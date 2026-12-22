"""Subscriptions: a free trial, then a plan paid for by bank transfer and confirmed by the platform owner.

A company's access runs until the later of its trial end and its paid-until date. After that comes a short grace
period (everything still works, with a warning), then the company is read-only: staff can still sign in, look at
their data and open the Subscription page, but cannot record anything new until a payment is approved. The platform
owner's own company and demo companies are never charged or locked.
"""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from app.core import tenancy
from app.core.clock import iso, now_iso, parse_iso, utcnow
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, Forbidden, NotFound
from app.services import audit_service

PLAN_COLUMNS = "code, name, monthly_kobo, yearly_kobo, max_users, perks, sort_order, is_active"
PAYMENT_COLUMNS = ("id, company_id, plan_code, period, amount_kobo, reference, status, review_note, requested_by, "
                   "created_at, reviewed_at, paid_until_after")
PERIOD_DAYS = {"monthly": 30, "yearly": 365}
MAX_PENDING = 3
MAX_EXTEND_DAYS = 365


def _p(ctx: Ctx) -> str:
    return tenancy.platform(ctx.settings)


def _owner_only(ctx: Ctx) -> None:
    if not ctx.require_principal().is_platform:
        raise Forbidden("Only the platform owner can do this")


def settings_row(ctx: Ctx) -> dict[str, Any]:
    row = ctx.conn.execute(
        f"SELECT bank_name, account_number, account_name, grace_days, trial_days FROM {_p(ctx)}.subscription_settings "
        "WHERE id = 1").fetchone()
    assert row is not None
    return dict(row)


def new_trial_end(ctx: Ctx) -> str:
    days = int(ctx.conn.execute(f"SELECT trial_days FROM {_p(ctx)}.subscription_settings WHERE id = 1").fetchone()[0])
    return iso(utcnow() + timedelta(days=days))


def list_plans(ctx: Ctx, *, include_inactive: bool = False) -> list[dict[str, Any]]:
    where = "" if include_inactive else "WHERE is_active = 1"
    rows = ctx.conn.execute(f"SELECT {PLAN_COLUMNS} FROM {_p(ctx)}.subscription_plans {where} ORDER BY sort_order, code"
                            ).fetchall()
    return [{**dict(r), "is_active": bool(r["is_active"])} for r in rows]


def _plan(ctx: Ctx, code: str) -> dict[str, Any]:
    row = ctx.conn.execute(f"SELECT {PLAN_COLUMNS} FROM {_p(ctx)}.subscription_plans WHERE code = ?", (code,)).fetchone()
    if not row:
        raise NotFound("That plan does not exist")
    return {**dict(row), "is_active": bool(row["is_active"])}


def compute_state(*, trial_ends_at: str | None, paid_until: str | None, exempt: bool, grace_days: int,
                  restricted: bool = False) -> dict[str, Any]:
    """Pure function of the dates, so every rule can be tested without a clock."""
    if exempt:
        return {"state": "free", "ends_at": None, "days_left": None, "locked": False}
    now = utcnow()
    if restricted:  # the platform owner limited this company by hand; dates no longer matter
        ends = max((d for d in (trial_ends_at, paid_until) if d), default=None)
        return {"state": "restricted", "ends_at": ends, "days_left": 0, "locked": True}
    ends = max((d for d in (trial_ends_at, paid_until) if d), default=None)
    if ends is None:
        return {"state": "expired", "ends_at": None, "days_left": 0, "locked": True}
    end_dt = parse_iso(ends)
    if now <= end_dt:
        paying = bool(paid_until) and parse_iso(paid_until) >= now  # type: ignore[arg-type]
        return {"state": "active" if paying else "trial", "ends_at": ends,
                "days_left": max(0, math.ceil((end_dt - now).total_seconds() / 86400)), "locked": False}
    if now <= end_dt + timedelta(days=grace_days):
        left = max(0, math.ceil((end_dt + timedelta(days=grace_days) - now).total_seconds() / 86400))
        return {"state": "grace", "ends_at": ends, "days_left": left, "locked": False}
    return {"state": "expired", "ends_at": ends, "days_left": 0, "locked": True}


def _company_row(ctx: Ctx, company_id: int) -> dict[str, Any]:
    row = ctx.conn.execute(
        f"SELECT id, name, is_home, demo, trial_ends_at, paid_until, plan_code, restricted_at, restricted_reason FROM {_p(ctx)}.companies WHERE id = ?",
        (company_id,)).fetchone()
    if not row:
        raise NotFound("Company not found")
    return dict(row)


