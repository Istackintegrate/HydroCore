from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.commerce import (CategoryList, ConfirmIn, CustomerDetailOut, CustomerIn, CustomerPage,
                                  CustomerQuery, CustomerUpdateIn, DashboardOut, ExpenseIn, ExpenseOut, ExpensePage,
                                  ExpenseQuery, FinanceSummaryOut, InvoiceOut, InvoicePage, InvoiceQuery, OrderIn,
                                  OrderOut, OrderPage, OrderQuery, PaymentIn, PaymentOut, PeriodQuery, PriceIn,
                                  ReceivablesOut, StatementOut)
from app.services import finance_service, sales_service

customers_bp = Blueprint("customers", __name__, url_prefix="/api/v1/customers")
orders_bp = Blueprint("sales", __name__, url_prefix="/api/v1/sales-orders")
invoices_bp = Blueprint("invoices", __name__, url_prefix="/api/v1/invoices")
payments_bp = Blueprint("payments", __name__, url_prefix="/api/v1/payments")
expenses_bp = Blueprint("expenses", __name__, url_prefix="/api/v1/expenses")
finance_bp = Blueprint("finance", __name__, url_prefix="/api/v1/finance")
dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/v1/dashboard")


# ---------------- customers ----------------

@endpoint(customers_bp, "", method="POST", permission="customers:write", body=CustomerIn, response=CustomerDetailOut,
          status=201, summary="Create a customer")
def create_customer(ctx: Ctx, body: CustomerIn) -> dict[str, Any]:
    return sales_service.create_customer(ctx, body.model_dump())


@endpoint(customers_bp, "", permission="customers:read", query=CustomerQuery, response=CustomerPage,
          summary="Customers with outstanding balances")
def list_customers(ctx: Ctx, query: CustomerQuery) -> dict[str, Any]:
    items, total = sales_service.list_customers(ctx, page=query.page, page_size=query.page_size,
                                                search=query.search, with_balance=query.with_balance)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(customers_bp, "/<int:customer_id>", permission="customers:read", response=CustomerDetailOut,
          summary="Customer with special prices")
def get_customer(ctx: Ctx, customer_id: int) -> dict[str, Any]:
    return sales_service.get_customer(ctx, customer_id)


@endpoint(customers_bp, "/<int:customer_id>", method="PATCH", permission="customers:write", body=CustomerUpdateIn,
          response=CustomerDetailOut, summary="Update a customer, including credit limit")
def update_customer(ctx: Ctx, customer_id: int, body: CustomerUpdateIn) -> dict[str, Any]:
    return sales_service.update_customer(ctx, customer_id, body.model_dump(exclude_unset=True))


@endpoint(customers_bp, "/<int:customer_id>/prices/<int:product_id>", method="PUT", permission="customers:write",
          body=PriceIn, response=CustomerDetailOut, summary="Set a customer-specific price per bag")
def set_price(ctx: Ctx, customer_id: int, product_id: int, body: PriceIn) -> dict[str, Any]:
    return sales_service.set_customer_price(ctx, customer_id, product_id, body.price_per_bag_kobo)


@endpoint(customers_bp, "/<int:customer_id>/statement", permission="customers:read", response=StatementOut,
          summary="Customer statement: invoices, payments and running balance")
def statement(ctx: Ctx, customer_id: int) -> dict[str, Any]:
    return sales_service.customer_statement(ctx, customer_id)


# ---------------- orders ----------------

@endpoint(orders_bp, "", method="POST", permission="sales:write", body=OrderIn, response=OrderOut, status=201,
          summary="Create a draft order; prices come from the product or the customer's special price")
def create_order(ctx: Ctx, body: OrderIn) -> dict[str, Any]:
    return sales_service.create_order(ctx, body.model_dump())


@endpoint(orders_bp, "", permission="sales:read", query=OrderQuery, response=OrderPage, summary="Sales orders")
def list_orders(ctx: Ctx, query: OrderQuery) -> dict[str, Any]:
    items, total = sales_service.list_orders(ctx, page=query.page, page_size=query.page_size, status=query.status,
                                             customer_id=query.customer_id, channel=query.channel)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(orders_bp, "/<int:order_id>", permission="sales:read", response=OrderOut,
          summary="Order with lines and invoice")
