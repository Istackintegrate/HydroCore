"""Schemas for customers, sales, payments, expenses, finance and the dashboard."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import (Email, IdempotencyKey, Kobo, Name, OutModel, Page, PageQuery, Phone, PositiveKobo,
                                Quantity, ShortText, StrictModel)
from app.schemas.operations import PaymentMethod

CustomerType = Literal["retail", "wholesale", "distributor"]
Channel = Literal["walk_in", "retail", "wholesale", "distributor"]


class CustomerIn(StrictModel):
    name: Name
    business_name: Name | None = None
    phone: Phone | None = None
    email: Email | None = None
    address: ShortText | None = None
    customer_type: CustomerType
    credit_limit_kobo: Kobo = 0


class CustomerUpdateIn(StrictModel):
    name: Name | None = None
    business_name: Name | None = None
    phone: Phone | None = None
    email: Email | None = None
    address: ShortText | None = None
    customer_type: CustomerType | None = None
    credit_limit_kobo: Kobo | None = None
    is_active: bool | None = None


class CustomerQuery(PageQuery):
    search: str | None = Field(None, max_length=80)
    with_balance: bool = False


class PriceIn(StrictModel):
    price_per_bag_kobo: Kobo


class CustomerPriceOut(OutModel):
    product_id: int
    product_name: str
    price_per_bag_kobo: int


class CustomerOut(OutModel):
    id: int
    name: str
    business_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    customer_type: str
    credit_limit_kobo: int
    outstanding_kobo: int
    is_active: bool
    created_at: str


class CustomerDetailOut(CustomerOut):
    prices: list[CustomerPriceOut]


class CustomerPage(Page[CustomerOut]):
    pass


class StatementEntry(OutModel):
    date: str
    kind: str
    reference: str
    debit_kobo: int
    credit_kobo: int
    balance_kobo: int


class StatementOut(OutModel):
    customer_id: int
    customer_name: str
    credit_limit_kobo: int
    outstanding_kobo: int
    entries: list[StatementEntry]


class OrderLineIn(StrictModel):
    product_id: int = Field(ge=1)
    quantity_bags: Quantity


class OrderIn(StrictModel):
    customer_id: int | None = Field(None, ge=1)
    channel: Channel
    warehouse_id: int | None = Field(None, ge=1)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=30)
    discount_kobo: Kobo = 0
    notes: ShortText | None = None


class PaymentDetailsIn(StrictModel):
    amount_kobo: PositiveKobo
    method: PaymentMethod
    reference: str | None = Field(None, max_length=80)
    idempotency_key: IdempotencyKey


class ConfirmIn(StrictModel):
    payment: PaymentDetailsIn | None = None


class OrderQuery(PageQuery):
    status: Literal["draft", "confirmed", "cancelled"] | None = None
    customer_id: int | None = Field(None, ge=1)
    channel: Channel | None = None


class OrderLineOut(OutModel):
    id: int
    product_id: int
    product_name: str
    quantity_bags: int
    unit_price_kobo: int
    line_total_kobo: int


class InvoiceOut(OutModel):
    id: int
    invoice_number: str
    order_id: int
    customer_id: int | None
    total_kobo: int
    amount_paid_kobo: int
    status: str
    due_date: str
    created_at: str


class OrderSummaryOut(OutModel):
    id: int
    order_number: str
    customer_id: int | None
    customer_name: str | None
    channel: str
    status: str
    total_kobo: int
    created_at: str
    confirmed_at: str | None


class OrderPage(Page[OrderSummaryOut]):
    pass


class OrderOut(OrderSummaryOut):
    warehouse_id: int
    subtotal_kobo: int
    discount_kobo: int
    notes: str | None
    created_by: int | None
    confirmed_by: int | None
    lines: list[OrderLineOut]
    invoice: InvoiceOut | None


class InvoiceQuery(PageQuery):
    status: Literal["unpaid", "partially_paid", "paid"] | None = None
    customer_id: int | None = Field(None, ge=1)
    overdue: bool = False


class InvoiceListOut(InvoiceOut):
    customer_name: str | None


class InvoicePage(Page[InvoiceListOut]):
    pass


class PaymentIn(PaymentDetailsIn):
    invoice_id: int = Field(ge=1)


class PaymentOut(OutModel):
    id: int
    receipt_number: str
    invoice_id: int
    customer_id: int | None
    amount_kobo: int
    method: str
    reference: str | None
    received_by: int | None
    created_at: str


class ExpenseIn(StrictModel):
    category_id: int = Field(ge=1)
    amount_kobo: PositiveKobo
    description: str = Field(min_length=3, max_length=300)
    paid_to: Name | None = None
    expense_date: date


class ExpenseQuery(PageQuery):
    category_id: int | None = Field(None, ge=1)
    date_from: date | None = None
    date_to: date | None = None


class ExpenseOut(OutModel):
    id: int
    category_id: int
    category_name: str
    amount_kobo: int
    description: str
    paid_to: str | None
    expense_date: str
    created_by: int | None
    created_at: str


class ExpensePage(Page[ExpenseOut]):
    pass


class CategoryOut(OutModel):
    id: int
    name: str


class CategoryList(OutModel):
    items: list[CategoryOut]


class PeriodQuery(StrictModel):
    date_from: date | None = None
    date_to: date | None = None


class FinanceSummaryOut(OutModel):
    date_from: str
    date_to: str
    gross_sales_kobo: int
    returns_credit_kobo: int
    sales_revenue_kobo: int
    cash_received_kobo: int
    supplier_payments_kobo: int
    expenses_kobo: int
    expenses_by_category: list[dict[str, Any]]
    material_cost_of_production_kobo: int
    operating_profit_kobo: int
    receivables_now_kobo: int
    payables_now_kobo: int
    basis: str


class ReceivablesOut(OutModel):
    total_kobo: int
    overdue_count: int
    overdue_kobo: int
    walk_in_outstanding_kobo: int
    debtors: list[dict[str, Any]]


class DashboardOut(OutModel):
    date_from: str
    date_to: str
    generated_at: str
    production: dict[str, Any]
    sales: dict[str, Any]
    inventory: dict[str, Any]
    finance: dict[str, Any] | None
    open_security_alerts: int | None
    trend: list[dict[str, Any]]
