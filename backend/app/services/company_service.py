"""Company self-registration: a new private workspace with its own first administrator."""

from __future__ import annotations

from app.core import security, tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import Conflict
from app.core.migrate import latest_version, migrate
from app.repositories import users as users_repo
from app.services import audit_service


def register_company(ctx: Ctx, *, name: str, full_name: str, email: str, password: str) -> tenancy.Company:
    s = ctx.settings
    p = tenancy.platform(s)
    email = email.strip().lower()
    if tenancy.email_in_use(ctx, email):
        raise Conflict("An account with this email already exists. Sign in instead.", code="EMAIL_TAKEN")

    schema = tenancy.new_schema_name(s)
    home_schema = tenancy.safe_schema(s.db_schema or "public")
    row = ctx.conn.execute(
        f"INSERT INTO {p}.companies (name, slug, schema_name, status, created_at) "
        "VALUES (?, ?, ?, 'provisioning', ?) RETURNING id",
        (name, tenancy.slugify(name), schema, now_iso())).fetchone()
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
        password_hash = security.hash_password(password, s.password_scrypt_n)
        with transaction(ctx.conn):
            now = now_iso()
            user_id = users_repo.create(ctx.conn, {
                "email": email, "full_name": full_name, "role_id": admin_role["id"],
                "password_hash": password_hash, "department": None, "created_at": now, "updated_at": now,
            })
            audit_service.record(ctx, "company.registered", "company", company_id,
                                 after={"name": name, "admin_user_id": user_id})
        ctx.conn.execute(f"UPDATE {p}.companies SET status = 'active', schema_version = ? WHERE id = ?",
                         (latest_version(), company_id))
    except BaseException:
        # Leave nothing half-built behind.
        ctx.conn.raw.execute(f"SET search_path TO {home_schema}, public")
        ctx.company_id = tenancy.HOME_ID
        ctx.conn.raw.execute(f"DROP SCHEMA IF EXISTS {tenancy.safe_schema(schema)} CASCADE")
        ctx.conn.execute(f"DELETE FROM {p}.companies WHERE id = ?", (company_id,))
        raise
    company = tenancy.get_company(ctx.conn, s, company_id)
    assert company is not None
    return company
