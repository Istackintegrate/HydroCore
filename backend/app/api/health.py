from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import PUBLIC, REGISTRY, endpoint
from app.core.openapi import build_openapi

bp = Blueprint("system", __name__)


@endpoint(bp, "/health", permission=PUBLIC, summary="Liveness and database check")
def health(ctx: Ctx) -> dict[str, Any]:
    try:
        ctx.conn.execute("SELECT 1").fetchone()
        database = "ok"
    except Exception:  # noqa: BLE001 - the health check reports, it does not raise
        database = "unavailable"
    return {"status": "ok" if database == "ok" else "degraded", "database": database}


@endpoint(bp, "/api/v1/openapi.json", permission=PUBLIC, summary="OpenAPI 3.1 document for this API")
def openapi(ctx: Ctx) -> dict[str, Any]:
    return build_openapi(REGISTRY)
