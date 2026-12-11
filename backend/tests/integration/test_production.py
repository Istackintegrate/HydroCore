from __future__ import annotations

from typing import Any

import pytest

from tests.conftest import error_code
from tests.helpers import create_material, create_product, ok, receive_stock

PASSING_TEST = {"ph_x100": 720, "tds_mg_l": 120, "turbidity_x100": 80, "coliform_present": False}


@pytest.fixture
def staff(as_role: Any) -> dict[str, dict[str, str]]:
    return {"store": as_role("storekeeper"), "manager": as_role("manager"),
            "supervisor": as_role("production_supervisor"), "qc": as_role("quality_officer"),
            "viewer": as_role("viewer"), "admin": as_role("admin")}


@pytest.fixture
def setup(client: Any, staff: Any) -> dict[str, Any]:
    product = create_product(client, staff["manager"], sachets_per_bag=20)
    film = create_material(client, staff["store"], reorder_level=0)
    receive_stock(client, buyer=staff["store"], approver=staff["manager"], material_id=film["id"], quantity=50,
                  unit_cost_kobo=2000_00)
    return {"product": product, "film": film}


def _completed_batch(client: Any, staff: Any, setup: Any, *, sachets: int = 1005, rejected: int = 5,
                     film: int = 2) -> dict[str, Any]:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["supervisor"], json={
        "product_id": setup["product"]["id"], "planned_bags": 50, "shift": "morning", "machine": "Line 1"}), 201)
    ok(client.post(f"/api/v1/production/batches/{batch['id']}/start", headers=staff["supervisor"]))
    return ok(client.post(f"/api/v1/production/batches/{batch['id']}/complete", headers=staff["supervisor"],  # type: ignore[no-any-return]
                          json={"sachets_produced": sachets, "rejected_sachets": rejected,
                                "materials": [{"material_id": setup["film"]["id"], "quantity": film}]}))


def _fg_bags(client: Any, headers: dict[str, str], product_id: int) -> int:
    stock = ok(client.get("/api/v1/inventory/finished-goods", headers=headers))["items"]
    return sum(row["bags"] for row in stock if row["product_id"] == product_id)


def test_completion_calculates_bags_and_consumes_materials(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup)
    assert batch["status"] == "completed"
    assert (batch["bags_produced"], batch["loose_sachets"]) == (50, 0)  # (1005 - 5) / 20
    assert batch["materials_consumed"][0]["quantity"] == 2
    assert batch["material_cost_kobo"] == 2 * 2000_00
    film = ok(client.get(f"/api/v1/materials/{setup['film']['id']}", headers=staff["viewer"]))
    assert film["balance"] == 48
    assert _fg_bags(client, staff["viewer"], setup["product"]["id"]) == 0  # nothing sellable before QC


def test_loose_sachets_are_kept_separately(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup, sachets=1017, rejected=0)
    assert (batch["bags_produced"], batch["loose_sachets"]) == (50, 17)


def test_completion_fails_whole_when_material_is_short(client: Any, staff: Any, setup: Any, db: Any) -> None:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["supervisor"], json={
        "product_id": setup["product"]["id"], "planned_bags": 10, "shift": "night"}), 201)
    ok(client.post(f"/api/v1/production/batches/{batch['id']}/start", headers=staff["supervisor"]))
    resp = client.post(f"/api/v1/production/batches/{batch['id']}/complete", headers=staff["supervisor"],
                       json={"sachets_produced": 200, "materials": [{"material_id": setup["film"]["id"],
                                                                     "quantity": 51}]})
    assert resp.status_code == 422 and error_code(resp) == "INSUFFICIENT_STOCK"
    after = ok(client.get(f"/api/v1/production/batches/{batch['id']}", headers=staff["viewer"]))
    assert after["status"] == "in_progress"
    assert db.execute("SELECT COUNT(*) FROM material_movements WHERE movement_type = 'consumption'").fetchone()[0] == 0


def test_rejected_cannot_exceed_produced(client: Any, staff: Any, setup: Any) -> None:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["supervisor"], json={
        "product_id": setup["product"]["id"], "planned_bags": 10, "shift": "night"}), 201)
    ok(client.post(f"/api/v1/production/batches/{batch['id']}/start", headers=staff["supervisor"]))
    resp = client.post(f"/api/v1/production/batches/{batch['id']}/complete", headers=staff["supervisor"],
                       json={"sachets_produced": 10, "rejected_sachets": 11})
    assert resp.status_code == 422


