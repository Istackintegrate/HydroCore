from dataclasses import replace

import pytest

from app.core.bootstrap import bootstrap_admin, password_meets_policy
from app.core.config import ConfigError
from app.repositories import users as users_repo

GOOD = "Solid-Passw0rd-2026"


def _with(settings, email, password):
    return replace(settings, bootstrap_admin_email=email, bootstrap_admin_password=password)


def test_skipped_when_not_configured(settings, db):
    assert bootstrap_admin(db, settings) == "skipped"
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_creates_admin_when_no_users(settings, db):
    assert bootstrap_admin(db, _with(settings, "boss@example.com", GOOD)) == "created"
    user = users_repo.get_by_email(db, "boss@example.com")
    assert user is not None and user["password_hash"] != GOOD


def test_admin_can_sign_in(settings, client, db):
    bootstrap_admin(db, _with(settings, "boss@example.com", GOOD))
    res = client.post("/api/v1/auth/login", json={"email": "boss@example.com", "password": GOOD})
    assert res.status_code == 200


def test_never_touches_existing_users(settings, db, make_user):
    make_user("viewer")
    assert bootstrap_admin(db, _with(settings, "boss@example.com", GOOD)) == "not_needed"
    assert users_repo.get_by_email(db, "boss@example.com") is None


def test_second_run_is_a_no_op(settings, db):
    cfg = _with(settings, "boss@example.com", GOOD)
    assert bootstrap_admin(db, cfg) == "created"
    assert bootstrap_admin(db, cfg) == "not_needed"
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


@pytest.mark.parametrize("email,password", [
    ("boss@example.com", None), (None, GOOD), ("not-an-email", GOOD),
    ("boss@example.com", "short1"), ("boss@example.com", "onlylettersnodigits"),
])
def test_invalid_configuration_is_rejected(settings, db, email, password):
    with pytest.raises(ConfigError):
        bootstrap_admin(db, _with(settings, email, password))
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_password_policy():
    assert password_meets_policy(GOOD)
    assert not password_meets_policy("123456789012") and not password_meets_policy("abcdefghijkl")


def test_password_not_in_settings_repr(settings):
    assert GOOD not in repr(_with(settings, "boss@example.com", GOOD))
