"""Equipment and maintenance, distribution and sales returns."""

from __future__ import annotations

from typing import Any

from app.core.clock import local_today, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.repositories import finance as finance_repo
from app.repositories import inventory as inventory_repo
from app.repositories import operations as repo
from app.repositories import sales as sales_repo
from app.repositories.base import Row, next_number
from app.services import audit_service, notification_service

# ---------------------------------------------------------------- equipment


def _equipment_or_404(ctx: Ctx, equipment_id: int) -> Row:
    item = repo.get_equipment(ctx.conn, equipment_id)
    if item is None:
        raise NotFound("Equipment not found")
    return item


def create_equipment(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        if repo.equipment_by_name(ctx.conn, data["name"]):
            raise Conflict("Equipment with this name already exists", code="EQUIPMENT_EXISTS")
        now = now_iso()
        values = {**data, "last_serviced_on": data["last_serviced_on"].isoformat() if data.get("last_serviced_on")
                  else None, "created_at": now, "updated_at": now}
        equipment_id = repo.create_equipment(ctx.conn, values)
        audit_service.record(ctx, "equipment.created", "equipment", equipment_id, after=values)
    return get_equipment(ctx, equipment_id)


def update_equipment(ctx: Ctx, equipment_id: int, changes: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        before = _equipment_or_404(ctx, equipment_id)
        if changes:
            repo.update_equipment(ctx.conn, equipment_id, {**changes, "updated_at": now_iso()})
            audit_service.record(ctx, "equipment.updated", "equipment", equipment_id,
                                 before={k: before[k] for k in changes}, after=changes)
    return get_equipment(ctx, equipment_id)


def get_equipment(ctx: Ctx, equipment_id: int) -> Row:
    item = _equipment_or_404(ctx, equipment_id)
    item["maintenance"] = repo.maintenance_history(ctx.conn, equipment_id)
    return item


def list_equipment(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_equipment(ctx.conn, **filters)


def maintenance_due(ctx: Ctx) -> list[Row]:
    return repo.maintenance_due(ctx.conn, local_today(ctx.settings.business_utc_offset_hours).isoformat())


def record_maintenance(ctx: Ctx, equipment_id: int, data: dict[str, Any]) -> Row:
    """Breakdowns mark equipment broken down; a completed service or repair returns it to operational and,
    for scheduled service, resets the service clock. A cost can be posted to expenses in the same step."""
    with transaction(ctx.conn):
        equipment = _equipment_or_404(ctx, equipment_id)
        if equipment["status"] == "retired":
            raise BusinessRuleError("Retired equipment cannot be maintained", code="EQUIPMENT_RETIRED")
        now = now_iso()
        completed = data.get("completed", False)
        expense_id = None
        if data.get("cost_kobo", 0) > 0 and data.get("expense_category_id"):
            if finance_repo.get_category(ctx.conn, data["expense_category_id"]) is None:
                raise BusinessRuleError("Unknown expense category", code="UNKNOWN_CATEGORY")
            expense_id = finance_repo.add_expense(ctx.conn, {
                "category_id": data["expense_category_id"], "amount_kobo": data["cost_kobo"],
                "description": f"{equipment['name']}: {data['description']}"[:300],
                "paid_to": data.get("performed_by"),
                "expense_date": local_today(ctx.settings.business_utc_offset_hours).isoformat(),
                "created_by": ctx.actor_id, "created_at": now,
            })
        record_id = repo.add_maintenance(ctx.conn, {
            "equipment_id": equipment_id, "kind": data["kind"], "description": data["description"],
            "started_at": now, "completed_at": now if completed else None,
            "downtime_minutes": data.get("downtime_minutes", 0), "cost_kobo": data.get("cost_kobo", 0),
            "expense_id": expense_id, "performed_by": data.get("performed_by"), "recorded_by": ctx.actor_id,
            "created_at": now,
        })
        if data["kind"] == "breakdown" and not completed:
            new_status = "broken_down"
        elif completed:
            new_status = "operational"
        else:
            new_status = "under_maintenance"
        changes: dict[str, Any] = {"status": new_status, "updated_at": now}
        if completed and data["kind"] in {"scheduled", "repair", "inspection"}:
            changes["last_serviced_on"] = local_today(ctx.settings.business_utc_offset_hours).isoformat()
        repo.update_equipment(ctx.conn, equipment_id, changes)
        audit_service.record(ctx, f"equipment.{data['kind']}", "equipment", equipment_id,
                             before={"status": equipment["status"]},
                             after={"status": new_status, "record_id": record_id, "cost_kobo": data.get("cost_kobo", 0)})
        if new_status == "broken_down":
            notification_service.notify_permission_holders(
                ctx, "equipment:write", kind="equipment_breakdown", severity="high",
                title=f"Breakdown: {equipment['name']}", body=data["description"],
                link=f"/equipment/{equipment_id}")
    return get_equipment(ctx, equipment_id)


def complete_maintenance(ctx: Ctx, equipment_id: int, record_id: int, downtime_minutes: int) -> Row:
    with transaction(ctx.conn):
        equipment = _equipment_or_404(ctx, equipment_id)
        record = repo.get_maintenance(ctx.conn, record_id)
        if record is None or record["equipment_id"] != equipment_id:
            raise NotFound("Maintenance record not found")
        if record["completed_at"] is not None:
            raise BusinessRuleError("This maintenance record is already complete", code="ALREADY_COMPLETED")
        repo.update_maintenance(ctx.conn, record_id, {"completed_at": now_iso(), "downtime_minutes": downtime_minutes})
        changes: dict[str, Any] = {"status": "operational", "updated_at": now_iso()}
        if record["kind"] in {"scheduled", "repair", "inspection"}:
            changes["last_serviced_on"] = local_today(ctx.settings.business_utc_offset_hours).isoformat()
        repo.update_equipment(ctx.conn, equipment_id, changes)
        audit_service.record(ctx, "equipment.maintenance_completed", "equipment", equipment_id,
                             before={"status": equipment["status"]},
                             after={"status": "operational", "record_id": record_id,
                                    "downtime_minutes": downtime_minutes})
    return get_equipment(ctx, equipment_id)


# ---------------------------------------------------------------- vehicles and drivers


def create_vehicle(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        if repo.vehicle_by_plate(ctx.conn, data["plate_number"]):
            raise Conflict("A vehicle with this plate number already exists", code="VEHICLE_EXISTS")
        vehicle_id = repo.create_vehicle(ctx.conn, {**data, "created_at": now_iso()})
        audit_service.record(ctx, "vehicle.created", "vehicle", vehicle_id, after=data)
    vehicle = repo.get_vehicle(ctx.conn, vehicle_id)
    assert vehicle is not None
    return vehicle


def create_driver(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        driver_id = repo.create_driver(ctx.conn, {**data, "created_at": now_iso()})
        audit_service.record(ctx, "driver.created", "driver", driver_id, after=data)
    driver = repo.get_driver(ctx.conn, driver_id)
    assert driver is not None
    return driver


def list_vehicles(ctx: Ctx) -> list[Row]:
    return repo.list_vehicles(ctx.conn)


def list_drivers(ctx: Ctx) -> list[Row]:
    return repo.list_drivers(ctx.conn)


# ---------------------------------------------------------------- deliveries

DELIVERY_TRANSITIONS: dict[str, set[str]] = {
    "scheduled": {"dispatched", "cancelled"},
    "dispatched": {"delivered", "failed"},
    "failed": {"scheduled"},
}


def _delivery_or_404(ctx: Ctx, delivery_id: int) -> Row:
    delivery = repo.get_delivery(ctx.conn, delivery_id)
    if delivery is None:
        raise NotFound("Delivery not found")
    delivery["returns"] = repo.returns_for_order(ctx.conn, delivery["order_id"])
    return delivery


def get_delivery(ctx: Ctx, delivery_id: int) -> Row:
    return _delivery_or_404(ctx, delivery_id)


def list_deliveries(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_deliveries(ctx.conn, **filters)


def schedule_delivery(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        order = sales_repo.get_order(ctx.conn, data["order_id"])
        if order is None:
            raise NotFound("Sales order not found")
        if order["status"] != "confirmed":
            raise BusinessRuleError("Only confirmed orders can be delivered", code="ORDER_NOT_CONFIRMED")
        if repo.delivery_for_order(ctx.conn, order["id"]):
            raise Conflict("This order already has a delivery", code="DELIVERY_EXISTS")
        _check_vehicle_and_driver(ctx, data.get("vehicle_id"), data.get("driver_id"))
        now = now_iso()
        delivery_id = repo.create_delivery(ctx.conn, {
            "delivery_number": next_number(ctx.conn, "delivery", "DN"), "order_id": order["id"],
            "vehicle_id": data.get("vehicle_id"), "driver_id": data.get("driver_id"), "status": "scheduled",
            "destination": data["destination"], "scheduled_for": data["scheduled_for"].isoformat(),
            "notes": data.get("notes"), "created_by": ctx.actor_id, "created_at": now, "updated_at": now,
        })
        audit_service.record(ctx, "delivery.scheduled", "delivery", delivery_id,
                             after={**data, "scheduled_for": data["scheduled_for"].isoformat()})
    return _delivery_or_404(ctx, delivery_id)


def _check_vehicle_and_driver(ctx: Ctx, vehicle_id: int | None, driver_id: int | None) -> None:
    if vehicle_id is not None:
        vehicle = repo.get_vehicle(ctx.conn, vehicle_id)
        if vehicle is None or not vehicle["is_active"]:
            raise BusinessRuleError("Vehicle is not available", code="VEHICLE_UNAVAILABLE")
    if driver_id is not None:
        driver = repo.get_driver(ctx.conn, driver_id)
        if driver is None or not driver["is_active"]:
            raise BusinessRuleError("Driver is not available", code="DRIVER_UNAVAILABLE")


def change_delivery_status(ctx: Ctx, delivery_id: int, data: dict[str, Any]) -> Row:
    target = data["status"]
    with transaction(ctx.conn):
        delivery = _delivery_or_404(ctx, delivery_id)
        if target not in DELIVERY_TRANSITIONS.get(delivery["status"], set()):
            raise BusinessRuleError(f"Cannot move a {delivery['status']} delivery to {target}",
                                    code="INVALID_TRANSITION")
        now = now_iso()
        changes: dict[str, Any] = {"status": target, "updated_at": now}
        if target == "dispatched":
            if delivery["vehicle_id"] is None or delivery["driver_id"] is None:
                raise BusinessRuleError("Assign a vehicle and driver before dispatch", code="NOT_ASSIGNED")
            changes["dispatched_at"] = now
        if target == "delivered":
            if not data.get("received_by_name"):
                raise BusinessRuleError("Record who received the goods", code="RECEIVER_REQUIRED")
            changes.update(delivered_at=now, received_by_name=data["received_by_name"])
        if data.get("notes"):
            changes["notes"] = data["notes"]
        repo.update_delivery(ctx.conn, delivery_id, changes)
        audit_service.record(ctx, f"delivery.{target}", "delivery", delivery_id,
                             before={"status": delivery["status"]}, after=changes)
    return _delivery_or_404(ctx, delivery_id)


def assign_delivery(ctx: Ctx, delivery_id: int, vehicle_id: int | None, driver_id: int | None) -> Row:
    with transaction(ctx.conn):
        delivery = _delivery_or_404(ctx, delivery_id)
        if delivery["status"] != "scheduled":
            raise BusinessRuleError("Only scheduled deliveries can be reassigned", code="INVALID_TRANSITION")
        _check_vehicle_and_driver(ctx, vehicle_id, driver_id)
        repo.update_delivery(ctx.conn, delivery_id, {"vehicle_id": vehicle_id, "driver_id": driver_id,
                                                     "updated_at": now_iso()})
        audit_service.record(ctx, "delivery.assigned", "delivery", delivery_id,
                             after={"vehicle_id": vehicle_id, "driver_id": driver_id})
    return _delivery_or_404(ctx, delivery_id)


# ---------------------------------------------------------------- returns


def record_return(ctx: Ctx, order_id: int, data: dict[str, Any]) -> Row:
    """Returned bags go back to stock (good) or are written off (damaged); the invoice is credited at the
    price charged. A credit can only reduce what is still unpaid: cash refunds are outside this system."""
    with transaction(ctx.conn):
        order = sales_repo.get_order(ctx.conn, order_id)
        if order is None:
            raise NotFound("Sales order not found")
        if order["status"] != "confirmed" or order["invoice"] is None:
            raise BusinessRuleError("Only confirmed orders can have returns", code="ORDER_NOT_CONFIRMED")
        delivery_id = data.get("delivery_id")
        if delivery_id is not None:
            delivery = repo.get_delivery(ctx.conn, delivery_id)
            if delivery is None or delivery["order_id"] != order_id:
                raise BusinessRuleError("Delivery does not belong to this order", code="DELIVERY_MISMATCH")
        lines = {line["product_id"]: line for line in order["lines"]}
        now = now_iso()
        total_credit = 0
        for item in data["lines"]:
            line = lines.get(item["product_id"])
            if line is None:
                raise BusinessRuleError(f"Product {item['product_id']} is not on this order", code="NOT_ON_ORDER")
            already = repo.returned_bags(ctx.conn, order_id, item["product_id"])
            if already + item["bags"] > line["quantity_bags"]:
                raise BusinessRuleError(f"Only {line['quantity_bags'] - already} bags of {line['product_name']} "
                                        "can still be returned", code="OVER_RETURN")
            credit = item["bags"] * line["unit_price_kobo"]
            total_credit += credit
            return_id = repo.add_return(ctx.conn, {
                "order_id": order_id, "delivery_id": delivery_id, "product_id": item["product_id"],
                "bags": item["bags"], "condition": item["condition"], "credit_kobo": credit,
                "reason": data["reason"], "created_by": ctx.actor_id, "created_at": now,
            })
            inventory_repo.add_fg_movement(ctx.conn, {
                "product_id": item["product_id"], "warehouse_id": order["warehouse_id"], "movement_type": "return",
                "quantity_bags": item["bags"], "reference_type": "sales_return", "reference_id": return_id,
                "reason": data["reason"], "created_by": ctx.actor_id, "created_at": now,
            })
            if item["condition"] == "damaged":
                inventory_repo.add_fg_movement(ctx.conn, {
                    "product_id": item["product_id"], "warehouse_id": order["warehouse_id"],
                    "movement_type": "damage", "quantity_bags": -item["bags"], "reference_type": "sales_return",
                    "reference_id": return_id, "reason": f"Returned damaged: {data['reason']}",
                    "created_by": ctx.actor_id, "created_at": now,
                })
        invoice = order["invoice"]
        unpaid = invoice["total_kobo"] - invoice["amount_paid_kobo"]
        if total_credit > unpaid:
            raise BusinessRuleError(
                f"Credit of ₦{total_credit / 100:,.2f} exceeds the unpaid balance of ₦{unpaid / 100:,.2f}. "
                "Refund the difference outside the system first.", code="RETURN_EXCEEDS_UNPAID")
        new_total = invoice["total_kobo"] - total_credit
        status = "paid" if invoice["amount_paid_kobo"] >= new_total else (
            "partially_paid" if invoice["amount_paid_kobo"] > 0 else "unpaid")
        ctx.conn.execute("UPDATE invoices SET total_kobo = ?, status = ?, updated_at = ? WHERE id = ?",
                         (new_total, status, now, invoice["id"]))
        audit_service.record(ctx, "sales_order.returned", "sales_order", order_id,
                             before={"invoice_total_kobo": invoice["total_kobo"]},
                             after={"invoice_total_kobo": new_total, "credit_kobo": total_credit,
                                    "lines": data["lines"], "reason": data["reason"]})
    updated = sales_repo.get_order(ctx.conn, order_id)
    assert updated is not None
    updated["returns"] = repo.returns_for_order(ctx.conn, order_id)
    return updated
