"""Raw materials, suppliers, procurement and finished-goods stock control.

Stock only changes through ledger movements; balances are always the sum of the ledger.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.core.clock import local_today, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.repositories import inventory as repo
from app.repositories import production as production_repo
from app.repositories import security as security_repo
from app.repositories.base import Row, next_number
from app.services import audit_service, notification_service, risk, security_service

# ---------------------------------------------------------------- materials


def _material_or_404(ctx: Ctx, material_id: int) -> Row:
    material = repo.get_material(ctx.conn, material_id)
    if material is None:
        raise NotFound("Material not found")
    return material


def create_material(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        if repo.material_by_sku(ctx.conn, data["sku"]):
            raise Conflict("A material with this SKU already exists", code="SKU_TAKEN")
        now = now_iso()
        material_id = repo.create_material(ctx.conn, {**data, "created_at": now, "updated_at": now})
        audit_service.record(ctx, "material.created", "material", material_id, after=data)
    return _material_or_404(ctx, material_id)


def update_material(ctx: Ctx, material_id: int, changes: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        before = _material_or_404(ctx, material_id)
        if changes:
            repo.update_material(ctx.conn, material_id, {**changes, "updated_at": now_iso()})
            audit_service.record(ctx, "material.updated", "material", material_id,
                                 before={k: before[k] for k in changes}, after=changes)
    return _material_or_404(ctx, material_id)


def get_material(ctx: Ctx, material_id: int) -> Row:
    return _material_or_404(ctx, material_id)


def list_materials(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_materials(ctx.conn, **filters)


def list_material_movements(ctx: Ctx, material_id: int, page: int, page_size: int) -> tuple[list[Row], int]:
    _material_or_404(ctx, material_id)
    return repo.list_material_movements(ctx.conn, material_id, page=page, page_size=page_size)


def check_low_stock(ctx: Ctx, material: Row, new_balance: int) -> None:
    if material["is_active"] and new_balance <= material["reorder_level"] < material["balance"]:
        notification_service.notify_permission_holders(
            ctx, "procurement:write", kind="low_stock", severity="medium",
            title=f"Low stock: {material['name']}",
            body=f"{material['name']} is at {new_balance} {material['unit']}, at or below the reorder level of "
                 f"{material['reorder_level']}.",
            link=f"/materials/{material['id']}", dedupe_minutes=24 * 60,
        )


def _record_adjustment_event(ctx: Ctx, *, item_kind: str, item_id: int, movement_id: int, quantity: int,
                             value_kobo: int, reason: str | None, z: float | None) -> None:
    security_service.record_event(ctx, "inventory.adjustment", user_id=ctx.actor_id, resource="inventory", details={
        "item_kind": item_kind, "item_id": item_id, "movement_id": movement_id, "quantity": quantity,
        "value_kobo": value_kobo, "reason": reason, "z_score": None if z is None else round(z, 2),
    })


def record_material_movement(ctx: Ctx, material_id: int, *, movement_type: str, quantity: int,
                             reason: str | None) -> Row:
    """Manual movements: `issue` and `damage` take a positive quantity that leaves stock;
    `adjustment` takes a signed quantity."""
    with transaction(ctx.conn):
        material = _material_or_404(ctx, material_id)
        if not material["is_active"]:
            raise BusinessRuleError("This material is inactive", code="MATERIAL_INACTIVE")
        signed = quantity if movement_type == "adjustment" else -abs(quantity)
        new_balance = material["balance"] + signed
        if new_balance < 0:
            raise BusinessRuleError(f"Only {material['balance']} {material['unit']} in stock",
                                    code="INSUFFICIENT_STOCK")
        history = security_repo.historical_adjustment_magnitudes(ctx.conn, material_id)
        movement_id = repo.add_material_movement(ctx.conn, {
            "material_id": material_id, "movement_type": movement_type, "quantity": signed,
            "unit_cost_kobo": material["unit_cost_kobo"], "reference_type": "manual", "reason": reason,
            "created_by": ctx.actor_id, "created_at": now_iso(),
        })
        audit_service.record(ctx, f"material.{movement_type}", "material", material_id,
                             before={"balance": material["balance"]},
                             after={"balance": new_balance, "quantity": signed, "reason": reason})
        if movement_type in {"adjustment", "damage"}:
            _record_adjustment_event(ctx, item_kind="material", item_id=material_id, movement_id=movement_id,
                                     quantity=signed, value_kobo=abs(signed) * material["unit_cost_kobo"],
                                     reason=reason, z=risk.z_score(abs(signed), history))
        check_low_stock(ctx, material, new_balance)
    return _material_or_404(ctx, material_id)


def count_material(ctx: Ctx, material_id: int, counted: int, reason: str) -> Row:
    """Physical stock count: records the difference as an adjustment so the ledger matches the shelf."""
    material = _material_or_404(ctx, material_id)
    difference = counted - material["balance"]
    if difference == 0:
        return material
    return record_material_movement(ctx, material_id, movement_type="adjustment", quantity=difference,
                                    reason=f"Stock count: {reason}")


def expiring_materials(ctx: Ctx, within_days: int) -> list[Row]:
    horizon = (local_today(ctx.settings.business_utc_offset_hours) + timedelta(days=within_days)).isoformat()
    return repo.expiring_receipts(ctx.conn, horizon)


# ---------------------------------------------------------------- suppliers


def _supplier_or_404(ctx: Ctx, supplier_id: int) -> Row:
    supplier = repo.get_supplier(ctx.conn, supplier_id)
    if supplier is None:
        raise NotFound("Supplier not found")
    return supplier


def create_supplier(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        if repo.supplier_by_name(ctx.conn, data["name"]):
            raise Conflict("A supplier with this name already exists", code="SUPPLIER_EXISTS")
        now = now_iso()
        supplier_id = repo.create_supplier(ctx.conn, {**data, "created_at": now, "updated_at": now})
        audit_service.record(ctx, "supplier.created", "supplier", supplier_id, after=data)
    return _supplier_or_404(ctx, supplier_id)


def update_supplier(ctx: Ctx, supplier_id: int, changes: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        before = _supplier_or_404(ctx, supplier_id)
        if "name" in changes:
            existing = repo.supplier_by_name(ctx.conn, changes["name"])
            if existing and existing["id"] != supplier_id:
                raise Conflict("A supplier with this name already exists", code="SUPPLIER_EXISTS")
        if changes:
            repo.update_supplier(ctx.conn, supplier_id, {**changes, "updated_at": now_iso()})
            audit_service.record(ctx, "supplier.updated", "supplier", supplier_id,
                                 before={k: before[k] for k in changes}, after=changes)
    return get_supplier(ctx, supplier_id)


def get_supplier(ctx: Ctx, supplier_id: int) -> Row:
    supplier = _supplier_or_404(ctx, supplier_id)
    receipts, payments = repo.supplier_history(ctx.conn, supplier_id)
    return {**supplier, "goods_receipts": receipts, "payments": payments}


def list_suppliers(ctx: Ctx, page: int, page_size: int) -> tuple[list[Row], int]:
    return repo.list_suppliers(ctx.conn, page=page, page_size=page_size)


def pay_supplier(ctx: Ctx, supplier_id: int, *, amount_kobo: int, method: str, reference: str | None,
                 idempotency_key: str) -> tuple[Row, bool]:
    """Returns (payment, created). Replaying the same key returns the original payment."""
    with transaction(ctx.conn):
        existing = repo.supplier_payment_by_key(ctx.conn, idempotency_key)
        if existing:
            if existing["supplier_id"] != supplier_id or existing["amount_kobo"] != amount_kobo:
                raise Conflict("This idempotency key was already used for a different payment",
                               code="IDEMPOTENCY_KEY_REUSED")
            return existing, False
        supplier = _supplier_or_404(ctx, supplier_id)
        if amount_kobo > supplier["balance_kobo"]:
            raise BusinessRuleError(f"Payment exceeds the amount owed (₦{supplier['balance_kobo'] / 100:,.2f})",
                                    code="OVERPAYMENT")
        payment_id = repo.add_supplier_payment(ctx.conn, {
            "supplier_id": supplier_id, "amount_kobo": amount_kobo, "method": method, "reference": reference,
            "idempotency_key": idempotency_key, "created_by": ctx.actor_id, "created_at": now_iso(),
        })
        audit_service.record(ctx, "supplier.payment_recorded", "supplier", supplier_id,
                             after={"payment_id": payment_id, "amount_kobo": amount_kobo, "method": method})
        payment = repo.supplier_payment_by_key(ctx.conn, idempotency_key)
        assert payment is not None
        return payment, True


# ---------------------------------------------------------------- purchase orders

PO_TRANSITIONS = {"draft": {"approved", "cancelled"}, "approved": {"cancelled"}}


def _po_or_404(ctx: Ctx, po_id: int) -> Row:
    po = repo.get_po(ctx.conn, po_id)
    if po is None:
        raise NotFound("Purchase order not found")
    po["goods_receipts"] = repo.goods_receipts_for_po(ctx.conn, po_id)
    return po


def create_po(ctx: Ctx, supplier_id: int, lines: list[dict[str, Any]], notes: str | None) -> Row:
    with transaction(ctx.conn):
        supplier = _supplier_or_404(ctx, supplier_id)
        if not supplier["is_active"]:
            raise BusinessRuleError("This supplier is inactive", code="SUPPLIER_INACTIVE")
        material_ids = [line["material_id"] for line in lines]
        if len(set(material_ids)) != len(material_ids):
            raise BusinessRuleError("Each material may appear only once per order", code="DUPLICATE_LINE")
        for material_id in material_ids:
            if repo.get_material(ctx.conn, material_id) is None:
                raise BusinessRuleError(f"Material {material_id} does not exist", code="UNKNOWN_MATERIAL")
        total = sum(line["quantity"] * line["unit_cost_kobo"] for line in lines)
        now = now_iso()
        po_id = repo.create_po(ctx.conn, {
            "po_number": next_number(ctx.conn, "purchase_order", "PO"), "supplier_id": supplier_id,
            "status": "draft", "total_kobo": total, "notes": notes, "created_by": ctx.actor_id,
            "created_at": now, "updated_at": now,
        })
        for line in lines:
            repo.add_po_line(ctx.conn, {"po_id": po_id, **line})
        audit_service.record(ctx, "purchase_order.created", "purchase_order", po_id,
                             after={"supplier_id": supplier_id, "total_kobo": total, "lines": lines})
    return _po_or_404(ctx, po_id)


def get_po(ctx: Ctx, po_id: int) -> Row:
    return _po_or_404(ctx, po_id)


def list_pos(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_pos(ctx.conn, **filters)


def change_po_status(ctx: Ctx, po_id: int, new_status: str) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        po = _po_or_404(ctx, po_id)
        if new_status not in PO_TRANSITIONS.get(po["status"], set()):
            raise BusinessRuleError(f"Cannot move a {po['status']} order to {new_status}", code="INVALID_TRANSITION")
        if new_status == "approved" and po["created_by"] == principal.user_id:
            raise BusinessRuleError("A purchase order must be approved by someone other than its creator",
                                    code="SEGREGATION_OF_DUTIES")
        if new_status == "cancelled" and po["goods_receipts"]:
            raise BusinessRuleError("Goods were already received against this order", code="ALREADY_RECEIVED")
        repo.update_po(ctx.conn, po_id, {"status": new_status, "updated_at": now_iso(),
                                         **({"approved_by": principal.user_id} if new_status == "approved" else {})})
        audit_service.record(ctx, f"purchase_order.{new_status}", "purchase_order", po_id,
                             before={"status": po["status"]}, after={"status": new_status})
    return _po_or_404(ctx, po_id)


def receive_po(ctx: Ctx, po_id: int, lines: list[dict[str, Any]]) -> Row:
    """Goods received note: adds stock at the ordered cost and updates the weighted average cost."""
    with transaction(ctx.conn):
        po = _po_or_404(ctx, po_id)
        if po["status"] not in {"approved", "partially_received"}:
            raise BusinessRuleError("Only approved orders can be received", code="PO_NOT_APPROVED")
        by_material = {line["material_id"]: line for line in po["lines"]}
        seen: set[int] = set()
        now = now_iso()
        grn_total = 0
        grn_number = next_number(ctx.conn, "goods_receipt", "GRN")
        grn_id = repo.add_goods_receipt(ctx.conn, {
            "grn_number": grn_number, "po_id": po_id, "supplier_id": po["supplier_id"], "total_kobo": 0,
            "received_by": ctx.actor_id, "created_at": now,
        })
        for item in lines:
            material_id = item["material_id"]
            if material_id in seen:
                raise BusinessRuleError("Each material may appear only once per receipt", code="DUPLICATE_LINE")
            seen.add(material_id)
            po_line = by_material.get(material_id)
            if po_line is None:
                raise BusinessRuleError(f"Material {material_id} is not on this order", code="NOT_ON_ORDER")
            remaining = po_line["quantity"] - po_line["received_quantity"]
            if item["quantity"] > remaining:
                raise BusinessRuleError(f"Only {remaining} {po_line['unit']} of {po_line['material_name']} remain "
                                        "to be received", code="OVER_RECEIPT")
            material = repo.get_material(ctx.conn, material_id)
            assert material is not None
            old_qty = max(material["balance"], 0)
            new_avg = round((old_qty * material["unit_cost_kobo"] + item["quantity"] * po_line["unit_cost_kobo"])
                            / (old_qty + item["quantity"]))
            repo.update_material(ctx.conn, material_id, {"unit_cost_kobo": new_avg, "updated_at": now})
            repo.add_material_movement(ctx.conn, {
                "material_id": material_id, "movement_type": "receipt", "quantity": item["quantity"],
                "unit_cost_kobo": po_line["unit_cost_kobo"], "reference_type": "goods_receipt",
                "reference_id": grn_id, "expiry_date": item.get("expiry_date"), "created_by": ctx.actor_id,
                "created_at": now,
            })
            repo.receive_po_line(ctx.conn, po_line["id"], item["quantity"])
            grn_total += item["quantity"] * po_line["unit_cost_kobo"]
        ctx.conn.execute("UPDATE goods_receipts SET total_kobo = ? WHERE id = ?", (grn_total, grn_id))
        refreshed = repo.get_po(ctx.conn, po_id)
        assert refreshed is not None
        fully = all(line["received_quantity"] == line["quantity"] for line in refreshed["lines"])
        repo.update_po(ctx.conn, po_id, {"status": "received" if fully else "partially_received", "updated_at": now})
        audit_service.record(ctx, "purchase_order.received", "purchase_order", po_id,
                             after={"grn_number": grn_number, "total_kobo": grn_total, "lines": lines})
    return _po_or_404(ctx, po_id)


# ---------------------------------------------------------------- finished goods


def finished_goods_stock(ctx: Ctx) -> list[Row]:
    rows = repo.fg_stock(ctx.conn)
    for row in rows:
        row["value_kobo"] = max(row["bags"], 0) * row["price_per_bag_kobo"]
    return rows


def list_fg_movements(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_fg_movements(ctx.conn, **filters)


def adjust_finished_goods(ctx: Ctx, *, product_id: int, warehouse_id: int, movement_type: str, quantity_bags: int,
                          reason: str) -> Row:
    with transaction(ctx.conn):
        product = production_repo.get_product(ctx.conn, product_id)
        if product is None:
            raise NotFound("Product not found")
        if repo.get_warehouse(ctx.conn, warehouse_id) is None:
            raise NotFound("Warehouse not found")
        signed = -abs(quantity_bags) if movement_type == "damage" else quantity_bags
        balance = repo.fg_balance(ctx.conn, product_id, warehouse_id)
        if balance + signed < 0:
            raise BusinessRuleError(f"Only {balance} bags in stock", code="INSUFFICIENT_STOCK")
        history = [abs(r["quantity_bags"]) for r in ctx.conn.execute(
            "SELECT quantity_bags FROM finished_goods_movements WHERE product_id = ? "
            "AND movement_type IN ('adjustment','damage') ORDER BY id DESC LIMIT 100", (product_id,)).fetchall()]
        movement_id = repo.add_fg_movement(ctx.conn, {
            "product_id": product_id, "warehouse_id": warehouse_id, "movement_type": movement_type,
            "quantity_bags": signed, "reference_type": "manual", "reason": reason, "created_by": ctx.actor_id,
            "created_at": now_iso(),
        })
        audit_service.record(ctx, f"finished_goods.{movement_type}", "product", product_id,
                             before={"bags": balance}, after={"bags": balance + signed, "reason": reason,
                                                              "warehouse_id": warehouse_id})
        _record_adjustment_event(ctx, item_kind="product", item_id=product_id, movement_id=movement_id,
                                 quantity=signed, value_kobo=abs(signed) * product["price_per_bag_kobo"],
                                 reason=reason, z=risk.z_score(abs(signed), history))
        return {"product_id": product_id, "warehouse_id": warehouse_id, "bags": balance + signed}


def count_finished_goods(ctx: Ctx, *, product_id: int, warehouse_id: int, counted_bags: int, reason: str) -> Row:
    balance = repo.fg_balance(ctx.conn, product_id, warehouse_id)
    if counted_bags == balance:
        return {"product_id": product_id, "warehouse_id": warehouse_id, "bags": balance}
    return adjust_finished_goods(ctx, product_id=product_id, warehouse_id=warehouse_id, movement_type="adjustment",
                                 quantity_bags=counted_bags - balance, reason=f"Stock count: {reason}")


def list_warehouses(ctx: Ctx) -> list[Row]:
    return repo.list_warehouses(ctx.conn)


def create_warehouse(ctx: Ctx, name: str, location: str | None) -> Row:
    with transaction(ctx.conn):
        if any(w["name"].lower() == name.lower() for w in repo.list_warehouses(ctx.conn)):
            raise Conflict("A warehouse with this name already exists", code="WAREHOUSE_EXISTS")
        warehouse_id = repo.create_warehouse(ctx.conn, {"name": name, "location": location, "created_at": now_iso()})
        audit_service.record(ctx, "warehouse.created", "warehouse", warehouse_id, after={"name": name})
    warehouse = repo.get_warehouse(ctx.conn, warehouse_id)
    assert warehouse is not None
    return warehouse
