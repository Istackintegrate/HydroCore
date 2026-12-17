"""Operational commands.

    python -m app.cli migrate
    python -m app.cli create-admin --email you@example.com --name "Your Name"   (password read from a prompt)
    python -m app.cli gen-key
    python -m app.cli openapi > openapi.json
    python -m app.cli run-jobs        (from cron: overdue invoices, maintenance due, expiring stock)
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys

from app.core import security
from app.core.clock import now_iso
from app.core.config import ConfigError, load_settings
from app.core.db import connect, transaction
from app.core.migrate import migrate
from app.core.tenancy import ensure_platform
from app.repositories import users as users_repo


def _migrate() -> int:
    settings = load_settings()
    conn = connect(settings.database_url, settings.db_schema)
    applied = migrate(conn)
    print(f"Applied: {', '.join(applied) if applied else 'nothing new'}")
    ensure_platform(conn, settings)
    # Bring every company's schema up to date too.
    from app.core.tenancy import platform, safe_schema
    for row in conn.execute(f"SELECT id, name, schema_name FROM {platform(settings)}.companies "
                            "WHERE NOT is_home AND status <> 'provisioning'").fetchall():
        conn.raw.execute(f"SET search_path TO {safe_schema(row['schema_name'])}, public")
        done = migrate(conn, home=False)
        print(f"  {row['name']}: {', '.join(done) if done else 'up to date'}")
    return 0


def _create_admin(email: str, name: str) -> int:
    settings = load_settings()
    conn = connect(settings.database_url, settings.db_schema)
    migrate(conn)
    if users_repo.get_by_email(conn, email):
        print("A user with that email already exists.", file=sys.stderr)
        return 1
    password = getpass.getpass("Password (min 12 chars, letters and digits): ")
    if len(password) < 12 or password.isalpha() or password.isdigit():
        print("Password does not meet the policy.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat password: ") != password:
        print("Passwords do not match.", file=sys.stderr)
        return 1
    role = users_repo.role_by_name(conn, "admin")
    assert role is not None
    now = now_iso()
    with transaction(conn):
        users_repo.create(conn, {"email": email, "full_name": name, "role_id": role["id"],
                                 "password_hash": security.hash_password(password, settings.password_scrypt_n),
                                 "created_at": now, "updated_at": now})
    print(f"Administrator {email} created. Enable two-factor authentication after the first sign-in.")
    return 0


def _run_jobs() -> int:
    from app.core.context import Ctx, RequestMeta
    from app.core.ratelimit import SlidingWindowLimiter
    from app.services import jobs_service

    settings = load_settings()
    conn = connect(settings.database_url, settings.db_schema)
    ctx = Ctx(conn=conn, settings=settings, limiter=SlidingWindowLimiter(), meta=RequestMeta(ip="scheduler"))
    results = jobs_service.run_all(ctx)
    print(json.dumps(results))
    return 1 if "failed" in results.values() else 0


def _openapi() -> int:
    from app import create_app
    from app.core.openapi import build_openapi
    from app.core.routing import REGISTRY

    create_app()
    print(json.dumps(build_openapi(REGISTRY), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate")
    admin = sub.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    sub.add_parser("gen-key")
    sub.add_parser("openapi")
    sub.add_parser("run-jobs")
    args = parser.parse_args(argv)
    try:
        if args.command == "migrate":
            return _migrate()
        if args.command == "create-admin":
            return _create_admin(args.email, args.name)
        if args.command == "run-jobs":
            return _run_jobs()
        if args.command == "gen-key":
            print(security.SecretBox.generate_key())
            return 0
        return _openapi()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
