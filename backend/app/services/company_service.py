"""Company onboarding. A company applies with details the owner can verify; approval creates its workspace."""

from __future__ import annotations

from typing import Any

import psycopg

from app.core import security, tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.core.migrate import latest_version, migrate
from app.repositories import users as users_repo
from app.services import audit_service, security_service, settings_service, subscription_service

APPLICATION_COLUMNS = ("id, company_name, rc_number, business_type, industry, address, city, state, phone, website, "
                       "tin, description, contact_name, contact_role, email, referral, logo, status, review_note, "
                       "reviewed_at, company_id, created_at")


def _provision(ctx: Ctx, *, name: str, full_name: str, email: str, password_hash: str) -> tenancy.Company:
    """Create the workspace, its schema and its first administrator. Leaves nothing behind on failure."""
    s = ctx.settings
    p = tenancy.platform(s)
    schema = tenancy.new_schema_name(s)
    home_schema = tenancy.safe_schema(s.db_schema or "public")
    row = ctx.conn.execute(
        f"INSERT INTO {p}.companies (name, slug, schema_name, status, created_at, trial_ends_at) "
        f"VALUES (?, ?, ?, 'provisioning', ?, ?) RETURNING id",
        (name, tenancy.slugify(name), schema, now_iso(), subscription_service.new_trial_end(ctx))).fetchone()
    assert row is not None
    company_id = int(row[0])
    try:
        tenancy.claim_email(ctx, email, company_id)
        ctx.conn.raw.execute(f"CREATE SCHEMA {tenancy.safe_schema(schema)}")
        ctx.conn.raw.execute(f"SET search_path TO {tenancy.safe_schema(schema)}, public")
        ctx.company_id = company_id
        migrate(ctx.conn, home=False)
        admin_role = users_repo.role_by_name(ctx.conn, "admin")
        assert admin_role is not None
        with transaction(ctx.conn):
            now = now_iso()
            user_id = users_repo.create(ctx.conn, {
                "email": email, "full_name": full_name, "role_id": admin_role["id"],
                "password_hash": password_hash, "department": None, "created_at": now, "updated_at": now,
            })
        ctx.conn.raw.execute(f"SET search_path TO {home_schema}, public")
        ctx.company_id = tenancy.HOME_ID
        # Recorded in the owner's own log: the acting user lives there, not in the new company's schema.
        with transaction(ctx.conn):
            audit_service.record(ctx, "company.created", "company", company_id,
                                 after={"name": name, "admin_user_id": user_id})
        ctx.conn.execute(f"UPDATE {p}.companies SET status = 'active', schema_version = ? WHERE id = ?",
                         (latest_version(), company_id))
    except BaseException:
        ctx.conn.raw.execute(f"SET search_path TO {home_schema}, public")
        ctx.company_id = tenancy.HOME_ID
        ctx.conn.raw.execute(f"DROP SCHEMA IF EXISTS {tenancy.safe_schema(schema)} CASCADE")
        ctx.conn.execute(f"DELETE FROM {p}.companies WHERE id = ?", (company_id,))
        raise
    company = tenancy.get_company(ctx.conn, s, company_id)
    assert company is not None
    return company


def apply(ctx: Ctx, data: dict[str, Any], *, password: str) -> int:
    """Public: record an application. Nothing is created until the platform owner approves it."""
    p = tenancy.platform(ctx.settings)
    email = data["email"].strip().lower()
    if tenancy.email_in_use(ctx, email):
        raise Conflict("An account with this email already exists. Sign in instead.", code="EMAIL_TAKEN")
    logo = settings_service.check_logo(data["logo"], max_bytes=100_000) if data.get("logo") else None
    password_hash = security.hash_password(password, ctx.settings.password_scrypt_n)
    cols = ["company_name", "rc_number", "business_type", "industry", "address", "city", "state", "phone",
            "website", "tin", "description", "contact_name", "contact_role", "referral", "logo"]
    values = [(logo if c == "logo" else data.get(c)) or None for c in cols]
    try:
        row = ctx.conn.execute(
            f"INSERT INTO {p}.applications ({', '.join(cols)}, email, password_hash, ip, created_at) "
            f"VALUES ({', '.join('?' for _ in cols)}, ?, ?, ?, ?) RETURNING id",
            (*values, email, password_hash, ctx.meta.ip, now_iso())).fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict("An application for this email is already waiting for review.",
                       code="APPLICATION_EXISTS") from exc
    assert row is not None
    return int(row[0])


def application_for_login(ctx: Ctx, email: str) -> Any:
    """The latest application for an email, with its password hash, for the sign-in message only."""
    p = tenancy.platform(ctx.settings)
    return ctx.conn.execute(
        f"SELECT status, password_hash, review_note FROM {p}.applications WHERE email = ? "
        "ORDER BY id DESC LIMIT 1", (email,)).fetchone()


def get_application(ctx: Ctx, application_id: int) -> Any:
    p = tenancy.platform(ctx.settings)
    row = ctx.conn.execute(f"SELECT {APPLICATION_COLUMNS}, password_hash FROM {p}.applications WHERE id = ?",
                           (application_id,)).fetchone()
    if row is None:
        raise NotFound("Application not found")
    return row


def approve(ctx: Ctx, application_id: int) -> tenancy.Company:
    app = get_application(ctx, application_id)
    if app["status"] != "pending":
        raise BusinessRuleError(f"This application was already {app['status']}", code="ALREADY_REVIEWED")
    company = _provision(ctx, name=app["company_name"], full_name=app["contact_name"], email=app["email"].lower(),
                         password_hash=app["password_hash"])
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        ctx.conn.execute(
            f"UPDATE {p}.applications SET status = 'approved', reviewed_at = ?, company_id = ?, "
            "review_note = NULL WHERE id = ?", (now_iso(), company.id, application_id))
        if app["logo"]:
            # The logo they sent with the application becomes the company's logo from their first sign-in.
            ctx.conn.execute(f"UPDATE {p}.companies SET logo = ? WHERE id = ?", (app["logo"], company.id))
        audit_service.record(ctx, "application.approved", "application", application_id,
                             after={"company": app["company_name"], "company_id": company.id})
        security_service.record_event(ctx, "application.approved", user_id=ctx.actor_id, resource="platform",
                                      details={"application_id": application_id, "company_id": company.id})
    return company


def reject(ctx: Ctx, application_id: int, reason: str) -> None:
    app = get_application(ctx, application_id)
    if app["status"] != "pending":
        raise BusinessRuleError(f"This application was already {app['status']}", code="ALREADY_REVIEWED")
    p = tenancy.platform(ctx.settings)
    with transaction(ctx.conn):
        ctx.conn.execute(f"UPDATE {p}.applications SET status = 'rejected', review_note = ?, reviewed_at = ? "
                         "WHERE id = ?", (reason, now_iso(), application_id))
        audit_service.record(ctx, "application.rejected", "application", application_id,
                             after={"company": app["company_name"], "reason": reason})
        security_service.record_event(ctx, "application.rejected", user_id=ctx.actor_id, resource="platform",
                                      details={"application_id": application_id})
