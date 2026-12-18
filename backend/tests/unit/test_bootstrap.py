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


def _reset(settings, email, password):
    return replace(settings, bootstrap_admin_email=email, bootstrap_admin_password=password, bootstrap_reset_password=True)


def test_reset_gives_the_admin_a_new_password_unlocks_and_ends_sessions(settings, client, db):
    assert bootstrap_admin(db, _with(settings, "boss@example.com", GOOD)) == "created"
    old = client.post("/api/v1/auth/login", json={"email": "boss@example.com", "password": GOOD}).get_json()
    user = users_repo.get_by_email(db, "boss@example.com")
    users_repo.set_fields(db, user["id"], {"locked_until": "2999-01-01T00:00:00+00:00"})
    new = "Another-Passw0rd-77"
    assert bootstrap_admin(db, _reset(settings, "boss@example.com", new)) == "reset"
    assert client.post("/api/v1/auth/login", json={"email": "boss@example.com", "password": GOOD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "boss@example.com", "password": new}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old['access_token']}"}).status_code == 401


def test_reset_is_off_unless_the_switch_is_set(settings, db):
    bootstrap_admin(db, _with(settings, "boss@example.com", GOOD))
    assert bootstrap_admin(db, _with(settings, "boss@example.com", "Another-Passw0rd-77")) == "not_needed"


def test_reset_refuses_a_non_admin_and_creates_a_missing_admin(settings, db, make_user):
    make_user("viewer", email="v@example.com")
    with pytest.raises(ConfigError):
        bootstrap_admin(db, _reset(settings, "v@example.com", GOOD))
    assert bootstrap_admin(db, _reset(settings, "new@example.com", GOOD)) == "created"
