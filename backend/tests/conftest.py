from __future__ import annotations

import itertools
import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.core import security
from app.core.clock import now_iso
from app.core.config import Settings, load_settings
from app.core.context import Ctx, RequestMeta
from app.core.db import connect, transaction
from app.core.migrate import migrate
from app.core.tenancy import ensure_platform
from app.core.ratelimit import SlidingWindowLimiter
from app.repositories import users as users_repo

TEST_PASSWORD = "Correct-horse-42"
_seq = itertools.count(1)


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:55432/postgres")


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    """Each test gets its own schema in the test database, so tests never see each other's rows."""
    base = load_settings({
        "APP_ENV": "test",
        "DATABASE_URL": TEST_DATABASE_URL,
        "DB_SCHEMA": f"t_{uuid.uuid4().hex[:12]}",
        "PLATFORM_SCHEMA": f"p_{uuid.uuid4().hex[:12]}",
        "JWT_SECRET": "test-secret-that-is-long-enough-for-hs256-0123456789",
        "MFA_ENCRYPTION_KEY": security.SecretBox.generate_key(),
        "PASSWORD_SCRYPT_N": "1024",
        "REQUIRE_MFA_FOR_PRIVILEGED": "false",
        "CORS_ORIGINS": "http://localhost:3000",
        # Keep business-hours rules deterministic: the whole day counts as business hours.
        "BUSINESS_HOURS_START": "0",
        "BUSINESS_HOURS_END": "24",
        "LOGIN_RATE_LIMIT_PER_MINUTE": "1000",
    })
    return replace(base, **overrides)


@pytest.fixture
def settings(tmp_path: Path) -> Iterator[Settings]:
    s = make_settings(tmp_path)
    yield s
    admin = connect(s.database_url)
    admin.raw.execute(f'DROP SCHEMA IF EXISTS "{s.db_schema}" CASCADE')
    for (name,) in admin.raw.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE %s",
                                      [s.platform_schema.replace("_", "\\_") + "%"]).fetchall():
        admin.raw.execute(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')
    admin.close()


@pytest.fixture
def app(settings: Settings) -> Flask:
    conn = connect(settings.database_url)
    conn.raw.execute(f'CREATE SCHEMA "{settings.db_schema}"')
    conn.close()
    conn = connect(settings.database_url, settings.db_schema)
    migrate(conn)
    ensure_platform(conn, settings)
    conn.close()
    return create_app(settings)


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def db(settings: Settings, app: Flask) -> Iterator[Any]:
    conn = connect(settings.database_url, settings.db_schema)
    yield conn
    conn.close()


@pytest.fixture
def ctx(settings: Settings, db: Any) -> Ctx:
    """Service-level context for unit tests that bypass HTTP."""
    return Ctx(conn=db, settings=settings, limiter=SlidingWindowLimiter(), meta=RequestMeta(ip="10.0.0.9"))


@dataclass
class TestUser:
    id: int
    email: str
    password: str
    role: str


@pytest.fixture
def make_user(db: Any, settings: Settings) -> Callable[..., TestUser]:
    def _make(role: str = "viewer", *, email: str | None = None, password: str = TEST_PASSWORD) -> TestUser:
        email = email or f"user{next(_seq)}@waterflow.test"
        role_row = users_repo.role_by_name(db, role)
        assert role_row is not None, role
        now = now_iso()
        with transaction(db):
            user_id = users_repo.create(db, {
                "email": email, "full_name": f"{role.title()} User", "role_id": role_row["id"],
                "password_hash": security.hash_password(password, settings.password_scrypt_n),
                "created_at": now, "updated_at": now,
            })
        return TestUser(user_id, email, password, role)

    return _make


@pytest.fixture
def login(client: FlaskClient) -> Callable[..., dict[str, str]]:
    def _login(user: TestUser, otp: str | None = None) -> dict[str, str]:
        body: dict[str, Any] = {"email": user.email, "password": user.password}
        if otp:
            body["otp"] = otp
        resp = client.post("/api/v1/auth/login", json=body)
        assert resp.status_code == 200, resp.get_json()
        return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}

    return _login


@pytest.fixture
def as_role(make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> Callable[[str], dict[str, str]]:
    def _as(role: str) -> dict[str, str]:
        return login(make_user(role))

    return _as


def error_code(resp: Any) -> str:
    return str(resp.get_json()["error"]["code"])
