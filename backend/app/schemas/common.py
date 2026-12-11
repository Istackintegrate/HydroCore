from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

T = TypeVar("T")


class StrictModel(BaseModel):
    """Request schema base: unknown fields are rejected, strings are trimmed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutModel(BaseModel):
    """Response schema base: only declared fields leave the server."""

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class PageQuery(StrictModel):
    page: int = Field(1, ge=1, le=100_000)
    page_size: int = Field(25, ge=1, le=100)


class Page(OutModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int


def _password_rules(value: str) -> str:
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("must contain at least one letter and one digit")
    return value


Password = Annotated[str, Field(min_length=12, max_length=128), AfterValidator(_password_rules)]
Name = Annotated[str, Field(min_length=1, max_length=120)]
ShortText = Annotated[str, Field(max_length=500)]
Kobo = Annotated[int, Field(ge=0, le=10**13)]
PositiveKobo = Annotated[int, Field(gt=0, le=10**13)]
Quantity = Annotated[int, Field(gt=0, le=10**9)]
IdempotencyKey = Annotated[str, Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")]
Sku = Annotated[str, Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")]
Phone = Annotated[str, Field(min_length=7, max_length=20, pattern=r"^\+?[0-9 ()-]+$")]
Email = Annotated[str, Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class DateRangeQuery(PageQuery):
    date_from: date | None = None
    date_to: date | None = None


def day_start(d: date | None) -> str | None:
    return None if d is None else f"{d.isoformat()}T00:00:00.000000Z"


def day_end_exclusive(d: date | None) -> str | None:
    if d is None:
        return None
    return datetime.fromordinal(d.toordinal() + 1).strftime("%Y-%m-%dT00:00:00.000000Z")
