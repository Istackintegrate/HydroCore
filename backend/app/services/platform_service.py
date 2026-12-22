"""Platform owner tools: see every company on HydroCore and suspend or reactivate one."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.core import tenancy
from app.core.clock import iso, now_iso, utcnow
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Forbidden, NotFound
from app.services import audit_service, company_service, security_service, subscription_service, wallet_service


def _owner_only(ctx: Ctx) -> None:
    if not ctx.require_principal().is_platform:
        raise Forbidden("Only the platform owner can do this")


def _stats(ctx: Ctx, schema_name: str) -> dict[str, Any]:
    s = tenancy.safe_schema(schema_name)
    try:
        counts = ctx.conn.execute(
            f"SELECT COUNT(*) AS users, COUNT(*) FILTER (WHERE is_active = 1) AS active_users, "
            f"MAX(last_login_at) AS last_login_at FROM {s}.users").fetchone()
        admin = ctx.conn.execute(
            f"SELECT u.email, u.full_name FROM {s}.users u JOIN {s}.roles r ON r.id = u.role_id "
            "WHERE r.name = 'admin' ORDER BY u.id LIMIT 1").fetchone()
    except Exception:  # a company whose schema is unreachable must not break the whole list
        return {"user_count": 0, "active_user_count": 0, "last_login_at": None, "admin_email": None,
                "admin_name": None}
    return {"user_count": int(counts["users"]), "active_user_count": int(counts["active_users"]),
            "last_login_at": counts["last_login_at"],
            "admin_email": admin["email"] if admin else None, "admin_name": admin["full_name"] if admin else None}


def _row(ctx: Ctx, c: tenancy.Company, balance_kobo: int = 0) -> dict[str, Any]:
    sub = subscription_service.state_for(ctx, c.id)
    return {"subscription_state": sub["state"], "subscription_days_left": sub["days_left"],
            "plan_code": sub["plan_code"], "subscription_ends_at": sub["ends_at"],
            "balance_kobo": balance_kobo, "id": c.id, "name": c.name, "slug": c.slug, "status": c.status, "is_home": c.is_home,
            "created_at": c.created_at, "suspended_at": c.suspended_at, "suspended_reason": c.suspended_reason,
            **_stats(ctx, c.schema_name)}


def summary(ctx: Ctx) -> dict[str, Any]:
    _owner_only(ctx)
    p = tenancy.platform(ctx.settings)
    rows = ctx.conn.execute(f"SELECT schema_name, status, created_at FROM {p}.companies "
                            "WHERE status <> 'provisioning'").fetchall()
    since = iso(utcnow() - timedelta(days=30))
    total_users = sum(_stats(ctx, r["schema_name"])["user_count"] for r in rows)
    pending = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.applications WHERE status = 'pending'").fetchone()[0])
    return {"pending_applications": pending, "companies": len(rows),
            "active": sum(1 for r in rows if r["status"] == "active"),
            "suspended": sum(1 for r in rows if r["status"] == "suspended"),
            "joined_last_30_days": sum(1 for r in rows if r["created_at"] >= since),
            "users": total_users, **wallet_service.owner_totals(ctx), **subscription_service.owner_counts(ctx)}


def list_companies(ctx: Ctx, *, page: int, page_size: int, search: str | None,
                   status: str | None) -> tuple[list[dict[str, Any]], int]:
    _owner_only(ctx)
    p = tenancy.platform(ctx.settings)
    where, params = ["status <> 'provisioning'"], list[Any]()
    if status:
        where.append("status = ?")
        params.append(status)
    if search:
        where.append("name ILIKE ? ESCAPE '\\'")
        params.append("%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    clause = " AND ".join(where)
    total = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.companies WHERE {clause}", params).fetchone()[0])
    rows = ctx.conn.execute(
        f"SELECT {tenancy._COLUMNS} FROM {p}.companies WHERE {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        [*params, page_size, (page - 1) * page_size]).fetchall()
    companies = [tenancy._company(r) for r in rows]
    bal = wallet_service.balances(ctx, [c.id for c in companies])
    return [_row(ctx, c, bal.get(c.id, 0)) for c in companies], total


def set_status(ctx: Ctx, company_id: int, *, suspend: bool, reason: str | None) -> dict[str, Any]:
    _owner_only(ctx)
    company = tenancy.get_company(ctx.conn, ctx.settings, company_id)
    if company is None or company.status == "provisioning":
        raise NotFound("Company not found")
    if company.is_home:
        raise BusinessRuleError("The platform owner's own company cannot be suspended", code="HOME_COMPANY")
    target = "suspended" if suspend else "active"
    if company.status == target:
        raise BusinessRuleError(f"This company is already {target}", code="NO_CHANGE")
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        ctx.conn.execute(
            f"UPDATE {p}.companies SET status = ?, suspended_at = ?, suspended_reason = ? WHERE id = ?",
            (target, now_iso() if suspend else None, reason if suspend else None, company_id))
        audit_service.record(ctx, "company.suspended" if suspend else "company.reactivated", "company",
                             company_id, after={"name": company.name, "reason": reason})
        security_service.record_event(ctx, "company.suspended" if suspend else "company.reactivated",
                                      user_id=ctx.actor_id, resource="platform",
                                      details={"company_id": company_id, "name": company.name})
    updated = tenancy.get_company(ctx.conn, ctx.settings, company_id)
    assert updated is not None
    return _row(ctx, updated, wallet_service.balances(ctx, [company_id]).get(company_id, 0))


def list_applications(ctx: Ctx, *, page: int, page_size: int, search: str | None,
                      status: str | None) -> tuple[list[dict[str, Any]], int]:
    _owner_only(ctx)
    p = tenancy.platform(ctx.settings)
    where, params = ["TRUE"], list[Any]()
    if status:
        where.append("status = ?")
        params.append(status)
    if search:
        like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(company_name ILIKE ? ESCAPE '\\' OR email::text ILIKE ? ESCAPE '\\' "
                     "OR rc_number ILIKE ? ESCAPE '\\')")
        params += [like, like, like]
    clause = " AND ".join(where)
    total = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.applications WHERE {clause}", params).fetchone()[0])
    rows = ctx.conn.execute(
        f"SELECT {company_service.APPLICATION_COLUMNS} FROM {p}.applications WHERE {clause} "
        "ORDER BY (status = 'pending') DESC, id DESC LIMIT ? OFFSET ?",
        [*params, page_size, (page - 1) * page_size]).fetchall()
    return [dict(r) for r in rows], total


def approve_application(ctx: Ctx, application_id: int) -> dict[str, Any]:
    _owner_only(ctx)
    company_service.approve(ctx, application_id)
    return _application(ctx, application_id)


def reject_application(ctx: Ctx, application_id: int, reason: str) -> dict[str, Any]:
    _owner_only(ctx)
    company_service.reject(ctx, application_id, reason)
    return _application(ctx, application_id)


def _application(ctx: Ctx, application_id: int) -> dict[str, Any]:
    p = tenancy.platform(ctx.settings)
    return dict(ctx.conn.execute(
        f"SELECT {company_service.APPLICATION_COLUMNS} FROM {p}.applications WHERE id = ?", (application_id,)).fetchone())


def company_exists(ctx: Ctx, company_id: int) -> bool:
    c = tenancy.get_company(ctx.conn, ctx.settings, company_id)
    return c is not None and c.status != "provisioning"
