from __future__ import annotations

from typing import Annotated

from pydantic import Field

from app.schemas.common import Name, OutModel, Phone, StrictModel

Short = Annotated[str, Field(max_length=120)]


class ProfileIn(StrictModel):
    full_name: Name | None = None
    department: Annotated[str | None, Field(max_length=80)] = None


class ProfileOut(OutModel):
    full_name: str
    department: str | None


class CompanyProfileIn(StrictModel):
    name: Name | None = None
    phone: Phone | None = None
    address: Annotated[str | None, Field(max_length=200)] = None
    city: Short | None = None
    state: Short | None = None
    website: Annotated[str | None, Field(max_length=200, pattern=r"^(https?://)?[^\s]+\.[^\s]+$")] = None
    about: Annotated[str | None, Field(max_length=500)] = None
    bank_name: Annotated[str | None, Field(max_length=80)] = None
    account_number: Annotated[str | None, Field(pattern=r"^(\d{10})?$")] = None
    account_name: Annotated[str | None, Field(max_length=120)] = None


class CompanyProfileOut(OutModel):
    id: int
    name: str
    status: str
    phone: str | None
    address: str | None
    city: str | None
    state: str | None
    website: str | None
    about: str | None
    logo: str | None = None
    bank_name: str | None = None
    account_number: str | None = None
    account_name: str | None = None


class LogoIn(StrictModel):
    # A small picture sent as a data URL; the service checks the type and size.
    logo: Annotated[str, Field(min_length=30, max_length=300_000)]
