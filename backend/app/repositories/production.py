from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, update


def get_product(conn: sqlite3.Connection, product_id: int) -> Row | None:
    return one(conn, "SELECT * FROM products WHERE id = ?", (product_id,))


def product_by_sku(conn: sqlite3.Connection, sku: str) -> Row | None:
    return one(conn, "SELECT id FROM products WHERE sku = ?", (sku,))


def create_product(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "products", values)


def update_product(conn: sqlite3.Connection, product_id: int, values: dict[str, object]) -> None:
    update(conn, "products", product_id, values,
           {"name", "sachets_per_bag", "price_per_bag_kobo", "is_active", "updated_at"})


def list_products(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, "SELECT * FROM products ORDER BY name")


_BATCH_SELECT = """b.*, p.name AS product_name, p.sku AS product_sku"""


def get_batch(conn: sqlite3.Connection, batch_id: int) -> Row | None:
    batch = one(conn, f"SELECT {_BATCH_SELECT} FROM production_batches b JOIN products p ON p.id = b.product_id "
                      "WHERE b.id = ?", (batch_id,))
    if batch is not None:
        batch["materials_consumed"] = all_rows(conn, """
            SELECT mm.material_id, m.name AS material_name, m.unit, -mm.quantity AS quantity,
                   mm.unit_cost_kobo
            FROM material_movements mm JOIN materials m ON m.id = mm.material_id
            WHERE mm.reference_type = 'production_batch' AND mm.reference_id = ? AND mm.movement_type = 'consumption'
            ORDER BY mm.id""", (batch_id,))
        batch["quality_tests"] = list_quality_tests(conn, batch_id)
    return batch


def create_batch(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "production_batches", values)


def update_batch(conn: sqlite3.Connection, batch_id: int, values: dict[str, object]) -> None:
    update(conn, "production_batches", batch_id, values, {
        "status", "sachets_produced", "rejected_sachets", "bags_produced", "loose_sachets", "material_cost_kobo",
        "started_at", "completed_at", "decided_by", "decided_at", "rejection_reason", "updated_at", "machine",
    })


def list_batches(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
                 date_from: str | None, date_to: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("b.status = ?", status), ("b.production_date >= ?", date_from),
                          ("b.production_date <= ?", date_to)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="b.id, b.batch_number, b.product_id, p.name AS product_name, b.production_date, "
                                 "b.shift, b.machine, b.status, b.planned_bags, b.bags_produced, "
                                 "b.rejected_sachets, b.created_at",
                    from_where=f"FROM production_batches b JOIN products p ON p.id = b.product_id "
                               f"WHERE {' AND '.join(where)}",
                    params=params, order_by="b.id DESC", page=page, page_size=page_size)


def add_quality_test(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "quality_tests", values)


def list_quality_tests(conn: sqlite3.Connection, batch_id: int) -> list[Row]:
    return all_rows(conn, "SELECT * FROM quality_tests WHERE batch_id = ? ORDER BY id", (batch_id,))


def latest_quality_test(conn: sqlite3.Connection, batch_id: int) -> Row | None:
    return one(conn, "SELECT * FROM quality_tests WHERE batch_id = ? ORDER BY id DESC LIMIT 1", (batch_id,))
