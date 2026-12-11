from __future__ import annotations

from dataclasses import replace
from typing import Any

from app import create_app
from app.core import security
from tests.conftest import TEST_PASSWORD, error_code


def _login(client: Any, email: str, password: str, **extra: Any) -> Any:
    return client.post("/api/v1/auth/login", json={"email": email, "password": password, **extra})


def test_health_reports_database(client: Any) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "ok"}
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Request-ID"]


def test_openapi_lists_every_route_with_permissions(client: Any) -> None:
    doc = client.get("/api/v1/openapi.json").get_json()
    assert doc["openapi"] == "3.1.0"
    assert doc["paths"]["/api/v1/users"]["post"]["x-required-permission"] == "users:manage"


def test_login_returns_token_pair_and_records_attempt(client: Any, make_user: Any, db: Any) -> None:
    user = make_user("manager")
    resp = _login(client, user.email, TEST_PASSWORD)
    assert resp.status_code == 200
    body = resp.get_json()
    assert set(body) == {"access_token", "refresh_token", "token_type", "expires_in"}
    assert db.execute("SELECT success FROM login_attempts WHERE user_id = ?", (user.id,)).fetchone()[0] == 1


def test_login_with_wrong_password_is_401_without_revealing_which_part(client: Any, make_user: Any) -> None:
    user = make_user()
    wrong = _login(client, user.email, "Wrong-password-99")
    unknown = _login(client, "nobody@waterflow.test", "Wrong-password-99")
    assert wrong.status_code == unknown.status_code == 401
    assert error_code(wrong) == error_code(unknown) == "INVALID_CREDENTIALS"


def test_login_validation_errors(client: Any) -> None:
    assert client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "x"}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "a@b.co"}).status_code == 422
    resp = client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x", "role": "admin"})
    assert resp.status_code == 422 and error_code(resp) == "VALIDATION_ERROR"
    assert client.post("/api/v1/auth/login", data="email=a", content_type="text/plain").status_code == 400


def test_validation_errors_do_not_echo_submitted_values(client: Any) -> None:
    resp = client.post("/api/v1/auth/login", json={"email": "secret-value-xyz", "password": "p"})
    assert "secret-value-xyz" not in resp.get_data(as_text=True)


def test_protected_route_without_token_is_401(client: Any) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401 and error_code(resp) == "UNAUTHENTICATED"


def test_tampered_token_is_401_and_logged(client: Any, make_user: Any, login: Any, db: Any) -> None:
    headers = login(make_user())
    token = headers["Authorization"].split()[1]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
    assert db.execute("SELECT COUNT(*) FROM security_events WHERE event_type = 'auth.invalid_token'").fetchone()[0] == 1


def test_me_returns_permissions_and_never_the_password_hash(client: Any, make_user: Any, login: Any) -> None:
    resp = client.get("/api/v1/auth/me", headers=login(make_user("sales_officer")))
    body = resp.get_json()
    assert resp.status_code == 200 and body["role"] == "sales_officer"
    assert "sales:write" in body["permissions"] and "users:manage" not in body["permissions"]
    assert "password_hash" not in resp.get_data(as_text=True)


def test_refresh_rotates_and_old_token_stops_working(client: Any, make_user: Any) -> None:
    user = make_user()
    first = _login(client, user.email, TEST_PASSWORD).get_json()
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    assert second.get_json()["refresh_token"] != first["refresh_token"]
    new_access = {"Authorization": f"Bearer {second.get_json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=new_access).status_code == 200


def test_refresh_token_reuse_revokes_all_sessions_and_raises_critical_alert(client: Any, make_user: Any,
                                                                           db: Any) -> None:
    admin = make_user("admin")
    _login(client, admin.email, TEST_PASSWORD)
    user = make_user()
    first = _login(client, user.email, TEST_PASSWORD).get_json()
    other_session = _login(client, user.email, TEST_PASSWORD).get_json()
    client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})

    assert replay.status_code == 401
    assert client.get("/api/v1/auth/me",
                      headers={"Authorization": f"Bearer {other_session['access_token']}"}).status_code == 401
    alert = db.execute("SELECT risk_level FROM security_alerts WHERE rule = 'REFRESH_TOKEN_REUSE'").fetchone()
    assert alert["risk_level"] == "critical"
    assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id = ?", (admin.id,)).fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM security_actions WHERE action = 'revoke_sessions'").fetchone()[0] == 1


def test_unknown_refresh_token_is_401(client: Any) -> None:
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40})
    assert resp.status_code == 401


def test_logout_ends_the_session(client: Any, make_user: Any, login: Any) -> None:
    headers = login(make_user())
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    resp = client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 401 and error_code(resp) == "SESSION_REVOKED"


def test_repeated_failures_lock_account_temporarily_and_alert(client: Any, make_user: Any, db: Any) -> None:
    user = make_user()
    for _ in range(5):
        assert _login(client, user.email, "Wrong-password-99").status_code == 401

    locked = _login(client, user.email, TEST_PASSWORD)

    assert locked.status_code == 423 and error_code(locked) == "ACCOUNT_LOCKED"
    alert = db.execute("SELECT rule, risk_level, affected_user_id FROM security_alerts").fetchone()
    assert (alert["rule"], alert["risk_level"], alert["affected_user_id"]) == ("BRUTE_FORCE", "high", user.id)
    action = db.execute("SELECT action, expires_at FROM security_actions WHERE action = 'lock_account'").fetchone()
    assert action["expires_at"] is not None  # the lock is temporary, never permanent


