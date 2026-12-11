from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from tests.conftest import error_code
from tests.helpers import create_customer, create_product, key, ok, opening_stock


@pytest.fixture
def staff(as_role: Any) -> dict[str, dict[str, str]]:
    return {"manager": as_role("manager"), "sales": as_role("sales_officer"), "store": as_role("storekeeper"),
            "accountant": as_role("accountant"), "viewer": as_role("viewer"), "admin": as_role("admin")}


@pytest.fixture
def product(client: Any, staff: Any) -> dict[str, Any]:
    item = create_product(client, staff["manager"], price_per_bag_kobo=300_00)
    opening_stock(client, staff["store"], item["id"], 100)
    return item


def _order(client: Any, headers: dict[str, str], product_id: int, bags: int, **extra: Any) -> dict[str, Any]:
    body = {"channel": extra.pop("channel", "wholesale"), "lines": [{"product_id": product_id, "quantity_bags": bags}],
            **extra}
    return ok(client.post("/api/v1/sales-orders", json=body, headers=headers), 201)  # type: ignore[no-any-return]


def _bags(client: Any, headers: dict[str, str], product_id: int) -> int:
    rows = ok(client.get("/api/v1/inventory/finished-goods", headers=headers))["items"]
    return sum(r["bags"] for r in rows if r["product_id"] == product_id)


def test_prices_are_computed_on_the_server(client: Any, staff: Any, product: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    order = _order(client, staff["sales"], product["id"], 10, customer_id=customer["id"], discount_kobo=500_00)
    assert (order["subtotal_kobo"], order["discount_kobo"], order["total_kobo"]) == (3000_00, 500_00, 2500_00)
    sneaky = client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "wholesale", "customer_id": customer["id"],
        "lines": [{"product_id": product["id"], "quantity_bags": 1, "unit_price_kobo": 1}]})
    assert sneaky.status_code == 422


def test_customer_specific_price_is_used(client: Any, staff: Any, product: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    ok(client.put(f"/api/v1/customers/{customer['id']}/prices/{product['id']}",
                  json={"price_per_bag_kobo": 250_00}, headers=staff["sales"]))
    order = _order(client, staff["sales"], product["id"], 4, customer_id=customer["id"])
    assert order["lines"][0]["unit_price_kobo"] == 250_00 and order["total_kobo"] == 1000_00


def test_walk_in_sale_must_be_paid_in_full(client: Any, staff: Any, product: Any) -> None:
    order = _order(client, staff["sales"], product["id"], 2, channel="walk_in")
    url = f"/api/v1/sales-orders/{order['id']}/confirm"
    unpaid = client.post(url, json={}, headers=staff["sales"])
    assert unpaid.status_code == 422 and error_code(unpaid) == "WALK_IN_MUST_PAY_IN_FULL"
    assert _bags(client, staff["viewer"], product["id"]) == 100

    paid = ok(client.post(url, headers=staff["sales"], json={"payment": {
        "amount_kobo": 600_00, "method": "cash", "idempotency_key": key()}}))
    assert paid["status"] == "confirmed" and paid["invoice"]["status"] == "paid"
    assert _bags(client, staff["viewer"], product["id"]) == 98


def test_credit_sale_partial_payments_and_statement(client: Any, staff: Any, product: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=5000_00)
    order = _order(client, staff["sales"], product["id"], 10, customer_id=customer["id"])
    confirmed = ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", json={}, headers=staff["sales"]))
    invoice = confirmed["invoice"]
    assert invoice["status"] == "unpaid" and invoice["due_date"] > date.today().isoformat()

    pay = {"invoice_id": invoice["id"], "method": "transfer"}
    first = ok(client.post("/api/v1/payments", json={**pay, "amount_kobo": 1000_00, "idempotency_key": key()},
                           headers=staff["accountant"]), 201)
    assert first["receipt_number"] == "RCT-000001"
    assert ok(client.get(f"/api/v1/invoices/{invoice['id']}", headers=staff["viewer"]))["status"] == "partially_paid"

    over = client.post("/api/v1/payments", json={**pay, "amount_kobo": 2000_01, "idempotency_key": key()},
                       headers=staff["accountant"])
    assert over.status_code == 422 and error_code(over) == "OVERPAYMENT"

    idem = key()
    a = ok(client.post("/api/v1/payments", json={**pay, "amount_kobo": 2000_00, "idempotency_key": idem},
                       headers=staff["accountant"]), 201)
    b = ok(client.post("/api/v1/payments", json={**pay, "amount_kobo": 2000_00, "idempotency_key": idem},
                       headers=staff["accountant"]), 201)
    assert a["id"] == b["id"]  # a retried request does not take the money twice
    assert ok(client.get(f"/api/v1/invoices/{invoice['id']}", headers=staff["viewer"]))["status"] == "paid"

    statement = ok(client.get(f"/api/v1/customers/{customer['id']}/statement", headers=staff["viewer"]))
    assert [e["balance_kobo"] for e in statement["entries"]] == [3000_00, 2000_00, 0]
    assert statement["outstanding_kobo"] == 0


def test_credit_limit_is_enforced(client: Any, staff: Any, product: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=1000_00)
    order = _order(client, staff["sales"], product["id"], 10, customer_id=customer["id"])
    url = f"/api/v1/sales-orders/{order['id']}/confirm"
    resp = client.post(url, json={}, headers=staff["sales"])
    assert resp.status_code == 422 and error_code(resp) == "CREDIT_LIMIT_EXCEEDED"
    # Paying the excess upfront brings it within the limit.
    ok(client.post(url, headers=staff["sales"], json={"payment": {
        "amount_kobo": 2000_00, "method": "pos", "idempotency_key": key()}}))


def test_cannot_sell_more_than_available(client: Any, staff: Any, product: Any, db: Any) -> None:
    order = _order(client, staff["sales"], product["id"], 101, channel="walk_in")
    resp = client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=staff["sales"], json={"payment": {
        "amount_kobo": 101 * 300_00, "method": "cash", "idempotency_key": key()}})
    assert resp.status_code == 422 and error_code(resp) == "INSUFFICIENT_STOCK"
    assert _bags(client, staff["viewer"], product["id"]) == 100
    assert db.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 0


