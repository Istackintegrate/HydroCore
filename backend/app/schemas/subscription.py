from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StrictBool

from app.schemas.common import OutModel, Page, PageQuery, StrictModel

Kobo = Annotated[int, Field(gt=0, le=10**11)]


class PlanOut(OutModel):
    code: str
    name: str
    monthly_kobo: int
    yearly_kobo: int
    max_users: int | None
    perks: str
    is_active: bool


class BankOut(OutModel):
    bank_name: str | None
    account_number: str | None
    account_name: str | None


class SubscriptionOut(OutModel):
    state: Literal["free", "trial", "active", "grace", "expired", "restricted"]
    locked: bool
    ends_at: str | None
    days_left: int | None
    plan_code: str | None
    trial_ends_at: str | None
    paid_until: str | None
    grace_days: int
    plans: list[PlanOut]
    bank: BankOut
    pending_payments: int
    restricted_reason: str | None = None


class PaymentIn(StrictModel):
    plan_code: Annotated[str, Field(min_length=1, max_length=40)]
    period: Literal["monthly", "yearly"]
    reference: Annotated[str, Field(min_length=3, max_length=120)]


class PaymentOut(OutModel):
    id: int
    company_id: int
    company_name: str
    plan_code: str
    period: str
    amount_kobo: int
    reference: str
    status: str
    review_note: str | None
    requested_by: str
    created_at: str
    reviewed_at: str | None
    paid_until_after: str | None


PaymentPage = Page[PaymentOut]


class PaymentQuery(PageQuery):
    status: Literal["pending", "approved", "rejected", "cancelled"] | None = None


class ReviewIn(StrictModel):
    note: Annotated[str | None, Field(max_length=300)] = None


class ExtendIn(StrictModel):
    days: Annotated[int, Field(ge=1, le=365)]
    reason: Annotated[str, Field(min_length=3, max_length=200)]


class CompanySubscriptionOut(OutModel):
    state: str
    locked: bool
    ends_at: str | None
    days_left: int | None
    plan_code: str | None
    paid_until: str | None


class PlanUpdateIn(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=40)] = None
    monthly_kobo: Kobo | None = None
    yearly_kobo: Kobo | None = None
    max_users: Annotated[int | None, Field(ge=1, le=100_000)] = None
    perks: Annotated[str | None, Field(max_length=160)] = None
    is_active: bool | None = None


class SettingsIn(StrictModel):
    bank_name: Annotated[str | None, Field(max_length=80)] = None
    account_number: Annotated[str | None, Field(pattern=r"^[0-9]{10}$")] = None
    account_name: Annotated[str | None, Field(max_length=120)] = None
    grace_days: Annotated[int | None, Field(ge=0, le=60)] = None
    trial_days: Annotated[int | None, Field(ge=0, le=365)] = None


class SettingsOut(OutModel):
    bank_name: str | None
    account_number: str | None
    account_name: str | None
    grace_days: int
    trial_days: int


class RestrictIn(StrictModel):
    restricted: StrictBool
    reason: Annotated[str | None, Field(max_length=200)] = None