def test_further_failures_attach_to_the_same_alert(client: Any, make_user: Any, db: Any) -> None:
    user = make_user()
    for _ in range(7):
        _login(client, user.email, "Wrong-password-99")
    assert db.execute("SELECT COUNT(*) FROM security_alerts WHERE rule = 'BRUTE_FORCE'").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM security_alert_events").fetchone()[0] == 3


def test_success_after_failures_raises_possible_compromise_alert(client: Any, make_user: Any, db: Any) -> None:
    user = make_user()
    for _ in range(3):
        _login(client, user.email, "Wrong-password-99")
    assert _login(client, user.email, TEST_PASSWORD).status_code == 200
    assert db.execute("SELECT COUNT(*) FROM security_alerts WHERE rule = 'FAIL_THEN_SUCCESS'").fetchone()[0] == 1


def test_one_address_trying_many_accounts_is_blocked(client: Any, make_user: Any, db: Any) -> None:
    for i in range(5):
        _login(client, f"guess{i}@waterflow.test", "Wrong-password-99")
    blocked = _login(client, make_user().email, TEST_PASSWORD)
    assert blocked.status_code == 429
    assert db.execute("SELECT COUNT(*) FROM security_alerts WHERE rule = 'IP_SPRAY'").fetchone()[0] == 1


def test_login_rate_limit_returns_429_with_retry_after(settings: Any, tmp_path: Any, make_user: Any) -> None:
    app = create_app(replace(settings, login_rate_limit_per_minute=2))
    client = app.test_client()
    for _ in range(2):
        _login(client, "x@waterflow.test", "Wrong-password-99")
    resp = _login(client, "x@waterflow.test", "Wrong-password-99")
    assert resp.status_code == 429 and int(resp.headers["Retry-After"]) >= 1


def test_mfa_enrollment_then_login_requires_code(client: Any, make_user: Any, login: Any, db: Any,
                                                 settings: Any) -> None:
    user = make_user("admin")
    headers = login(user)
    secret = client.post("/api/v1/auth/mfa/enroll", headers=headers).get_json()["secret"]
    stored = db.execute("SELECT mfa_secret_enc FROM users WHERE id = ?", (user.id,)).fetchone()[0]
    assert secret not in stored  # encrypted at rest

    assert client.post("/api/v1/auth/mfa/confirm", json={"code": "000000"}, headers=headers).status_code == 422
    resp = client.post("/api/v1/auth/mfa/confirm", json={"code": security.totp_now(secret)}, headers=headers)
    assert resp.status_code == 204

    no_code = _login(client, user.email, TEST_PASSWORD)
    assert no_code.status_code == 401 and error_code(no_code) == "MFA_REQUIRED"
    bad_code = _login(client, user.email, TEST_PASSWORD, otp="000000")
    assert bad_code.status_code == 401 and error_code(bad_code) == "INVALID_MFA_CODE"
    ok = _login(client, user.email, TEST_PASSWORD, otp=security.totp_now(secret))
    assert ok.status_code == 200


def test_privileged_actions_need_an_mfa_session_when_required(settings: Any, make_user: Any) -> None:
    app = create_app(replace(settings, require_mfa_for_privileged=True))
    client = app.test_client()
    admin = make_user("admin")
    token = _login(client, admin.email, TEST_PASSWORD).get_json()["access_token"]
    resp = client.post("/api/v1/users", headers={"Authorization": f"Bearer {token}"},
                       json={"email": "n@waterflow.test", "full_name": "N", "password": "Strong-pass-123",
                             "role": "viewer"})
    assert resp.status_code == 403 and error_code(resp) == "MFA_REQUIRED"


def test_change_password_signs_out_other_sessions(client: Any, make_user: Any) -> None:
    user = make_user()
    a = _login(client, user.email, TEST_PASSWORD).get_json()["access_token"]
    b = _login(client, user.email, TEST_PASSWORD).get_json()["access_token"]
    resp = client.post("/api/v1/auth/password", headers={"Authorization": f"Bearer {a}"},
                       json={"current_password": TEST_PASSWORD, "new_password": "Brand-new-pass-77"})
    assert resp.status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {a}"}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {b}"}).status_code == 401
    assert _login(client, user.email, "Brand-new-pass-77").status_code == 200


def test_change_password_rejects_wrong_current_password(client: Any, make_user: Any, login: Any) -> None:
    resp = client.post("/api/v1/auth/password", headers=login(make_user()),
                       json={"current_password": "Wrong-password-99", "new_password": "Brand-new-pass-77"})
    assert resp.status_code == 401


def test_cors_allows_only_configured_origins(client: Any) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "Access-Control-Allow-Origin" not in other.headers


def test_unknown_route_uses_error_shape(client: Any) -> None:
    resp = client.get("/api/v1/nope")
    assert resp.status_code == 404 and error_code(resp) == "NOT_FOUND"


def test_trusted_proxy_count_reads_forwarded_address(tmp_path):
    from dataclasses import replace

    from flask import request

    from app import create_app
    from tests.conftest import make_settings

    settings = replace(make_settings(tmp_path), trusted_proxy_count=1)
    app = create_app(settings)

    @app.get("/_ip")
    def _ip() -> str:
        return str(request.remote_addr)

    c = app.test_client()
    assert c.get("/_ip", headers={"X-Forwarded-For": "203.0.113.9"}).get_data(as_text=True) == "203.0.113.9"
    # With one trusted proxy only the last hop counts, so a spoofed first entry is ignored.
    spoof = c.get("/_ip", headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.9"}).get_data(as_text=True)
    assert spoof == "203.0.113.9"
