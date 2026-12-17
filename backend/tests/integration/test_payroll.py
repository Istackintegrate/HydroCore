"""Payroll: staff records, paying everyone from the wallet once a month, and who may do it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient

from tests.conftest import TestUser, error_code
from tests.integration.test_tenancy import register, sign_in  # noqa: F401

NAIRA = 100


@pytest.fixture
def owner(make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> dict[str, str]:
    return login(make_user("admin", email="treasurer@home.test"))


@pytest.fixture
def co(client: FlaskClient, register: Callable[..., Any]) -> dict[str, Any]:  # noqa: F811
    r = register("Acme Foods", "boss@acme.test")
    return {"h": sign_in(client, "boss@acme.test"), "id": r.get_json()["company_id"]}


def staff(name: str = "Amina Sani", salary: int = 80_000, **over: Any) -> dict[str, Any]:
    return {"full_name": name, "job_title": "Operator", "bank_name": "GTBank", "account_number": "0123456789",
            "account_name": name.upper(), "monthly_salary_kobo": salary * NAIRA, **over}


def fund(client: FlaskClient, owner: dict[str, str], cid: int, naira: int) -> None:
    r = client.post(f"/api/v1/platform/companies/{cid}/wallet/credit", headers=owner,
                    json={"amount_kobo": naira * NAIRA, "reason": "Test funding"})
    assert r.status_code == 201


def balance(client: FlaskClient, h: dict[str, str]) -> int:
    return client.get("/api/v1/wallet", headers=h).get_json()["balance_kobo"]


def test_paying_everyone_debits_the_wallet_once_and_keeps_payslips(client: FlaskClient, owner: dict[str, str],
                                                                    co: dict[str, Any]) -> None:
    h = co["h"]
    assert client.post("/api/v1/payroll/employees", headers=h, json=staff("Amina Sani", 80_000)).status_code == 201
    assert client.post("/api/v1/payroll/employees", headers=h, json=staff("Bala Musa", 120_000)).status_code == 201
    fund(client, owner, co["id"], 500_000)
    pre = client.get("/api/v1/payroll/preview?period=2026-12", headers=h).get_json()
    assert pre["employee_count"] == 2 and pre["total_kobo"] == 200_000 * NAIRA and not pre["already_paid"]
    run = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-12"})
    assert run.status_code == 201 and run.get_json()["total_kobo"] == 200_000 * NAIRA
    assert balance(client, h) == 300_000 * NAIRA
    detail = client.get(f"/api/v1/payroll/runs/{run.get_json()['id']}", headers=h).get_json()
    assert [s["full_name"] for s in detail["payslips"]] == ["Amina Sani", "Bala Musa"]
    assert detail["payslips"][0]["account_number"] == "0123456789"
    entry = client.get("/api/v1/wallet/entries", headers=h).get_json()["items"][0]
    assert entry["kind"] == "payroll" and entry["amount_kobo"] == -200_000 * NAIRA
    again = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-12"})
    assert again.status_code == 409 and error_code(again) == "ALREADY_PAID"
    assert balance(client, h) == 300_000 * NAIRA
    assert client.post("/api/v1/payroll/runs", headers=h, json={"period": "2027-01"}).status_code == 201
    assert len(client.get("/api/v1/payroll/runs", headers=h).get_json()["items"]) == 2


def test_not_enough_money_pays_nobody(client: FlaskClient, owner: dict[str, str], co: dict[str, Any]) -> None:
    h = co["h"]
    client.post("/api/v1/payroll/employees", headers=h, json=staff(salary=80_000))
    fund(client, owner, co["id"], 79_999)
    r = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-12"})
    assert r.status_code == 422 and error_code(r) == "INSUFFICIENT_FUNDS"
    assert balance(client, h) == 79_999 * NAIRA
    assert client.get("/api/v1/payroll/runs", headers=h).get_json()["items"] == []
    fund(client, owner, co["id"], 1)  # the same month can be paid once there is enough
    assert client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-12"}).status_code == 201


def test_only_active_staff_are_paid_and_edits_apply(client: FlaskClient, owner: dict[str, str],
                                                     co: dict[str, Any]) -> None:
    h = co["h"]
    a = client.post("/api/v1/payroll/employees", headers=h, json=staff("A One", 50_000)).get_json()
    b = client.post("/api/v1/payroll/employees", headers=h, json=staff("B Two", 60_000)).get_json()
    client.patch(f"/api/v1/payroll/employees/{b['id']}", headers=h, json={"is_active": False})
    client.patch(f"/api/v1/payroll/employees/{a['id']}", headers=h, json={"monthly_salary_kobo": 55_000 * NAIRA})
    fund(client, owner, co["id"], 200_000)
    run = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-11"}).get_json()
    assert run["employee_count"] == 1 and run["total_kobo"] == 55_000 * NAIRA
    none = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-10"})
    assert none.status_code == 201  # A One is still active
    client.patch(f"/api/v1/payroll/employees/{a['id']}", headers=h, json={"is_active": False})
    empty = client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-09"})
    assert empty.status_code == 422 and error_code(empty) == "NO_EMPLOYEES"


def test_validation(client: FlaskClient, co: dict[str, Any]) -> None:
    h = co["h"]
    for bad in (staff(account_number="12345"), staff(account_number="01234567ab"), staff(monthly_salary_kobo=0),
                staff(monthly_salary_kobo=-5), staff(full_name=""), staff(bank_name="x"), {**staff(), "extra": 1}):
        assert client.post("/api/v1/payroll/employees", headers=h, json=bad).status_code == 422, bad
    for period in ("2026-13", "2026-1", "December", "2026-00"):
        assert client.post("/api/v1/payroll/runs", headers=h, json={"period": period}).status_code == 422
    assert client.patch("/api/v1/payroll/employees/999", headers=h, json={"is_active": False}).status_code == 404
    assert client.get("/api/v1/payroll/runs/999", headers=h).status_code == 404


def test_payroll_is_private_and_permission_gated(client: FlaskClient, co: dict[str, Any],
                                                  register: Callable[..., Any],  # noqa: F811
                                                  as_role: Callable[[str], dict[str, str]]) -> None:
    client.post("/api/v1/payroll/employees", headers=co["h"], json=staff())
    register("Other Co", "boss@other.test")
    other = sign_in(client, "boss@other.test")
    assert client.get("/api/v1/payroll/employees", headers=other).get_json()["items"] == []
    assert client.get("/api/v1/payroll/employees").status_code == 401
    for role in ("manager", "viewer", "storekeeper"):
        h = as_role(role)
        assert client.get("/api/v1/payroll/employees", headers=h).status_code == 403
        assert client.post("/api/v1/payroll/runs", headers=h, json={"period": "2026-12"}).status_code == 403
    acct = as_role("accountant")
    assert client.get("/api/v1/payroll/employees", headers=acct).status_code == 200
