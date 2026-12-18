"""Settings: a person's own profile, and the company profile that admins keep up to date."""

from __future__ import annotations

from typing import Any

from app.core import tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, NotFound
from app.services import audit_service

COMPANY_FIELDS = ("phone", "address", "city", "state", "website", "about")


def update_profile(ctx: Ctx, data: dict[str, Any]) -> dict[str, Any]:
    data = {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
    if "full_name" in data and not data["full_name"]:
        raise BusinessRuleError("Your name cannot be empty", code="INVALID_NAME")
    if "department" in data and data["department"] == "":
        data["department"] = None
    if not data:
        raise BusinessRuleError("Nothing to change", code="NO_CHANGE")
    uid = ctx.require_principal().user_id
    with transaction(ctx.conn):
        cols = list(data)
        row = ctx.conn.execute(
            f"UPDATE users SET {', '.join(c + ' = ?' for c in cols)}, updated_at = ? WHERE id = ? "
            "RETURNING full_name, department", [*data.values(), now_iso(), uid]).fetchone()
        audit_service.record(ctx, "profile.updated", "user", uid, after={k: data[k] for k in cols})
    return dict(row)


def get_company(ctx: Ctx) -> dict[str, Any]:
    p = tenancy.platform(ctx.settings)
    row = ctx.conn.execute(
        f"SELECT id, name, status, {', '.join(COMPANY_FIELDS)} FROM {p}.companies WHERE id = ?",
        (ctx.company_id,)).fetchone()
    if not row:
        raise NotFound("Company not found")
    return dict(row)


def update_company(ctx: Ctx, data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for k, v in data.items():
        v = v.strip() if isinstance(v, str) else v
        clean[k] = v or None if k != "name" else v
    if "name" in clean and not clean["name"]:
        raise BusinessRuleError("The company name cannot be empty", code="INVALID_NAME")
    if not clean:
        raise BusinessRuleError("Nothing to change", code="NO_CHANGE")
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        cols = list(clean)
        ctx.conn.execute(f"UPDATE {p}.companies SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
                         [*clean.values(), ctx.company_id])
        audit_service.record(ctx, "company.profile_updated", "company", ctx.company_id, after=clean)
    return get_company(ctx)
