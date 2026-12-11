"""Raw materials, suppliers, procurement and finished-goods ledgers."""

from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar, update

# ---------------- materials ----------------

_MATERIAL_SELECT = """m.id, m.sku, m.name, m.category, m.unit, m.unit_cost_kobo, m.reorder_level, m.is_active,
    m.created_at, m.updated_at,
    COALESCE((SELECT SUM(quantity) FROM material_movements mm WHERE mm.material_id = m.id), 0) AS balance"""


def get_material(conn: sqlite3.Connection, material_id: int) -> Row | None:
    return one(conn, f"SELECT {_MATERIAL_SELECT} FROM materials m WHERE m.id = ?", (material_id,))


def material_by_sku(conn: sqlite3.Connection, sku: str) -> Row | None:
    return one(conn, "SELECT id FROM materials WHERE sku = ?", (sku,))


def create_material(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "materials", values)


def update_material(conn: sqlite3.Connection, material_id: int, values: dict[str, object]) -> None:
    update(conn, "materials", material_id, values,
           {"name", "category", "unit", "reorder_level", "is_active", "unit_cost_kobo", "updated_at"})


def list_materials(conn: sqlite3.Connection, *, page: int, page_size: int, category: str | None,
                   low_stock: bool, search: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if category:
        where.append("category = ?")
        params.append(category)
    if search:
        where.append("(name LIKE ? ESCAPE '\\' OR sku LIKE ? ESCAPE '\\')")
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params += [pattern, pattern]
    inner = f"SELECT {_MATERIAL_SELECT} FROM materials m"
    outer_where = " AND ".join(where) + (" AND balance <= reorder_level AND is_active = 1" if low_stock else "")
    return paginate(conn, select="*", from_where=f"FROM ({inner}) WHERE {outer_where}", params=params,
                    order_by="name", page=page, page_size=page_size)


def material_balance(conn: sqlite3.Connection, material_id: int) -> int:
    return int(scalar(conn, "SELECT COALESCE(SUM(quantity), 0) FROM material_movements WHERE material_id = ?",
                      (material_id,)) or 0)


def add_material_movement(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "material_movements", values)


def list_material_movements(conn: sqlite3.Connection, material_id: int, *, page: int,
                            page_size: int) -> tuple[list[Row], int]:
    return paginate(conn, select="id, movement_type, quantity, unit_cost_kobo, reference_type, reference_id, "
                                 "reason, expiry_date, created_by, created_at",
                    from_where="FROM material_movements WHERE material_id = ?", params=[material_id],
                    order_by="id DESC", page=page, page_size=page_size)


def expiring_receipts(conn: sqlite3.Connection, before: str) -> list[Row]:
    return all_rows(conn, """
        SELECT mm.material_id, m.name, mm.expiry_date, mm.quantity
        FROM material_movements mm JOIN materials m ON m.id = mm.material_id
        WHERE mm.movement_type = 'receipt' AND mm.expiry_date IS NOT NULL AND mm.expiry_date <= ?
        ORDER BY mm.expiry_date""", (before,))


def low_stock_materials(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, f"SELECT * FROM (SELECT {_MATERIAL_SELECT} FROM materials m WHERE m.is_active = 1) "
                          "WHERE balance <= reorder_level ORDER BY name")


def raw_material_valuation(conn: sqlite3.Connection) -> int:
    return int(scalar(conn, f"SELECT COALESCE(SUM(MAX(balance, 0) * unit_cost_kobo), 0) "
                            f"FROM (SELECT {_MATERIAL_SELECT} FROM materials m)") or 0)


# ---------------- suppliers ----------------

_SUPPLIER_SELECT = """s.id, s.name, s.contact_name, s.phone, s.email, s.address, s.is_active, s.created_at,
    s.updated_at,
    COALESCE((SELECT SUM(total_kobo) FROM goods_receipts g WHERE g.supplier_id = s.id), 0)
      - COALESCE((SELECT SUM(amount_kobo) FROM supplier_payments p WHERE p.supplier_id = s.id), 0)
      AS balance_kobo"""


def get_supplier(conn: sqlite3.Connection, supplier_id: int) -> Row | None:
    return one(conn, f"SELECT {_SUPPLIER_SELECT} FROM suppliers s WHERE s.id = ?", (supplier_id,))


def supplier_by_name(conn: sqlite3.Connection, name: str) -> Row | None:
    return one(conn, "SELECT id FROM suppliers WHERE name = ?", (name,))


def create_supplier(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "suppliers", values)


def update_supplier(conn: sqlite3.Connection, supplier_id: int, values: dict[str, object]) -> None:
    update(conn, "suppliers", supplier_id, values,
           {"name", "contact_name", "phone", "email", "address", "is_active", "updated_at"})


def list_suppliers(conn: sqlite3.Connection, *, page: int, page_size: int) -> tuple[list[Row], int]:
    return paginate(conn, select=_SUPPLIER_SELECT, from_where="FROM suppliers s", params=[],
                    order_by="s.name", page=page, page_size=page_size)


def supplier_payment_by_key(conn: sqlite3.Connection, key: str) -> Row | None:
    return one(conn, "SELECT * FROM supplier_payments WHERE idempotency_key = ?", (key,))


def add_supplier_payment(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "supplier_payments", values)


def supplier_history(conn: sqlite3.Connection, supplier_id: int) -> tuple[list[Row], list[Row]]:
    receipts = all_rows(conn, "SELECT id, grn_number, po_id, total_kobo, created_at FROM goods_receipts "
                              "WHERE supplier_id = ? ORDER BY id DESC LIMIT 100", (supplier_id,))
    payments = all_rows(conn, "SELECT id, amount_kobo, method, reference, created_at FROM supplier_payments "
                              "WHERE supplier_id = ? ORDER BY id DESC LIMIT 100", (supplier_id,))
    return receipts, payments


def total_payables(conn: sqlite3.Connection) -> int:
    return int(scalar(conn, "SELECT COALESCE((SELECT SUM(total_kobo) FROM goods_receipts), 0) "
                            "- COALESCE((SELECT SUM(amount_kobo) FROM supplier_payments), 0)") or 0)


# ---------------- purchase orders ----------------

def create_po(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "purchase_orders", values)


def add_po_line(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "purchase_order_lines", values)


def get_po(conn: sqlite3.Connection, po_id: int) -> Row | None:
    po = one(conn, "SELECT p.*, s.name AS supplier_name FROM purchase_orders p "
                   "JOIN suppliers s ON s.id = p.supplier_id WHERE p.id = ?", (po_id,))
    if po is not None:
        po["lines"] = all_rows(conn, """
            SELECT l.id, l.material_id, m.name AS material_name, m.unit, l.quantity, l.unit_cost_kobo,
                   l.received_quantity
            FROM purchase_order_lines l JOIN materials m ON m.id = l.material_id
            WHERE l.po_id = ? ORDER BY l.id""", (po_id,))
    return po


def update_po(conn: sqlite3.Connection, po_id: int, values: dict[str, object]) -> None:
    update(conn, "purchase_orders", po_id, values, {"status", "approved_by", "updated_at"})


def receive_po_line(conn: sqlite3.Connection, line_id: int, quantity: int) -> None:
    conn.execute("UPDATE purchase_order_lines SET received_quantity = received_quantity + ? WHERE id = ?",
                 (quantity, line_id))


def list_pos(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
             supplier_id: int | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if status:
        where.append("p.status = ?")
        params.append(status)
    if supplier_id:
        where.append("p.supplier_id = ?")
        params.append(supplier_id)
    return paginate(conn, select="p.id, p.po_number, p.supplier_id, s.name AS supplier_name, p.status, "
                                 "p.total_kobo, p.created_at",
                    from_where=f"FROM purchase_orders p JOIN suppliers s ON s.id = p.supplier_id "
                               f"WHERE {' AND '.join(where)}",
                    params=params, order_by="p.id DESC", page=page, page_size=page_size)


def add_goods_receipt(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "goods_receipts", values)


def goods_receipts_for_po(conn: sqlite3.Connection, po_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, grn_number, total_kobo, received_by, created_at FROM goods_receipts "
                          "WHERE po_id = ? ORDER BY id", (po_id,))


# ---------------- finished goods ----------------

def fg_balance(conn: sqlite3.Connection, product_id: int, warehouse_id: int) -> int:
    return int(scalar(conn, "SELECT COALESCE(SUM(quantity_bags), 0) FROM finished_goods_movements "
                            "WHERE product_id = ? AND warehouse_id = ?", (product_id, warehouse_id)) or 0)


def add_fg_movement(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "finished_goods_movements", values)


def fg_stock(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, """
        SELECT p.id AS product_id, p.name AS product_name, w.id AS warehouse_id, w.name AS warehouse_name,
               p.price_per_bag_kobo, COALESCE(SUM(f.quantity_bags), 0) AS bags
        FROM products p CROSS JOIN warehouses w
        LEFT JOIN finished_goods_movements f ON f.product_id = p.id AND f.warehouse_id = w.id
        WHERE p.is_active = 1
        GROUP BY p.id, w.id ORDER BY p.name, w.name""")


def list_fg_movements(conn: sqlite3.Connection, *, page: int, page_size: int, product_id: int | None,
                      movement_type: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if product_id:
        where.append("product_id = ?")
        params.append(product_id)
    if movement_type:
        where.append("movement_type = ?")
        params.append(movement_type)
    return paginate(conn, select="id, product_id, warehouse_id, batch_id, movement_type, quantity_bags, "
                                 "reference_type, reference_id, reason, created_by, created_at",
                    from_where=f"FROM finished_goods_movements WHERE {' AND '.join(where)}", params=params,
                    order_by="id DESC", page=page, page_size=page_size)


def get_warehouse(conn: sqlite3.Connection, warehouse_id: int) -> Row | None:
    return one(conn, "SELECT id, name, location, created_at FROM warehouses WHERE id = ?", (warehouse_id,))


def list_warehouses(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, "SELECT id, name, location, created_at FROM warehouses ORDER BY id")


def create_warehouse(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "warehouses", values)


def consumption_by_material(conn: sqlite3.Connection, since: str, until: str) -> list[Row]:
    return all_rows(conn, """
        SELECT m.id AS material_id, m.name, m.unit, -SUM(mm.quantity) AS quantity,
               -SUM(mm.quantity * mm.unit_cost_kobo) AS value_kobo
        FROM material_movements mm JOIN materials m ON m.id = mm.material_id
        WHERE mm.movement_type IN ('consumption','issue') AND mm.created_at >= ? AND mm.created_at < ?
        GROUP BY m.id ORDER BY value_kobo DESC""", (since, until))
