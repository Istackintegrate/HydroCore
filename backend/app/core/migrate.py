"""Applies numbered SQL migrations once each, then syncs the role catalogue from code."""

from __future__ import annotations

from app.core.db import Conn
import re
from pathlib import Path

from app.core.clock import now_iso
from app.core.db import WRITE_LOCK_KEY, Conn, transaction
from app.core.permissions import ROLES, role_permissions

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_VERSION_RE = re.compile(r"^\d{4}_[a-z0-9_]+$")


def applied_versions(conn: Conn) -> set[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    return {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}


def latest_version() -> str:
    return max(p.stem for p in MIGRATIONS_DIR.glob("*.sql"))


def migrate(conn: Conn, *, home: bool = True) -> list[str]:
    # One migrator at a time (several serverless instances may start together).
    conn.raw.execute("SELECT pg_advisory_lock(%s)", [WRITE_LOCK_KEY + 1])
    try:
        done = applied_versions(conn)
        newly_applied: list[str] = []
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = path.stem
            if not _VERSION_RE.match(version):
                raise RuntimeError(f"Bad migration file name: {path.name}")
            if version in done:
                continue
            script = path.read_text(encoding="utf-8")
            with transaction(conn):
                conn.script(script)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)", (version, now_iso())
                )
            newly_applied.append(version)
        sync_roles(conn, home=home)
        return newly_applied
    finally:
        conn.raw.execute("SELECT pg_advisory_unlock(%s)", [WRITE_LOCK_KEY + 1])


def sync_roles(conn: Conn, *, home: bool = True) -> None:
    with transaction(conn):
        for name, (description, _) in ROLES.items():
            perms = role_permissions(name, home=home)
            conn.execute(
                "INSERT INTO roles (name, description) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET description = excluded.description",
                (name, description),
            )
            role_id = conn.execute("SELECT id FROM roles WHERE name = ?", (name,)).fetchone()[0]
            conn.execute("DELETE FROM role_permissions WHERE role_id = ?", (role_id,))
            conn.executemany(
                "INSERT INTO role_permissions (role_id, permission) VALUES (?, ?)",
                [(role_id, p) for p in sorted(perms)],
            )
