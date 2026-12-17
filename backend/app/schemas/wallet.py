from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.common import IdempotencyKey, OutModel, Page, PageQuery, PositiveKobo, StrictModel

WalletCode = Annotated[str, Field(pattern=r"^[1-9][0-9]{9}$")]
Note = Annotated[str, Field(min_length=1, max_length=200)]


class WalletOut(OutModel):
    balance_kobo: int
    code: str
    pending_requests: int
    pending_deposit_kobo: int
    pending_withdrawal_kobo: int


class EntryOut(OutModel):
    id: int
    kind: str
    amount_kobo: int
    balance_after_kobo: int
    description: str | None
    counterparty_name: str | None
    request_id: int | None
    created_by: str
    created_at: str


EntryPage = Page[EntryOut]


class EntryQuery(PageQuery):
    kind: Literal["deposit", "withdrawal", "transfer_in", "transfer_out", "adjustment_credit",
                  "adjustment_debit", "payroll"] | None = None


class LookupQuery(StrictModel):
    code: WalletCode


class LookupOut(OutModel):
    company_name: str
    is_self: bool


class TransferIn(StrictModel):
    code: WalletCode
    amount_kobo: PositiveKobo
    note: Annotated[str | None, Field(max_length=200)] = None
    idempotency_key: IdempotencyKey


class RequestIn(StrictModel):
    kind: Literal["deposit", "withdrawal"]
    amount_kobo: PositiveKobo
    reference: Annotated[str | None, Field(max_length=120)] = None
    note: Annotated[str | None, Field(max_length=200)] = None


class RequestOut(OutModel):
    id: int
    company_id: int
    company_name: str | None = None
    kind: str
    amount_kobo: int
    reference: str | None
    note: str | None
    status: str
    review_note: str | None
    requested_by: str
    created_at: str
    reviewed_at: str | None


RequestPage = Page[RequestOut]


class RequestQuery(PageQuery):
    status: Literal["pending", "approved", "rejected", "cancelled"] | None = None


class AdjustIn(StrictModel):
    amount_kobo: PositiveKobo
    reason: Annotated[str, Field(min_length=5, max_length=200)]
    idempotency_key: IdempotencyKey | None = None


class ReviewIn(StrictModel):
    note: Annotated[str | None, Field(max_length=200)] = None


class RejectRequestIn(StrictModel):
    note: Annotated[str, Field(min_length=5, max_length=200)]
