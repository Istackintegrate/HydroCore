from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.schemas.common import Name, OutModel, PositiveKobo, StrictModel

Period = Annotated[str, Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]
AccountNumber = Annotated[str, Field(pattern=r"^[0-9]{10}$")]
Bank = Annotated[str, Field(min_length=2, max_length=80)]


class EmployeeIn(StrictModel):
    full_name: Name
    job_title: Annotated[str | None, Field(max_length=80)] = None
    bank_name: Bank
    account_number: AccountNumber
    account_name: Name
    monthly_salary_kobo: PositiveKobo


class EmployeeUpdate(StrictModel):
    full_name: Name | None = None
    job_title: Annotated[str | None, Field(max_length=80)] = None
    bank_name: Bank | None = None
    account_number: AccountNumber | None = None
    account_name: Name | None = None
    monthly_salary_kobo: PositiveKobo | None = None
    is_active: bool | None = None


class EmployeeOut(OutModel):
    id: int
    full_name: str
    job_title: str | None
    bank_name: str
    account_number: str
    account_name: str
    monthly_salary_kobo: int
    is_active: bool
    created_at: str


class EmployeeList(OutModel):
    items: list[EmployeeOut]


class PeriodQuery(StrictModel):
    period: Period


class PreviewOut(OutModel):
    period: str
    employee_count: int
    total_kobo: int
    already_paid: bool
    balance_kobo: int


class RunIn(StrictModel):
    period: Period


class RunOut(OutModel):
    id: int
    period: str
    employee_count: int
    total_kobo: int
    paid_by: str
    created_at: str


class RunList(OutModel):
    items: list[RunOut]


class PayslipOut(OutModel):
    id: int
    full_name: str
    bank_name: str
    account_number: str
    account_name: str
    amount_kobo: int


class RunDetail(RunOut):
    payslips: list[PayslipOut]
