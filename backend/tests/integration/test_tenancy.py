"""Multi-company behaviour: registration, strict data isolation, suspension and the owner-only console."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from flask.testing import FlaskClient

from tests.conftest import TEST_PASSWORD, TestUser, error_code

PW = "Another-pass-77"


def register(client: FlaskClient, name: str = "Acme Foods", email: str = "boss@acme.test", **over: Any) -> Any:
    body = {"company_name": name, "full_name": "Ada Okafor", "email": email, "password": PW, **over}
    return client.post("/api/v1/companies/register", json=body)


def sign_in(client: FlaskClient, email: str, password: str = PW) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.get_json()
    return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}


def material(name: str) -> dict[str, Any]:
    return {"sku": "RES-001", "name": name, "category": "other", "unit": "kg", "reorder_level": 10, "unit_cost_kobo": 5000}


# ---------------- registration ----------------

def test_registration_creates_a_workspace_with_its_own_admin(client: FlaskClient) -> None:
    resp = register(client)
    assert resp.status_code == 201
    assert resp.get_json()["name"] == "Acme Foods"
    headers = sign_in(client, "boss@acme.test")
    me = client.get("/api/v1/auth/me", headers=headers).get_json()
    assert me["role"] == "admin" and me["email"] == "boss@acme.test"
    assert "users:manage" in me["permissions"]
    assert "platform:manage" not in me["permissions"]


def test_registration_validates_input(client: FlaskClient) -> None:
    assert register(client, password="short1").status_code == 422
    assert register(client, password="onlyletterspassword").status_code == 422
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, company_name="A").status_code == 422
    resp = client.post("/api/v1/companies/register", json={"company_name": "Acme", "full_name": "A B",
                                                          "email": "a@b.co", "password": PW, "role": "admin"})
    assert resp.status_code == 422


def test_registration_rejects_an_email_already_in_use(client: FlaskClient,
                                                       make_user: Callable[..., TestUser]) -> None:
    home = make_user("admin", email="owner@home.test")
    assert register(client, email=home.email).status_code == 409
    assert register(client, email="dup@acme.test").status_code == 201
    resp = register(client, name="Other Co", email="DUP@acme.test")
    assert resp.status_code == 409 and error_code(resp) == "EMAIL_TAKEN"


def test_registration_is_rate_limited(client: FlaskClient) -> None:
    codes = [register(client, name=f"Co {i}", email=f"u{i}@x.test").status_code for i in range(6)]
    assert codes[:5] == [201] * 5
    assert codes[5] == 429


# ---------------- isolation ----------------

def test_companies_cannot_see_each_others_data(client: FlaskClient, make_user: Callable[..., TestUser],
                                               login: Callable[..., dict[str, str]]) -> None:
    register(client, "Alpha Ltd", "a@alpha.test")
    register(client, "Beta Ltd", "b@beta.test")
    alpha, beta = sign_in(client, "a@alpha.test"), sign_in(client, "b@beta.test")
    home = login(make_user("admin", email="owner@home.test"))

    created = client.post("/api/v1/materials", json=material("Alpha secret resin"), headers=alpha)
    assert created.status_code == 201, created.get_json()
    mid = created.get_json()["id"]

    def names(headers: dict[str, str]) -> list[str]:
        return [m["name"] for m in client.get("/api/v1/materials", headers=headers).get_json()["items"]]

    assert names(alpha) == ["Alpha secret resin"]
    assert names(beta) == []
    assert names(home) == []
    # Even knowing the id does not help.
    assert client.get(f"/api/v1/materials/{mid}", headers=beta).status_code == 404
    assert client.get(f"/api/v1/materials/{mid}", headers=home).status_code == 404

    users_seen_by_beta = [u["email"] for u in client.get("/api/v1/users", headers=beta).get_json()["items"]]
    assert users_seen_by_beta == ["b@beta.test"]


def test_each_company_manages_its_own_staff_and_emails_stay_unique(client: FlaskClient) -> None:
    register(client, "Alpha Ltd", "a@alpha.test")
    register(client, "Beta Ltd", "b@beta.test")
    alpha = sign_in(client, "a@alpha.test")
    staff = {"email": "store@alpha.test", "full_name": "Store Keeper", "password": PW, "role": "storekeeper"}
    assert client.post("/api/v1/users", json=staff, headers=alpha).status_code == 201
    # The new staff member can sign in and lands in Alpha.
    assert client.get("/api/v1/auth/me", headers=sign_in(client, "store@alpha.test")).get_json()["role"] == "storekeeper"
    # Beta cannot reuse an Alpha email.
    beta = sign_in(client, "b@beta.test")
    resp = client.post("/api/v1/users", json=staff, headers=beta)
    assert resp.status_code == 409 and error_code(resp) == "EMAIL_TAKEN"


def test_refresh_stays_inside_the_company(client: FlaskClient) -> None:
    register(client, "Alpha Ltd", "a@alpha.test")
    first = client.post("/api/v1/auth/login", json={"email": "a@alpha.test", "password": PW}).get_json()
    again = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert again.status_code == 200
    headers = {"Authorization": f"Bearer {again.get_json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).get_json()["email"] == "a@alpha.test"
    # A used refresh token is rejected, as before.
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401


def test_home_company_users_still_sign_in_after_upgrade(client: FlaskClient,
                                                        make_user: Callable[..., TestUser]) -> None:
    legacy = make_user("manager", email="old@home.test")  # created without a directory entry
    resp = client.post("/api/v1/auth/login", json={"email": legacy.email, "password": TEST_PASSWORD})
    assert resp.status_code == 200


# ---------------- owner console ----------------

def test_owner_sees_every_company_and_customer_admins_cannot(client: FlaskClient,
                                                             make_user: Callable[..., TestUser],
                                                             login: Callable[..., dict[str, str]]) -> None:
    register(client, "Alpha Ltd", "a@alpha.test")
    register(client, "Beta Ltd", "b@beta.test")
    owner = login(make_user("admin", email="owner@home.test"))

    page = client.get("/api/v1/platform/companies", headers=owner).get_json()
    names = [c["name"] for c in page["items"]]
    assert page["total"] == 3 and {"Alpha Ltd", "Beta Ltd"} <= set(names)
    alpha = next(c for c in page["items"] if c["name"] == "Alpha Ltd")
    assert alpha["admin_email"] == "a@alpha.test" and alpha["user_count"] == 1 and alpha["status"] == "active"
    assert next(c for c in page["items"] if c["is_home"])["user_count"] >= 1

    summary = client.get("/api/v1/platform/summary", headers=owner).get_json()
    assert summary["companies"] == 3 and summary["active"] == 3 and summary["joined_last_30_days"] >= 2

    searched = client.get("/api/v1/platform/companies?search=beta", headers=owner).get_json()
    assert [c["name"] for c in searched["items"]] == ["Beta Ltd"]

    tenant_admin = sign_in(client, "a@alpha.test")
    for path in ("/api/v1/platform/companies", "/api/v1/platform/summary"):
        assert client.get(path, headers=tenant_admin).status_code == 403
    assert client.post(f"/api/v1/platform/companies/{alpha['id']}/suspend", json={}, headers=tenant_admin).status_code == 403
    assert client.get("/api/v1/platform/companies").status_code == 401


def test_only_the_home_admin_role_gets_platform_access(client: FlaskClient, make_user: Callable[..., TestUser],
                                                       login: Callable[..., dict[str, str]]) -> None:
    manager = login(make_user("manager", email="m@home.test"))
    assert client.get("/api/v1/platform/companies", headers=manager).status_code == 403


def test_suspension_blocks_sign_in_and_existing_sessions_then_reactivation_restores(
        client: FlaskClient, make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> None:
    register(client, "Alpha Ltd", "a@alpha.test")
    owner = login(make_user("admin", email="owner@home.test"))
    alpha_headers = sign_in(client, "a@alpha.test")
    cid = next(c["id"] for c in client.get("/api/v1/platform/companies", headers=owner).get_json()["items"]
               if c["name"] == "Alpha Ltd")

    resp = client.post(f"/api/v1/platform/companies/{cid}/suspend", json={"reason": "Unpaid"}, headers=owner)
    assert resp.status_code == 200 and resp.get_json()["status"] == "suspended"
    assert resp.get_json()["suspended_reason"] == "Unpaid"

    # The live session stops working immediately, and signing in again is refused.
    denied = client.get("/api/v1/auth/me", headers=alpha_headers)
    assert denied.status_code == 401 and error_code(denied) == "COMPANY_SUSPENDED"
    login_try = client.post("/api/v1/auth/login", json={"email": "a@alpha.test", "password": PW})
    assert login_try.status_code == 403 and error_code(login_try) == "COMPANY_SUSPENDED"
    wrong = client.post("/api/v1/auth/login", json={"email": "a@alpha.test", "password": "Wrong-pass-123"})
    assert wrong.status_code == 401 and error_code(wrong) == "INVALID_CREDENTIALS"  # no status leak without the password

    assert client.post(f"/api/v1/platform/companies/{cid}/suspend", json={}, headers=owner).status_code == 422

    back = client.post(f"/api/v1/platform/companies/{cid}/reactivate", headers=owner)
    assert back.status_code == 200 and back.get_json()["status"] == "active"
    assert client.get("/api/v1/auth/me", headers=sign_in(client, "a@alpha.test")).status_code == 200


def test_the_home_company_cannot_be_suspended_and_unknown_ids_404(client: FlaskClient,
                                                                  make_user: Callable[..., TestUser],
                                                                  login: Callable[..., dict[str, str]]) -> None:
    owner = login(make_user("admin", email="owner@home.test"))
    home_id = next(c["id"] for c in client.get("/api/v1/platform/companies", headers=owner).get_json()["items"]
                   if c["is_home"])
    assert client.post(f"/api/v1/platform/companies/{home_id}/suspend", json={}, headers=owner).status_code == 422
    assert client.post("/api/v1/platform/companies/99999/suspend", json={}, headers=owner).status_code == 404


def test_a_failed_registration_leaves_nothing_behind(client: FlaskClient, db: Any, settings: Any,
                                                     monkeypatch: Any) -> None:
    from app.services import company_service

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("migration blew up")

    monkeypatch.setattr(company_service, "migrate", boom)
    resp = register(client, "Broken Co", "x@broken.test")
    assert resp.status_code == 500
    monkeypatch.undo()
    p = settings.platform_schema
    assert db.execute(f'SELECT COUNT(*) FROM "{p}".companies WHERE name = ?', ("Broken Co",)).fetchone()[0] == 0
    assert db.execute(f'SELECT COUNT(*) FROM "{p}".directory WHERE email = ?', ("x@broken.test",)).fetchone()[0] == 0
    # The email is free again.
    assert register(client, "Fixed Co", "x@broken.test").status_code == 201
