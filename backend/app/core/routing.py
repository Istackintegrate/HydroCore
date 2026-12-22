"""Endpoint registration. Every route declares its permission (default deny), its request schemas
and its response schema; the same declarations generate the OpenAPI document.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from typing import Any

from flask import Blueprint, Response, current_app, g, jsonify, request
from pydantic import BaseModel

from app.core.context import Ctx, RequestMeta
from app.core.db import get_conn
from app.core.errors import AppError, Forbidden, TooManyRequests, Unauthorized
from app.core.permissions import PERMISSIONS, PRIVILEGED

PUBLIC = "public"
AUTHENTICATED = "authenticated"


@dataclass(frozen=True)
class RouteSpec:
    rule: str
    method: str
    summary: str
    tag: str
    permission: str
    body: type[BaseModel] | None
    query: type[BaseModel] | None
    response: type[BaseModel] | None
    status: int


REGISTRY: list[RouteSpec] = []


def build_ctx() -> Ctx:
    if "ctx" not in g:
        g.ctx = Ctx(
            conn=get_conn(),
            settings=current_app.config["SETTINGS"],
            limiter=current_app.extensions["limiter"],
            meta=RequestMeta(request_id=g.get("request_id"), ip=request.remote_addr,
                             user_agent=request.headers.get("User-Agent")),
        )
    ctx: Ctx = g.ctx
    return ctx


def _authenticate(ctx: Ctx) -> None:
    from app.services import (
        auth_service,  # local import: services depend on core, not the reverse
    )

    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthorized("Authentication required")
    ctx.principal = auth_service.resolve_principal(ctx, token.strip())
    g.principal = ctx.principal


def _authorize(ctx: Ctx, permission: str) -> None:
    from app.services import security_service

    principal = ctx.require_principal()
    if permission == AUTHENTICATED:
        return
    if not principal.can(permission):
        security_service.record_event(ctx, "authz.denied", user_id=principal.user_id,
                                      resource=permission.split(":")[0],
                                      details={"permission": permission, "path": request.path,
                                               "method": request.method})
        raise Forbidden("You do not have permission to perform this action")
    if permission in PRIVILEGED and ctx.settings.require_mfa_for_privileged and not principal.mfa:
        raise Forbidden("Sign in with two-factor authentication to perform this action", code="MFA_REQUIRED")


def _rate_limit(ctx: Ctx, name: str, limit: int, window: int) -> None:
    from app.services import security_service

    key = f"{name}:{ctx.principal.user_id if ctx.principal else ctx.meta.ip}"
    allowed, retry = ctx.limiter.hit(key, limit, window)
    if not allowed:
        security_service.record_event(ctx, "api.rate_limited", user_id=ctx.actor_id, resource=name,
                                      details={"limit": name})
        raise TooManyRequests("Too many requests. Slow down.", retry_after=retry)


_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Signing in, paying and reading notifications must keep working when a company's subscription has run out.
_ALWAYS_OPEN = frozenset({"auth", "subscription", "notifications"})


def _require_subscription(ctx: Ctx) -> None:
    from app.services import subscription_service

    if subscription_service.is_locked(ctx):
        raise Forbidden("Your subscription has ended. Renew it to record new work. Your data is safe.",
                        code="SUBSCRIPTION_EXPIRED")


def _parse_json_body(model: type[BaseModel]) -> BaseModel:
    if not request.is_json:
        raise AppError("Request body must be JSON", code="INVALID_CONTENT_TYPE")
    data = request.get_json(silent=True)
    if data is None:
        raise AppError("Request body is not valid JSON", code="INVALID_JSON")
    return model.model_validate(data)


def _serialize(result: Any, response_model: type[BaseModel] | None) -> Any:
    if result is None:
        return None
    if response_model is not None and not isinstance(result, BaseModel):
        result = response_model.model_validate(result)
    if isinstance(result, BaseModel):
        return result.model_dump(mode="json")
    return result


def endpoint(bp: Blueprint, rule: str, *, method: str = "GET", permission: str, summary: str,
             body: type[BaseModel] | None = None, query: type[BaseModel] | None = None,
             response: type[BaseModel] | None = None, status: int = 200,
             rate_limit: tuple[int, int] | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    if permission not in (PUBLIC, AUTHENTICATED) and permission not in PERMISSIONS:
        raise RuntimeError(f"Unknown permission {permission!r} on {method} {rule}")

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def view(**path_params: Any) -> tuple[Response, int] | Response:
            ctx = build_ctx()
            if permission != PUBLIC:
                _authenticate(ctx)
                _authorize(ctx, permission)
            if permission != PUBLIC and request.method not in _SAFE_METHODS and bp.name not in _ALWAYS_OPEN:
                _require_subscription(ctx)
            if rate_limit is not None:
                _rate_limit(ctx, f"{bp.name}.{fn.__name__}", *rate_limit)
            kwargs: dict[str, Any] = dict(path_params)
            if body is not None:
                kwargs["body"] = _parse_json_body(body)
            if query is not None:
                kwargs["query"] = query.model_validate(request.args.to_dict())
            result = fn(ctx, **kwargs)
            if status == 204:
                return Response(status=204)
            return jsonify(_serialize(result, response)), status

        bp.add_url_rule(rule, endpoint=fn.__name__, view_func=view, methods=[method])
        prefix = bp.url_prefix or ""
        REGISTRY.append(RouteSpec(rule=prefix + rule, method=method, summary=summary, tag=bp.name,
                                  permission=permission, body=body, query=query, response=response,
                                  status=status))
        return view

    return decorator