def state_for(ctx: Ctx, company_id: int, *, grace_days: int | None = None) -> dict[str, Any]:
    c = _company_row(ctx, company_id)
    grace = settings_row(ctx)["grace_days"] if grace_days is None else grace_days
    trial = c["trial_ends_at"]
    if c["demo"]:  # the demo shows prospects exactly what a customer sees: a trial that always has days left
        trial = iso(utcnow() + timedelta(days=settings_row(ctx)["trial_days"]))
    state = compute_state(trial_ends_at=trial, paid_until=c["paid_until"], exempt=bool(c["is_home"]),
                          grace_days=int(grace), restricted=bool(c["restricted_at"]) and not c["demo"])
    if c["demo"]:
        state["locked"] = False  # ...but a demo is never locked
    return {**state,
            "plan_code": c["plan_code"], "restricted_reason": c["restricted_reason"], "trial_ends_at": trial, "paid_until": c["paid_until"],
            "company_name": c["name"]}


def is_locked(ctx: Ctx) -> bool:
    """Used by the request pipeline: a locked company may read, but not change anything."""
    principal = ctx.principal
    if principal is None or principal.is_platform:
        return False
    return bool(state_for(ctx, principal.company_id)["locked"])


def plan_user_limit(ctx: Ctx) -> int | None:
    """The staff cap of the company's paid plan. Trials and exempt companies have no cap."""
    st = state_for(ctx, ctx.company_id)
    if st["state"] in ("free", "trial") or not st["plan_code"]:
        return None
    row = ctx.conn.execute(f"SELECT max_users FROM {_p(ctx)}.subscription_plans WHERE code = ?",
                           (st["plan_code"],)).fetchone()
    return int(row[0]) if row and row[0] is not None else None


def status(ctx: Ctx) -> dict[str, Any]:
    cfg = settings_row(ctx)
    st = state_for(ctx, ctx.company_id, grace_days=cfg["grace_days"])
    bank = {k: cfg[k] for k in ("bank_name", "account_number", "account_name")}
    pending = int(ctx.conn.execute(
        f"SELECT COUNT(*) FROM {_p(ctx)}.subscription_payments WHERE company_id = ? AND status = 'pending'",
        (ctx.company_id,)).fetchone()[0])
    return {**st, "grace_days": cfg["grace_days"], "plans": list_plans(ctx), "bank": bank,
            "pending_payments": pending}


def _payments(ctx: Ctx, where: str, args: tuple[Any, ...], page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    p = _p(ctx)
    total = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.subscription_payments s WHERE {where}", args).fetchone()[0])
    rows = ctx.conn.execute(
        f"SELECT s.id, s.company_id, c.name AS company_name, s.plan_code, s.period, s.amount_kobo, s.reference, "
        f"s.status, s.review_note, s.requested_by, s.created_at, s.reviewed_at, s.paid_until_after "
        f"FROM {p}.subscription_payments s JOIN {p}.companies c ON c.id = s.company_id WHERE {where} "
        "ORDER BY (s.status = 'pending') DESC, s.id DESC LIMIT ? OFFSET ?",
        (*args, page_size, (page - 1) * page_size)).fetchall()
    return [dict(r) for r in rows], total


def list_mine(ctx: Ctx, *, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    return _payments(ctx, "s.company_id = ?", (ctx.company_id,), page, page_size)


def list_all(ctx: Ctx, *, page: int, page_size: int, status_filter: str | None) -> tuple[list[dict[str, Any]], int]:
    _owner_only(ctx)
    if status_filter:
        return _payments(ctx, "s.status = ?", (status_filter,), page, page_size)
    return _payments(ctx, "TRUE", (), page, page_size)


def submit_payment(ctx: Ctx, *, plan_code: str, period: str, reference: str) -> dict[str, Any]:
    principal = ctx.require_principal()
    if principal.is_platform:
        raise BusinessRuleError("The platform owner's workspace is not charged", code="NOT_BILLABLE")
    plan = _plan(ctx, plan_code)
    if not plan["is_active"]:
        raise BusinessRuleError("That plan is no longer on offer", code="PLAN_UNAVAILABLE")
    amount = int(plan["monthly_kobo"] if period == "monthly" else plan["yearly_kobo"])
    if plan["max_users"] is not None:
        staff = int(ctx.conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0])
        if staff > int(plan["max_users"]):
            raise BusinessRuleError(
                f"You have {staff} active staff accounts and {plan['name']} allows {plan['max_users']}. "
                "Deactivate some staff or choose a bigger plan.", code="PLAN_TOO_SMALL")
    p = _p(ctx)
    with transaction(ctx.conn):
        ctx.conn.execute(f"SELECT id FROM {p}.companies WHERE id = ? FOR UPDATE", (ctx.company_id,))
        if int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.subscription_payments WHERE company_id = ? "
                                "AND status = 'pending'", (ctx.company_id,)).fetchone()[0]) >= MAX_PENDING:
            raise BusinessRuleError("Payments are already waiting for review. Wait for them to be confirmed.",
                                    code="TOO_MANY_PENDING")
        dup = ctx.conn.execute(f"SELECT 1 FROM {p}.subscription_payments WHERE company_id = ? AND reference = ? "
                               "AND status IN ('pending', 'approved')", (ctx.company_id, reference)).fetchone()
        if dup:
            raise Conflict("You already sent a payment with this reference", code="DUPLICATE_REFERENCE")
        row = ctx.conn.execute(
            f"INSERT INTO {p}.subscription_payments (company_id, plan_code, period, amount_kobo, reference, "
            f"requested_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING {PAYMENT_COLUMNS}",
            (ctx.company_id, plan_code, period, amount, reference, principal.email, now_iso())).fetchone()
        audit_service.record(ctx, "subscription.payment_submitted", "subscription_payment", row["id"],
                             after={"plan": plan_code, "period": period, "amount_kobo": amount, "reference": reference})
    out = dict(row)
    out["company_name"] = _company_row(ctx, ctx.company_id)["name"]
    return out


