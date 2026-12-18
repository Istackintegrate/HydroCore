"""Settings: own profile, company profile, and who may change what."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from flask.testing import FlaskClient

from tests.integration.test_tenancy import register, sign_in  # noqa: F401


def test_a_person_can_change_their_own_name_and_department(client: FlaskClient,
                                                            as_role: Callable[[str], dict[str, str]]) -> None:
    h = as_role("viewer")
    r = client.patch("/api/v1/auth/profile", headers=h, json={"full_name": "  Fatima Yusuf ", "department": "Sales"})
    assert r.status_code == 200 and r.get_json() == {"full_name": "Fatima Yusuf", "department": "Sales"}
    me = client.get("/api/v1/auth/me", headers=h).get_json()
    assert me["full_name"] == "Fatima Yusuf" and me["department"] == "Sales"
    assert client.patch("/api/v1/auth/profile", headers=h, json={"department": ""}).get_json()["department"] is None


def test_profile_validation_and_auth(client: FlaskClient, as_role: Callable[[str], dict[str, str]]) -> None:
    h = as_role("viewer")
    assert client.patch("/api/v1/auth/profile", json={"full_name": "X"}).status_code == 401
    assert client.patch("/api/v1/auth/profile", headers=h, json={"full_name": "   "}).status_code == 422
    assert client.patch("/api/v1/auth/profile", headers=h, json={}).status_code == 422
    assert client.patch("/api/v1/auth/profile", headers=h, json={"role": "admin"}).status_code == 422
    assert client.patch("/api/v1/auth/profile", headers=h, json={"email": "a@b.co"}).status_code == 422


def test_admin_edits_the_company_profile_and_others_can_only_read(client: FlaskClient,
                                                                   register: Callable[..., Any],  # noqa: F811
                                                                   as_role: Callable[[str], dict[str, str]]) -> None:
    register("Acme Foods", "boss@acme.test")
    h = sign_in(client, "boss@acme.test")
    got = client.get("/api/v1/company", headers=h).get_json()
    assert got["name"] == "Acme Foods"
    r = client.patch("/api/v1/company", headers=h, json={"name": "Acme Foods Ltd", "phone": "+234 801 234 5678",
                                                          "city": "Katsina", "website": "acme.test", "about": "Table water"})
    assert r.status_code == 200 and r.get_json()["name"] == "Acme Foods Ltd" and r.get_json()["city"] == "Katsina"
    assert client.patch("/api/v1/company", headers=h, json={"city": ""}).get_json()["city"] is None
    for bad in ({"name": ""}, {"phone": "abc"}, {"website": "no spaces allowed.com x"}, {"about": "x" * 501},
                {"status": "suspended"}, {}):
        assert client.patch("/api/v1/company", headers=h, json=bad).status_code == 422, bad
    viewer = as_role("viewer")
    assert client.get("/api/v1/company", headers=viewer).status_code == 200
    assert client.patch("/api/v1/company", headers=viewer, json={"city": "Kano"}).status_code == 403
    assert client.patch("/api/v1/company", headers=as_role("manager"), json={"city": "Kano"}).status_code == 403
    assert client.patch("/api/v1/company", json={"city": "Kano"}).status_code == 401


def test_each_company_edits_only_its_own_profile(client: FlaskClient, register: Callable[..., Any]) -> None:  # noqa: F811
    register("Acme Foods", "boss@acme.test")
    register("Bravo Water", "boss@bravo.test")
    a, b = sign_in(client, "boss@acme.test"), sign_in(client, "boss@bravo.test")
    client.patch("/api/v1/company", headers=a, json={"city": "Katsina"})
    assert client.get("/api/v1/company", headers=b).get_json()["city"] is None
    assert client.get("/api/v1/company", headers=b).get_json()["name"] == "Bravo Water"
