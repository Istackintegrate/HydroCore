from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import AUTHENTICATED, endpoint
from app.schemas.settings import CompanyProfileIn, CompanyProfileOut, LogoIn, ProfileIn, ProfileOut
from app.services import settings_service

bp = Blueprint("settings", __name__, url_prefix="/api/v1")


@endpoint(bp, "/auth/profile", method="PATCH", permission=AUTHENTICATED, body=ProfileIn, response=ProfileOut,
          rate_limit=(30, 600), summary="Change your own name or department")
def update_profile(ctx: Ctx, body: ProfileIn) -> dict[str, Any]:
    return settings_service.update_profile(ctx, body.model_dump(exclude_unset=True))


@endpoint(bp, "/company", permission=AUTHENTICATED, response=CompanyProfileOut, summary="Your company's profile")
def company(ctx: Ctx) -> dict[str, Any]:
    return settings_service.get_company(ctx)


@endpoint(bp, "/company", method="PATCH", permission="settings:manage", body=CompanyProfileIn,
          response=CompanyProfileOut, rate_limit=(30, 600), summary="Edit your company's profile")
def update_company(ctx: Ctx, body: CompanyProfileIn) -> dict[str, Any]:
    return settings_service.update_company(ctx, body.model_dump(exclude_unset=True))


@endpoint(bp, "/company/logo", method="PUT", permission="settings:manage", body=LogoIn, response=CompanyProfileOut,
          rate_limit=(20, 600), summary="Set your company's logo")
def set_logo(ctx: Ctx, body: LogoIn) -> dict[str, Any]:
    return settings_service.set_logo(ctx, body.logo)


@endpoint(bp, "/company/logo", method="DELETE", permission="settings:manage", response=CompanyProfileOut,
          rate_limit=(20, 600), summary="Remove your company's logo")
def remove_logo(ctx: Ctx) -> dict[str, Any]:
    return settings_service.set_logo(ctx, None)
