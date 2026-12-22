from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.common import Email, Name, OutModel, Page, PageQuery, Password, Phone, StrictModel

CompanyName = Annotated[str, Field(min_length=2, max_length=120)]


Line = Annotated[str, Field(min_length=2, max_length=120)]


class ApplyIn(StrictModel):
    """Everything the platform owner needs to check that a company is real before letting it in."""

    company_name: CompanyName
    rc_number: Annotated[str, Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9][A-Za-z0-9 /.-]*$")]
    business_type: Literal["limited_company", "business_name", "incorporated_trustees", "other"]
    industry: Line
    address: Annotated[str, Field(min_length=5, max_length=200)]
    city: Line
    state: Line
    phone: Phone
    website: Annotated[str | None, Field(max_length=200, pattern=r"^https?://\S+$")] = None
    tin: Annotated[str | None, Field(max_length=20)] = None
    description: Annotated[str, Field(min_length=20, max_length=1000)]
    contact_name: Name
    contact_role: Line
    email: Email
    password: Password
    referral: Annotated[str | None, Field(max_length=200)] = None
    # A small picture sent as a data URL; the service checks that it is a real PNG, JPEG or WebP.
    logo: Annotated[str | None, Field(min_length=30, max_length=200_000)] = None
    confirm_accurate: Literal[True]


class ApplicationReceivedOut(OutModel):
    id: int
    status: str


class ApplicationOut(OutModel):
    id: int
    company_name: str
    rc_number: str
    business_type: str
    industry: str
    address: str
    city: str
    state: str
    phone: str
    website: str | None
    tin: str | None
    description: str
    contact_name: str
    contact_role: str
    email: str
    referral: str | None
    logo: str | None = None
    status: str
    review_note: str | None
    reviewed_at: str | None
    company_id: int | None
    created_at: str


class ApplicationQuery(PageQuery):
    search: str | None = Field(None, max_length=80)
    status: Literal["pending", "approved", "rejected"] | None = None


class ApplicationPage(Page[ApplicationOut]):
    pass


class RejectIn(StrictModel):
    reason: Annotated[str, Field(min_length=5, max_length=300)]


class CompanyQuery(PageQuery):
    search: str | None = Field(None, max_length=80)
    status: Literal["active", "suspended"] | None = None


class SuspendIn(StrictModel):
    reason: str | None = Field(None, max_length=300)


class CompanyOut(OutModel):
    id: int
    name: str
    slug: str
    status: str
    is_home: bool
    created_at: str
    suspended_at: str | None
    suspended_reason: str | None
    user_count: int
    active_user_count: int
    last_login_at: str | None
    admin_email: str | None
    admin_name: str | None
    balance_kobo: int = 0
    subscription_state: str = "free"
    subscription_days_left: int | None = None
    plan_code: str | None = None
    subscription_ends_at: str | None = None


class CompanyPage(Page[CompanyOut]):
    pass


class PlatformSummaryOut(OutModel):
    pending_applications: int
    companies: int
    active: int
    suspended: int
    joined_last_30_days: int
    users: int
    wallet_total_kobo: int = 0
    pending_wallet_requests: int = 0
    pending_subscription_payments: int = 0
    subscribed_companies: int = 0
    trial_companies: int = 0
    payment_due_companies: int = 0
    restricted_companies: int = 0


class DemoOut(OutModel):
    company_id: int
    company_name: str
    email: str
    password: str
