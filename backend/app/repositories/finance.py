"""Expenses and read-only aggregates for finance and the dashboard. Period bounds are UTC timestamps."""

from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar


def expense_categories(conn: sqlite3.Connection) -> list[Row]:
    return all_rows(conn, "SELECT id, name FROM expense_categories ORDER BY name")


def get_category(conn: sqlite3.Connection, category_id: int) -> Row | None:
    return one(conn, "SELECT id, name FROM expense_categories WHERE id = ?", (category_id,))


def add_expense(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "expenses", values)


def get_expense(conn: sqlite3.Connection, expense_id: int) -> Row | None:
    return one(conn, "SELECT e.*, c.name AS category_name FROM expenses e "
                     "JOIN expense_categories c ON c.id = e.category_id WHERE e.id = ?", (expense_id,))


def list_expenses(conn: sqlite3.Connection, *, page: int, page_size: int, category_id: int | None,
                  date_from: str | None, date_to: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("e.category_id = ?", category_id), ("e.expense_date >= ?", date_from),
                          ("e.expense_date <= ?", date_to)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="e.*, c.name AS category_name",
                    from_where=f"FROM expenses e JOIN expense_categories c ON c.id = e.category_id "
                               f"WHERE {' AND '.join(where)}",
                    params=params, order_by="e.expense_date DESC, e.id DESC", page=page, page_size=page_size)


def _sum(conn: sqlite3.Connection, sql: str, params: tuple[object, ...]) -> int:
    return int(scalar(conn, sql, params) or 0)


def sales_revenue(conn: sqlite3.Connection, since: str, until: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(total_kobo), 0) FROM sales_orders WHERE status = 'confirmed' "
                      "AND confirmed_at >= ? AND confirmed_at < ?", (since, until))


def returns_credit(conn: sqlite3.Connection, since: str, until: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(credit_kobo), 0) FROM sales_returns WHERE created_at >= ? AND created_at < ?",
                (since, until))


def cash_received(conn: sqlite3.Connection, since: str, until: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(amount_kobo), 0) FROM payments WHERE created_at >= ? AND created_at < ?",
                (since, until))


def expenses_total(conn: sqlite3.Connection, date_from: str, date_to: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(amount_kobo), 0) FROM expenses WHERE expense_date >= ? "
                      "AND expense_date <= ?", (date_from, date_to))


def expenses_by_category(conn: sqlite3.Connection, date_from: str, date_to: str) -> list[Row]:
    return all_rows(conn, "SELECT c.name AS category, SUM(e.amount_kobo) AS amount_kobo FROM expenses e "
                          "JOIN expense_categories c ON c.id = e.category_id "
                          "WHERE e.expense_date >= ? AND e.expense_date <= ? GROUP BY c.name "
                          "ORDER BY amount_kobo DESC", (date_from, date_to))


def material_cost_of_production(conn: sqlite3.Connection, since: str, until: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(material_cost_kobo), 0) FROM production_batches "
                      "WHERE completed_at >= ? AND completed_at < ?", (since, until))


def supplier_payments_total(conn: sqlite3.Connection, since: str, until: str) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(amount_kobo), 0) FROM supplier_payments "
                      "WHERE created_at >= ? AND created_at < ?", (since, until))


def production_totals(conn: sqlite3.Connection, date_from: str, date_to: str) -> Row:
    row = one(conn, """
        SELECT COALESCE(SUM(CASE WHEN status IN ('completed','approved') THEN bags_produced END), 0) AS bags,
               COALESCE(SUM(CASE WHEN status = 'approved' THEN bags_produced END), 0) AS approved_bags,
               COALESCE(SUM(CASE WHEN status IN ('completed','approved','rejected') THEN sachets_produced END), 0)
                   AS sachets,
               COALESCE(SUM(CASE WHEN status IN ('completed','approved','rejected') THEN rejected_sachets END), 0)
                   AS rejected_sachets,
               COALESCE(SUM(CASE WHEN status IN ('completed','approved','rejected')
                                 THEN planned_bags * sachets_per_bag END), 0) AS planned_sachets,
               COUNT(CASE WHEN status = 'rejected' THEN 1 END) AS rejected_batches,
               COUNT(CASE WHEN status = 'completed' THEN 1 END) AS awaiting_qc
        FROM production_batches WHERE production_date >= ? AND production_date <= ?""", (date_from, date_to))
    assert row is not None
    return row


