from __future__ import annotations

from typing import Any

import pytest

from tests.conftest import error_code
from tests.helpers import create_customer, create_product, key, ok, opening_stock


@pytest.fixture
def staff(as_role: Any) -> dict[str, dict[str, str]]:
    return {"manager": as_role("manager"), "sales": as_role("sales_officer"), "store": as_role("storekeeper"),
            "supervisor": as_role("production_supervisor"), "viewer": as_role("viewer"),
            "accountant": as_role("accountant")}


# ---------------- equipment ----------------

def test_equipment_breakdown_and_repair_cycle(client: Any, staff: Any, db: Any) -> None:
    machine = ok(client.post("/api/v1/equipment", headers=staff["supervisor"], json={
        "name": "Sachet Line 1", "kind": "production_machine", "maintenance_interval_days": 30}), 201)
    assert machine["status"] == "operational"

    broken = ok(client.post(f"/api/v1/equipment/{machine['id']}/maintenance", headers=staff["supervisor"], json={
        "kind": "breakdown", "description": "Sealing jaw failed"}), 201)
    assert broken["status"] == "broken_down"
    assert db.execute("SELECT COUNT(*) FROM notifications WHERE kind = 'equipment_breakdown'").fetchone()[0] >= 1

    record_id = broken["maintenance"][0]["id"]
    fixed = ok(client.post(f"/api/v1/equipment/{machine['id']}/maintenance/{record_id}/complete",
                           headers=staff["supervisor"], json={"downtime_minutes": 180}))
    assert fixed["status"] == "operational" and fixed["maintenance"][0]["downtime_minutes"] == 180
    again = client.post(f"/api/v1/equipment/{machine['id']}/maintenance/{record_id}/complete",
                        headers=staff["supervisor"], json={"downtime_minutes": 1})
    assert again.status_code == 422 and error_code(again) == "ALREADY_COMPLETED"


def test_service_cost_posts_to_expenses_and_resets_due_date(client: Any, staff: Any, db: Any) -> None:
    pump = ok(client.post("/api/v1/equipment", headers=staff["supervisor"], json={
        "name": "Borehole pump", "kind": "pump", "maintenance_interval_days": 90, "last_serviced_on": "2020-01-01"}),
        201)
    due = ok(client.get("/api/v1/equipment/maintenance-due", headers=staff["viewer"]))["items"]
    assert [d["id"] for d in due] == [pump["id"]]
    category = db.execute("SELECT id FROM expense_categories WHERE name = 'Maintenance and repairs'").fetchone()[0]
    ok(client.post(f"/api/v1/equipment/{pump['id']}/maintenance", headers=staff["supervisor"], json={
        "kind": "scheduled", "description": "Quarterly service", "completed": True, "cost_kobo": 25_000_00,
        "expense_category_id": category}), 201)
    assert ok(client.get("/api/v1/equipment/maintenance-due", headers=staff["viewer"]))["items"] == []
    assert db.execute("SELECT amount_kobo FROM expenses").fetchone()[0] == 25_000_00


def test_equipment_permissions_and_validation(client: Any, staff: Any) -> None:
    assert client.post("/api/v1/equipment", headers=staff["sales"],
                       json={"name": "x", "kind": "pump"}).status_code == 403
    assert client.post("/api/v1/equipment", headers=staff["supervisor"],
                       json={"name": "x", "kind": "spaceship"}).status_code == 422
    assert client.get("/api/v1/equipment/999", headers=staff["viewer"]).status_code == 404


# ---------------- distribution and returns ----------------

@pytest.fixture
def credit_sale(client: Any, staff: Any) -> dict[str, Any]:
    product = create_product(client, staff["manager"], price_per_bag_kobo=300_00)
    opening_stock(client, staff["store"], product["id"], 50)
    customer = create_customer(client, staff["sales"], credit_limit_kobo=10**8)
    order = ok(client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "distributor", "customer_id": customer["id"],
        "lines": [{"product_id": product["id"], "quantity_bags": 20}]}), 201)
    confirmed = ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", json={}, headers=staff["sales"]))
    return {"order": confirmed, "product": product, "customer": customer}


