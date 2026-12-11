from __future__ import annotations

from typing import Any

import pytest

from tests.conftest import error_code
from tests.helpers import create_material, create_supplier, key, ok, receive_stock


@pytest.fixture
def staff(as_role: Any) -> dict[str, dict[str, str]]:
    return {"store": as_role("storekeeper"), "manager": as_role("manager"), "accountant": as_role("accountant"),
            "sales": as_role("sales_officer"), "viewer": as_role("viewer")}


def test_register_material_and_validation(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"], sku="FILM-500")
    assert material["balance"] == 0 and material["category"] == "packaging_film"
    dup = client.post("/api/v1/materials", headers=staff["store"],
                      json={"sku": "film-500", "name": "x", "category": "filter", "unit": "pc"})
    assert dup.status_code == 409 and error_code(dup) == "SKU_TAKEN"
    bad = client.post("/api/v1/materials", headers=staff["store"],
                      json={"sku": "X1", "name": "x", "category": "gold", "unit": "pc"})
    assert bad.status_code == 422
    assert client.post("/api/v1/materials", headers=staff["sales"],
                       json={"sku": "X2", "name": "x", "category": "filter", "unit": "pc"}).status_code == 403
    assert client.get("/api/v1/materials/999", headers=staff["viewer"]).status_code == 404


def test_purchase_order_lifecycle_updates_stock_cost_and_payables(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    supplier = create_supplier(client, staff["store"])
    po = ok(client.post("/api/v1/purchase-orders", headers=staff["store"], json={
        "supplier_id": supplier["id"],
        "lines": [{"material_id": material["id"], "quantity": 10, "unit_cost_kobo": 1000_00}]}), 201)
    assert po["status"] == "draft" and po["total_kobo"] == 10 * 1000_00

    receive_draft = client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=staff["store"],
                                json={"lines": [{"material_id": material["id"], "quantity": 1}]})
    assert receive_draft.status_code == 422 and error_code(receive_draft) == "PO_NOT_APPROVED"
    assert client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "approved"},
                       headers=staff["store"]).status_code == 403
    ok(client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "approved"},
                   headers=staff["manager"]))

    partial = ok(client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=staff["store"],
                             json={"lines": [{"material_id": material["id"], "quantity": 4,
                                              "expiry_date": "2027-06-30"}]}), 201)
    assert partial["status"] == "partially_received" and partial["goods_receipts"][0]["grn_number"] == "GRN-000001"
    over = client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=staff["store"],
                       json={"lines": [{"material_id": material["id"], "quantity": 7}]})
    assert over.status_code == 422 and error_code(over) == "OVER_RECEIPT"
    done = ok(client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=staff["store"],
                          json={"lines": [{"material_id": material["id"], "quantity": 6}]}), 201)
    assert done["status"] == "received"

    refreshed = ok(client.get(f"/api/v1/materials/{material['id']}", headers=staff["viewer"]))
    assert refreshed["balance"] == 10 and refreshed["unit_cost_kobo"] == 1000_00
    supplier_now = ok(client.get(f"/api/v1/suppliers/{supplier['id']}", headers=staff["viewer"]))
    assert supplier_now["balance_kobo"] == 10 * 1000_00

    cancel = client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "cancelled"},
                         headers=staff["manager"])
    assert cancel.status_code == 422


def test_creator_cannot_approve_own_purchase_order(client: Any, staff: Any) -> None:
    material = create_material(client, staff["manager"])
    supplier = create_supplier(client, staff["manager"])
    po = ok(client.post("/api/v1/purchase-orders", headers=staff["manager"], json={
        "supplier_id": supplier["id"], "lines": [{"material_id": material["id"], "quantity": 1,
                                                   "unit_cost_kobo": 100}]}), 201)
    resp = client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "approved"},
                       headers=staff["manager"])
    assert resp.status_code == 422 and error_code(resp) == "SEGREGATION_OF_DUTIES"


def test_weighted_average_cost_across_receipts(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"],
                  quantity=10, unit_cost_kobo=100_00)
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"],
                  quantity=30, unit_cost_kobo=200_00)
    refreshed = ok(client.get(f"/api/v1/materials/{material['id']}", headers=staff["viewer"]))
    assert refreshed["unit_cost_kobo"] == 175_00  # (10*100 + 30*200) / 40


