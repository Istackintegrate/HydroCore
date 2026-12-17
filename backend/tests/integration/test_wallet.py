"""Wallets: balances, transfers between companies, requests, owner adjustments and who may do what."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient

from tests.conftest import TestUser, error_code
from tests.integration.test_tenancy import register, sign_in  # noqa: F401  (register is a fixture)

NAIRA = 100  # kobo


def key() -> str:
    return uuid.uuid4().hex


@pytest.fixture
def owner(make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> dict[str, str]:
    return login(make_user("admin", email="treasurer@home.test"))


@pytest.fixture
def two(client: FlaskClient, register: Callable[..., Any]) -> dict[str, Any]:  # noqa: F811
    """Two approved companies, each with its admin signed in."""
    a, b = register("Acme Foods", "boss@acme.test"), register("Bravo Water", "boss@bravo.test")
    assert a.status_code == 200 and b.status_code == 200
    return {"a": sign_in(client, "boss@acme.test"), "b": sign_in(client, "boss@bravo.test"),
            "a_id": a.get_json()["company_id"], "b_id": b.get_json()["company_id"]}


def credit(client: FlaskClient, owner: dict[str, str], company_id: int, naira: int, **kw: Any) -> Any:
    return client.post(f"/api/v1/platform/companies/{company_id}/wallet/credit", headers=owner,
                       json={"amount_kobo": naira * NAIRA, "reason": "Opening balance", **kw})


def wallet(client: FlaskClient, headers: dict[str, str]) -> dict[str, Any]:
    resp = client.get("/api/v1/wallet", headers=headers)
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def send(client: FlaskClient, headers: dict[str, str], code: str, naira: int, **kw: Any) -> Any:
    return client.post("/api/v1/wallet/transfer", headers=headers,
                       json={"code": code, "amount_kobo": naira * NAIRA, "idempotency_key": key(), **kw})


# ---------------- the wallet itself ----------------

def test_a_new_wallet_is_empty_and_has_a_unique_code(client: FlaskClient, two: dict[str, Any]) -> None:
    a, b = wallet(client, two["a"]), wallet(client, two["b"])
    assert a["balance_kobo"] == 0 and b["balance_kobo"] == 0
    assert len(a["code"]) == 10 and a["code"].isdigit() and a["code"] != b["code"]
    assert wallet(client, two["a"])["code"] == a["code"]  # stable


def test_wallet_needs_authentication_and_permission(client: FlaskClient, two: dict[str, Any],
                                                     as_role: Callable[[str], dict[str, str]]) -> None:
    assert client.get("/api/v1/wallet").status_code == 401
    viewer = as_role("viewer")
    assert client.get("/api/v1/wallet", headers=viewer).status_code == 403
    assert send(client, viewer, "1234567890", 1).status_code == 403


def test_a_manager_can_view_but_not_move_money(client: FlaskClient, as_role: Callable[[str], dict[str, str]]) -> None:
    manager = as_role("manager")
    assert client.get("/api/v1/wallet", headers=manager).status_code == 200
    assert send(client, manager, "1234567890", 1).status_code == 403
    assert client.post("/api/v1/wallet/requests", headers=manager,
                       json={"kind": "deposit", "amount_kobo": 100}).status_code == 403


# ---------------- owner adds and deducts ----------------

def test_owner_can_add_and_deduct_money_with_a_reason(client: FlaskClient, owner: dict[str, str],
                                                       two: dict[str, Any]) -> None:
    resp = credit(client, owner, two["a_id"], 5_000)
    assert resp.status_code == 201 and resp.get_json()["balance_after_kobo"] == 5_000 * NAIRA
    debit = client.post(f"/api/v1/platform/companies/{two['a_id']}/wallet/debit", headers=owner,
                        json={"amount_kobo": 1_200 * NAIRA, "reason": "Bank charge reversal"})
    assert debit.status_code == 201
    assert debit.get_json()["amount_kobo"] == -1_200 * NAIRA and debit.get_json()["kind"] == "adjustment_debit"
    assert wallet(client, two["a"])["balance_kobo"] == 3_800 * NAIRA
    ledger = client.get(f"/api/v1/platform/companies/{two['a_id']}/wallet/entries", headers=owner).get_json()
    assert ledger["total"] == 2 and ledger["items"][0]["description"] == "Bank charge reversal"
    companies = client.get("/api/v1/platform/companies", headers=owner).get_json()["items"]
    assert {c["id"]: c["balance_kobo"] for c in companies}[two["a_id"]] == 3_800 * NAIRA
    assert client.get("/api/v1/platform/summary", headers=owner).get_json()["wallet_total_kobo"] == 3_800 * NAIRA


def test_owner_cannot_deduct_more_than_the_balance(client: FlaskClient, owner: dict[str, str],
                                                    two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    resp = client.post(f"/api/v1/platform/companies/{two['a_id']}/wallet/debit", headers=owner,
                       json={"amount_kobo": 101 * NAIRA, "reason": "Too much"})
    assert resp.status_code == 422 and error_code(resp) == "INSUFFICIENT_FUNDS"
    assert wallet(client, two["a"])["balance_kobo"] == 100 * NAIRA


def test_owner_adjustment_validates_input(client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    url = f"/api/v1/platform/companies/{two['a_id']}/wallet/credit"
    for body in ({"amount_kobo": 0, "reason": "Nothing"}, {"amount_kobo": -5, "reason": "Negative"},
                 {"amount_kobo": 100, "reason": "no"}, {"amount_kobo": 100}, {"amount_kobo": "ten", "reason": "Text"},
                 {"amount_kobo": 100, "reason": "Valid reason", "extra": 1},
                 {"amount_kobo": 10**12 + 1, "reason": "Huge amount"}):
        assert client.post(url, headers=owner, json=body).status_code in (422, 400), body
    assert client.post("/api/v1/platform/companies/999999/wallet/credit", headers=owner,
                       json={"amount_kobo": 100, "reason": "Nobody"}).status_code == 404


def test_owner_adjustment_is_idempotent(client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    k = key()
    first = credit(client, owner, two["a_id"], 10, idempotency_key=k)
    again = credit(client, owner, two["a_id"], 10, idempotency_key=k)
    assert first.get_json()["id"] == again.get_json()["id"]
    assert wallet(client, two["a"])["balance_kobo"] == 10 * NAIRA


def test_only_the_platform_owner_can_adjust_wallets(client: FlaskClient, two: dict[str, Any]) -> None:
    url = f"/api/v1/platform/companies/{two['b_id']}/wallet/credit"
    body = {"amount_kobo": 100, "reason": "Sneaky top up"}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, headers=two["a"], json=body).status_code == 403  # a company admin
    assert client.get("/api/v1/platform/wallet-requests", headers=two["a"]).status_code == 403
    assert client.get(f"/api/v1/platform/companies/{two['b_id']}/wallet/entries", headers=two["a"]).status_code == 403
    assert wallet(client, two["b"])["balance_kobo"] == 0


def test_owner_can_adjust_a_suspended_companys_wallet(client: FlaskClient, owner: dict[str, str],
                                                       two: dict[str, Any]) -> None:
    client.post(f"/api/v1/platform/companies/{two['a_id']}/suspend", headers=owner, json={"reason": "Unpaid invoice"})
    assert credit(client, owner, two["a_id"], 50).status_code == 201


# ---------------- transfers ----------------

def test_transfer_moves_money_and_records_both_sides(client: FlaskClient, owner: dict[str, str],
                                                      two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 1_000)
    code_b = wallet(client, two["b"])["code"]
    lookup = client.get(f"/api/v1/wallet/lookup?code={code_b}", headers=two["a"])
    assert lookup.status_code == 200 and lookup.get_json() == {"company_name": "Bravo Water", "is_self": False}
    resp = send(client, two["a"], code_b, 400, note="Pallets of sachets")
    assert resp.status_code == 201 and resp.get_json()["kind"] == "transfer_out"
    assert resp.get_json()["counterparty_name"] == "Bravo Water"
    assert wallet(client, two["a"])["balance_kobo"] == 600 * NAIRA
    assert wallet(client, two["b"])["balance_kobo"] == 400 * NAIRA
    got = client.get("/api/v1/wallet/entries", headers=two["b"]).get_json()["items"][0]
    assert got["kind"] == "transfer_in" and got["counterparty_name"] == "Acme Foods"
    assert got["amount_kobo"] == 400 * NAIRA and got["balance_after_kobo"] == 400 * NAIRA


def test_transfer_cannot_overdraw_or_go_to_yourself_or_nowhere(client: FlaskClient, owner: dict[str, str],
                                                                two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    code_a, code_b = wallet(client, two["a"])["code"], wallet(client, two["b"])["code"]
    over = send(client, two["a"], code_b, 101)
    assert over.status_code == 422 and error_code(over) == "INSUFFICIENT_FUNDS"
    me = send(client, two["a"], code_a, 1)
    assert me.status_code == 422 and error_code(me) == "SELF_TRANSFER"
    assert send(client, two["a"], "9999999999", 1).status_code == 404
    assert wallet(client, two["a"])["balance_kobo"] == 100 * NAIRA
    assert wallet(client, two["b"])["balance_kobo"] == 0


def test_transfer_validates_input(client: FlaskClient, two: dict[str, Any]) -> None:
    code_b = wallet(client, two["b"])["code"]
    h = two["a"]
    base = {"code": code_b, "amount_kobo": 100, "idempotency_key": key()}
    for bad in ({"amount_kobo": 0}, {"amount_kobo": -1}, {"amount_kobo": 1.5}, {"code": "12"}, {"code": "abcdefghij"},
                {"idempotency_key": "x"}, {"note": "n" * 201}, {"unknown": True}):
        assert client.post("/api/v1/wallet/transfer", headers=h, json={**base, **bad}).status_code == 422, bad
    missing = {k: v for k, v in base.items() if k != "idempotency_key"}
    assert client.post("/api/v1/wallet/transfer", headers=h, json=missing).status_code == 422


def test_a_repeated_transfer_with_the_same_key_moves_money_once(client: FlaskClient, owner: dict[str, str],
                                                                two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 1_000)
    code_b = wallet(client, two["b"])["code"]
    k = key()
    body = {"code": code_b, "amount_kobo": 300 * NAIRA, "idempotency_key": k}
    first = client.post("/api/v1/wallet/transfer", headers=two["a"], json=body)
    again = client.post("/api/v1/wallet/transfer", headers=two["a"], json=body)
    assert first.status_code == again.status_code == 201
    assert first.get_json()["id"] == again.get_json()["id"]
    assert wallet(client, two["a"])["balance_kobo"] == 700 * NAIRA
    assert wallet(client, two["b"])["balance_kobo"] == 300 * NAIRA


def test_a_suspended_company_cannot_send_and_a_suspended_one_cannot_receive(
        client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    code_b = wallet(client, two["b"])["code"]
    client.post(f"/api/v1/platform/companies/{two['b_id']}/suspend", headers=owner, json={"reason": "Under review"})
    gone = send(client, two["a"], code_b, 10)
    assert gone.status_code == 404  # an inactive wallet cannot be paid
    assert wallet(client, two["a"])["balance_kobo"] == 100 * NAIRA


def test_simultaneous_transfers_never_overdraw(app: Any, client: FlaskClient, owner: dict[str, str],
                                                two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    code_b = wallet(client, two["b"])["code"]
    results: list[int] = []

    def go() -> None:
        c = app.test_client()
        results.append(send(c, two["a"], code_b, 60).status_code)

    threads = [threading.Thread(target=go) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 422, 422, 422]
    assert wallet(client, two["a"])["balance_kobo"] == 40 * NAIRA
    assert wallet(client, two["b"])["balance_kobo"] == 60 * NAIRA


def test_wallets_are_private_between_companies(client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    code_a = wallet(client, two["a"])["code"]
    send(client, two["a"], wallet(client, two["b"])["code"], 10)
    assert client.get("/api/v1/wallet/entries", headers=two["b"]).get_json()["total"] == 1
    assert client.get("/api/v1/wallet/entries", headers=two["a"]).get_json()["total"] == 2
    assert wallet(client, two["b"])["code"] != code_a


# ---------------- deposit and withdrawal requests ----------------

def test_deposit_request_is_approved_by_the_owner_and_credits_the_wallet(
        client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    resp = client.post("/api/v1/wallet/requests", headers=two["a"],
                       json={"kind": "deposit", "amount_kobo": 250 * NAIRA, "reference": "GTB TRF 99812"})
    assert resp.status_code == 201 and resp.get_json()["status"] == "pending"
    rid = resp.get_json()["id"]
    assert wallet(client, two["a"])["pending_requests"] == 1 and wallet(client, two["a"])["balance_kobo"] == 0
    queue = client.get("/api/v1/platform/wallet-requests?status=pending", headers=owner).get_json()
    assert queue["total"] == 1 and queue["items"][0]["company_name"] == "Acme Foods"
    assert client.get("/api/v1/platform/summary", headers=owner).get_json()["pending_wallet_requests"] == 1
    ok = client.post(f"/api/v1/platform/wallet-requests/{rid}/approve", headers=owner, json={})
    assert ok.status_code == 200 and ok.get_json()["status"] == "approved"
    assert wallet(client, two["a"])["balance_kobo"] == 250 * NAIRA
    entry = client.get("/api/v1/wallet/entries", headers=two["a"]).get_json()["items"][0]
    assert entry["kind"] == "deposit" and entry["request_id"] == rid
    again = client.post(f"/api/v1/platform/wallet-requests/{rid}/approve", headers=owner, json={})
    assert again.status_code == 409
    assert wallet(client, two["a"])["balance_kobo"] == 250 * NAIRA


def test_withdrawal_request_debits_only_when_approved_and_is_balance_checked(
        client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 500)
    too_much = client.post("/api/v1/wallet/requests", headers=two["a"], json={"kind": "withdrawal", "amount_kobo": 501 * NAIRA})
    assert too_much.status_code == 422 and error_code(too_much) == "INSUFFICIENT_FUNDS"
    ok = client.post("/api/v1/wallet/requests", headers=two["a"], json={"kind": "withdrawal", "amount_kobo": 300 * NAIRA})
    assert ok.status_code == 201
    # Money already promised to a pending withdrawal cannot be promised twice.
    second = client.post("/api/v1/wallet/requests", headers=two["a"], json={"kind": "withdrawal", "amount_kobo": 300 * NAIRA})
    assert second.status_code == 422
    assert wallet(client, two["a"])["balance_kobo"] == 500 * NAIRA
    client.post(f"/api/v1/platform/wallet-requests/{ok.get_json()['id']}/approve", headers=owner, json={})
    assert wallet(client, two["a"])["balance_kobo"] == 200 * NAIRA


def test_withdrawal_cannot_be_approved_after_the_money_has_moved_away(
        client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    req = client.post("/api/v1/wallet/requests", headers=two["a"], json={"kind": "withdrawal", "amount_kobo": 100 * NAIRA})
    send(client, two["a"], wallet(client, two["b"])["code"], 100)
    resp = client.post(f"/api/v1/platform/wallet-requests/{req.get_json()['id']}/approve", headers=owner, json={})
    assert resp.status_code == 422 and error_code(resp) == "INSUFFICIENT_FUNDS"
    still = client.get("/api/v1/wallet/requests", headers=two["a"]).get_json()["items"][0]
    assert still["status"] == "pending"


def test_rejecting_needs_a_reason_and_changes_nothing(client: FlaskClient, owner: dict[str, str],
                                                       two: dict[str, Any]) -> None:
    rid = client.post("/api/v1/wallet/requests", headers=two["a"],
                      json={"kind": "deposit", "amount_kobo": 5000}).get_json()["id"]
    assert client.post(f"/api/v1/platform/wallet-requests/{rid}/reject", headers=owner, json={}).status_code == 422
    done = client.post(f"/api/v1/platform/wallet-requests/{rid}/reject", headers=owner,
                       json={"note": "Payment not received"})
    assert done.status_code == 200 and done.get_json()["status"] == "rejected"
    assert done.get_json()["review_note"] == "Payment not received"
    assert wallet(client, two["a"])["balance_kobo"] == 0
    assert client.post(f"/api/v1/platform/wallet-requests/{rid}/reject", headers=owner,
                       json={"note": "Second try"}).status_code == 409


def test_a_company_can_cancel_only_its_own_waiting_request(client: FlaskClient, two: dict[str, Any]) -> None:
    rid = client.post("/api/v1/wallet/requests", headers=two["a"],
                      json={"kind": "deposit", "amount_kobo": 5000}).get_json()["id"]
    assert client.post(f"/api/v1/wallet/requests/{rid}/cancel", headers=two["b"]).status_code == 404
    assert client.get("/api/v1/wallet/requests", headers=two["b"]).get_json()["total"] == 0
    ok = client.post(f"/api/v1/wallet/requests/{rid}/cancel", headers=two["a"])
    assert ok.status_code == 200 and ok.get_json()["status"] == "cancelled"
    assert client.post(f"/api/v1/wallet/requests/{rid}/cancel", headers=two["a"]).status_code == 409
    assert client.post("/api/v1/wallet/requests/999999/cancel", headers=two["a"]).status_code == 404


def test_request_validation(client: FlaskClient, two: dict[str, Any]) -> None:
    h = two["a"]
    for bad in ({"kind": "gift", "amount_kobo": 100}, {"kind": "deposit", "amount_kobo": 0},
                {"kind": "deposit", "amount_kobo": -5}, {"kind": "deposit"}, {"amount_kobo": 100},
                {"kind": "deposit", "amount_kobo": 100, "reference": "r" * 121}):
        assert client.post("/api/v1/wallet/requests", headers=h, json=bad).status_code == 422, bad


def test_money_actions_are_audited(client: FlaskClient, owner: dict[str, str], two: dict[str, Any]) -> None:
    credit(client, owner, two["a_id"], 100)
    send(client, two["a"], wallet(client, two["b"])["code"], 10)
    log = client.get("/api/v1/audit-logs?page_size=100", headers=two["a"])
    assert log.status_code == 200
    assert any(e["action"] == "wallet.transfer" for e in log.get_json()["items"])
    home = client.get("/api/v1/audit-logs?page_size=100", headers=owner).get_json()["items"]
    assert any(e["action"] == "wallet.owner_credit" for e in home)


def test_a_workspace_made_before_wallets_gets_the_new_permissions_on_next_sign_in(
        client: FlaskClient, register: Callable[..., Any], settings: Any, db: Any) -> None:  # noqa: F811
    register("Old Co", "old@acme.test")
    p = settings.platform_schema
    # Pretend this company was last migrated before wallets existed and lost the new permissions.
    cid = db.execute(f"SELECT id FROM {p}.companies WHERE name = 'Old Co'").fetchone()[0]
    schema = db.execute(f"SELECT schema_name FROM {p}.companies WHERE id = ?", (cid,)).fetchone()[0]
    db.execute(f"UPDATE {p}.companies SET schema_version = '0002_operations' WHERE id = ?", (cid,))
    db.execute(f"DELETE FROM {schema}.role_permissions WHERE permission LIKE 'wallet:%'")
    db.raw.commit()
    headers = sign_in(client, "old@acme.test")
    assert client.get("/api/v1/wallet", headers=headers).status_code == 200