def test_delivery_lifecycle(client: Any, staff: Any, credit_sale: Any) -> None:
    vehicle = ok(client.post("/api/v1/distribution/vehicles", headers=staff["sales"],
                             json={"plate_number": "KTN 123 AB", "capacity_bags": 400}), 201)
    driver = ok(client.post("/api/v1/distribution/drivers", headers=staff["sales"],
                            json={"full_name": "Musa Bello", "phone": "08030000000"}), 201)
    delivery = ok(client.post("/api/v1/distribution/deliveries", headers=staff["sales"], json={
        "order_id": credit_sale["order"]["id"], "destination": "Kofar Kaura Market, Katsina",
        "scheduled_for": "2026-12-12"}), 201)
    url = f"/api/v1/distribution/deliveries/{delivery['id']}"

    unassigned = client.post(f"{url}/status", headers=staff["sales"], json={"status": "dispatched"})
    assert unassigned.status_code == 422 and error_code(unassigned) == "NOT_ASSIGNED"
    ok(client.post(f"{url}/assign", headers=staff["sales"], json={"vehicle_id": vehicle["id"],
                                                                   "driver_id": driver["id"]}))
    ok(client.post(f"{url}/status", headers=staff["sales"], json={"status": "dispatched"}))
    no_receiver = client.post(f"{url}/status", headers=staff["sales"], json={"status": "delivered"})
    assert error_code(no_receiver) == "RECEIVER_REQUIRED"
    done = ok(client.post(f"{url}/status", headers=staff["sales"],
                          json={"status": "delivered", "received_by_name": "Hajiya Amina"}))
    assert done["status"] == "delivered" and done["driver_name"] == "Musa Bello"

    duplicate = client.post("/api/v1/distribution/deliveries", headers=staff["sales"], json={
        "order_id": credit_sale["order"]["id"], "destination": "Elsewhere", "scheduled_for": "2026-12-12"})
    assert duplicate.status_code == 409


def test_draft_orders_cannot_be_delivered(client: Any, staff: Any) -> None:
    product = create_product(client, staff["manager"])
    order = ok(client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "walk_in", "lines": [{"product_id": product["id"], "quantity_bags": 1}]}), 201)
    resp = client.post("/api/v1/distribution/deliveries", headers=staff["sales"], json={
        "order_id": order["id"], "destination": "Shop", "scheduled_for": "2026-12-12"})
    assert resp.status_code == 422 and error_code(resp) == "ORDER_NOT_CONFIRMED"


def _fg(client: Any, headers: dict[str, str], product_id: int) -> int:
    rows = ok(client.get("/api/v1/inventory/finished-goods", headers=headers))["items"]
    return sum(r["bags"] for r in rows if r["product_id"] == product_id)


def test_returns_restock_good_bags_write_off_damaged_and_credit_invoice(client: Any, staff: Any,
                                                                        credit_sale: Any) -> None:
    order, product = credit_sale["order"], credit_sale["product"]
    assert _fg(client, staff["viewer"], product["id"]) == 30
    result = ok(client.post(f"/api/v1/sales-orders/{order['id']}/returns", headers=staff["sales"], json={
        "reason": "Customer over-ordered; some bags burst in transit",
        "lines": [{"product_id": product["id"], "bags": 3, "condition": "good"}]}), 201)
    assert result["invoice"]["total_kobo"] == 17 * 300_00
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/returns", headers=staff["sales"], json={
        "reason": "Burst bags", "lines": [{"product_id": product["id"], "bags": 2, "condition": "damaged"}]}), 201)
    assert _fg(client, staff["viewer"], product["id"]) == 33  # 30 + 3 good; damaged in then written off

    too_many = client.post(f"/api/v1/sales-orders/{order['id']}/returns", headers=staff["sales"], json={
        "reason": "More", "lines": [{"product_id": product["id"], "bags": 16, "condition": "good"}]})
    assert too_many.status_code == 422 and error_code(too_many) == "OVER_RETURN"

    summary = ok(client.get("/api/v1/finance/summary", headers=staff["accountant"]))
    assert summary["gross_sales_kobo"] == 20 * 300_00
    assert summary["returns_credit_kobo"] == 5 * 300_00
    assert summary["sales_revenue_kobo"] == 15 * 300_00
    assert summary["receivables_now_kobo"] == 15 * 300_00


def test_return_cannot_credit_more_than_unpaid(client: Any, staff: Any) -> None:
    product = create_product(client, staff["manager"], price_per_bag_kobo=300_00)
    opening_stock(client, staff["store"], product["id"], 10)
    order = ok(client.post("/api/v1/sales-orders", headers=staff["sales"], json={
        "channel": "walk_in", "lines": [{"product_id": product["id"], "quantity_bags": 2}]}), 201)
    ok(client.post(f"/api/v1/sales-orders/{order['id']}/confirm", headers=staff["sales"], json={"payment": {
        "amount_kobo": 600_00, "method": "cash", "idempotency_key": key()}}))
    resp = client.post(f"/api/v1/sales-orders/{order['id']}/returns", headers=staff["sales"], json={
        "reason": "Changed mind", "lines": [{"product_id": product["id"], "bags": 1, "condition": "good"}]})
    assert resp.status_code == 422 and error_code(resp) == "RETURN_EXCEEDS_UNPAID"
    assert _fg(client, staff["viewer"], product["id"]) == 8  # rolled back entirely