def test_order_state_rules(client: Any, staff: Any, product: Any) -> None:
    order = _order(client, staff["sales"], product["id"], 1, channel="walk_in")
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=staff["sales"], json={"payment": {
        "amount_kobo": 300_00, "method": "cash", "idempotency_key": key()}}))
    again = client.post(f"/api/v1/sales-orders/{order['id']}/confirm", json={}, headers=staff["sales"])
    assert again.status_code == 422 and error_code(again) == "INVALID_TRANSITION"
    assert client.post(f"/api/v1/sales-orders/{order['id']}/cancel", headers=staff["sales"]).status_code == 422
    draft = _order(client, staff["sales"], product["id"], 1, channel="walk_in")
    assert ok(client.post(f"/api/v1/sales-orders/{draft['id']}/cancel", headers=staff["sales"]))["status"] == "cancelled"


def test_order_validation(client: Any, staff: Any, product: Any) -> None:
    no_customer = client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "distributor", "lines": [{"product_id": product["id"], "quantity_bags": 1}]})
    assert no_customer.status_code == 422 and error_code(no_customer) == "CUSTOMER_REQUIRED"
    too_much_off = client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "walk_in", "discount_kobo": 300_01, "lines": [{"product_id": product["id"], "quantity_bags": 1}]})
    assert error_code(too_much_off) == "DISCOUNT_TOO_LARGE"
    zero = client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "walk_in", "lines": [{"product_id": product["id"], "quantity_bags": 0}]})
    assert zero.status_code == 422
    assert client.post("/api/v1/sales-orders", headers=staff["viewer"], json={
        "channel": "walk_in", "lines": [{"product_id": product["id"], "quantity_bags": 1}]}).status_code == 403
    assert client.get("/api/v1/sales-orders/999", headers=staff["viewer"]).status_code == 404


def test_finished_goods_damage_cannot_go_negative(client: Any, staff: Any, product: Any) -> None:
    resp = client.post("/api/v1/inventory/finished-goods/adjustments", headers=staff["store"], json={
        "product_id": product["id"], "movement_type": "damage", "quantity_bags": 101, "reason": "Burst bags"})
    assert resp.status_code == 422
    ok(client.post("/api/v1/inventory/finished-goods/adjustments", headers=staff["store"], json={
        "product_id": product["id"], "movement_type": "damage", "quantity_bags": 3, "reason": "Burst bags"}), 201)
    counted = ok(client.post("/api/v1/inventory/finished-goods/stock-counts", headers=staff["store"], json={
        "product_id": product["id"], "counted_bags": 95, "reason": "Weekly count"}), 201)
    assert counted["bags"] == 95


