from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import AUTHENTICATED, endpoint
from app.schemas.settings import CompanyProfileIn, CompanyProfileOut, ProfileIn, ProfileOut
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
