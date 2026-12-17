from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.payroll import (EmployeeIn, EmployeeList, EmployeeOut, EmployeeUpdate, PeriodQuery, PreviewOut,
                                 RunDetail, RunIn, RunList, RunOut)
from app.services import payroll_service

bp = Blueprint("payroll", __name__, url_prefix="/api/v1/payroll")


@endpoint(bp, "/employees", permission="payroll:view", response=EmployeeList, summary="Staff on the payroll")
def employees(ctx: Ctx) -> dict[str, Any]:
    return {"items": payroll_service.list_employees(ctx, active_only=False)}


@endpoint(bp, "/employees", method="POST", permission="payroll:manage", body=EmployeeIn, response=EmployeeOut,
          status=201, rate_limit=(60, 600), summary="Add a person to the payroll")
def add_employee(ctx: Ctx, body: EmployeeIn) -> dict[str, Any]:
    return payroll_service.create_employee(ctx, body.model_dump())


@endpoint(bp, "/employees/<int:employee_id>", method="PATCH", permission="payroll:manage", body=EmployeeUpdate,
          response=EmployeeOut, rate_limit=(60, 600), summary="Change salary or bank details, or stop paying someone")
def update_employee(ctx: Ctx, employee_id: int, body: EmployeeUpdate) -> dict[str, Any]:
    return payroll_service.update_employee(ctx, employee_id, body.model_dump(exclude_unset=True))


@endpoint(bp, "/preview", permission="payroll:view", query=PeriodQuery, response=PreviewOut,
          summary="What paying all active staff for a month would cost")
def preview(ctx: Ctx, query: PeriodQuery) -> dict[str, Any]:
    return payroll_service.preview(ctx, query.period)


@endpoint(bp, "/runs", method="POST", permission="payroll:manage", body=RunIn, response=RunOut, status=201,
          rate_limit=(10, 600), summary="Pay all active staff for a month from the company wallet")
def run(ctx: Ctx, body: RunIn) -> dict[str, Any]:
    return payroll_service.run(ctx, body.period)


@endpoint(bp, "/runs", permission="payroll:view", response=RunList, summary="Past payroll runs")
def runs(ctx: Ctx) -> dict[str, Any]:
    return {"items": payroll_service.list_runs(ctx)}


@endpoint(bp, "/runs/<int:run_id>", permission="payroll:view", response=RunDetail,
          summary="One payroll run with every payslip and payout detail")
def run_detail(ctx: Ctx, run_id: int) -> dict[str, Any]:
    return payroll_service.get_run(ctx, run_id)
