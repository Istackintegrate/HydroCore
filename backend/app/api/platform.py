from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.platform import CompanyOut, CompanyPage, CompanyQuery, PlatformSummaryOut, SuspendIn
from app.services import platform_service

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
