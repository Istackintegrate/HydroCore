from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from app.api import (auth, companies, health, inventory, operations, platform, production, sales, security,
                         users, wallet, payroll, settings, subscription)

    for bp in (
        health.bp, auth.bp, companies.bp, platform.bp, subscription.bp, wallet.bp, payroll.bp, settings.bp, users.bp, security.bp, security.notifications_bp, security.audit_bp,
        inventory.materials_bp, inventory.suppliers_bp, inventory.procurement_bp, inventory.stock_bp,
        production.products_bp, production.batches_bp,
        sales.customers_bp, sales.orders_bp, sales.invoices_bp, sales.payments_bp, sales.expenses_bp,
        sales.finance_bp, sales.dashboard_bp,
        operations.equipment_bp, operations.distribution_bp, operations.returns_bp, operations.assistant_bp,
        operations.analysis_bp,
    ):
        app.register_blueprint(bp)
