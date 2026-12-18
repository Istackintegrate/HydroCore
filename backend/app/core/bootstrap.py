"""One-time creation of the first administrator from environment variables.

Meant for hosts where nobody can run the CLI (for example Vercel). It acts only while the users
table is empty, so once any account exists it can never create or change anything. Remove both
variables after the first sign-in.

Recovery: when BOOTSTRAP_RESET_PASSWORD is "true" as well, the named administrator (and only an
administrator of the original company) gets the password from BOOTSTRAP_ADMIN_PASSWORD, is unlocked,
and every one of their sessions is ended. Only someone who can edit the host's variables can do this.
Remove the switch after signing in.
"""

from __future__ import annotations

import re

from app.core import security
from app.core.clock import now_iso
from app.core.config import ConfigError, Settings
from app.core.db import Conn, transaction
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def password_meets_policy(password: str) -> bool:
    return len(password) >= 12 and not password.isalpha() and not password.isdigit()


def bootstrap_admin(conn: Conn, settings: Settings) -> str:
    """Return "skipped", "created" or "not_needed". Never logs or returns the password."""
    email, password = settings.bootstrap_admin_email, settings.bootstrap_admin_password
    if not email and not password:
        return "skipped"
    if not email or not password:
        raise ConfigError("BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be set together")
    if not _EMAIL_RE.match(email):
        raise ConfigError("BOOTSTRAP_ADMIN_EMAIL is not a valid email address")
    if not password_meets_policy(password):
        raise ConfigError("BOOTSTRAP_ADMIN_PASSWORD must be 12+ characters with letters and digits")
    role = users_repo.role_by_name(conn, "admin")
    if role is None:
        raise ConfigError("admin role missing; run migrations first")
    now = now_iso()
    with transaction(conn):  # the global write lock serialises concurrent cold starts
        existing = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing and settings.bootstrap_reset_password:
            return _reset(conn, settings, email, password, role["id"], now)
        if existing:
            return "not_needed"
        users_repo.create(conn, {
            "email": email, "full_name": "Administrator", "role_id": role["id"],
            "password_hash": security.hash_password(password, settings.password_scrypt_n),
            "created_at": now, "updated_at": now,
        })
    return "created"


def _reset(conn: Conn, settings: Settings, email: str, password: str, admin_role_id: int, now: str) -> str:
    user = users_repo.get_by_email(conn, email)
    hashed = security.hash_password(password, settings.password_scrypt_n)
    if user is None:
        users_repo.create(conn, {
            "email": email, "full_name": "Administrator", "role_id": admin_role_id,
            "password_hash": hashed, "created_at": now, "updated_at": now,
        })
        return "created"
    if user["role_id"] != admin_role_id:
        raise ConfigError("BOOTSTRAP_ADMIN_EMAIL belongs to a user who is not an administrator; nothing was changed")
    users_repo.set_fields(conn, user["id"], {"password_hash": hashed, "locked_until": None, "is_active": 1,
                                             "updated_at": now})
    sessions_repo.revoke_all_for_user(conn, user["id"], "password_reset_by_host", now)
    return "reset"
