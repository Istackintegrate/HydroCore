"""Applies numbered SQL migrations once each, then syncs the role catalogue from code."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from app.core.permissions import ROLES

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_VERSION_RE = re.compile(r"^\d{4}_[a-z0-9_]+$")


def applied_versions(conn: sqlite3.Connection) -> set[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    return {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}


def migrate(conn: sqlite3.Connection) -> list[str]:
    done = applied_versions(conn)
    newly_applied: list[str] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = path.stem
        if not _VERSION_RE.match(version):
            raise RuntimeError(f"Bad migration file name: {path.name}")
        if version in done:
            continue
        script = path.read_text(encoding="utf-8")
        # executescript commits on its own; the version row is written in the same script.
        conn.executescript(
            "BEGIN;\n" + script +
            f"\nINSERT INTO schema_migrations (version, applied_at) "
            f"VALUES ('{version}', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));\nCOMMIT;"
        )
        newly_applied.append(version)
    sync_roles(conn)
    return newly_applied


def sync_roles(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN IMMEDIATE")
    try:
        for name, (description, perms) in ROLES.items():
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
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