def daily_production(conn: sqlite3.Connection, date_from: str, date_to: str) -> list[Row]:
    return all_rows(conn, "SELECT production_date AS day, COALESCE(SUM(bags_produced), 0) AS bags "
                          "FROM production_batches WHERE status IN ('completed','approved') "
                          "AND production_date >= ? AND production_date <= ? GROUP BY production_date",
                    (date_from, date_to))


def daily_sales(conn: sqlite3.Connection, since: str, until: str, offset: str) -> list[Row]:
    return all_rows(conn, "SELECT date(confirmed_at, ?) AS day, SUM(total_kobo) AS revenue_kobo "
                          "FROM sales_orders WHERE status = 'confirmed' AND confirmed_at >= ? AND confirmed_at < ? "
                          "GROUP BY day", (offset, since, until))


def top_products(conn: sqlite3.Connection, since: str, until: str, limit: int = 5) -> list[Row]:
    return all_rows(conn, """
        SELECT p.id AS product_id, p.name, SUM(l.quantity_bags) AS bags, SUM(l.line_total_kobo) AS revenue_kobo
        FROM sales_order_lines l JOIN sales_orders o ON o.id = l.order_id JOIN products p ON p.id = l.product_id
        WHERE o.status = 'confirmed' AND o.confirmed_at >= ? AND o.confirmed_at < ?
        GROUP BY p.id ORDER BY bags DESC LIMIT ?""", (since, until, limit))


def top_customers(conn: sqlite3.Connection, since: str, until: str, limit: int = 5) -> list[Row]:
    return all_rows(conn, """
        SELECT c.id AS customer_id, c.name, COUNT(o.id) AS orders, SUM(o.total_kobo) AS revenue_kobo
        FROM sales_orders o JOIN customers c ON c.id = o.customer_id
        WHERE o.status = 'confirmed' AND o.confirmed_at >= ? AND o.confirmed_at < ?
        GROUP BY c.id ORDER BY revenue_kobo DESC LIMIT ?""", (since, until, limit))


def damaged_bags(conn: sqlite3.Connection, since: str, until: str) -> int:
    return -_sum(conn, "SELECT COALESCE(SUM(quantity_bags), 0) FROM finished_goods_movements "
                       "WHERE movement_type = 'damage' AND created_at >= ? AND created_at < ?", (since, until))


def count_draft_orders(conn: sqlite3.Connection) -> int:
    return _sum(conn, "SELECT COUNT(*) FROM sales_orders WHERE status = 'draft'", ())


def overdue_invoices(conn: sqlite3.Connection, today: str) -> Row:
    row = one(conn, "SELECT COUNT(*) AS count, COALESCE(SUM(total_kobo - amount_paid_kobo), 0) AS amount_kobo "
                    "FROM invoices WHERE status <> 'paid' AND due_date < ?", (today,))
    assert row is not None
    return row


def debtors(conn: sqlite3.Connection, limit: int = 10) -> list[Row]:
    return all_rows(conn, """
        SELECT c.id AS customer_id, c.name, SUM(i.total_kobo - i.amount_paid_kobo) AS outstanding_kobo,
               MIN(CASE WHEN i.status <> 'paid' THEN i.due_date END) AS oldest_due_date
        FROM invoices i JOIN customers c ON c.id = i.customer_id
        GROUP BY c.id HAVING outstanding_kobo > 0 ORDER BY outstanding_kobo DESC LIMIT ?""", (limit,))


def walk_in_outstanding(conn: sqlite3.Connection) -> int:
    return _sum(conn, "SELECT COALESCE(SUM(total_kobo - amount_paid_kobo), 0) FROM invoices "
                      "WHERE customer_id IS NULL", ())