def test_invalid_transitions_are_rejected(client: Any, staff: Any, setup: Any) -> None:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["supervisor"], json={
        "product_id": setup["product"]["id"], "planned_bags": 10, "shift": "afternoon"}), 201)
    resp = client.post(f"/api/v1/production/batches/{batch['id']}/complete", headers=staff["supervisor"],
                       json={"sachets_produced": 100})
    assert resp.status_code == 422 and error_code(resp) == "INVALID_TRANSITION"
    test = client.post(f"/api/v1/production/batches/{batch['id']}/quality-tests", headers=staff["qc"],
                       json=PASSING_TEST)
    assert test.status_code == 422 and error_code(test) == "BATCH_NOT_AWAITING_QC"


def test_quality_gate_controls_stock(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup)
    url = f"/api/v1/production/batches/{batch['id']}"

    untested = client.post(f"{url}/approve", headers=staff["qc"])
    assert untested.status_code == 422 and error_code(untested) == "QUALITY_TEST_REQUIRED"

    failed = ok(client.post(f"{url}/quality-tests", headers=staff["qc"],
                            json={**PASSING_TEST, "coliform_present": True}), 201)
    assert failed["quality_tests"][0]["passed"] is False
    assert "Coliform bacteria detected" in failed["quality_tests"][0]["failures"]
    blocked = client.post(f"{url}/approve", headers=staff["qc"])
    assert blocked.status_code == 422 and error_code(blocked) == "QUALITY_TEST_FAILED"

    ok(client.post(f"{url}/quality-tests", headers=staff["qc"], json=PASSING_TEST), 201)
    approved = ok(client.post(f"{url}/approve", headers=staff["qc"]))
    assert approved["status"] == "approved"
    assert _fg_bags(client, staff["viewer"], setup["product"]["id"]) == 50


def test_client_cannot_declare_a_test_passed(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup)
    resp = client.post(f"/api/v1/production/batches/{batch['id']}/quality-tests", headers=staff["qc"],
                       json={**PASSING_TEST, "passed": True})
    assert resp.status_code == 422


def test_rejected_batch_adds_nothing_to_stock(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup)
    rejected = ok(client.post(f"/api/v1/production/batches/{batch['id']}/reject", headers=staff["qc"],
                              json={"reason": "Seal failures on line 1"}))
    assert rejected["status"] == "rejected" and rejected["rejection_reason"] == "Seal failures on line 1"
    assert _fg_bags(client, staff["viewer"], setup["product"]["id"]) == 0
    again = client.post(f"/api/v1/production/batches/{batch['id']}/approve", headers=staff["qc"])
    assert again.status_code == 422


def test_person_who_ran_batch_cannot_approve_it(client: Any, staff: Any, setup: Any) -> None:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["admin"], json={
        "product_id": setup["product"]["id"], "planned_bags": 10, "shift": "morning"}), 201)
    url = f"/api/v1/production/batches/{batch['id']}"
    ok(client.post(f"{url}/start", headers=staff["admin"]))
    ok(client.post(f"{url}/complete", headers=staff["admin"], json={"sachets_produced": 200}))
    ok(client.post(f"{url}/quality-tests", headers=staff["admin"], json=PASSING_TEST), 201)
    resp = client.post(f"{url}/approve", headers=staff["admin"])
    assert resp.status_code == 422 and error_code(resp) == "SEGREGATION_OF_DUTIES"


def test_supervisor_cannot_approve_quality(client: Any, staff: Any, setup: Any) -> None:
    batch = _completed_batch(client, staff, setup)
    assert client.post(f"/api/v1/production/batches/{batch['id']}/approve",
                       headers=staff["supervisor"]).status_code == 403


def test_qc_officer_is_notified_when_batch_awaits_approval(client: Any, staff: Any, setup: Any) -> None:
    _completed_batch(client, staff, setup)
    notes = ok(client.get("/api/v1/notifications", headers=staff["qc"]))
    assert notes["items"][0]["kind"] == "batch_awaiting_qc"


def test_product_change_does_not_rewrite_existing_batches(client: Any, staff: Any, setup: Any) -> None:
    batch = ok(client.post("/api/v1/production/batches", headers=staff["supervisor"], json={
        "product_id": setup["product"]["id"], "planned_bags": 10, "shift": "morning"}), 201)
    ok(client.patch(f"/api/v1/products/{setup['product']['id']}", json={"sachets_per_bag": 30},
                    headers=staff["manager"]))
    assert ok(client.get(f"/api/v1/production/batches/{batch['id']}",
                         headers=staff["viewer"]))["sachets_per_bag"] == 20


def test_batch_listing_and_404(client: Any, staff: Any, setup: Any) -> None:
    _completed_batch(client, staff, setup)
    page = ok(client.get("/api/v1/production/batches?status=completed", headers=staff["viewer"]))
    assert page["total"] == 1 and page["items"][0]["batch_number"] == "BATCH-000001"
    assert client.get("/api/v1/production/batches/999", headers=staff["viewer"]).status_code == 404
