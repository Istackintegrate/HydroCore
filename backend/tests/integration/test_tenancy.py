"""Multi-company behaviour: registration, strict data isolation, suspension and the owner-only console."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient

from tests.conftest import TEST_PASSWORD, TestUser, error_code

PW = "Another-pass-77"


def application(name: str = "Acme Foods", email: str = "boss@acme.test", **over: Any) -> dict[str, Any]:
    return {"company_name": name, "rc_number": "RC 1234567", "business_type": "limited_company",
            "industry": "Food and beverage", "address": "12 Market Road", "city": "Katsina", "state": "Katsina",
            "phone": "+2348012345678", "description": "We bottle and distribute table water across the state.",
            "contact_name": "Ada Okafor", "contact_role": "Managing director", "email": email, "password": PW,
            "confirm_accurate": True, **over}


_ips = iter(f"10.1.{i // 250}.{i % 250 + 1}" for i in range(100_000))


def apply(client: FlaskClient, name: str = "Acme Foods", email: str = "boss@acme.test", *,
          same_ip: bool = False, **over: Any) -> Any:
    kw = {} if same_ip else {"environ_overrides": {"REMOTE_ADDR": next(_ips)}}
    return client.post("/api/v1/companies/apply", json=application(name, email, **over), **kw)


@pytest.fixture
def register(client: FlaskClient, make_user: Callable[..., TestUser],
             login: Callable[..., dict[str, str]]) -> Callable[..., Any]:
    """Apply and have the platform owner approve, the way a real company gets in."""
    owner = login(make_user("admin", email="gatekeeper@home.test"))

    def _register(name: str = "Acme Foods", email: str = "boss@acme.test", **over: Any) -> Any:
        resp = apply(client, name, email, **over)
        if resp.status_code != 201:
            return resp
        return client.post(f"/api/v1/platform/applications/{resp.get_json()['id']}/approve", headers=owner)

    return _register


def sign_in(client: FlaskClient, email: str, password: str = PW) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.get_json()
    return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}


def material(name: str) -> dict[str, Any]:
    return {"sku": "RES-001", "name": name, "category": "other", "unit": "kg", "reorder_level": 10, "unit_cost_kobo": 5000}


# ---------------- applying ----------------

def test_an_application_creates_nothing_until_the_owner_approves(client: FlaskClient) -> None:
    resp = apply(client)
    assert resp.status_code == 201 and resp.get_json()["status"] == "pending"
    # No workspace yet: the applicant is told so, but only once the password proves it is them.
    pending = client.post("/api/v1/auth/login", json={"email": "boss@acme.test", "password": PW})
    assert pending.status_code == 403 and error_code(pending) == "APPLICATION_PENDING"
    wrong = client.post("/api/v1/auth/login", json={"email": "boss@acme.test", "password": "Wrong-pass-123"})
    assert wrong.status_code == 401 and error_code(wrong) == "INVALID_CREDENTIALS"


def test_approval_creates_a_workspace_with_its_own_admin(client: FlaskClient, register: Callable[..., Any]) -> None:
    resp = register()
    assert resp.status_code == 200 and resp.get_json()["status"] == "approved"
    headers = sign_in(client, "boss@acme.test")
    me = client.get("/api/v1/auth/me", headers=headers).get_json()
    assert me["role"] == "admin" and me["email"] == "boss@acme.test"
    assert "users:manage" in me["permissions"]
    assert "platform:manage" not in me["permissions"]


def test_application_validates_input(client: FlaskClient) -> None:
    assert apply(client, password="short1").status_code == 422
    assert apply(client, password="onlyletterspassword").status_code == 422
    assert apply(client, email="not-an-email").status_code == 422
    assert apply(client, company_name="A").status_code == 422
    assert apply(client, rc_number="").status_code == 422
    assert apply(client, description="too short").status_code == 422
    assert apply(client, website="javascript:alert(1)").status_code == 422
    assert apply(client, business_type="pirate").status_code == 422
    assert apply(client, confirm_accurate=False).status_code == 422
    assert apply(client, role="admin").status_code == 422  # unknown field


def test_application_rejects_an_email_already_in_use(client: FlaskClient, register: Callable[..., Any],
                                                      make_user: Callable[..., TestUser]) -> None:
    home = make_user("admin", email="owner@home.test")
    assert apply(client, email=home.email).status_code == 409
    assert apply(client, email="dup@acme.test").status_code == 201
    again = apply(client, name="Other Co", email="DUP@acme.test")
    assert again.status_code == 409 and error_code(again) == "APPLICATION_EXISTS"
    assert register("Third Co", "third@acme.test").status_code == 200
    taken = apply(client, name="Fourth Co", email="third@acme.test")
    assert taken.status_code == 409 and error_code(taken) == "EMAIL_TAKEN"


def test_applying_is_rate_limited(client: FlaskClient) -> None:
    codes = [apply(client, name=f"Co {i}", email=f"u{i}@x.test", same_ip=True).status_code for i in range(6)]
    assert codes[:5] == [201] * 5
    assert codes[5] == 429


def test_owner_reviews_applications_and_can_reject_with_a_reason(client: FlaskClient,
                                                                make_user: Callable[..., TestUser],
                                                                login: Callable[..., dict[str, str]]) -> None:
    owner = login(make_user("admin", email="owner@home.test"))
    first = apply(client, "Real Foods", "a@real.test").get_json()["id"]
    second = apply(client, "Doubtful Ltd", "b@doubtful.test").get_json()["id"]

    page = client.get("/api/v1/platform/applications", headers=owner).get_json()
    assert page["total"] == 2
    detail = next(a for a in page["items"] if a["id"] == first)
    assert detail["rc_number"] == "RC 1234567" and detail["state"] == "Katsina" and "password_hash" not in detail
    assert client.get("/api/v1/platform/summary", headers=owner).get_json()["pending_applications"] == 2
    assert [a["id"] for a in client.get("/api/v1/platform/applications?search=doubtful",
                                         headers=owner).get_json()["items"]] == [second]

    short = client.post(f"/api/v1/platform/applications/{second}/reject", json={"reason": "no"}, headers=owner)
    assert short.status_code == 422
    done = client.post(f"/api/v1/platform/applications/{second}/reject",
                       json={"reason": "RC number not found on the CAC register"}, headers=owner)
    assert done.status_code == 200 and done.get_json()["status"] == "rejected"
    assert done.get_json()["review_note"].startswith("RC number")

    rejected = client.post("/api/v1/auth/login", json={"email": "b@doubtful.test", "password": PW})
    assert rejected.status_code == 403 and error_code(rejected) == "APPLICATION_REJECTED"

    # Decisions are final, and a rejected email may apply again.
    assert client.post(f"/api/v1/platform/applications/{second}/approve", headers=owner).status_code == 422
    assert apply(client, "Doubtful Ltd", "b@doubtful.test").status_code == 201

    ok = client.post(f"/api/v1/platform/applications/{first}/approve", headers=owner)
    assert ok.status_code == 200
    assert client.post(f"/api/v1/platform/applications/{first}/approve", headers=owner).status_code == 422
    assert client.post("/api/v1/platform/applications/99999/approve", headers=owner).status_code == 404
    assert client.get("/api/v1/platform/summary", headers=owner).get_json()["pending_applications"] == 1


def test_only_the_owner_can_review_applications(client: FlaskClient, register: Callable[..., Any]) -> None:
    register("Alpha Ltd", "a@alpha.test")
    app_id = apply(client, "Beta Ltd", "b@beta.test").get_json()["id"]
    tenant = sign_in(client, "a@alpha.test")
    assert client.get("/api/v1/platform/applications", headers=tenant).status_code == 403
    assert client.post(f"/api/v1/platform/applications/{app_id}/approve", headers=tenant).status_code == 403
    assert client.post(f"/api/v1/platform/applications/{app_id}/reject", json={"reason": "nope nope"},
                       headers=tenant).status_code == 403
    assert client.get("/api/v1/platform/applications").status_code == 401


# ---------------- isolation ----------------

def test_companies_cannot_see_each_others_data(client: FlaskClient, register: Callable[..., Any], make_user: Callable[..., TestUser],
                                               login: Callable[..., dict[str, str]]) -> None:
    register("Alpha Ltd", "a@alpha.test")
    register("Beta Ltd", "b@beta.test")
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


def test_each_company_manages_its_own_staff_and_emails_stay_unique(client: FlaskClient, register: Callable[..., Any]) -> None:
    register("Alpha Ltd", "a@alpha.test")
    register("Beta Ltd", "b@beta.test")
    alpha = sign_in(client, "a@alpha.test")
    staff = {"email": "store@alpha.test", "full_name": "Store Keeper", "password": PW, "role": "storekeeper"}
    assert client.post("/api/v1/users", json=staff, headers=alpha).status_code == 201
    # The new staff member can sign in and lands in Alpha.
    assert client.get("/api/v1/auth/me", headers=sign_in(client, "store@alpha.test")).get_json()["role"] == "storekeeper"
    # Beta cannot reuse an Alpha email.
    beta = sign_in(client, "b@beta.test")
    resp = client.post("/api/v1/users", json=staff, headers=beta)
    assert resp.status_code == 409 and error_code(resp) == "EMAIL_TAKEN"


def test_refresh_stays_inside_the_company(client: FlaskClient, register: Callable[..., Any]) -> None:
    register("Alpha Ltd", "a@alpha.test")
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

def test_owner_sees_every_company_and_customer_admins_cannot(client: FlaskClient, register: Callable[..., Any],
                                                             make_user: Callable[..., TestUser],
                                                             login: Callable[..., dict[str, str]]) -> None:
    register("Alpha Ltd", "a@alpha.test")
    register("Beta Ltd", "b@beta.test")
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
        client: FlaskClient, register: Callable[..., Any], make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> None:
    register("Alpha Ltd", "a@alpha.test")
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


def test_a_failed_approval_leaves_nothing_behind(client: FlaskClient, register: Callable[..., Any], db: Any,
                                                 settings: Any, monkeypatch: Any) -> None:
    from app.services import company_service

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("migration blew up")

    monkeypatch.setattr(company_service, "migrate", boom)
    resp = register("Broken Co", "x@broken.test")
    assert resp.status_code == 500
    monkeypatch.undo()
    p = settings.platform_schema
    assert db.execute(f'SELECT COUNT(*) FROM "{p}".companies WHERE name = ?', ("Broken Co",)).fetchone()[0] == 0
    assert db.execute(f'SELECT COUNT(*) FROM "{p}".directory WHERE email = ?', ("x@broken.test",)).fetchone()[0] == 0
    # The application is still waiting, and approving it again now works.
    pending = db.execute(f'SELECT id, status FROM "{p}".applications WHERE email = ?', ("x@broken.test",)).fetchone()
    assert pending["status"] == "pending"
    owner = sign_in(client, "gatekeeper@home.test", TEST_PASSWORD)
    assert client.post(f"/api/v1/platform/applications/{pending['id']}/approve", headers=owner).status_code == 200
    assert sign_in(client, "x@broken.test")


# ---------------- demo company ----------------

def test_owner_can_create_a_demo_company_full_of_sample_data(client: FlaskClient, make_user: Callable[..., TestUser],
                                                             login: Callable[..., dict[str, str]]) -> None:
    owner = login(make_user("admin", email="owner@home.test"))
    resp = client.post("/api/v1/platform/demo", headers=owner)
    assert resp.status_code == 200, resp.get_json()
    creds = resp.get_json()
    assert creds["email"] == "demo@stokvia.test" and len(creds["password"]) >= 12

    demo = sign_in(client, creds["email"], creds["password"])
    me = client.get("/api/v1/auth/me", headers=demo).get_json()
    assert me["role"] == "admin" and "platform:manage" not in me["permissions"]
    assert client.get("/api/v1/platform/companies", headers=demo).status_code == 403

    def total(path: str) -> int:
        return client.get(path, headers=demo).get_json()["total"]

    assert total("/api/v1/materials") == 6 and total("/api/v1/suppliers") == 3 and total("/api/v1/customers") == 3
    assert total("/api/v1/sales-orders") == 4 and total("/api/v1/expenses") == 4 and total("/api/v1/equipment") == 3
    dash = client.get("/api/v1/dashboard", headers=demo)
    assert dash.status_code == 200
    # The owner's own workspace stays empty of it.
    assert client.get("/api/v1/materials", headers=owner).get_json()["total"] == 0

    # Running it again hands out a new password, keeps the same data, and revokes the old password.
    again = client.post("/api/v1/platform/demo", headers=owner).get_json()
    assert again["company_id"] == creds["company_id"] and again["password"] != creds["password"]
    assert client.post("/api/v1/auth/login", json={"email": creds["email"], "password": creds["password"]}
                       ).status_code == 401
    assert total("/api/v1/materials") == 6
    sign_in(client, again["email"], again["password"])


def test_only_the_owner_can_create_the_demo_company(client: FlaskClient, register: Callable[..., Any]) -> None:
    register("Alpha Ltd", "a@alpha.test")
    assert client.post("/api/v1/platform/demo", headers=sign_in(client, "a@alpha.test")).status_code == 403
    assert client.post("/api/v1/platform/demo").status_code == 401