def test_duplicate_material_on_po_is_rejected(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    supplier = create_supplier(client, staff["store"])
    line = {"material_id": material["id"], "quantity": 1, "unit_cost_kobo": 1}
    resp = client.post("/api/v1/purchase-orders", headers=staff["store"],
                       json={"supplier_id": supplier["id"], "lines": [line, line]})
    assert resp.status_code == 422 and error_code(resp) == "DUPLICATE_LINE"


def test_supplier_payments_are_capped_and_idempotent(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    supplier = create_supplier(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=5,
                  unit_cost_kobo=1000_00, supplier_id=supplier["id"])
    url = f"/api/v1/suppliers/{supplier['id']}/payments"
    over = client.post(url, headers=staff["accountant"],
                       json={"amount_kobo": 6000_00, "method": "transfer", "idempotency_key": key()})
    assert over.status_code == 422 and error_code(over) == "OVERPAYMENT"

    idem = key()
    first = ok(client.post(url, headers=staff["accountant"],
                           json={"amount_kobo": 2000_00, "method": "transfer", "idempotency_key": idem}), 201)
    replay = ok(client.post(url, headers=staff["accountant"],
                            json={"amount_kobo": 2000_00, "method": "transfer", "idempotency_key": idem}), 201)
    assert first["id"] == replay["id"]
    clash = client.post(url, headers=staff["accountant"],
                        json={"amount_kobo": 999, "method": "transfer", "idempotency_key": idem})
    assert clash.status_code == 409
    assert ok(client.get(f"/api/v1/suppliers/{supplier['id']}", headers=staff["viewer"]))["balance_kobo"] == 3000_00
    assert client.post(url, headers=staff["store"], json={"amount_kobo": 1, "method": "cash",
                                                          "idempotency_key": key()}).status_code == 403


def test_issue_cannot_take_stock_below_zero(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=3,
                  unit_cost_kobo=100)
    resp = client.post(f"/api/v1/materials/{material['id']}/issues", headers=staff["store"],
                       json={"movement_type": "issue", "quantity": 4})
    assert resp.status_code == 422 and error_code(resp) == "INSUFFICIENT_STOCK"
    issued = ok(client.post(f"/api/v1/materials/{material['id']}/issues", headers=staff["store"],
                            json={"movement_type": "issue", "quantity": 3}), 201)
    assert issued["balance"] == 0


def test_adjustments_need_a_reason_and_are_ledgered(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    no_reason = client.post(f"/api/v1/materials/{material['id']}/adjustments", headers=staff["store"],
                            json={"movement_type": "adjustment", "quantity": 5})
    assert no_reason.status_code == 422
    ok(client.post(f"/api/v1/materials/{material['id']}/adjustments", headers=staff["store"],
                   json={"movement_type": "adjustment", "quantity": 5, "reason": "Found in store"}), 201)
    ledger = ok(client.get(f"/api/v1/materials/{material['id']}/movements", headers=staff["viewer"]))
    assert ledger["total"] == 1 and ledger["items"][0]["quantity"] == 5


def test_stock_count_posts_only_the_difference(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=20,
                  unit_cost_kobo=100)
    counted = ok(client.post(f"/api/v1/materials/{material['id']}/stock-counts", headers=staff["store"],
                             json={"counted_quantity": 17, "reason": "Month-end count"}), 201)
    assert counted["balance"] == 17
    ledger = ok(client.get(f"/api/v1/materials/{material['id']}/movements", headers=staff["viewer"]))
    assert ledger["items"][0]["quantity"] == -3 and ledger["items"][0]["movement_type"] == "adjustment"


def test_dropping_to_reorder_level_notifies_buyers_once(client: Any, staff: Any, db: Any) -> None:
    material = create_material(client, staff["store"], reorder_level=5)
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=10,
                  unit_cost_kobo=100)
    for qty in (5, 1):
        client.post(f"/api/v1/materials/{material['id']}/issues", headers=staff["store"],
                    json={"movement_type": "issue", "quantity": qty})
    count = db.execute("SELECT COUNT(DISTINCT user_id), COUNT(*) FROM notifications WHERE kind = 'low_stock'").fetchone()
    assert count[0] == count[1] >= 1  # each buyer told once, not once per issue
    low = ok(client.get("/api/v1/materials?low_stock=true", headers=staff["viewer"]))
    assert [m["id"] for m in low["items"]] == [material["id"]]


def test_large_adjustment_raises_security_alert(client: Any, staff: Any, db: Any) -> None:
    material = create_material(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=100,
                  unit_cost_kobo=1000_00)
    ok(client.post(f"/api/v1/materials/{material['id']}/adjustments", headers=staff["store"],
                   json={"movement_type": "damage", "quantity": 60, "reason": "Water damage"}), 201)
    alert = db.execute("SELECT rule, affected_user_id FROM security_alerts").fetchone()
    assert alert["rule"] == "LARGE_STOCK_ADJUSTMENT"


def test_unusual_adjustment_against_history_raises_alert(client: Any, staff: Any, db: Any) -> None:
    material = create_material(client, staff["store"])
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=material["id"], quantity=500,
                  unit_cost_kobo=10)
    url = f"/api/v1/materials/{material['id']}/adjustments"
    for qty in (2, 3, 2, 1, 3, 2):
        ok(client.post(url, headers=staff["store"], json={"movement_type": "damage", "quantity": qty,
                                                         "reason": "Torn roll"}), 201)
    assert db.execute("SELECT COUNT(*) FROM security_alerts").fetchone()[0] == 0
    ok(client.post(url, headers=staff["store"], json={"movement_type": "damage", "quantity": 90,
                                                     "reason": "Torn roll"}), 201)
    assert db.execute("SELECT rule FROM security_alerts").fetchone()[0] == "ANOMALOUS_STOCK_ADJUSTMENT"


def test_expiring_materials(client: Any, staff: Any) -> None:
    material = create_material(client, staff["store"], category="treatment_chemical", unit="kg")
    supplier = create_supplier(client, staff["store"])
    po = ok(client.post("/api/v1/purchase-orders", headers=staff["store"], json={
        "supplier_id": supplier["id"], "lines": [{"material_id": material["id"], "quantity": 5,
                                                   "unit_cost_kobo": 100}]}), 201)
    ok(client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "approved"}, headers=staff["manager"]))
    ok(client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=staff["store"],
                   json={"lines": [{"material_id": material["id"], "quantity": 5, "expiry_date": "2020-01-01"}]}), 201)
    expiring = ok(client.get("/api/v1/materials/expiring?within_days=30", headers=staff["viewer"]))
    assert expiring["items"][0]["material_id"] == material["id"]


def test_every_stock_change_is_audited(client: Any, staff: Any, db: Any) -> None:
    material = create_material(client, staff["store"])
    ok(client.post(f"/api/v1/materials/{material['id']}/adjustments", headers=staff["store"],
                   json={"movement_type": "adjustment", "quantity": 5, "reason": "Opening balance"}), 201)
    actions = {r[0] for r in db.execute("SELECT action FROM audit_logs WHERE entity = 'material'")}
    assert {"material.created", "material.adjustment"} <= actions
