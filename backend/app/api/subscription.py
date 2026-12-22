from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import AUTHENTICATED, endpoint
from app.schemas.common import PageQuery
from app.schemas.subscription import (
    CompanySubscriptionOut,
    ExtendIn,
    PaymentIn,
    PaymentOut,
    PaymentPage,
    PaymentQuery,
    PlanOut,
    PlanUpdateIn,
    RestrictIn,
    ReviewIn,
    SettingsIn,
    SettingsOut,
    SubscriptionOut,
)
from app.services import subscription_service as svc

bp = Blueprint("subscription", __name__, url_prefix="/api/v1/subscription")


@endpoint(bp, "", permission=AUTHENTICATED, response=SubscriptionOut,
          summary="This company's trial or plan, the plans on offer and where to pay")
def status(ctx: Ctx) -> dict[str, Any]:
    return svc.status(ctx)


@endpoint(bp, "/payments", permission="subscription:manage", query=PageQuery, response=PaymentPage,
          summary="This company's subscription payments, newest first")
def my_payments(ctx: Ctx, query: PageQuery) -> dict[str, Any]:
    items, total = svc.list_mine(ctx, page=query.page, page_size=query.page_size)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/payments", method="POST", permission="subscription:manage", body=PaymentIn, response=PaymentOut,
          status=201, rate_limit=(10, 3600), summary="Tell HydroCore you paid for a plan, with the bank reference")
def submit(ctx: Ctx, body: PaymentIn) -> dict[str, Any]:
    return svc.submit_payment(ctx, plan_code=body.plan_code, period=body.period, reference=body.reference)


@endpoint(bp, "/payments/<int:payment_id>/cancel", method="POST", permission="subscription:manage",
          response=PaymentOut, rate_limit=(30, 600), summary="Cancel a payment that is still waiting")
def cancel(ctx: Ctx, payment_id: int) -> dict[str, Any]:
    return svc.cancel_payment(ctx, payment_id)


# ---- platform owner ----

@endpoint(bp, "/admin/payments", permission="platform:manage", query=PaymentQuery, response=PaymentPage,
          summary="Every company's subscription payments, waiting ones first")
def all_payments(ctx: Ctx, query: PaymentQuery) -> dict[str, Any]:
    items, total = svc.list_all(ctx, page=query.page, page_size=query.page_size, status_filter=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/admin/payments/<int:payment_id>/approve", method="POST", permission="platform:manage", body=ReviewIn,
          response=PaymentOut, rate_limit=(60, 600), summary="Confirm a payment arrived and extend the company's plan")
def approve(ctx: Ctx, payment_id: int, body: ReviewIn) -> dict[str, Any]:
    return svc.review_payment(ctx, payment_id, approve=True, note=body.note)


@endpoint(bp, "/admin/payments/<int:payment_id>/reject", method="POST", permission="platform:manage", body=ReviewIn,
          response=PaymentOut, rate_limit=(60, 600), summary="Reject a payment that never arrived")
def reject(ctx: Ctx, payment_id: int, body: ReviewIn) -> dict[str, Any]:
    return svc.review_payment(ctx, payment_id, approve=False, note=body.note)


@endpoint(bp, "/admin/companies/<int:company_id>/extend", method="POST", permission="platform:manage", body=ExtendIn,
          response=CompanySubscriptionOut, rate_limit=(30, 600),
          summary="Give a company extra days (a gift, or a payment made outside the app)")
def extend(ctx: Ctx, company_id: int, body: ExtendIn) -> dict[str, Any]:
    return svc.extend(ctx, company_id, days=body.days, reason=body.reason)


@endpoint(bp, "/admin/plans", permission="platform:manage", response=None, summary="Every plan, including hidden ones")
def admin_plans(ctx: Ctx) -> dict[str, Any]:
    svc._owner_only(ctx)
    return {"items": svc.list_plans(ctx, include_inactive=True)}


@endpoint(bp, "/admin/plans/<code>", method="PATCH", permission="platform:manage", body=PlanUpdateIn,
          response=PlanOut, rate_limit=(60, 600), summary="Change a plan's name, prices, staff limit or visibility")
def update_plan(ctx: Ctx, code: str, body: PlanUpdateIn) -> dict[str, Any]:
    return svc.update_plan(ctx, code, **body.model_dump(exclude_unset=True))


@endpoint(bp, "/admin/settings", permission="platform:manage", response=SettingsOut,
          summary="Bank account for subscription payments, trial length and grace period")
def get_settings(ctx: Ctx) -> dict[str, Any]:
    svc._owner_only(ctx)
    return svc.settings_row(ctx)


@endpoint(bp, "/admin/settings", method="PATCH", permission="platform:manage", body=SettingsIn,
          response=SettingsOut, rate_limit=(30, 600), summary="Change the payment account, trial length or grace period")
def put_settings(ctx: Ctx, body: SettingsIn) -> dict[str, Any]:
    return svc.update_settings(ctx, **body.model_dump(exclude_unset=True))


@endpoint(bp, "/admin/companies/<int:company_id>/restrict", method="POST", permission="platform:manage",
          body=RestrictIn, response=CompanySubscriptionOut, rate_limit=(30, 600),
          summary="Make a company read-only (for example when it has not paid), or lift that limit")
def restrict(ctx: Ctx, company_id: int, body: RestrictIn) -> dict[str, Any]:
    return svc.restrict(ctx, company_id, restricted=body.restricted, reason=body.reason)
