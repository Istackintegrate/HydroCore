from __future__ import annotations

from typing import Any

from tests.conftest import TEST_PASSWORD, error_code

NEW_USER = {"email": "new.staff@waterflow.test", "full_name": "New Staff", "password": "Strong-pass-123",
            "role": "storekeeper", "department": "Stores"}


def test_admin_creates_user_and_it_is_audited(client: Any, as_role: Any, db: Any) -> None:
    resp = client.post("/api/v1/users", json=NEW_USER, headers=as_role("admin"))
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["role"] == "storekeeper" and "password" not in str(body)
    audit = db.execute("SELECT action, after_json FROM audit_logs WHERE entity = 'user'").fetchone()
    assert audit["action"] == "user.created" and "Strong-pass-123" not in audit["after_json"]


def test_duplicate_email_is_409(client: Any, as_role: Any) -> None:
    headers = as_role("admin")
    client.post("/api/v1/users", json=NEW_USER, headers=headers)
    resp = client.post("/api/v1/users", json={**NEW_USER, "email": NEW_USER["email"].upper()}, headers=headers)
    assert resp.status_code == 409 and error_code(resp) == "EMAIL_TAKEN"


def test_weak_password_and_unknown_role_are_422(client: Any, as_role: Any) -> None:
    headers = as_role("admin")
    assert client.post("/api/v1/users", json={**NEW_USER, "password": "short1"}, headers=headers).status_code == 422
    assert client.post("/api/v1/users", json={**NEW_USER, "password": "onlyletterslong"},
                       headers=headers).status_code == 422
    assert client.post("/api/v1/users", json={**NEW_USER, "role": "superuser"}, headers=headers).status_code == 422


def test_non_admin_cannot_create_users_and_denial_is_recorded(client: Any, as_role: Any, db: Any) -> None:
    resp = client.post("/api/v1/users", json=NEW_USER, headers=as_role("manager"))
    assert resp.status_code == 403
    assert db.execute("SELECT COUNT(*) FROM security_events WHERE event_type = 'authz.denied'").fetchone()[0] == 1


def test_repeated_denials_raise_an_alert(client: Any, as_role: Any, db: Any) -> None:
    headers = as_role("viewer")
    for _ in range(5):
        assert client.get("/api/v1/security/overview", headers=headers).status_code == 403
    assert db.execute("SELECT COUNT(*) FROM security_alerts WHERE rule = 'AUTHZ_DENIED_BURST'").fetchone()[0] == 1


def test_missing_user_is_404(client: Any, as_role: Any) -> None:
    assert client.get("/api/v1/users/9999", headers=as_role("admin")).status_code == 404


def test_role_change_to_admin_raises_high_alert_and_signs_user_out(client: Any, make_user: Any, login: Any,
                                                                   db: Any) -> None:
    admin_headers = login(make_user("admin"))
    target = make_user("viewer")
    target_headers = login(target)
    resp = client.patch(f"/api/v1/users/{target.id}", json={"role": "admin"}, headers=admin_headers)
    assert resp.status_code == 200 and resp.get_json()["role"] == "admin"
    alert = db.execute("SELECT rule, risk_level FROM security_alerts").fetchone()
    assert alert["rule"] == "PRIVILEGE_ESCALATION" and alert["risk_level"] == "high"
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401


def test_last_admin_cannot_be_demoted_or_deactivate_self(client: Any, make_user: Any, login: Any) -> None:
    admin = make_user("admin")
    headers = login(admin)
    resp = client.patch(f"/api/v1/users/{admin.id}", json={"is_active": False}, headers=headers)
    assert resp.status_code == 422 and error_code(resp) == "SELF_DEACTIVATION"
    resp = client.patch(f"/api/v1/users/{admin.id}", json={"role": "viewer"}, headers=headers)
    assert resp.status_code == 422 and error_code(resp) == "SELF_ROLE_CHANGE"


def test_deactivated_user_loses_access_immediately(client: Any, make_user: Any, login: Any) -> None:
    admin_headers = login(make_user("admin"))
    target = make_user()
    target_headers = login(target)
    client.patch(f"/api/v1/users/{target.id}", json={"is_active": False}, headers=admin_headers)
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401
    resp = client.post("/api/v1/auth/login", json={"email": target.email, "password": TEST_PASSWORD})
    assert resp.status_code == 401


def test_admin_password_reset_unlocks_and_signs_out(client: Any, make_user: Any, login: Any) -> None:
    admin_headers = login(make_user("admin"))
    target = make_user()
    target_headers = login(target)
    resp = client.post(f"/api/v1/users/{target.id}/password", json={"new_password": "Reset-pass-2026"},
                       headers=admin_headers)
    assert resp.status_code == 204
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401


def test_security_overview_reflects_real_events(client: Any, make_user: Any, login: Any) -> None:
    admin_headers = login(make_user("admin"))
    victim = make_user()
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": victim.email, "password": "Wrong-password-99"})
    body = client.get("/api/v1/security/overview", headers=admin_headers).get_json()
    assert body["last_24h"]["failed_logins"] == 5
    assert body["open_alerts_by_level"]["high"] == 1
    assert body["status"] == "high_risk"
    assert body["recent_actions"][0]["action"] == "lock_account"


