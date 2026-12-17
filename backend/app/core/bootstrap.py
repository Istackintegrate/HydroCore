"""One-time creation of the first administrator from environment variables.

Meant for hosts where nobody can run the CLI (for example Vercel). It acts only while the users
table is empty, so once any account exists it can never create or change anything. Remove both
variables after the first sign-in.
"""

from __future__ import annotations

import re

from app.core import security
from app.core.clock import now_iso
from app.core.config import ConfigError, Settings
from app.core.db import Conn, transaction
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
        if existing:
            return "not_needed"
        users_repo.create(conn, {
            "email": email, "full_name": "Administrator", "role_id": role["id"],
            "password_hash": security.hash_password(password, settings.password_scrypt_n),
            "created_at": now, "updated_at": now,
        })
    return "created"
