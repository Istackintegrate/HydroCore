"""Expenses, financial summary and the executive dashboard. Every figure is computed from stored records."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.core.clock import local_range_bounds_utc, local_today, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, NotFound
from app.repositories import finance as repo
from app.repositories import inventory as inventory_repo
from app.repositories import operations as operations_repo
from app.repositories import sales as sales_repo
from app.repositories import security as security_repo
from app.repositories.base import Row
from app.services import audit_service, inventory_service


def list_categories(ctx: Ctx) -> list[Row]:
    return repo.expense_categories(ctx.conn)


def record_expense(ctx: Ctx, data: dict[str, Any]) -> Row:
    today = local_today(ctx.settings.business_utc_offset_hours)
    if data["expense_date"] > today:
        raise BusinessRuleError("Expense date cannot be in the future", code="FUTURE_DATE")
    with transaction(ctx.conn):
        if repo.get_category(ctx.conn, data["category_id"]) is None:
            raise BusinessRuleError("Unknown expense category", code="UNKNOWN_CATEGORY")
        expense_id = repo.add_expense(ctx.conn, {
            **data, "expense_date": data["expense_date"].isoformat(), "created_by": ctx.actor_id,
            "created_at": now_iso(),
        })
        audit_service.record(ctx, "expense.recorded", "expense", expense_id,
                             after={**data, "expense_date": data["expense_date"].isoformat()})
    expense = repo.get_expense(ctx.conn, expense_id)
    assert expense is not None
    return expense


def get_expense(ctx: Ctx, expense_id: int) -> Row:
    expense = repo.get_expense(ctx.conn, expense_id)
    if expense is None:
        raise NotFound("Expense not found")
    return expense


def list_expenses(ctx: Ctx, *, date_from: date | None, date_to: date | None, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_expenses(ctx.conn, date_from=date_from.isoformat() if date_from else None,
                              date_to=date_to.isoformat() if date_to else None, **filters)


def _period(ctx: Ctx, date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = local_today(ctx.settings.business_utc_offset_hours)
    first = date_from or today.replace(day=1)
    last = date_to or today
    if first > last:
        raise BusinessRuleError("date_from must be on or before date_to", code="INVALID_RANGE")
    if (last - first).days > 366:
        raise BusinessRuleError("The period cannot exceed one year", code="RANGE_TOO_LONG")
    return first, last


def summary(ctx: Ctx, date_from: date | None, date_to: date | None) -> Row:
    first, last = _period(ctx, date_from, date_to)
    since, until = local_range_bounds_utc(first, last, ctx.settings.business_utc_offset_hours)
    gross_sales = repo.sales_revenue(ctx.conn, since, until)
    returns = repo.returns_credit(ctx.conn, since, until)
    revenue = gross_sales - returns
    material_cost = repo.material_cost_of_production(ctx.conn, since, until)
    expenses = repo.expenses_total(ctx.conn, first.isoformat(), last.isoformat())
    return {
        "date_from": first.isoformat(), "date_to": last.isoformat(),
        "gross_sales_kobo": gross_sales,
        "returns_credit_kobo": returns,
        "sales_revenue_kobo": revenue,
        "cash_received_kobo": repo.cash_received(ctx.conn, since, until),
        "supplier_payments_kobo": repo.supplier_payments_total(ctx.conn, since, until),
        "expenses_kobo": expenses,
        "expenses_by_category": repo.expenses_by_category(ctx.conn, first.isoformat(), last.isoformat()),
        "material_cost_of_production_kobo": material_cost,
        "operating_profit_kobo": revenue - material_cost - expenses,
        "receivables_now_kobo": sales_repo.total_receivables(ctx.conn),
        "payables_now_kobo": inventory_repo.total_payables(ctx.conn),
        "basis": ("Revenue is confirmed sales in the period less credits for returns (accrual). Cash received is payments recorded in the "
                  "period. Operating profit = revenue − raw materials consumed by production completed in the "
                  "period − recorded expenses. Receivables and payables are balances as of now."),
    }


def receivables(ctx: Ctx) -> Row:
    today = local_today(ctx.settings.business_utc_offset_hours).isoformat()
    overdue = repo.overdue_invoices(ctx.conn, today)
    return {"total_kobo": sales_repo.total_receivables(ctx.conn), "overdue_count": overdue["count"],
            "overdue_kobo": overdue["amount_kobo"], "walk_in_outstanding_kobo": repo.walk_in_outstanding(ctx.conn),
            "debtors": repo.debtors(ctx.conn)}


def dashboard(ctx: Ctx, date_from: date | None, date_to: date | None) -> Row:
    offset_hours = ctx.settings.business_utc_offset_hours
    today = local_today(offset_hours)
    first, last = _period(ctx, date_from, date_to)
    since, until = local_range_bounds_utc(first, last, offset_hours)
    day_since, day_until = local_range_bounds_utc(today, today, offset_hours)

    production_today = repo.production_totals(ctx.conn, today.isoformat(), today.isoformat())
    production_period = repo.production_totals(ctx.conn, first.isoformat(), last.isoformat())
    planned = production_period["planned_sachets"]
    produced = production_period["sachets"]
    good = produced - production_period["rejected_sachets"]

    fg = inventory_service.finished_goods_stock(ctx)
    low_stock = inventory_repo.low_stock_materials(ctx.conn)
    trend_start = last - timedelta(days=13)
    t_since, t_until = local_range_bounds_utc(trend_start, last, offset_hours)
    production_by_day = {r["day"]: r["bags"] for r in
                         repo.daily_production(ctx.conn, trend_start.isoformat(), last.isoformat())}
    sales_by_day = {r["day"]: r["revenue_kobo"] for r in
                    repo.daily_sales(ctx.conn, t_since, t_until, f"{offset_hours:+d} hours")}
    trend = []
    for i in range(14):
        day = (trend_start + timedelta(days=i)).isoformat()
        trend.append({"day": day, "bags_produced": production_by_day.get(day, 0),
                      "sales_revenue_kobo": sales_by_day.get(day, 0)})

    principal = ctx.require_principal()
    open_alerts = (sum(security_repo.open_alert_counts_by_level(ctx.conn).values())
                   if principal.can("security:read") else None)
    can_see_finance = principal.can("finance:read")
    expenses = repo.expenses_total(ctx.conn, first.isoformat(), last.isoformat())

    return {
        "date_from": first.isoformat(), "date_to": last.isoformat(), "generated_at": now_iso(),
        "production": {
            "today_bags": production_today["bags"],
            "period_bags": production_period["bags"],
            "period_approved_bags": production_period["approved_bags"],
            "batches_awaiting_qc": production_period["awaiting_qc"],
            "rejected_batches": production_period["rejected_batches"],
            "rejected_sachets": production_period["rejected_sachets"],
            # Good sachets as a share of planned sachets for batches that finished; null when nothing ran.
            "efficiency_pct": round(good * 100 / planned, 1) if planned else None,
            "reject_rate_pct": round(production_period["rejected_sachets"] * 100 / produced, 1) if produced else None,
        },
        "sales": {
            "today_revenue_kobo": repo.sales_revenue(ctx.conn, day_since, day_until),
            "period_revenue_kobo": repo.sales_revenue(ctx.conn, since, until) - repo.returns_credit(ctx.conn, since, until),
            "period_cash_received_kobo": repo.cash_received(ctx.conn, since, until),
            "draft_orders": repo.count_draft_orders(ctx.conn),
            "pending_deliveries": operations_repo.pending_deliveries(ctx.conn),
            "top_products": repo.top_products(ctx.conn, since, until),
            "top_customers": repo.top_customers(ctx.conn, since, until),
        },
        "inventory": {
            "raw_material_value_kobo": inventory_repo.raw_material_valuation(ctx.conn),
            "finished_goods_bags": sum(max(r["bags"], 0) for r in fg),
            "finished_goods_value_kobo": sum(r["value_kobo"] for r in fg),
            "damaged_bags_period": repo.damaged_bags(ctx.conn, since, until),
            "low_stock": [{"id": m["id"], "name": m["name"], "balance": m["balance"], "unit": m["unit"],
                           "reorder_level": m["reorder_level"]} for m in low_stock],
        },
        "finance": {
            "receivables_kobo": sales_repo.total_receivables(ctx.conn),
            "payables_kobo": inventory_repo.total_payables(ctx.conn),
            "period_expenses_kobo": expenses,
        } if can_see_finance else None,
        "open_security_alerts": open_alerts,
        "trend": trend,
    }
