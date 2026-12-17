from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.wallet import (EntryOut, EntryPage, EntryQuery, LookupOut, LookupQuery, RequestIn, RequestOut,
                                RequestPage, RequestQuery, TransferIn, WalletOut)
from app.services import wallet_service

bp = Blueprint("wallet", __name__, url_prefix="/api/v1/wallet")


@endpoint(bp, "", permission="wallet:view", response=WalletOut, summary="This company's wallet balance and code")
def summary(ctx: Ctx) -> dict[str, Any]:
    return wallet_service.summary(ctx)


@endpoint(bp, "/entries", permission="wallet:view", query=EntryQuery, response=EntryPage,
          summary="Wallet transactions, newest first")
def entries(ctx: Ctx, query: EntryQuery) -> dict[str, Any]:
    items, total = wallet_service.list_entries(ctx, ctx.company_id, page=query.page, page_size=query.page_size,
                                               kind=query.kind)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/lookup", permission="wallet:manage", query=LookupQuery, response=LookupOut, rate_limit=(30, 600),
          summary="Check which company owns a wallet code before sending money")
def lookup(ctx: Ctx, query: LookupQuery) -> dict[str, Any]:
    return wallet_service.lookup(ctx, query.code)


@endpoint(bp, "/transfer", method="POST", permission="wallet:manage", body=TransferIn, response=EntryOut,
          status=201, rate_limit=(30, 600), summary="Send money to another company's wallet")
def transfer(ctx: Ctx, body: TransferIn) -> dict[str, Any]:
    return wallet_service.transfer(ctx, code=body.code, amount_kobo=body.amount_kobo, note=body.note,
                                   key=body.idempotency_key)


@endpoint(bp, "/requests", permission="wallet:view", query=RequestQuery, response=RequestPage,
          summary="This company's deposit and withdrawal requests")
def list_requests(ctx: Ctx, query: RequestQuery) -> dict[str, Any]:
    items, total = wallet_service.list_requests(ctx, ctx.company_id, page=query.page, page_size=query.page_size,
                                                status=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/requests", method="POST", permission="wallet:manage", body=RequestIn, response=RequestOut,
          status=201, rate_limit=(20, 3600), summary="Ask to add money to, or take money out of, the wallet")
def create_request(ctx: Ctx, body: RequestIn) -> dict[str, Any]:
    return wallet_service.create_request(ctx, kind=body.kind, amount_kobo=body.amount_kobo,
                                         reference=body.reference, note=body.note)


@endpoint(bp, "/requests/<int:request_id>/cancel", method="POST", permission="wallet:manage", response=RequestOut,
          rate_limit=(30, 600), summary="Cancel a request that is still waiting")
def cancel_request(ctx: Ctx, request_id: int) -> dict[str, Any]:
    return wallet_service.cancel_request(ctx, request_id)
