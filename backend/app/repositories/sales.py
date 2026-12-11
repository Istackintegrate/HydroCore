from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar, update

_CUSTOMER_SELECT = """c.id, c.name, c.business_name, c.phone, c.email, c.address, c.customer_type,
    c.credit_limit_kobo, c.is_active, c.created_at, c.updated_at,
    COALESCE((SELECT SUM(total_kobo - amount_paid_kobo) FROM invoices i WHERE i.customer_id = c.id), 0)
      AS outstanding_kobo"""


def get_customer(conn: sqlite3.Connection, customer_id: int) -> Row | None:
    return one(conn, f"SELECT {_CUSTOMER_SELECT} FROM customers c WHERE c.id = ?", (customer_id,))


def create_customer(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "customers", values)


def update_customer(conn: sqlite3.Connection, customer_id: int, values: dict[str, object]) -> None:
    update(conn, "customers", customer_id, values, {
        "name", "business_name", "phone", "email", "address", "customer_type", "credit_limit_kobo",
        "is_active", "updated_at"})


def list_customers(conn: sqlite3.Connection, *, page: int, page_size: int, search: str | None,
                   with_balance: bool) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if search:
        where.append("(name LIKE ? ESCAPE '\\' OR business_name LIKE ? ESCAPE '\\' OR phone LIKE ? ESCAPE '\\')")
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params += [pattern, pattern, pattern]
    if with_balance:
        where.append("outstanding_kobo > 0")
    return paginate(conn, select="*", from_where=f"FROM (SELECT {_CUSTOMER_SELECT} FROM customers c) "
                                                 f"WHERE {' AND '.join(where)}",
                    params=params, order_by="name", page=page, page_size=page_size)


def set_customer_price(conn: sqlite3.Connection, customer_id: int, product_id: int, price: int) -> None:
    conn.execute("INSERT INTO customer_prices (customer_id, product_id, price_per_bag_kobo) VALUES (?, ?, ?) "
                 "ON CONFLICT(customer_id, product_id) DO UPDATE SET price_per_bag_kobo = excluded.price_per_bag_kobo",
                 (customer_id, product_id, price))


def customer_prices(conn: sqlite3.Connection, customer_id: int) -> list[Row]:
    return all_rows(conn, "SELECT cp.product_id, p.name AS product_name, cp.price_per_bag_kobo "
                          "FROM customer_prices cp JOIN products p ON p.id = cp.product_id "
                          "WHERE cp.customer_id = ? ORDER BY p.name", (customer_id,))


def customer_price(conn: sqlite3.Connection, customer_id: int, product_id: int) -> int | None:
    value = scalar(conn, "SELECT price_per_bag_kobo FROM customer_prices WHERE customer_id = ? AND product_id = ?",
                   (customer_id, product_id))
    return None if value is None else int(value)


def customer_invoices(conn: sqlite3.Connection, customer_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, invoice_number, order_id, total_kobo, amount_paid_kobo, status, due_date, "
                          "created_at FROM invoices WHERE customer_id = ? ORDER BY id", (customer_id,))


def customer_payments(conn: sqlite3.Connection, customer_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, receipt_number, invoice_id, amount_kobo, method, reference, created_at "
                          "FROM payments WHERE customer_id = ? ORDER BY id", (customer_id,))


# ---------------- orders ----------------

def create_order(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "sales_orders", values)


def add_order_line(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "sales_order_lines", values)


def update_order(conn: sqlite3.Connection, order_id: int, values: dict[str, object]) -> None:
    update(conn, "sales_orders", order_id, values, {"status", "confirmed_by", "confirmed_at", "updated_at"})


def get_order(conn: sqlite3.Connection, order_id: int) -> Row | None:
    order = one(conn, "SELECT o.*, c.name AS customer_name FROM sales_orders o "
                      "LEFT JOIN customers c ON c.id = o.customer_id WHERE o.id = ?", (order_id,))
    if order is not None:
        order["lines"] = all_rows(conn, """
            SELECT l.id, l.product_id, p.name AS product_name, l.quantity_bags, l.unit_price_kobo, l.line_total_kobo
            FROM sales_order_lines l JOIN products p ON p.id = l.product_id WHERE l.order_id = ? ORDER BY l.id""",
                                  (order_id,))
        order["invoice"] = one(conn, "SELECT * FROM invoices WHERE order_id = ?", (order_id,))
    return order


def list_orders(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
                customer_id: int | None, channel: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("o.status = ?", status), ("o.customer_id = ?", customer_id), ("o.channel = ?", channel)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="o.id, o.order_number, o.customer_id, c.name AS customer_name, o.channel, o.status, "
                                 "o.total_kobo, o.created_at, o.confirmed_at",
                    from_where=f"FROM sales_orders o LEFT JOIN customers c ON c.id = o.customer_id "
                               f"WHERE {' AND '.join(where)}",
                    params=params, order_by="o.id DESC", page=page, page_size=page_size)


# ---------------- invoices and payments ----------------

def create_invoice(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "invoices", values)


def get_invoice(conn: sqlite3.Connection, invoice_id: int) -> Row | None:
    return one(conn, "SELECT * FROM invoices WHERE id = ?", (invoice_id,))


def apply_payment_to_invoice(conn: sqlite3.Connection, invoice_id: int, amount: int, now: str) -> None:
    conn.execute("""
        UPDATE invoices SET amount_paid_kobo = amount_paid_kobo + ?,
               status = CASE WHEN amount_paid_kobo + ? >= total_kobo THEN 'paid' ELSE 'partially_paid' END,
               updated_at = ?
        WHERE id = ?""", (amount, amount, now, invoice_id))


def list_invoices(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
                  customer_id: int | None, overdue_on: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if status:
        where.append("i.status = ?")
        params.append(status)
    if customer_id:
        where.append("i.customer_id = ?")
        params.append(customer_id)
    if overdue_on:
        where.append("i.status <> 'paid' AND i.due_date < ?")
        params.append(overdue_on)
    return paginate(conn, select="i.*, c.name AS customer_name",
                    from_where=f"FROM invoices i LEFT JOIN customers c ON c.id = i.customer_id "
                               f"WHERE {' AND '.join(where)}",
                    params=params, order_by="i.id DESC", page=page, page_size=page_size)


def payment_by_key(conn: sqlite3.Connection, key: str) -> Row | None:
    return one(conn, "SELECT * FROM payments WHERE idempotency_key = ?", (key,))


def add_payment(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "payments", values)


def get_payment(conn: sqlite3.Connection, payment_id: int) -> Row | None:
    return one(conn, "SELECT * FROM payments WHERE id = ?", (payment_id,))


def total_receivables(conn: sqlite3.Connection) -> int:
    return int(scalar(conn, "SELECT COALESCE(SUM(total_kobo - amount_paid_kobo), 0) FROM invoices") or 0)
