from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.errors import NotFound
from app.core.routing import endpoint
from app.schemas.platform import (ApplicationOut, ApplicationPage, ApplicationQuery, CompanyOut, CompanyPage,
                                  CompanyQuery, DemoOut, PlatformSummaryOut, RejectIn, SuspendIn)
from app.schemas.wallet import AdjustIn, EntryOut, EntryPage, EntryQuery, RejectRequestIn, RequestOut, RequestPage, RequestQuery, ReviewIn
from app.services import demo_service, platform_service, wallet_service

bp = Blueprint("platform", __name__, url_prefix="/api/v1/platform")


@endpoint(bp, "/summary", permission="platform:manage", response=PlatformSummaryOut,
          summary="Totals across every company on the platform")
def summary(ctx: Ctx) -> dict[str, Any]:
    return platform_service.summary(ctx)


@endpoint(bp, "/companies", permission="platform:manage", query=CompanyQuery, response=CompanyPage,
          summary="Every registered company with its size and last activity")
def list_companies(ctx: Ctx, query: CompanyQuery) -> dict[str, Any]:
    items, total = platform_service.list_companies(ctx, page=query.page, page_size=query.page_size,
                                                   search=query.search, status=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/companies/<int:company_id>/suspend", method="POST", permission="platform:manage",
          body=SuspendIn, response=CompanyOut, rate_limit=(30, 600),
          summary="Suspend a company; its staff are signed out and cannot sign in")
def suspend(ctx: Ctx, company_id: int, body: SuspendIn) -> dict[str, Any]:
    return platform_service.set_status(ctx, company_id, suspend=True, reason=body.reason)


@endpoint(bp, "/companies/<int:company_id>/reactivate", method="POST", permission="platform:manage",
          response=CompanyOut, rate_limit=(30, 600), summary="Let a suspended company sign in again")
def reactivate(ctx: Ctx, company_id: int) -> dict[str, Any]:
    return platform_service.set_status(ctx, company_id, suspend=False, reason=None)


@endpoint(bp, "/applications", permission="platform:manage", query=ApplicationQuery, response=ApplicationPage,
          summary="Company applications, waiting ones first")
def list_applications(ctx: Ctx, query: ApplicationQuery) -> dict[str, Any]:
    items, total = platform_service.list_applications(ctx, page=query.page, page_size=query.page_size,
                                                      search=query.search, status=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/applications/<int:application_id>/approve", method="POST", permission="platform:manage",
          response=ApplicationOut, rate_limit=(30, 600), summary="Approve an application and create the workspace")
def approve_application(ctx: Ctx, application_id: int) -> dict[str, Any]:
    return platform_service.approve_application(ctx, application_id)


@endpoint(bp, "/applications/<int:application_id>/reject", method="POST", permission="platform:manage",
          body=RejectIn, response=ApplicationOut, rate_limit=(30, 600), summary="Reject an application")
def reject_application(ctx: Ctx, application_id: int, body: RejectIn) -> dict[str, Any]:
    return platform_service.reject_application(ctx, application_id, body.reason)


@endpoint(bp, "/demo", method="POST", permission="platform:manage", response=DemoOut, rate_limit=(10, 3600),
          summary="Create the demo company with sample data, or give it a fresh password. Shown once.")
def demo(ctx: Ctx) -> dict[str, Any]:
    return demo_service.create_or_refresh(ctx)


def _owner(ctx: Ctx) -> None:
    wallet_service._owner_only(ctx)


@endpoint(bp, "/companies/<int:company_id>/wallet/credit", method="POST", permission="platform:manage",
          body=AdjustIn, response=EntryOut, status=201, rate_limit=(60, 600),
          summary="Add money to a company's wallet (a reason is required and kept)")
def wallet_credit(ctx: Ctx, company_id: int, body: AdjustIn) -> dict[str, Any]:
    return wallet_service.owner_adjust(ctx, company_id, direction="credit", amount_kobo=body.amount_kobo,
                                       reason=body.reason, key=body.idempotency_key)


@endpoint(bp, "/companies/<int:company_id>/wallet/debit", method="POST", permission="platform:manage",
          body=AdjustIn, response=EntryOut, status=201, rate_limit=(60, 600),
          summary="Take money from a company's wallet (a reason is required and kept)")
def wallet_debit(ctx: Ctx, company_id: int, body: AdjustIn) -> dict[str, Any]:
    return wallet_service.owner_adjust(ctx, company_id, direction="debit", amount_kobo=body.amount_kobo,
                                       reason=body.reason, key=body.idempotency_key)


@endpoint(bp, "/companies/<int:company_id>/wallet/entries", permission="platform:manage", query=EntryQuery,
          response=EntryPage, summary="A company's wallet transactions")
def wallet_entries(ctx: Ctx, company_id: int, query: EntryQuery) -> dict[str, Any]:
    _owner(ctx)
    if not platform_service.company_exists(ctx, company_id):
        raise NotFound("Company not found")
    items, total = wallet_service.list_entries(ctx, company_id, page=query.page, page_size=query.page_size,
                                               kind=query.kind)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/wallet-requests", permission="platform:manage", query=RequestQuery, response=RequestPage,
          summary="Deposit and withdrawal requests from every company, waiting ones first")
def wallet_requests(ctx: Ctx, query: RequestQuery) -> dict[str, Any]:
    _owner(ctx)
    items, total = wallet_service.list_requests(ctx, None, page=query.page, page_size=query.page_size,
                                                status=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/wallet-requests/<int:request_id>/approve", method="POST", permission="platform:manage",
          body=ReviewIn, response=RequestOut, rate_limit=(60, 600),
          summary="Approve a request: the money has moved outside the app, so the wallet is updated")
def approve_wallet_request(ctx: Ctx, request_id: int, body: ReviewIn) -> dict[str, Any]:
    return wallet_service.review_request(ctx, request_id, approve=True, note=body.note)


@endpoint(bp, "/wallet-requests/<int:request_id>/reject", method="POST", permission="platform:manage",
          body=RejectRequestIn, response=RequestOut, rate_limit=(60, 600), summary="Reject a request")
def reject_wallet_request(ctx: Ctx, request_id: int, body: RejectRequestIn) -> dict[str, Any]:
    return wallet_service.review_request(ctx, request_id, approve=False, note=body.note)
