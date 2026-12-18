"""Settings: a person's own profile, and the company profile that admins keep up to date."""

from __future__ import annotations

import base64
import binascii
from typing import Any

from app.core import tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, NotFound
from app.services import audit_service

COMPANY_FIELDS = ("phone", "address", "city", "state", "website", "about", "bank_name", "account_number", "account_name")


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
        f"SELECT id, name, status, logo, {', '.join(COMPANY_FIELDS)} FROM {p}.companies WHERE id = ?",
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
    bank_keys = {"bank_name", "account_number", "account_name"}
    if bank_keys & clean.keys():
        # The bank account is one unit: either all three are set or all are empty.
        current = get_company(ctx)
        merged = {k: clean.get(k, current[k]) for k in bank_keys}
        if any(merged.values()) and not all(merged.values()):
            raise BusinessRuleError("Give the bank, the 10-digit account number and the account name together",
                                    code="INCOMPLETE_BANK_ACCOUNT")
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        cols = list(clean)
        ctx.conn.execute(f"UPDATE {p}.companies SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
                         [*clean.values(), ctx.company_id])
        audit_service.record(ctx, "company.profile_updated", "company", ctx.company_id, after=clean)
    return get_company(ctx)


MAX_LOGO_BYTES = 150_000
_MAGIC = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff", "image/webp": b"RIFF"}


def check_logo(data_url: str, max_bytes: int = MAX_LOGO_BYTES) -> str:
    """Only a real small PNG, JPEG or WebP picture is accepted: SVG is refused because it can carry scripts."""
    head, sep, body = data_url.partition(";base64,")
    mime = head.removeprefix("data:")
    if not sep or not head.startswith("data:") or mime not in _MAGIC:
        raise BusinessRuleError("Use a PNG, JPEG or WebP picture", code="INVALID_LOGO")
    try:
        raw = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        raise BusinessRuleError("That picture could not be read", code="INVALID_LOGO") from None
    if not raw.startswith(_MAGIC[mime]) or (mime == "image/webp" and raw[8:12] != b"WEBP"):
        raise BusinessRuleError("That file is not a real picture of the type it claims", code="INVALID_LOGO")
    if len(raw) > max_bytes:
        raise BusinessRuleError(f"The picture is too large. Use one under {max_bytes // 1000} KB", code="LOGO_TOO_LARGE")
    return data_url


def set_logo(ctx: Ctx, data_url: str | None) -> dict[str, Any]:
    value = check_logo(data_url) if data_url else None
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        ctx.conn.execute(f"UPDATE {p}.companies SET logo = ? WHERE id = ?", (value, ctx.company_id))
        audit_service.record(ctx, "company.logo_changed" if value else "company.logo_removed", "company", ctx.company_id)
    return get_company(ctx)
