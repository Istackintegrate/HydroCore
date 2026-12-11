"""Equipment, maintenance, vehicles, drivers, deliveries and sales returns."""

from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar, update


def get_equipment(conn: sqlite3.Connection, equipment_id: int) -> Row | None:
    return one(conn, "SELECT * FROM equipment WHERE id = ?", (equipment_id,))


def equipment_by_name(conn: sqlite3.Connection, name: str) -> Row | None:
    return one(conn, "SELECT id FROM equipment WHERE name = ?", (name,))


def create_equipment(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "equipment", values)


def update_equipment(conn: sqlite3.Connection, equipment_id: int, values: dict[str, object]) -> None:
    update(conn, "equipment", equipment_id, values, {
        "name", "kind", "serial_number", "location", "status", "maintenance_interval_days", "last_serviced_on",
        "updated_at"})


def list_equipment(conn: sqlite3.Connection, *, page: int, page_size: int, kind: str | None,
                   status: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("kind = ?", kind), ("status = ?", status)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="*", from_where=f"FROM equipment WHERE {' AND '.join(where)}", params=params,
                    order_by="name", page=page, page_size=page_size)


def maintenance_due(conn: sqlite3.Connection, on_date: str) -> list[Row]:
    """Equipment whose service interval has passed, or that has never been serviced."""
    return all_rows(conn, """
        SELECT id, name, kind, status, maintenance_interval_days, last_serviced_on,
               CASE WHEN last_serviced_on IS NULL THEN NULL
                    ELSE date(last_serviced_on, '+' || maintenance_interval_days || ' days') END AS due_on
        FROM equipment
        WHERE status <> 'retired' AND maintenance_interval_days IS NOT NULL
          AND (last_serviced_on IS NULL
               OR date(last_serviced_on, '+' || maintenance_interval_days || ' days') <= ?)
        ORDER BY due_on""", (on_date,))


def add_maintenance(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "maintenance_records", values)


def get_maintenance(conn: sqlite3.Connection, record_id: int) -> Row | None:
    return one(conn, "SELECT * FROM maintenance_records WHERE id = ?", (record_id,))


def update_maintenance(conn: sqlite3.Connection, record_id: int, values: dict[str, object]) -> None:
    update(conn, "maintenance_records", record_id, values, {"completed_at", "downtime_minutes", "cost_kobo",
                                                           "expense_id"})


def maintenance_history(conn: sqlite3.Connection, equipment_id: int) -> list[Row]:
    return all_rows(conn, "SELECT * FROM maintenance_records WHERE equipment_id = ? ORDER BY started_at DESC LIMIT 100",
                    (equipment_id,))


def downtime_report(conn: sqlite3.Connection, since: str, until: str) -> list[Row]:
    return all_rows(conn, """
        SELECT e.id AS equipment_id, e.name, COUNT(m.id) AS events,
               COALESCE(SUM(CASE WHEN m.kind = 'breakdown' THEN 1 ELSE 0 END), 0) AS breakdowns,
               COALESCE(SUM(m.downtime_minutes), 0) AS downtime_minutes, COALESCE(SUM(m.cost_kobo), 0) AS cost_kobo
        FROM equipment e JOIN maintenance_records m ON m.equipment_id = e.id
        WHERE m.started_at >= ? AND m.started_at < ?
        GROUP BY e.id ORDER BY downtime_minutes DESC""", (since, until))


# ---------------- vehicles and drivers ----------------

def create_vehicle(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "vehicles", values)


def vehicle_by_plate(conn: sqlite3.Connection, plate: str) -> Row | None:
    return one(conn, "SELECT id FROM vehicles WHERE plate_number = ?", (plate,))


def get_vehicle(conn: sqlite3.Connection, vehicle_id: int) -> Row | None:
    return one(conn, "SELECT * FROM vehicles WHERE id = ?", (vehicle_id,))


def list_vehicles(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, "SELECT * FROM vehicles ORDER BY plate_number")


def create_driver(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "drivers", values)


def get_driver(conn: sqlite3.Connection, driver_id: int) -> Row | None:
    return one(conn, "SELECT * FROM drivers WHERE id = ?", (driver_id,))


def list_drivers(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, "SELECT * FROM drivers ORDER BY full_name")


# ---------------- deliveries and returns ----------------

def create_delivery(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "deliveries", values)


def get_delivery(conn: sqlite3.Connection, delivery_id: int) -> Row | None:
    return one(conn, """
        SELECT d.*, o.order_number, o.customer_id, c.name AS customer_name, v.plate_number, dr.full_name AS driver_name
        FROM deliveries d JOIN sales_orders o ON o.id = d.order_id
        LEFT JOIN customers c ON c.id = o.customer_id
        LEFT JOIN vehicles v ON v.id = d.vehicle_id LEFT JOIN drivers dr ON dr.id = d.driver_id
        WHERE d.id = ?""", (delivery_id,))


def delivery_for_order(conn: sqlite3.Connection, order_id: int) -> Row | None:
    return one(conn, "SELECT id FROM deliveries WHERE order_id = ?", (order_id,))


def update_delivery(conn: sqlite3.Connection, delivery_id: int, values: dict[str, object]) -> None:
    update(conn, "deliveries", delivery_id, values, {
        "status", "vehicle_id", "driver_id", "dispatched_at", "delivered_at", "received_by_name", "notes",
        "updated_at"})


def list_deliveries(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
                    driver_id: int | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("d.status = ?", status), ("d.driver_id = ?", driver_id)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="d.id, d.delivery_number, d.order_id, o.order_number, c.name AS customer_name, "
                                 "d.status, d.destination, d.scheduled_for, d.driver_id, d.vehicle_id, d.delivered_at",
                    from_where=f"FROM deliveries d JOIN sales_orders o ON o.id = d.order_id "
                               f"LEFT JOIN customers c ON c.id = o.customer_id WHERE {' AND '.join(where)}",
                    params=params, order_by="d.id DESC", page=page, page_size=page_size)


def delivery_performance(conn: sqlite3.Connection, since: str, until: str) -> Row:
    row = one(conn, """
        SELECT COUNT(*) AS total,
               COUNT(CASE WHEN status = 'delivered' THEN 1 END) AS delivered,
               COUNT(CASE WHEN status = 'failed' THEN 1 END) AS failed,
               COUNT(CASE WHEN status IN ('scheduled','dispatched') THEN 1 END) AS pending
        FROM deliveries WHERE created_at >= ? AND created_at < ?""", (since, until))
    assert row is not None
    return row


def add_return(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "sales_returns", values)


def returned_bags(conn: sqlite3.Connection, order_id: int, product_id: int) -> int:
    return int(scalar(conn, "SELECT COALESCE(SUM(bags), 0) FROM sales_returns WHERE order_id = ? AND product_id = ?",
                      (order_id, product_id)) or 0)


def returns_for_order(conn: sqlite3.Connection, order_id: int) -> list[Row]:
    return all_rows(conn, "SELECT * FROM sales_returns WHERE order_id = ? ORDER BY id", (order_id,))


def pending_deliveries(conn: sqlite3.Connection) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM deliveries WHERE status IN ('scheduled','dispatched')") or 0)
