"""Security intelligence engine: records events, runs detection rules, scores risk, raises alerts
and applies bounded automated responses.

Automated responses are limited to temporary, reversible actions: a timed account lock, session
revocation, a timed IP block and admin notification. The engine never deletes records, never
permanently disables accounts and never touches financial data.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from app.core.clock import ago_iso, iso, now_iso, utcnow
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, NotFound
from app.repositories import security as repo
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.repositories.base import Row
from app.services import audit_service, notification_service, risk

EVENT_SEVERITY: dict[str, str] = {
    "auth.login_failed": "low",
    "auth.login_succeeded": "informational",
    "auth.login_locked_account": "medium",
    "auth.invalid_token": "low",
    "auth.invalid_refresh": "low",
    "auth.refresh_reuse": "critical",
    "auth.password_changed": "informational",
    "auth.mfa_enabled": "informational",
    "auth.mfa_disabled": "medium",
    "authz.denied": "low",
    "api.rate_limited": "low",
    "user.created": "informational",
    "user.role_changed": "medium",
    "user.deactivated": "medium",
    "user.reactivated": "low",
    "user.password_reset": "medium",
    "inventory.adjustment": "informational",
    "finance.payment_recorded": "informational",
    "security.account_unlocked": "low",
    "wallet.transfer": "informational",
    "wallet.owner_credit": "low",
    "wallet.owner_debit": "medium",
    "wallet.request_reviewed": "informational",
    "system.job_failed": "high",
}

ALERT_TRANSITIONS: dict[str, set[str]] = {
    "open": {"investigating", "resolved", "dismissed"},
    "investigating": {"resolved", "dismissed", "open"},
    "resolved": {"open"},
    "dismissed": {"open"},
}


@dataclass
class AlertSpec:
    rule: str
    title: str
    reason: str
    recommended_action: str
    factors: risk.RiskFactors
    dedupe_key: str
    affected_user_id: int | None = None
    resource: str | None = None
    actions: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


# ---------------------------------------------------------------- recording

def record_event(ctx: Ctx, event_type: str, *, user_id: int | None = None, resource: str | None = None,
                 details: dict[str, Any] | None = None) -> int:
    """Store one security event and evaluate detection rules against it, in one transaction."""
    details = details or {}
    with transaction(ctx.conn):
        event_id = repo.add_event(ctx.conn, {
            "event_type": event_type,
            "severity": EVENT_SEVERITY.get(event_type, "informational"),
            "user_id": user_id,
            "ip": ctx.meta.ip,
            "resource": resource,
            "details_json": json.dumps(details, default=str),
            "request_id": ctx.meta.request_id,
            "created_at": now_iso(),
        })
        for spec in _evaluate(ctx, event_type, user_id, resource, details):
            raise_alert(ctx, spec, event_ids=[event_id])
    return event_id


# ---------------------------------------------------------------- detection rules

def _evaluate(ctx: Ctx, event_type: str, user_id: int | None, resource: str | None,
              details: dict[str, Any]) -> list[AlertSpec]:
    rule = _RULES.get(event_type)
    return rule(ctx, user_id, resource, details) if rule else []


def _privileged(ctx: Ctx, user_id: int | None) -> bool:
    if user_id is None:
        return False
    user = users_repo.get(ctx.conn, user_id)
    return bool(user and user["role"] in {"admin", "manager"})


def _off_hours(ctx: Ctx) -> bool:
    return risk.is_off_hours(utcnow(), ctx.settings)


def _rule_login_failed(ctx: Ctx, user_id: int | None, _resource: str | None,
                       details: dict[str, Any]) -> list[AlertSpec]:
    s = ctx.settings
    since = ago_iso(minutes=s.login_window_minutes)
    specs: list[AlertSpec] = []
    if user_id is not None:
        failures = sessions_repo.failures_since(ctx.conn, user_id, since)
        if failures >= s.login_max_failures:
            specs.append(AlertSpec(
                rule="BRUTE_FORCE",
                title="Repeated failed sign-ins on one account",
                reason=f"{failures} failed sign-in attempts in {s.login_window_minutes} minutes.",
                recommended_action="Confirm with the account owner. The account is locked for "
                                   f"{s.lockout_minutes} minutes; reset the password if the owner did not do this.",
                factors=risk.RiskFactors("BRUTE_FORCE", frequency=failures - s.login_max_failures + 1,
                                         resource="auth", off_hours=_off_hours(ctx),
                                         actor_privileged=_privileged(ctx, user_id)),
                dedupe_key=f"BRUTE_FORCE:user:{user_id}",
                affected_user_id=user_id, resource="auth",
                actions=[("lock_account", {"user_id": user_id, "minutes": s.lockout_minutes})],
            ))
    ip = ctx.meta.ip
    if ip:
        emails = sessions_repo.distinct_emails_failed_from_ip(ctx.conn, ip, since)
        if emails >= 5:
            specs.append(AlertSpec(
                rule="IP_SPRAY",
                title="One address is trying many accounts",
                reason=f"{emails} different accounts failed sign-in from {ip} in {s.login_window_minutes} minutes.",
                recommended_action=f"Sign-ins from {ip} are blocked for {s.lockout_minutes} minutes. "
                                   "Block the address at the firewall if it continues.",
                factors=risk.RiskFactors("IP_SPRAY", frequency=emails - 4, resource="auth",
                                         off_hours=_off_hours(ctx)),
                dedupe_key=f"IP_SPRAY:ip:{ip}", resource="auth",
                actions=[("block_ip", {"ip": ip, "minutes": s.lockout_minutes})],
            ))
    return specs


def _rule_login_succeeded(ctx: Ctx, user_id: int | None, _resource: str | None,
                          details: dict[str, Any]) -> list[AlertSpec]:
    prior = int(details.get("prior_failures", 0))
    if user_id is None or prior < 3:
        return []
    return [AlertSpec(
        rule="FAIL_THEN_SUCCESS",
        title="Successful sign-in after repeated failures",
        reason=f"Signed in after {prior} failed attempts. This can mean a guessed password.",
        recommended_action="Ask the account owner to confirm this sign-in. If they did not, revoke their sessions "
                           "and reset the password.",
        factors=risk.RiskFactors("FAIL_THEN_SUCCESS", frequency=prior - 2, resource="auth",
                                 off_hours=_off_hours(ctx), actor_privileged=_privileged(ctx, user_id)),
        dedupe_key=f"FAIL_THEN_SUCCESS:user:{user_id}", affected_user_id=user_id, resource="auth",
    )]


def _rule_refresh_reuse(ctx: Ctx, user_id: int | None, _resource: str | None,
                        details: dict[str, Any]) -> list[AlertSpec]:
    if user_id is None:
        return []
    return [AlertSpec(
        rule="REFRESH_TOKEN_REUSE",
        title="A used session token was presented again",
        reason="A refresh token that had already been exchanged was reused. The token was probably copied.",
        recommended_action="All sessions for this account were signed out. Reset the password and check the device.",
        factors=risk.RiskFactors("REFRESH_TOKEN_REUSE", resource="auth", authorized=False,
                                 actor_privileged=_privileged(ctx, user_id)),
        dedupe_key=f"REFRESH_TOKEN_REUSE:user:{user_id}", affected_user_id=user_id, resource="auth",
        actions=[("revoke_sessions", {"user_id": user_id, "reason": "refresh_token_reuse"})],
    )]


def _rule_authz_denied(ctx: Ctx, user_id: int | None, resource: str | None,
                       details: dict[str, Any]) -> list[AlertSpec]:
    if user_id is None:
        return []
    count = repo.count_events(ctx.conn, event_type="authz.denied", since=ago_iso(minutes=10), user_id=user_id)
    if count < 5:
        return []
    return [AlertSpec(
        rule="AUTHZ_DENIED_BURST",
        title="Repeated attempts to reach restricted areas",
        reason=f"{count} requests for actions this account is not permitted to perform in 10 minutes "
               f"(latest: {details.get('permission')}).",
        recommended_action="Review what the account was trying to reach. Revoke its sessions if it looks deliberate.",
        factors=risk.RiskFactors("AUTHZ_DENIED_BURST", frequency=count - 4, resource=resource,
                                 authorized=False, off_hours=_off_hours(ctx)),
        dedupe_key=f"AUTHZ_DENIED_BURST:user:{user_id}", affected_user_id=user_id, resource=resource,
    )]


def _rule_role_changed(ctx: Ctx, user_id: int | None, _resource: str | None,
                       details: dict[str, Any]) -> list[AlertSpec]:
    new_role = details.get("new_role")
    escalation = new_role in {"admin", "manager"}
    rule = "PRIVILEGE_ESCALATION" if escalation else "PRIVILEGE_CHANGE"
    return [AlertSpec(
        rule=rule,
        title="Account role changed" + (" to a privileged role" if escalation else ""),
        reason=f"Role changed from {details.get('old_role')} to {new_role} by user {details.get('changed_by')}.",
        recommended_action="Confirm the change was approved. Revert it from Staff & Permissions if not.",
        factors=risk.RiskFactors(rule, resource="users", off_hours=_off_hours(ctx)),
        dedupe_key=f"{rule}:user:{user_id}:{new_role}", affected_user_id=user_id, resource="users",
    )]


def _rule_inventory_adjustment(ctx: Ctx, user_id: int | None, _resource: str | None,
                               details: dict[str, Any]) -> list[AlertSpec]:
    value = abs(int(details.get("value_kobo", 0)))
    z = details.get("z_score")
    where = f"{details.get('item_kind')} {details.get('item_id')}"
    if value >= ctx.settings.large_adjustment_value_kobo:
        return [AlertSpec(
            rule="LARGE_STOCK_ADJUSTMENT",
            title="Large stock adjustment",
            reason=f"Adjustment of {details.get('quantity')} on {where} worth ₦{value / 100:,.2f}, "
                   f"at or above the review threshold. Reason given: {details.get('reason')!r}.",
            recommended_action="Check the adjustment against a physical count and the approving manager.",
            factors=risk.RiskFactors("LARGE_STOCK_ADJUSTMENT", resource="inventory", off_hours=_off_hours(ctx)),
            dedupe_key=f"LARGE_STOCK_ADJUSTMENT:{where}:{details.get('movement_id')}",
            affected_user_id=user_id, resource="inventory",
        )]
    if z is not None and float(z) >= 3.0:
        return [AlertSpec(
            rule="ANOMALOUS_STOCK_ADJUSTMENT",
            title="Unusual stock adjustment",
            reason=f"Adjustment of {details.get('quantity')} on {where} is {float(z):.1f} standard deviations "
                   "above this item's usual adjustments.",
            recommended_action="Confirm the adjustment with the storekeeper and a physical count.",
            factors=risk.RiskFactors("ANOMALOUS_STOCK_ADJUSTMENT", frequency=int(float(z)) - 2,
                                     resource="inventory", off_hours=_off_hours(ctx)),
            dedupe_key=f"ANOMALOUS_STOCK_ADJUSTMENT:{where}:{details.get('movement_id')}",
            affected_user_id=user_id, resource="inventory",
        )]
    return []


def _rule_payment(ctx: Ctx, user_id: int | None, _resource: str | None,
                  details: dict[str, Any]) -> list[AlertSpec]:
    amount = int(details.get("amount_kobo", 0))
    if not (_off_hours(ctx) and amount >= ctx.settings.large_adjustment_value_kobo):
        return []
    return [AlertSpec(
        rule="OFF_HOURS_LARGE_PAYMENT",
        title="Large payment recorded outside business hours",
        reason=f"Payment of ₦{amount / 100:,.2f} recorded outside business hours "
               f"(receipt {details.get('receipt_number')}).",
        recommended_action="Match the payment against the bank statement or cash book.",
        factors=risk.RiskFactors("OFF_HOURS_LARGE_PAYMENT", resource="payments", off_hours=True),
        dedupe_key=f"OFF_HOURS_LARGE_PAYMENT:{details.get('receipt_number')}",
        affected_user_id=user_id, resource="payments",
    )]


def _rule_rate_limited(ctx: Ctx, user_id: int | None, _resource: str | None,
                       details: dict[str, Any]) -> list[AlertSpec]:
    ip = ctx.meta.ip
    if not ip:
        return []
    count = repo.count_events(ctx.conn, event_type="api.rate_limited", since=ago_iso(minutes=10), ip=ip)
    if count < 3:
        return []
    return [AlertSpec(
        rule="RATE_LIMIT_ABUSE",
        title="Excessive request activity",
        reason=f"{count} rate-limit violations from {ip} in 10 minutes on {details.get('limit')}.",
        recommended_action="Watch for continued activity and block the address upstream if it persists.",
        factors=risk.RiskFactors("RATE_LIMIT_ABUSE", frequency=count - 2, resource="auth"),
        dedupe_key=f"RATE_LIMIT_ABUSE:ip:{ip}", resource="auth",
    )]


_RULES = {
    "auth.login_failed": _rule_login_failed,
    "auth.login_succeeded": _rule_login_succeeded,
    "auth.refresh_reuse": _rule_refresh_reuse,
    "authz.denied": _rule_authz_denied,
    "user.role_changed": _rule_role_changed,
    "inventory.adjustment": _rule_inventory_adjustment,
    "finance.payment_recorded": _rule_payment,
    "api.rate_limited": _rule_rate_limited,
}


# ---------------------------------------------------------------- alerts and responses

def raise_alert(ctx: Ctx, spec: AlertSpec, *, event_ids: list[int]) -> int:
    with transaction(ctx.conn):
        now = now_iso()
        existing = repo.find_open_alert(ctx.conn, spec.dedupe_key, ago_iso(hours=24))
        value = risk.score(spec.factors)
        if existing:
            alert_id = int(existing["id"])
            updates: dict[str, object] = {"updated_at": now, "reason": spec.reason}
            if value > existing["risk_score"]:
                updates.update(risk_score=value, risk_level=risk.level_for(value))
            repo.update_alert(ctx.conn, alert_id, updates)
        else:
            alert_id = repo.add_alert(ctx.conn, {
                "rule": spec.rule, "title": spec.title, "reason": spec.reason,
                "recommended_action": spec.recommended_action, "risk_score": value,
                "risk_level": risk.level_for(value), "status": "open",
                "affected_user_id": spec.affected_user_id, "resource": spec.resource,
                "dedupe_key": spec.dedupe_key, "created_at": now, "updated_at": now,
            })
            level = risk.level_for(value)
            if level in {"high", "critical"}:
                notification_service.notify_permission_holders(
                    ctx, "security:read", kind="security_alert", severity=level,
                    title=f"[{level.upper()}] {spec.title}", body=spec.reason,
                    link=f"/security/alerts/{alert_id}",
                )
                _log_action(ctx, alert_id, "notify_admins", details={"level": level})
        for event_id in event_ids:
            repo.link_event(ctx.conn, alert_id, event_id)
        for action, params in spec.actions:
            _apply_action(ctx, alert_id, action, params)
    return alert_id


def _log_action(ctx: Ctx, alert_id: int | None, action: str, *, target_user_id: int | None = None,
                target_ip: str | None = None, performed_by: int | None = None,
                details: dict[str, Any] | None = None, expires_at: str | None = None) -> None:
    repo.add_action(ctx.conn, {
        "alert_id": alert_id, "action": action, "target_user_id": target_user_id, "target_ip": target_ip,
        "performed_by": performed_by, "details_json": json.dumps(details or {}, default=str),
        "expires_at": expires_at, "created_at": now_iso(),
    })


def _apply_action(ctx: Ctx, alert_id: int, action: str, params: dict[str, Any]) -> None:
    if action == "lock_account":
        until = iso(utcnow() + timedelta(minutes=int(params["minutes"])))
        users_repo.set_fields(ctx.conn, int(params["user_id"]), {"locked_until": until, "updated_at": now_iso()})
        _log_action(ctx, alert_id, action, target_user_id=int(params["user_id"]), expires_at=until,
                    details={"minutes": params["minutes"]})
    elif action == "revoke_sessions":
        count = sessions_repo.revoke_all_for_user(ctx.conn, int(params["user_id"]), str(params["reason"]), now_iso())
        _log_action(ctx, alert_id, action, target_user_id=int(params["user_id"]), details={"sessions": count})
    elif action == "block_ip":
        minutes = int(params["minutes"])
        ctx.limiter.block(f"ip:{params['ip']}", minutes * 60)
        _log_action(ctx, alert_id, action, target_ip=str(params["ip"]),
                    expires_at=iso(utcnow() + timedelta(minutes=minutes)), details={"minutes": minutes})
    else:
        raise ValueError(f"unknown automated action {action}")


# ---------------------------------------------------------------- command centre queries

def overview(ctx: Ctx) -> dict[str, Any]:
    since_24h = ago_iso(hours=24)
    counts = repo.event_counts_by_type(ctx.conn, since_24h)
    open_by_level = repo.open_alert_counts_by_level(ctx.conn)
    if open_by_level.get("critical"):
        status = "critical"
    elif open_by_level.get("high"):
        status = "high_risk"
    elif open_by_level.get("medium"):
        status = "suspicious"
    elif open_by_level.get("low") or open_by_level.get("informational"):
        status = "monitoring"
    else:
        status = "normal"
    return {
        "status": status,
        "open_alerts_by_level": {lvl: open_by_level.get(lvl, 0) for lvl in risk.RISK_LEVELS},
        "last_24h": {
            "failed_logins": counts.get("auth.login_failed", 0),
            "successful_logins": counts.get("auth.login_succeeded", 0),
            "permission_denials": counts.get("authz.denied", 0),
            "rate_limit_violations": counts.get("api.rate_limited", 0),
            "invalid_tokens": counts.get("auth.invalid_token", 0) + counts.get("auth.invalid_refresh", 0),
            "token_reuse": counts.get("auth.refresh_reuse", 0),
            "privilege_changes": counts.get("user.role_changed", 0),
            "stock_adjustments": counts.get("inventory.adjustment", 0),
        },
        "recent_actions": [_action_out(a) for a in repo.recent_actions(ctx.conn, 10)],
        "generated_at": now_iso(),
    }


def _action_out(row: Row) -> Row:
    out = dict(row)
    out["details"] = json.loads(out.pop("details_json") or "{}")
    return out


def _event_out(row: Row) -> Row:
    out = dict(row)
    out["details"] = json.loads(out.pop("details_json") or "{}")
    return out


def list_events(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    rows, total = repo.list_events(ctx.conn, **filters)
    return [_event_out(r) for r in rows], total


def list_alerts(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_alerts(ctx.conn, **filters)


def alert_detail(ctx: Ctx, alert_id: int) -> Row:
    alert = repo.get_alert(ctx.conn, alert_id)
    if alert is None:
        raise NotFound("Alert not found")
    events = [_event_out(e) for e in repo.alert_events(ctx.conn, alert_id)]
    actions = [_action_out(a) for a in repo.alert_actions(ctx.conn, alert_id)]
    notes = repo.alert_notes(ctx.conn, alert_id)
    timeline = sorted(
        [{"at": e["created_at"], "kind": "event", "summary": e["event_type"]} for e in events]
        + [{"at": a["created_at"], "kind": "action", "summary": a["action"]} for a in actions]
        + [{"at": n["created_at"], "kind": "note", "summary": n["note"][:120]} for n in notes]
        + [{"at": alert["created_at"], "kind": "alert", "summary": f"alert raised ({alert['risk_level']})"}],
        key=lambda item: item["at"],
    )
    return {**alert, "events": events, "actions": actions, "notes": notes, "timeline": timeline}


def change_alert_status(ctx: Ctx, alert_id: int, new_status: str, note: str | None) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        alert = repo.get_alert(ctx.conn, alert_id)
        if alert is None:
            raise NotFound("Alert not found")
        if new_status not in ALERT_TRANSITIONS[alert["status"]]:
            raise BusinessRuleError(f"Cannot move an alert from {alert['status']} to {new_status}",
                                    code="INVALID_TRANSITION")
        now = now_iso()
        closing = new_status in {"resolved", "dismissed"}
        repo.update_alert(ctx.conn, alert_id, {
            "status": new_status, "updated_at": now,
            "resolved_at": now if closing else None, "resolved_by": principal.user_id if closing else None,
        })
        if note:
            repo.add_note(ctx.conn, {"alert_id": alert_id, "author_id": principal.user_id,
                                     "note": note, "created_at": now})
        audit_service.record(ctx, "security.alert_status_changed", "security_alert", alert_id,
                             before={"status": alert["status"]}, after={"status": new_status})
    return alert_detail(ctx, alert_id)


def add_note(ctx: Ctx, alert_id: int, note: str) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        if repo.get_alert(ctx.conn, alert_id) is None:
            raise NotFound("Alert not found")
        repo.add_note(ctx.conn, {"alert_id": alert_id, "author_id": principal.user_id,
                                 "note": note, "created_at": now_iso()})
        repo.update_alert(ctx.conn, alert_id, {"updated_at": now_iso()})
    return alert_detail(ctx, alert_id)


def revoke_user_sessions(ctx: Ctx, user_id: int, alert_id: int | None) -> int:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        if users_repo.get(ctx.conn, user_id) is None:
            raise NotFound("User not found")
        if alert_id is not None and repo.get_alert(ctx.conn, alert_id) is None:
            raise NotFound("Alert not found")
        count = sessions_repo.revoke_all_for_user(ctx.conn, user_id, "revoked_by_admin", now_iso())
        _log_action(ctx, alert_id, "revoke_sessions", target_user_id=user_id,
                    performed_by=principal.user_id, details={"sessions": count})
        audit_service.record(ctx, "security.sessions_revoked", "user", user_id, after={"sessions": count})
    return count


def unlock_account(ctx: Ctx, user_id: int) -> None:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        user = users_repo.get(ctx.conn, user_id)
        if user is None:
            raise NotFound("User not found")
        users_repo.set_fields(ctx.conn, user_id, {"locked_until": None, "updated_at": now_iso()})
        _log_action(ctx, None, "unlock_account", target_user_id=user_id, performed_by=principal.user_id)
        audit_service.record(ctx, "security.account_unlocked", "user", user_id,
                             before={"locked_until": user["locked_until"]}, after={"locked_until": None})
    record_event(ctx, "security.account_unlocked", user_id=user_id, resource="security")
