from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import PUBLIC, endpoint
from app.schemas.platform import CompanyRegisteredOut, RegisterCompanyIn
from app.services import company_service

bp = Blueprint("companies", __name__, url_prefix="/api/v1/companies")


@endpoint(bp, "/register", method="POST", permission=PUBLIC, body=RegisterCompanyIn, status=201,
          response=CompanyRegisteredOut, rate_limit=(5, 3600),
          summary="Register a company; creates its private workspace and first administrator")
def register(ctx: Ctx, body: RegisterCompanyIn) -> Any:
    return company_service.register_company(ctx, name=body.company_name, full_name=body.full_name,
                                            email=body.email, password=body.password)