def get_order(ctx: Ctx, order_id: int) -> dict[str, Any]:
    return sales_service.get_order(ctx, order_id)


@endpoint(orders_bp, "/<int:order_id>/confirm", method="POST", permission="sales:write", body=ConfirmIn,
          response=OrderOut, summary="Confirm: checks stock and credit, removes stock, raises the invoice, "
                                     "and records an optional upfront payment")
def confirm_order(ctx: Ctx, order_id: int, body: ConfirmIn) -> dict[str, Any]:
    return sales_service.confirm_order(ctx, order_id, body.payment.model_dump() if body.payment else None)


@endpoint(orders_bp, "/<int:order_id>/cancel", method="POST", permission="sales:write", response=OrderOut,
          summary="Cancel a draft order")
def cancel_order(ctx: Ctx, order_id: int) -> dict[str, Any]:
    return sales_service.cancel_order(ctx, order_id)


# ---------------- invoices and payments ----------------

@endpoint(invoices_bp, "", permission="sales:read", query=InvoiceQuery, response=InvoicePage,
          summary="Invoices; overdue=true lists unpaid invoices past their due date")
def list_invoices(ctx: Ctx, query: InvoiceQuery) -> dict[str, Any]:
    items, total = sales_service.list_invoices(ctx, page=query.page, page_size=query.page_size, status=query.status,
                                               customer_id=query.customer_id, overdue=query.overdue)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(invoices_bp, "/<int:invoice_id>", permission="sales:read", response=InvoiceOut, summary="One invoice")
def get_invoice(ctx: Ctx, invoice_id: int) -> dict[str, Any]:
    return sales_service.get_invoice(ctx, invoice_id)


@endpoint(payments_bp, "", method="POST", permission="payments:write", body=PaymentIn, response=PaymentOut,
          status=201, summary="Record a customer payment against an invoice (idempotent on idempotency_key)")
def record_payment(ctx: Ctx, body: PaymentIn) -> dict[str, Any]:
    payment, _created = sales_service.record_payment(ctx, **body.model_dump())
    return payment


# ---------------- expenses, finance and dashboard ----------------

@endpoint(expenses_bp, "/categories", permission="expenses:read", response=CategoryList,
          summary="Expense categories")
def categories(ctx: Ctx) -> dict[str, Any]:
    return {"items": finance_service.list_categories(ctx)}


@endpoint(expenses_bp, "", method="POST", permission="expenses:write", body=ExpenseIn, response=ExpenseOut,
          status=201, summary="Record an operating expense")
def record_expense(ctx: Ctx, body: ExpenseIn) -> dict[str, Any]:
    return finance_service.record_expense(ctx, body.model_dump())


@endpoint(expenses_bp, "", permission="expenses:read", query=ExpenseQuery, response=ExpensePage,
          summary="Expenses")
def list_expenses(ctx: Ctx, query: ExpenseQuery) -> dict[str, Any]:
    items, total = finance_service.list_expenses(ctx, page=query.page, page_size=query.page_size,
                                                 category_id=query.category_id, date_from=query.date_from,
                                                 date_to=query.date_to)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(expenses_bp, "/<int:expense_id>", permission="expenses:read", response=ExpenseOut, summary="One expense")
def get_expense(ctx: Ctx, expense_id: int) -> dict[str, Any]:
    return finance_service.get_expense(ctx, expense_id)


@endpoint(finance_bp, "/summary", permission="finance:read", query=PeriodQuery, response=FinanceSummaryOut,
          summary="Revenue, cash received, expenses, material cost, operating profit, receivables and payables")
def finance_summary(ctx: Ctx, query: PeriodQuery) -> dict[str, Any]:
    return finance_service.summary(ctx, query.date_from, query.date_to)


@endpoint(finance_bp, "/receivables", permission="finance:read", response=ReceivablesOut,
          summary="Customer debt, overdue invoices and largest debtors")
def receivables(ctx: Ctx) -> dict[str, Any]:
    return finance_service.receivables(ctx)


@endpoint(dashboard_bp, "", permission="dashboard:read", query=PeriodQuery, response=DashboardOut,
          summary="Executive dashboard; finance and security figures appear only for permitted roles")
def dashboard(ctx: Ctx, query: PeriodQuery) -> dict[str, Any]:
    return finance_service.dashboard(ctx, query.date_from, query.date_to)
