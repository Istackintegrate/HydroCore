"""API-level builders for business tests. They go through the real endpoints, so the ledgers stay consistent."""

from __future__ import annotations

import itertools
from typing import Any

_seq = itertools.count(1)


def ok(resp: Any, status: int = 200) -> Any:
    assert resp.status_code == status, (resp.status_code, resp.get_json())
    return resp.get_json()


def create_material(client: Any, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    n = next(_seq)
    body = {"sku": f"MAT-{n}", "name": f"Material {n}", "category": "packaging_film", "unit": "roll",
            "reorder_level": 5, **overrides}
    return ok(client.post("/api/v1/materials", json=body, headers=headers), 201)  # type: ignore[no-any-return]


def create_supplier(client: Any, headers: dict[str, str]) -> dict[str, Any]:
    n = next(_seq)
    return ok(client.post("/api/v1/suppliers", json={"name": f"Supplier {n}"}, headers=headers), 201)  # type: ignore[no-any-return]


def receive_stock(client: Any, *, buyer: dict[str, str], approver: dict[str, str], material_id: int, quantity: int,
                  unit_cost_kobo: int, supplier_id: int | None = None) -> dict[str, Any]:
    """Create, approve and fully receive a purchase order. Returns the received PO."""
    supplier_id = supplier_id or create_supplier(client, buyer)["id"]
    po = ok(client.post("/api/v1/purchase-orders", headers=buyer, json={
        "supplier_id": supplier_id,
        "lines": [{"material_id": material_id, "quantity": quantity, "unit_cost_kobo": unit_cost_kobo}]}), 201)
    ok(client.post(f"/api/v1/purchase-orders/{po['id']}/status", json={"status": "approved"}, headers=approver))
    return ok(client.post(f"/api/v1/purchase-orders/{po['id']}/receipts", headers=buyer,  # type: ignore[no-any-return]
                          json={"lines": [{"material_id": material_id, "quantity": quantity}]}), 201)


def create_product(client: Any, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    n = next(_seq)
    body = {"sku": f"PW-{n}", "name": f"Pure Water {n}", "sachet_volume_ml": 500, "sachets_per_bag": 20,
            "price_per_bag_kobo": 300_00, **overrides}
    return ok(client.post("/api/v1/products", json=body, headers=headers), 201)  # type: ignore[no-any-return]


def opening_stock(client: Any, headers: dict[str, str], product_id: int, bags: int) -> None:
    ok(client.post("/api/v1/inventory/finished-goods/adjustments", headers=headers, json={
        "product_id": product_id, "movement_type": "adjustment", "quantity_bags": bags,
        "reason": "Opening balance"}), 201)


def create_customer(client: Any, headers: dict[str, str], credit_limit_kobo: int = 0) -> dict[str, Any]:
    n = next(_seq)
    return ok(client.post("/api/v1/customers", headers=headers, json={  # type: ignore[no-any-return]
        "name": f"Customer {n}", "customer_type": "wholesale", "credit_limit_kobo": credit_limit_kobo,
        "phone": "+234 803 000 0000"}), 201)


def key() -> str:
    return f"idem-{next(_seq):08d}"
