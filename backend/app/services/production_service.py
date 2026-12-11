"""Products, production batches and quality control.

Batch lifecycle: planned -> in_progress -> completed -> approved | rejected (planned/in_progress may be cancelled).
Completion consumes raw materials. Finished goods enter stock only when a batch with a passing quality test
is approved, so untested water can never be sold.
"""

from __future__ import annotations

import json
from typing import Any

from app.core.clock import local_today, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.repositories import inventory as inventory_repo
from app.repositories import production as repo
from app.repositories.base import Row, next_number
from app.services import audit_service, inventory_service, notification_service, quality_rules

BATCH_TRANSITIONS: dict[str, set[str]] = {
    "planned": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": {"approved", "rejected"},
}


def _require_transition(batch: Row, target: str) -> None:
    if target not in BATCH_TRANSITIONS.get(batch["status"], set()):
        raise BusinessRuleError(f"Cannot move a {batch['status']} batch to {target}", code="INVALID_TRANSITION")


# ---------------- products ----------------

def _product_or_404(ctx: Ctx, product_id: int) -> Row:
    product = repo.get_product(ctx.conn, product_id)
    if product is None:
        raise NotFound("Product not found")
    return product


def create_product(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        if repo.product_by_sku(ctx.conn, data["sku"]):
            raise Conflict("A product with this SKU already exists", code="SKU_TAKEN")
        now = now_iso()
        product_id = repo.create_product(ctx.conn, {**data, "created_at": now, "updated_at": now})
        audit_service.record(ctx, "product.created", "product", product_id, after=data)
    return _product_or_404(ctx, product_id)


def update_product(ctx: Ctx, product_id: int, changes: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        before = _product_or_404(ctx, product_id)
        if changes:
            repo.update_product(ctx.conn, product_id, {**changes, "updated_at": now_iso()})
            audit_service.record(ctx, "product.updated", "product", product_id,
                                 before={k: before[k] for k in changes}, after=changes)
    return _product_or_404(ctx, product_id)


def list_products(ctx: Ctx) -> list[Row]:
    return repo.list_products(ctx.conn)


# ---------------- batches ----------------

def _batch_or_404(ctx: Ctx, batch_id: int) -> Row:
    batch = repo.get_batch(ctx.conn, batch_id)
    if batch is None:
        raise NotFound("Production batch not found")
    for test in batch["quality_tests"]:
        test["failures"] = json.loads(test["failures"])
    return batch


def get_batch(ctx: Ctx, batch_id: int) -> Row:
    return _batch_or_404(ctx, batch_id)


def list_batches(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_batches(ctx.conn, **filters)


def plan_batch(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        product = _product_or_404(ctx, data["product_id"])
        if not product["is_active"]:
            raise BusinessRuleError("This product is inactive", code="PRODUCT_INACTIVE")
        warehouse_id = data.get("warehouse_id") or 1
        if inventory_repo.get_warehouse(ctx.conn, warehouse_id) is None:
            raise NotFound("Warehouse not found")
        now = now_iso()
        production_date = data.get("production_date") or local_today(ctx.settings.business_utc_offset_hours)
        batch_id = repo.create_batch(ctx.conn, {
            "batch_number": next_number(ctx.conn, "production_batch", "BATCH"),
            "product_id": product["id"], "warehouse_id": warehouse_id,
            "production_date": str(production_date), "shift": data["shift"], "machine": data.get("machine"),
            "supervisor_id": data.get("supervisor_id") or ctx.actor_id, "planned_bags": data["planned_bags"],
            # Snapshot, so a later product change does not rewrite history.
            "sachets_per_bag": product["sachets_per_bag"],
            "status": "planned", "created_by": ctx.actor_id, "created_at": now, "updated_at": now,
        })
        audit_service.record(ctx, "batch.planned", "production_batch", batch_id,
                             after={**data, "production_date": str(production_date)})
    return _batch_or_404(ctx, batch_id)


def start_batch(ctx: Ctx, batch_id: int) -> Row:
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        _require_transition(batch, "in_progress")
        repo.update_batch(ctx.conn, batch_id, {"status": "in_progress", "started_at": now_iso(),
                                               "updated_at": now_iso()})
        audit_service.record(ctx, "batch.started", "production_batch", batch_id)
    return _batch_or_404(ctx, batch_id)


def cancel_batch(ctx: Ctx, batch_id: int, reason: str) -> Row:
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        _require_transition(batch, "cancelled")
        repo.update_batch(ctx.conn, batch_id, {"status": "cancelled", "rejection_reason": reason,
                                               "updated_at": now_iso()})
        audit_service.record(ctx, "batch.cancelled", "production_batch", batch_id, after={"reason": reason})
    return _batch_or_404(ctx, batch_id)


def complete_batch(ctx: Ctx, batch_id: int, *, sachets_produced: int, rejected_sachets: int,
                   materials: list[dict[str, Any]]) -> Row:
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        _require_transition(batch, "completed")
        if rejected_sachets > sachets_produced:
            raise BusinessRuleError("Rejected sachets cannot exceed sachets produced", code="INVALID_QUANTITIES")
        ids = [m["material_id"] for m in materials]
        if len(ids) != len(set(ids)):
            raise BusinessRuleError("Each material may appear only once", code="DUPLICATE_LINE")

        now = now_iso()
        material_cost = 0
        for item in materials:
            material = inventory_repo.get_material(ctx.conn, item["material_id"])
            if material is None:
                raise BusinessRuleError(f"Material {item['material_id']} does not exist", code="UNKNOWN_MATERIAL")
            if material["balance"] < item["quantity"]:
                raise BusinessRuleError(
                    f"Not enough {material['name']}: {material['balance']} {material['unit']} in stock, "
                    f"{item['quantity']} needed", code="INSUFFICIENT_STOCK")
            inventory_repo.add_material_movement(ctx.conn, {
                "material_id": material["id"], "movement_type": "consumption", "quantity": -item["quantity"],
                "unit_cost_kobo": material["unit_cost_kobo"], "reference_type": "production_batch",
                "reference_id": batch_id, "created_by": ctx.actor_id, "created_at": now,
            })
            material_cost += item["quantity"] * material["unit_cost_kobo"]
            inventory_service.check_low_stock(ctx, material, material["balance"] - item["quantity"])

        good = sachets_produced - rejected_sachets
        bags, loose = divmod(good, batch["sachets_per_bag"])
        repo.update_batch(ctx.conn, batch_id, {
            "status": "completed", "sachets_produced": sachets_produced, "rejected_sachets": rejected_sachets,
            "bags_produced": bags, "loose_sachets": loose, "material_cost_kobo": material_cost,
            "completed_at": now, "updated_at": now,
        })
        audit_service.record(ctx, "batch.completed", "production_batch", batch_id, after={
            "sachets_produced": sachets_produced, "rejected_sachets": rejected_sachets, "bags_produced": bags,
            "loose_sachets": loose, "materials": materials, "material_cost_kobo": material_cost})
        notification_service.notify_permission_holders(
            ctx, "quality:approve", kind="batch_awaiting_qc", severity="informational",
            title=f"Batch {batch['batch_number']} awaiting quality approval",
            body=f"{bags} bags produced. Record a quality test and approve or reject the batch.",
            link=f"/production/batches/{batch_id}")
    return _batch_or_404(ctx, batch_id)


def record_quality_test(ctx: Ctx, batch_id: int, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        if batch["status"] != "completed":
            raise BusinessRuleError("Quality tests are recorded on completed batches awaiting approval",
                                    code="BATCH_NOT_AWAITING_QC")
        result = quality_rules.evaluate(ph_x100=data["ph_x100"], tds_mg_l=data["tds_mg_l"],
                                        turbidity_x100=data["turbidity_x100"],
                                        coliform_present=data["coliform_present"])
        test_id = repo.add_quality_test(ctx.conn, {
            "batch_id": batch_id, "ph_x100": data["ph_x100"], "tds_mg_l": data["tds_mg_l"],
            "turbidity_x100": data["turbidity_x100"], "residual_chlorine_x100": data.get("residual_chlorine_x100"),
            "coliform_present": int(data["coliform_present"]), "passed": int(result.passed),
            "failures": json.dumps(result.failures), "notes": data.get("notes"), "tested_by": ctx.actor_id,
            "created_at": now_iso(),
        })
        audit_service.record(ctx, "quality.test_recorded", "production_batch", batch_id,
                             after={"test_id": test_id, "passed": result.passed, "failures": result.failures})
    return _batch_or_404(ctx, batch_id)


def approve_batch(ctx: Ctx, batch_id: int) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        _require_transition(batch, "approved")
        if principal.user_id in {batch["created_by"], batch["supervisor_id"]}:
            raise BusinessRuleError("A batch must be approved by someone other than the person who ran it",
                                    code="SEGREGATION_OF_DUTIES")
        latest = repo.latest_quality_test(ctx.conn, batch_id)
        if latest is None:
            raise BusinessRuleError("Record a quality test before approving", code="QUALITY_TEST_REQUIRED")
        if not latest["passed"]:
            raise BusinessRuleError("The latest quality test failed; this batch cannot be approved",
                                    code="QUALITY_TEST_FAILED")
        now = now_iso()
        repo.update_batch(ctx.conn, batch_id, {"status": "approved", "decided_by": principal.user_id,
                                               "decided_at": now, "updated_at": now})
        if batch["bags_produced"]:
            inventory_repo.add_fg_movement(ctx.conn, {
                "product_id": batch["product_id"], "warehouse_id": batch["warehouse_id"], "batch_id": batch_id,
                "movement_type": "production", "quantity_bags": batch["bags_produced"],
                "reference_type": "production_batch", "reference_id": batch_id, "created_by": principal.user_id,
                "created_at": now,
            })
        audit_service.record(ctx, "batch.approved", "production_batch", batch_id,
                             after={"bags_added_to_stock": batch["bags_produced"], "quality_test_id": latest["id"]})
    return _batch_or_404(ctx, batch_id)


def reject_batch(ctx: Ctx, batch_id: int, reason: str) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        batch = _batch_or_404(ctx, batch_id)
        _require_transition(batch, "rejected")
        now = now_iso()
        repo.update_batch(ctx.conn, batch_id, {"status": "rejected", "decided_by": principal.user_id,
                                               "decided_at": now, "rejection_reason": reason, "updated_at": now})
        audit_service.record(ctx, "batch.rejected", "production_batch", batch_id, after={"reason": reason})
        notification_service.notify_permission_holders(
            ctx, "production:write", kind="batch_rejected", severity="medium",
            title=f"Batch {batch['batch_number']} rejected", body=reason, link=f"/production/batches/{batch_id}")
    return _batch_or_404(ctx, batch_id)