def test_quiet_system_reports_normal(client: Any, as_role: Any) -> None:
    body = client.get("/api/v1/security/overview", headers=as_role("admin")).get_json()
    assert body["status"] == "normal" and sum(body["open_alerts_by_level"].values()) == 0


def test_alert_investigation_workflow(client: Any, make_user: Any, login: Any) -> None:
    admin_headers = login(make_user("admin"))
    victim = make_user()
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": victim.email, "password": "Wrong-password-99"})
    alert_id = client.get("/api/v1/security/alerts", headers=admin_headers).get_json()["items"][0]["id"]

    detail = client.get(f"/api/v1/security/alerts/{alert_id}", headers=admin_headers).get_json()
    assert len(detail["events"]) == 1
    assert {a["action"] for a in detail["actions"]} == {"notify_admins", "lock_account"}
    assert [t["kind"] for t in detail["timeline"]][0] in {"alert", "event"}

    resp = client.post(f"/api/v1/security/alerts/{alert_id}/status",
                       json={"status": "investigating", "note": "Calling the user"}, headers=admin_headers)
    assert resp.status_code == 200 and resp.get_json()["status"] == "investigating"
    assert resp.get_json()["notes"][0]["note"] == "Calling the user"

    resp = client.post(f"/api/v1/security/alerts/{alert_id}/status", json={"status": "resolved"},
                       headers=admin_headers)
    assert resp.get_json()["status"] == "resolved" and resp.get_json()["resolved_by"] is not None

    unlock = client.post(f"/api/v1/security/users/{victim.id}/unlock", headers=admin_headers)
    assert unlock.status_code == 204
    resp = client.post("/api/v1/auth/login", json={"email": victim.email, "password": TEST_PASSWORD})
    assert resp.status_code == 200


def test_invalid_alert_transition_is_rejected(client: Any, make_user: Any, login: Any, ctx: Any) -> None:
    from app.services import security_service
    from app.services.risk import RiskFactors

    admin_headers = login(make_user("admin"))
    alert_id = security_service.raise_alert(ctx, security_service.AlertSpec(
        rule="PRIVILEGE_CHANGE", title="t", reason="r", recommended_action="a",
        factors=RiskFactors("PRIVILEGE_CHANGE"), dedupe_key="k"), event_ids=[])
    client.post(f"/api/v1/security/alerts/{alert_id}/status", json={"status": "dismissed"}, headers=admin_headers)
    resp = client.post(f"/api/v1/security/alerts/{alert_id}/status", json={"status": "investigating"},
                       headers=admin_headers)
    assert resp.status_code == 422 and error_code(resp) == "INVALID_TRANSITION"


def test_manager_can_read_but_not_manage_security(client: Any, as_role: Any) -> None:
    headers = as_role("manager")
    assert client.get("/api/v1/security/alerts", headers=headers).status_code == 200
    assert client.post("/api/v1/security/users/1/unlock", headers=headers).status_code == 403


def test_missing_alert_is_404(client: Any, as_role: Any) -> None:
    assert client.get("/api/v1/security/alerts/999", headers=as_role("admin")).status_code == 404


def test_admin_revokes_sessions_manually(client: Any, make_user: Any, login: Any) -> None:
    admin_headers = login(make_user("admin"))
    target = make_user()
    target_headers = login(target)
    resp = client.post(f"/api/v1/security/users/{target.id}/revoke-sessions", json={}, headers=admin_headers)
    assert resp.get_json() == {"count": 1}
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401


def test_notifications_are_private_to_their_owner(client: Any, make_user: Any, login: Any, db: Any) -> None:
    admin_a, admin_b = make_user("admin"), make_user("admin")
    headers_a, headers_b = login(admin_a), login(admin_b)
    victim = make_user()
    login(victim)
    first = client.post("/api/v1/auth/login", json={"email": victim.email, "password": TEST_PASSWORD}).get_json()
    client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})  # critical alert

    mine = client.get("/api/v1/notifications", headers=headers_a).get_json()
    assert mine["unread"] == 1
    note_id = mine["items"][0]["id"]
    assert client.post(f"/api/v1/notifications/{note_id}/read", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/notifications/{note_id}/read", headers=headers_a).status_code == 204
    assert client.get("/api/v1/notifications", headers=headers_a).get_json()["unread"] == 0


def test_audit_log_requires_permission_and_filters(client: Any, as_role: Any) -> None:
    admin_headers = as_role("admin")
    client.post("/api/v1/users", json=NEW_USER, headers=admin_headers)
    assert client.get("/api/v1/audit-logs", headers=as_role("storekeeper")).status_code == 403
    page = client.get("/api/v1/audit-logs?entity=user", headers=admin_headers).get_json()
    assert page["total"] == 1 and page["items"][0]["action"] == "user.created"


def test_page_size_is_capped(client: Any, as_role: Any) -> None:
    resp = client.get("/api/v1/users?page_size=1000", headers=as_role("admin"))
    assert resp.status_code == 422
