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


_PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


def test_admin_sets_and_removes_the_company_logo(client: FlaskClient, register: Callable[..., Any],  # noqa: F811
                                                 as_role: Callable[[str], dict[str, str]]) -> None:
    register("Logo Foods", "boss@logo.test")
    h = sign_in(client, "boss@logo.test")
    assert client.get("/api/v1/company", headers=h).get_json()["logo"] is None
    r = client.put("/api/v1/company/logo", headers=h, json={"logo": _PNG})
    assert r.status_code == 200 and r.get_json()["logo"] == _PNG
    # Every signed-in person of the company can see it (it shows in the top bar).
    assert client.get("/api/v1/company", headers=h).get_json()["logo"] == _PNG
    assert client.delete("/api/v1/company/logo", headers=h).get_json()["logo"] is None


def test_logo_rules_type_content_size_and_who(client: FlaskClient, register: Callable[..., Any],  # noqa: F811
                                              as_role: Callable[[str], dict[str, str]]) -> None:
    import base64
    register("Rules Foods", "boss@rules.test")
    h = sign_in(client, "boss@rules.test")
    big = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 160_000).decode()
    fake = "data:image/png;base64," + base64.b64encode(b"<script>alert(1)</script>" + b"0" * 10).decode()
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='x'/>" + b"0" * 20).decode()
    for bad in (big, fake, svg, "not a data url but long enough to pass the length check", "data:image/png;base64,@@@@" + "A" * 40):
        assert client.put("/api/v1/company/logo", headers=h, json={"logo": bad}).status_code in (422, 400), bad[:30]
    assert client.put("/api/v1/company/logo", headers=as_role("manager"), json={"logo": _PNG}).status_code == 403
    assert client.delete("/api/v1/company/logo", headers=as_role("viewer")).status_code == 403
    assert client.put("/api/v1/company/logo", json={"logo": _PNG}).status_code == 401


def test_company_bank_account_is_all_or_nothing_and_validated(client: FlaskClient, register: Callable[..., Any],  # noqa: F811
                                                              as_role: Callable[[str], dict[str, str]]) -> None:
    register("Bank Foods", "boss@bank.test")
    h = sign_in(client, "boss@bank.test")
    ok = {"bank_name": "GTBank", "account_number": "0123456789", "account_name": "Bank Foods Ltd"}
    r = client.patch("/api/v1/company", headers=h, json=ok)
    assert r.status_code == 200 and r.get_json()["account_number"] == "0123456789"
    assert client.patch("/api/v1/company", headers=h, json={"account_number": "12345"}).status_code == 422
    assert client.patch("/api/v1/company", headers=h, json={"account_number": "12345abcde"}).status_code == 422
    # Clearing only one part would leave a half account behind.
    assert client.patch("/api/v1/company", headers=h, json={"account_name": ""}).status_code == 422
    clear = {"bank_name": "", "account_number": "", "account_name": ""}
    assert client.patch("/api/v1/company", headers=h, json=clear).get_json()["bank_name"] is None
    assert client.patch("/api/v1/company", headers=h, json={"bank_name": "GTBank"}).status_code == 422
    assert client.patch("/api/v1/company", headers=as_role("manager"), json=ok).status_code == 403


def test_application_logo_becomes_the_company_logo_on_approval(client: FlaskClient,
                                                               register: Callable[..., Any]) -> None:  # noqa: F811
    resp = register("Logo Applicant Ltd", "aisha@applicant.test", logo=_PNG)
    assert resp.status_code == 200, resp.get_json()
    h = sign_in(client, "aisha@applicant.test")
    assert client.get("/api/v1/company", headers=h).get_json()["logo"] == _PNG


def test_application_without_a_logo_is_fine_and_the_owner_sees_the_logo(client: FlaskClient,
                                                                       login: Callable[..., dict[str, str]],
                                                                       make_user: Callable[..., Any]) -> None:
    from tests.integration.test_tenancy import apply  # noqa: PLC0415
    owner = login(make_user("admin", email="gatekeeper2@home.test"))
    with_logo = apply(client, "Has Logo", "has@logo.test", logo=_PNG).get_json()["id"]
    apply(client, "No Logo", "no@logo.test")
    items = client.get("/api/v1/platform/applications", headers=owner).get_json()["items"]
    assert {a["id"]: a["logo"] for a in items}[with_logo] == _PNG
    assert sum(1 for a in items if a["logo"] is None) == 1


def test_application_logo_is_checked(client: FlaskClient) -> None:
    import base64
    from tests.integration.test_tenancy import apply  # noqa: PLC0415
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='x'/>" + b"0" * 20).decode()
    big = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 120_000).decode()
    for bad in (svg, big, "data:image/png;base64,@@@@" + "A" * 40):
        assert apply(client, "Bad Logo", "x@bad.test", logo=bad).status_code in (400, 422), bad[:30]