def cancel_payment(ctx: Ctx, payment_id: int) -> dict[str, Any]:
    p = _p(ctx)
    with transaction(ctx.conn):
        row = ctx.conn.execute(f"SELECT {PAYMENT_COLUMNS} FROM {p}.subscription_payments WHERE id = ? "
                               "AND company_id = ? FOR UPDATE", (payment_id, ctx.company_id)).fetchone()
        if not row:
            raise NotFound("Payment not found")
        if row["status"] != "pending":
            raise Conflict(f"This payment is already {row['status']}")
        updated = ctx.conn.execute(
            f"UPDATE {p}.subscription_payments SET status = 'cancelled', reviewed_at = ? WHERE id = ? "
            f"RETURNING {PAYMENT_COLUMNS}", (now_iso(), payment_id)).fetchone()
        audit_service.record(ctx, "subscription.payment_cancelled", "subscription_payment", payment_id)
    out = dict(updated)
    out["company_name"] = _company_row(ctx, ctx.company_id)["name"]
    return out


# ---------------- platform owner ----------------

def _new_paid_until(c: dict[str, Any], days: int) -> str:
    """Time is added after whatever the company already has, so paying early or during the trial loses nothing."""
    base = utcnow()
    for d in (c["trial_ends_at"], c["paid_until"]):
        if d and parse_iso(d) > base:
            base = parse_iso(d)
    return iso(base + timedelta(days=days))


def review_payment(ctx: Ctx, payment_id: int, *, approve: bool, note: str | None) -> dict[str, Any]:
    _owner_only(ctx)
    p = _p(ctx)
    with transaction(ctx.conn):
        row = ctx.conn.execute(f"SELECT {PAYMENT_COLUMNS} FROM {p}.subscription_payments WHERE id = ? FOR UPDATE",
                               (payment_id,)).fetchone()
        if not row:
            raise NotFound("Payment not found")
        if row["status"] != "pending":
            raise Conflict(f"This payment is already {row['status']}")
        company_id = int(row["company_id"])
        until = None
        if approve:
            ctx.conn.execute(f"SELECT id FROM {p}.companies WHERE id = ? FOR UPDATE", (company_id,))
            c = _company_row(ctx, company_id)
            until = _new_paid_until(c, PERIOD_DAYS[row["period"]])
            ctx.conn.execute(f"UPDATE {p}.companies SET paid_until = ?, plan_code = ? WHERE id = ?",
                             (until, row["plan_code"], company_id))
        updated = ctx.conn.execute(
            f"UPDATE {p}.subscription_payments SET status = ?, review_note = ?, reviewed_at = ?, paid_until_after = ? "
            f"WHERE id = ? RETURNING {PAYMENT_COLUMNS}",
            ("approved" if approve else "rejected", note, now_iso(), until, payment_id)).fetchone()
        audit_service.record(ctx, f"subscription.payment_{'approved' if approve else 'rejected'}",
                             "subscription_payment", payment_id,
                             after={"company_id": company_id, "plan": row["plan_code"], "paid_until": until})
    out = dict(updated)
    out["company_name"] = _company_row(ctx, company_id)["name"]
    return out


