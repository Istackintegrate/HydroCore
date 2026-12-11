"""Scheduled jobs: reminders that need no user action to start. Run with `python -m app.cli run-jobs` from cron
(every hour is enough). Each job is independent; a failing job is recorded and reported, and the others still run.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from app.core.clock import local_today
from app.core.context import Ctx
from app.repositories import sales as sales_repo
from app.services import inventory_service, notification_service, operations_service, security_service

log = logging.getLogger("app.jobs")
DAY = 24 * 60


def overdue_invoices(ctx: Ctx) -> int:
    today = local_today(ctx.settings.business_utc_offset_hours).isoformat()
    invoices, _ = sales_repo.list_invoices(ctx.conn, page=1, page_size=100, status=None, customer_id=None,
                                           overdue_on=today)
    sent = 0
    for inv in invoices:
        outstanding = inv["total_kobo"] - inv["amount_paid_kobo"]
        sent += notification_service.notify_permission_holders(
            ctx, "finance:read", kind="invoice_overdue", severity="medium",
            title=f"Invoice {inv['invoice_number']} is overdue",
            body=f"{inv['customer_name'] or 'Walk-in'} owes ₦{outstanding / 100:,.2f}, due {inv['due_date']}.",
            link=f"/invoices/{inv['id']}", dedupe_minutes=DAY)
    return sent


def maintenance_reminders(ctx: Ctx) -> int:
    sent = 0
    for item in operations_service.maintenance_due(ctx):
        sent += notification_service.notify_permission_holders(
            ctx, "equipment:write", kind="maintenance_due", severity="medium",
            title=f"Service due: {item['name']}",
            body=f"{item['name']} was due for service on {item['due_on'] or 'commissioning (never serviced)'}.",
            link=f"/equipment/{item['id']}", dedupe_minutes=DAY)
    return sent


def expiring_materials(ctx: Ctx) -> int:
    sent = 0
    for lot in inventory_service.expiring_materials(ctx, 30):
        sent += notification_service.notify_permission_holders(
            ctx, "materials:write", kind="material_expiring", severity="medium",
            title=f"{lot['name']} expires {lot['expiry_date']}",
            body=f"A received lot of {lot['quantity']} expires on {lot['expiry_date']}. Use it first or write it off.",
            link=f"/materials/{lot['material_id']}", dedupe_minutes=7 * DAY)
    return sent


JOBS: dict[str, Callable[[Ctx], int]] = {
    "overdue_invoices": overdue_invoices,
    "maintenance_reminders": maintenance_reminders,
    "expiring_materials": expiring_materials,
}


def run_all(ctx: Ctx) -> dict[str, int | str]:
    results: dict[str, int | str] = {}
    for name, job in JOBS.items():
        try:
            results[name] = job(ctx)
        except Exception as exc:  # noqa: BLE001 - one failing job must not stop the rest
            log.exception("job_failed", extra={"fields": {"job": name}})
            if ctx.conn.in_transaction:
                ctx.conn.execute("ROLLBACK")
            security_service.record_event(ctx, "system.job_failed", resource="system",
                                          details={"job": name, "error": type(exc).__name__})
            notification_service.notify_permission_holders(
                ctx, "security:read", kind="job_failed", severity="high", title=f"Scheduled job failed: {name}",
                body=f"{type(exc).__name__}. Check the server logs.", link="/security", dedupe_minutes=60)
            results[name] = "failed"
    return results
