from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.common import Email, Name, OutModel, Page, PageQuery, Password, StrictModel

CompanyName = Annotated[str, Field(min_length=2, max_length=120)]


class RegisterCompanyIn(StrictModel):
    company_name: CompanyName
    full_name: Name
    email: Email
    password: Password


class CompanyRegisteredOut(OutModel):
    id: int
    name: str
    slug: str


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


class CompanyPage(Page[CompanyOut]):
    pass


class PlatformSummaryOut(OutModel):
    companies: int
    active: int
    suspended: int
    joined_last_30_days: int
    users: int