def extend(ctx: Ctx, company_id: int, *, days: int, reason: str) -> dict[str, Any]:
    """Give a company extra days (a gift, or a payment that arrived outside the app)."""
    _owner_only(ctx)
    if days < 1 or days > MAX_EXTEND_DAYS:
        raise BusinessRuleError(f"Days must be between 1 and {MAX_EXTEND_DAYS}", code="INVALID_DAYS")
    p = _p(ctx)
    with transaction(ctx.conn):
        ctx.conn.execute(f"SELECT id FROM {p}.companies WHERE id = ? FOR UPDATE", (company_id,))
        c = _company_row(ctx, company_id)
        if c["is_home"] or c["demo"]:
            raise BusinessRuleError("This workspace is never charged", code="NOT_BILLABLE")
        until = _new_paid_until(c, days)
        ctx.conn.execute(f"UPDATE {p}.companies SET paid_until = ? WHERE id = ?", (until, company_id))
        audit_service.record(ctx, "subscription.extended", "company", company_id,
                             after={"days": days, "reason": reason, "paid_until": until})
    return state_for(ctx, company_id)


def update_plan(ctx: Ctx, code: str, **fields: Any) -> dict[str, Any]:
    _owner_only(ctx)
    plan = _plan(ctx, code)
    merged = {**plan, **{k: v for k, v in fields.items() if k in plan and (v is not None or k == "max_users")}}
    p = _p(ctx)
    with transaction(ctx.conn):
        ctx.conn.execute(
            f"UPDATE {p}.subscription_plans SET name = ?, monthly_kobo = ?, yearly_kobo = ?, max_users = ?, "
            "perks = ?, is_active = ? WHERE code = ?",
            (merged["name"], merged["monthly_kobo"], merged["yearly_kobo"], merged["max_users"], merged["perks"],
             1 if merged["is_active"] else 0, code))
        if not int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.subscription_plans WHERE is_active = 1").fetchone()[0]):
            raise BusinessRuleError("At least one plan must stay on offer", code="NO_ACTIVE_PLAN")
        audit_service.record(ctx, "subscription.plan_updated", "subscription_plan", None,
                             before={"code": code, **{k: plan[k] for k in ("name", "monthly_kobo", "yearly_kobo")}},
                             after={k: merged[k] for k in ("name", "monthly_kobo", "yearly_kobo", "max_users",
                                                           "is_active")})
    return _plan(ctx, code)


def update_settings(ctx: Ctx, **fields: Any) -> dict[str, Any]:
    _owner_only(ctx)
    cfg = {**settings_row(ctx), **fields}
    with transaction(ctx.conn):
        ctx.conn.execute(
            f"UPDATE {_p(ctx)}.subscription_settings SET bank_name = ?, account_number = ?, account_name = ?, "
            "grace_days = ?, trial_days = ? WHERE id = 1",
            (cfg["bank_name"], cfg["account_number"], cfg["account_name"], cfg["grace_days"], cfg["trial_days"]))
        audit_service.record(ctx, "subscription.settings_updated", "subscription_settings", None,
                             after={"grace_days": cfg["grace_days"], "trial_days": cfg["trial_days"]})
    return settings_row(ctx)


def restrict(ctx: Ctx, company_id: int, *, restricted: bool, reason: str | None) -> dict[str, Any]:
    """Limit a company to read-only (for example, because it has not paid), or lift the limit."""
    _owner_only(ctx)
    p = _p(ctx)
    with transaction(ctx.conn):
        ctx.conn.execute(f"SELECT id FROM {p}.companies WHERE id = ? FOR UPDATE", (company_id,))
        c = _company_row(ctx, company_id)
        if c["is_home"] or c["demo"]:
            raise BusinessRuleError("This workspace is never restricted", code="NOT_BILLABLE")
        if restricted and c["restricted_at"]:
            raise Conflict("This company is already restricted")
        if not restricted and not c["restricted_at"]:
            raise Conflict("This company is not restricted")
        ctx.conn.execute(f"UPDATE {p}.companies SET restricted_at = ?, restricted_reason = ? WHERE id = ?",
                         (now_iso() if restricted else None, reason if restricted else None, company_id))
        audit_service.record(ctx, "subscription.restricted" if restricted else "subscription.unrestricted", "company",
                             company_id, after={"reason": reason})
    return state_for(ctx, company_id)


def owner_counts(ctx: Ctx) -> dict[str, int]:
    p = _p(ctx)
    pending = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.subscription_payments WHERE status = 'pending'"
                                   ).fetchone()[0])
    grace = settings_row(ctx)["grace_days"]
    counts = {"subscribed_companies": 0, "trial_companies": 0, "payment_due_companies": 0,
              "restricted_companies": 0}
    rows = ctx.conn.execute(f"SELECT id FROM {p}.companies WHERE NOT is_home AND NOT demo "
                            "AND status <> 'provisioning'").fetchall()
    for r in rows:
        st = state_for(ctx, int(r["id"]), grace_days=grace)["state"]
        key = {"active": "subscribed_companies", "trial": "trial_companies", "grace": "payment_due_companies",
               "expired": "payment_due_companies", "restricted": "restricted_companies"}[st]
        counts[key] += 1
    return {"pending_subscription_payments": pending, **counts}
