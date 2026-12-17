"""Staff pay: employees with a salary and bank account, and a payroll run that pays them all from the wallet.

A run is one transaction: the wallet is debited once for the total, one payslip per person is kept, and a
month can only be paid once. Real bank transfers need a payment provider; until one is connected the run
produces the payout list (the payslips hold each person's bank details) for the company to pay out.
"""

from __future__ import annotations

from typing import Any

from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.services import audit_service, wallet_service

EMPLOYEE_COLUMNS = ("id, full_name, job_title, bank_name, account_number, account_name, monthly_salary_kobo, "
                    "is_active, created_at")


def list_employees(ctx: Ctx, *, active_only: bool) -> list[dict[str, Any]]:
    where = "WHERE is_active = 1" if active_only else ""
    rows = ctx.conn.execute(f"SELECT {EMPLOYEE_COLUMNS} FROM employees {where} ORDER BY full_name").fetchall()
    return [dict(r) for r in rows]


def create_employee(ctx: Ctx, data: dict[str, Any]) -> dict[str, Any]:
    now = now_iso()
    with transaction(ctx.conn):
        row = ctx.conn.execute(
            "INSERT INTO employees (full_name, job_title, bank_name, account_number, account_name, "
            f"monthly_salary_kobo, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING {EMPLOYEE_COLUMNS}",
            (data["full_name"], data.get("job_title"), data["bank_name"], data["account_number"],
             data["account_name"], data["monthly_salary_kobo"], now, now)).fetchone()
        audit_service.record(ctx, "payroll.employee_added", "employee", row["id"],
                             after={"name": data["full_name"], "salary_kobo": data["monthly_salary_kobo"]})
    return dict(row)


def update_employee(ctx: Ctx, employee_id: int, data: dict[str, Any]) -> dict[str, Any]:
    if not data:
        raise BusinessRuleError("Nothing to change", code="NO_CHANGE")
    with transaction(ctx.conn):
        before = ctx.conn.execute(f"SELECT {EMPLOYEE_COLUMNS} FROM employees WHERE id = ? FOR UPDATE",
                                  (employee_id,)).fetchone()
        if not before:
            raise NotFound("Employee not found")
        cols = list(data)
        row = ctx.conn.execute(
            f"UPDATE employees SET {', '.join(c + ' = ?' for c in cols)}, updated_at = ? WHERE id = ? "
            f"RETURNING {EMPLOYEE_COLUMNS}", [*data.values(), now_iso(), employee_id]).fetchone()
        audit_service.record(ctx, "payroll.employee_updated", "employee", employee_id,
                             before={"salary_kobo": before["monthly_salary_kobo"], "active": before["is_active"]},
                             after={"salary_kobo": row["monthly_salary_kobo"], "active": row["is_active"]})
    return dict(row)


def preview(ctx: Ctx, period: str) -> dict[str, Any]:
    staff = list_employees(ctx, active_only=True)
    total = sum(int(e["monthly_salary_kobo"]) for e in staff)
    paid = ctx.conn.execute("SELECT 1 FROM payroll_runs WHERE period = ?", (period,)).fetchone() is not None
    balance = int(wallet_service.ensure_wallet(ctx, ctx.company_id)["balance_kobo"])
    return {"period": period, "employee_count": len(staff), "total_kobo": total, "already_paid": paid,
            "balance_kobo": balance}


def run(ctx: Ctx, period: str) -> dict[str, Any]:
    cid = ctx.company_id
    actor = ctx.require_principal().email
    with transaction(ctx.conn):
        if ctx.conn.execute("SELECT 1 FROM payroll_runs WHERE period = ?", (period,)).fetchone():
            raise Conflict(f"Staff for {period} have already been paid", code="ALREADY_PAID")
        staff = [dict(r) for r in ctx.conn.execute(
            f"SELECT {EMPLOYEE_COLUMNS} FROM employees WHERE is_active = 1 ORDER BY full_name FOR UPDATE").fetchall()]
        if not staff:
            raise BusinessRuleError("Add at least one active employee first", code="NO_EMPLOYEES")
        total = sum(int(e["monthly_salary_kobo"]) for e in staff)
        if total > wallet_service.MAX_OPERATION_KOBO:
            raise BusinessRuleError("The payroll total is above the limit for one run", code="AMOUNT_TOO_LARGE")
        wallet_service._live_company(ctx, cid)
        wallet_service._post(ctx, cid, kind="payroll", signed=-total, description=f"Staff pay for {period}")
        row = ctx.conn.execute(
            "INSERT INTO payroll_runs (period, employee_count, total_kobo, paid_by, created_at) "
            "VALUES (?, ?, ?, ?, ?) RETURNING id, period, employee_count, total_kobo, paid_by, created_at",
            (period, len(staff), total, actor, now_iso())).fetchone()
        ctx.conn.executemany(
            "INSERT INTO payslips (run_id, employee_id, full_name, bank_name, account_number, account_name, "
            "amount_kobo) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(row["id"], e["id"], e["full_name"], e["bank_name"], e["account_number"], e["account_name"],
              e["monthly_salary_kobo"]) for e in staff])
        audit_service.record(ctx, "payroll.run", "payroll_run", row["id"],
                             after={"period": period, "employees": len(staff), "total_kobo": total})
    return dict(row)


def list_runs(ctx: Ctx) -> list[dict[str, Any]]:
    rows = ctx.conn.execute("SELECT id, period, employee_count, total_kobo, paid_by, created_at FROM payroll_runs "
                            "ORDER BY period DESC LIMIT 60").fetchall()
    return [dict(r) for r in rows]


def get_run(ctx: Ctx, run_id: int) -> dict[str, Any]:
    row = ctx.conn.execute("SELECT id, period, employee_count, total_kobo, paid_by, created_at FROM payroll_runs "
                           "WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise NotFound("Payroll run not found")
    slips = ctx.conn.execute("SELECT id, full_name, bank_name, account_number, account_name, amount_kobo "
                             "FROM payslips WHERE run_id = ? ORDER BY full_name", (run_id,)).fetchall()
    return {**dict(row), "payslips": [dict(s) for s in slips]}