def test_expenses(client: Any, staff: Any) -> None:
    category = ok(client.get("/api/v1/expenses/categories", headers=staff["accountant"]))["items"][0]
    expense = ok(client.post("/api/v1/expenses", headers=staff["accountant"], json={
        "category_id": category["id"], "amount_kobo": 45_000_00, "description": "Diesel for generator",
        "expense_date": date.today().isoformat()}), 201)
    assert expense["category_name"] == category["name"]
    future = client.post("/api/v1/expenses", headers=staff["accountant"], json={
        "category_id": category["id"], "amount_kobo": 1, "description": "Later",
        "expense_date": (date.today() + timedelta(days=3)).isoformat()})
    assert future.status_code == 422 and error_code(future) == "FUTURE_DATE"
    unknown = client.post("/api/v1/expenses", headers=staff["accountant"], json={
        "category_id": 999, "amount_kobo": 1, "description": "x" * 5, "expense_date": "2026-01-01"})
    assert error_code(unknown) == "UNKNOWN_CATEGORY"
    assert client.post("/api/v1/expenses", headers=staff["sales"], json={
        "category_id": category["id"], "amount_kobo": 1, "description": "xxxx",
        "expense_date": "2026-01-01"}).status_code == 403
    assert ok(client.get("/api/v1/expenses", headers=staff["accountant"]))["total"] == 1


def test_finance_summary_separates_revenue_cash_and_profit(client: Any, staff: Any, product: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    order = _order(client, staff["sales"], product["id"], 10, customer_id=customer["id"])
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=staff["sales"], json={"payment": {
        "amount_kobo": 1000_00, "method": "cash", "idempotency_key": key()}}))
    category = ok(client.get("/api/v1/expenses/categories", headers=staff["accountant"]))["items"][0]
    ok(client.post("/api/v1/expenses", headers=staff["accountant"], json={
        "category_id": category["id"], "amount_kobo": 500_00, "description": "Fuel",
        "expense_date": date.today().isoformat()}), 201)

    summary = ok(client.get("/api/v1/finance/summary", headers=staff["accountant"]))
    assert summary["sales_revenue_kobo"] == 3000_00
    assert summary["cash_received_kobo"] == 1000_00
    assert summary["receivables_now_kobo"] == 2000_00
    assert summary["expenses_kobo"] == 500_00
    assert summary["operating_profit_kobo"] == 3000_00 - 500_00
    assert client.get("/api/v1/finance/summary", headers=staff["sales"]).status_code == 403
    bad = client.get("/api/v1/finance/summary?date_from=2026-02-01&date_to=2026-01-01",
                     headers=staff["accountant"])
    assert bad.status_code == 422


def test_overdue_receivables(client: Any, staff: Any, product: Any, db: Any) -> None:
    customer = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    order = _order(client, staff["sales"], product["id"], 5, customer_id=customer["id"])
    confirmed = ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", json={}, headers=staff["sales"]))
    db.execute("UPDATE invoices SET due_date = '2020-01-01' WHERE id = ?", (confirmed["invoice"]["id"],))
    rec = ok(client.get("/api/v1/finance/receivables", headers=staff["accountant"]))
    assert (rec["total_kobo"], rec["overdue_count"], rec["overdue_kobo"]) == (1500_00, 1, 1500_00)
    assert rec["debtors"][0]["customer_id"] == customer["id"]
    overdue = ok(client.get("/api/v1/invoices?overdue=true", headers=staff["viewer"]))
    assert overdue["total"] == 1


def test_dashboard_uses_real_figures_and_respects_roles(client: Any, staff: Any, product: Any) -> None:
    order = _order(client, staff["sales"], product["id"], 4, channel="walk_in")
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=staff["sales"], json={"payment": {
        "amount_kobo": 1200_00, "method": "cash", "idempotency_key": key()}}))

    manager_view = ok(client.get("/api/v1/dashboard", headers=staff["manager"]))
    assert manager_view["sales"]["today_revenue_kobo"] == 1200_00
    assert manager_view["inventory"]["finished_goods_bags"] == 96
    assert manager_view["inventory"]["finished_goods_value_kobo"] == 96 * 300_00
    assert manager_view["finance"]["receivables_kobo"] == 0
    assert manager_view["open_security_alerts"] is not None
    assert manager_view["production"]["efficiency_pct"] is None  # nothing produced: no invented number
    assert len(manager_view["trend"]) == 14 and manager_view["trend"][-1]["sales_revenue_kobo"] == 1200_00
    assert manager_view["sales"]["top_products"][0]["bags"] == 4

    viewer_view = ok(client.get("/api/v1/dashboard", headers=staff["viewer"]))
    assert viewer_view["finance"] is None and viewer_view["open_security_alerts"] is None


def test_customer_list_and_balance_filter(client: Any, staff: Any, product: Any) -> None:
    debtor = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    create_customer(client, staff["sales"])
    order = _order(client, staff["sales"], product["id"], 1, customer_id=debtor["id"])
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", json={}, headers=staff["sales"]))
    page = ok(client.get("/api/v1/customers?with_balance=true", headers=staff["viewer"]))
    assert [c["id"] for c in page["items"]] == [debtor["id"]] and page["items"][0]["outstanding_kobo"] == 300_00
    assert client.get("/api/v1/customers/999", headers=staff["viewer"]).status_code == 404
