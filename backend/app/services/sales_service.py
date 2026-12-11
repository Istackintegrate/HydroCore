"""Customers, sales orders, invoices and payments.

Prices, totals and balances are always computed on the server. Confirming an order removes stock,
raises the invoice and (optionally) records an upfront payment in one transaction.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.core.clock import local_today, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.repositories import inventory as inventory_repo
from app.repositories import production as production_repo
from app.repositories import sales as repo
from app.repositories.base import Row, next_number
from app.services import audit_service, security_service

CREDIT_DAYS = 14

# ---------------- customers ----------------


def _customer_or_404(ctx: Ctx, customer_id: int) -> Row:
    customer = repo.get_customer(ctx.conn, customer_id)
    if customer is None:
        raise NotFound("Customer not found")
    return customer


def create_customer(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        now = now_iso()
        customer_id = repo.create_customer(ctx.conn, {**data, "created_at": now, "updated_at": now})
        audit_service.record(ctx, "customer.created", "customer", customer_id, after=data)
    return get_customer(ctx, customer_id)


def update_customer(ctx: Ctx, customer_id: int, changes: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        before = _customer_or_404(ctx, customer_id)
        if changes:
            repo.update_customer(ctx.conn, customer_id, {**changes, "updated_at": now_iso()})
            audit_service.record(ctx, "customer.updated", "customer", customer_id,
                                 before={k: before[k] for k in changes}, after=changes)
    return get_customer(ctx, customer_id)


def get_customer(ctx: Ctx, customer_id: int) -> Row:
    customer = _customer_or_404(ctx, customer_id)
    customer["prices"] = repo.customer_prices(ctx.conn, customer_id)
    return customer


def list_customers(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_customers(ctx.conn, **filters)


def set_customer_price(ctx: Ctx, customer_id: int, product_id: int, price: int) -> Row:
    with transaction(ctx.conn):
        _customer_or_404(ctx, customer_id)
        if production_repo.get_product(ctx.conn, product_id) is None:
            raise NotFound("Product not found")
        before = repo.customer_price(ctx.conn, customer_id, product_id)
        repo.set_customer_price(ctx.conn, customer_id, product_id, price)
        audit_service.record(ctx, "customer.price_set", "customer", customer_id,
                             before={"product_id": product_id, "price_per_bag_kobo": before},
                             after={"product_id": product_id, "price_per_bag_kobo": price})
    return get_customer(ctx, customer_id)


def customer_statement(ctx: Ctx, customer_id: int) -> Row:
    customer = _customer_or_404(ctx, customer_id)
    invoices = repo.customer_invoices(ctx.conn, customer_id)
    payments = repo.customer_payments(ctx.conn, customer_id)
    entries = sorted(
        [{"date": i["created_at"], "kind": "invoice", "reference": i["invoice_number"], "debit_kobo": i["total_kobo"],
          "credit_kobo": 0} for i in invoices]
        + [{"date": p["created_at"], "kind": "payment", "reference": p["receipt_number"], "debit_kobo": 0,
            "credit_kobo": p["amount_kobo"]} for p in payments],
        key=lambda e: e["date"],
    )
    running = 0
    for entry in entries:
        running += entry["debit_kobo"] - entry["credit_kobo"]
        entry["balance_kobo"] = running
    return {"customer_id": customer_id, "customer_name": customer["name"],
            "credit_limit_kobo": customer["credit_limit_kobo"], "outstanding_kobo": customer["outstanding_kobo"],
            "entries": entries}


# ---------------- orders ----------------

def _order_or_404(ctx: Ctx, order_id: int) -> Row:
    order = repo.get_order(ctx.conn, order_id)
    if order is None:
        raise NotFound("Sales order not found")
    return order


def get_order(ctx: Ctx, order_id: int) -> Row:
    return _order_or_404(ctx, order_id)


def list_orders(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return repo.list_orders(ctx.conn, **filters)


def create_order(ctx: Ctx, data: dict[str, Any]) -> Row:
    with transaction(ctx.conn):
        customer_id = data.get("customer_id")
        channel = data["channel"]
        if customer_id is None and channel != "walk_in":
            raise BusinessRuleError("A customer is required except for walk-in sales", code="CUSTOMER_REQUIRED")
        if customer_id is not None:
            customer = _customer_or_404(ctx, customer_id)
            if not customer["is_active"]:
                raise BusinessRuleError("This customer is inactive", code="CUSTOMER_INACTIVE")
        warehouse_id = data.get("warehouse_id") or 1
        if inventory_repo.get_warehouse(ctx.conn, warehouse_id) is None:
            raise NotFound("Warehouse not found")
        product_ids = [line["product_id"] for line in data["lines"]]
        if len(product_ids) != len(set(product_ids)):
            raise BusinessRuleError("Each product may appear only once per order", code="DUPLICATE_LINE")

        priced: list[dict[str, Any]] = []
        for line in data["lines"]:
            product = production_repo.get_product(ctx.conn, line["product_id"])
            if product is None or not product["is_active"]:
                raise BusinessRuleError(f"Product {line['product_id']} is not available", code="UNKNOWN_PRODUCT")
            special = repo.customer_price(ctx.conn, customer_id, product["id"]) if customer_id else None
            unit_price = special if special is not None else product["price_per_bag_kobo"]
            priced.append({"product_id": product["id"], "quantity_bags": line["quantity_bags"],
                           "unit_price_kobo": unit_price, "line_total_kobo": unit_price * line["quantity_bags"]})
        subtotal = sum(p["line_total_kobo"] for p in priced)
        discount = data.get("discount_kobo", 0)
        if discount > subtotal:
            raise BusinessRuleError("Discount cannot exceed the order subtotal", code="DISCOUNT_TOO_LARGE")
        now = now_iso()
        order_id = repo.create_order(ctx.conn, {
            "order_number": next_number(ctx.conn, "sales_order", "SO"), "customer_id": customer_id,
            "channel": channel, "warehouse_id": warehouse_id, "status": "draft", "subtotal_kobo": subtotal,
            "discount_kobo": discount, "total_kobo": subtotal - discount, "notes": data.get("notes"),
            "created_by": ctx.actor_id, "created_at": now, "updated_at": now,
        })
        for line in priced:
            repo.add_order_line(ctx.conn, {"order_id": order_id, **line})
        audit_service.record(ctx, "sales_order.created", "sales_order", order_id,
                             after={"customer_id": customer_id, "total_kobo": subtotal - discount, "lines": priced})
    return _order_or_404(ctx, order_id)


def cancel_order(ctx: Ctx, order_id: int) -> Row:
    with transaction(ctx.conn):
        order = _order_or_404(ctx, order_id)
        if order["status"] != "draft":
            raise BusinessRuleError("Only draft orders can be cancelled", code="INVALID_TRANSITION")
        repo.update_order(ctx.conn, order_id, {"status": "cancelled", "updated_at": now_iso()})
        audit_service.record(ctx, "sales_order.cancelled", "sales_order", order_id)
    return _order_or_404(ctx, order_id)


def confirm_order(ctx: Ctx, order_id: int, payment: dict[str, Any] | None) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        order = _order_or_404(ctx, order_id)
        if order["status"] != "draft":
            raise BusinessRuleError(f"Cannot confirm a {order['status']} order", code="INVALID_TRANSITION")
        upfront = payment["amount_kobo"] if payment else 0
        if upfront > order["total_kobo"]:
            raise BusinessRuleError("Payment exceeds the order total", code="OVERPAYMENT")

        if order["customer_id"] is None:
            if upfront != order["total_kobo"]:
                raise BusinessRuleError("Walk-in sales must be paid in full at confirmation",
                                        code="WALK_IN_MUST_PAY_IN_FULL")
        else:
            customer = _customer_or_404(ctx, order["customer_id"])
            exposure = customer["outstanding_kobo"] + order["total_kobo"] - upfront
            if exposure > customer["credit_limit_kobo"]:
                raise BusinessRuleError(
                    f"Credit limit exceeded: outstanding after this sale would be ₦{exposure / 100:,.2f}, "
                    f"limit ₦{customer['credit_limit_kobo'] / 100:,.2f}", code="CREDIT_LIMIT_EXCEEDED")

        now = now_iso()
        for line in order["lines"]:
            available = inventory_repo.fg_balance(ctx.conn, line["product_id"], order["warehouse_id"])
            if available < line["quantity_bags"]:
                raise BusinessRuleError(f"Only {available} bags of {line['product_name']} available",
                                        code="INSUFFICIENT_STOCK")
            inventory_repo.add_fg_movement(ctx.conn, {
                "product_id": line["product_id"], "warehouse_id": order["warehouse_id"], "movement_type": "sale",
                "quantity_bags": -line["quantity_bags"], "reference_type": "sales_order", "reference_id": order_id,
                "created_by": principal.user_id, "created_at": now,
            })
        today = local_today(ctx.settings.business_utc_offset_hours)
        due = today if order["customer_id"] is None else today + timedelta(days=CREDIT_DAYS)
        invoice_id = repo.create_invoice(ctx.conn, {
            "invoice_number": next_number(ctx.conn, "invoice", "INV"), "order_id": order_id,
            "customer_id": order["customer_id"], "total_kobo": order["total_kobo"], "amount_paid_kobo": 0,
            "status": "paid" if order["total_kobo"] == 0 else "unpaid", "due_date": due.isoformat(),
            "created_at": now, "updated_at": now,
        })
        repo.update_order(ctx.conn, order_id, {"status": "confirmed", "confirmed_by": principal.user_id,
                                               "confirmed_at": now, "updated_at": now})
        audit_service.record(ctx, "sales_order.confirmed", "sales_order", order_id,
                             after={"invoice_id": invoice_id, "total_kobo": order["total_kobo"]})
        if payment and upfront > 0:
            record_payment(ctx, invoice_id=invoice_id, amount_kobo=upfront, method=payment["method"],
                           reference=payment.get("reference"), idempotency_key=payment["idempotency_key"])
    return _order_or_404(ctx, order_id)


# ---------------- invoices and payments ----------------

def list_invoices(ctx: Ctx, *, overdue: bool, **filters: Any) -> tuple[list[Row], int]:
    overdue_on = local_today(ctx.settings.business_utc_offset_hours).isoformat() if overdue else None
    return repo.list_invoices(ctx.conn, overdue_on=overdue_on, **filters)


def get_invoice(ctx: Ctx, invoice_id: int) -> Row:
    invoice = repo.get_invoice(ctx.conn, invoice_id)
    if invoice is None:
        raise NotFound("Invoice not found")
    return invoice


def record_payment(ctx: Ctx, *, invoice_id: int, amount_kobo: int, method: str, reference: str | None,
                   idempotency_key: str) -> tuple[Row, bool]:
    """Returns (payment, created). Replaying an idempotency key returns the original payment."""
    with transaction(ctx.conn):
        existing = repo.payment_by_key(ctx.conn, idempotency_key)
        if existing:
            if existing["invoice_id"] != invoice_id or existing["amount_kobo"] != amount_kobo:
                raise Conflict("This idempotency key was already used for a different payment",
                               code="IDEMPOTENCY_KEY_REUSED")
            return existing, False
        invoice = get_invoice(ctx, invoice_id)
        outstanding = invoice["total_kobo"] - invoice["amount_paid_kobo"]
        if amount_kobo > outstanding:
            raise BusinessRuleError(f"Payment exceeds the outstanding balance of ₦{outstanding / 100:,.2f}",
                                    code="OVERPAYMENT")
        now = now_iso()
        receipt = next_number(ctx.conn, "receipt", "RCT")
        payment_id = repo.add_payment(ctx.conn, {
            "receipt_number": receipt, "invoice_id": invoice_id, "customer_id": invoice["customer_id"],
            "amount_kobo": amount_kobo, "method": method, "reference": reference,
            "idempotency_key": idempotency_key, "received_by": ctx.actor_id, "created_at": now,
        })
        repo.apply_payment_to_invoice(ctx.conn, invoice_id, amount_kobo, now)
        audit_service.record(ctx, "payment.recorded", "invoice", invoice_id,
                             after={"payment_id": payment_id, "receipt_number": receipt, "amount_kobo": amount_kobo,
                                    "method": method})
        security_service.record_event(ctx, "finance.payment_recorded", user_id=ctx.actor_id, resource="payments",
                                      details={"amount_kobo": amount_kobo, "receipt_number": receipt,
                                               "invoice_id": invoice_id})
        payment = repo.get_payment(ctx.conn, payment_id)
        assert payment is not None
        return payment, True
