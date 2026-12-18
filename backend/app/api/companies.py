from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import PUBLIC, endpoint
from app.schemas.platform import ApplicationReceivedOut, ApplyIn
from app.services import company_service

bp = Blueprint("companies", __name__, url_prefix="/api/v1/companies")


@endpoint(bp, "/apply", method="POST", permission=PUBLIC, body=ApplyIn, status=201, response=ApplicationReceivedOut,
          rate_limit=(5, 3600), summary="Apply to use HydroCore; the platform owner reviews it before anything is created")
def apply(ctx: Ctx, body: ApplyIn) -> Any:
    data = body.model_dump(exclude={"password", "confirm_accurate"})
    return {"id": company_service.apply(ctx, data, password=body.password), "status": "pending"}
