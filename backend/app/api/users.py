from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.auth import (PasswordResetIn, RoleList, UserCreateIn, UserDetailOut, UserOut, UserPage,
                              UserQuery, UserUpdateIn)
from app.services import user_service

bp = Blueprint("users", __name__, url_prefix="/api/v1/users")


@endpoint(bp, "", method="POST", permission="users:manage", body=UserCreateIn, response=UserOut, status=201,
          summary="Create a staff account")
def create_user(ctx: Ctx, body: UserCreateIn) -> dict[str, Any]:
    return user_service.create_user(ctx, **body.model_dump())


@endpoint(bp, "", permission="users:read", query=UserQuery, response=UserPage, summary="List staff accounts")
def list_users(ctx: Ctx, query: UserQuery) -> dict[str, Any]:
    items, total = user_service.list_users(ctx, page=query.page, page_size=query.page_size,
                                           role=query.role, search=query.search)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/roles", permission="users:read", response=RoleList, summary="Roles and their permissions")
def list_roles(ctx: Ctx) -> dict[str, Any]:
    return {"items": user_service.list_roles(ctx)}


@endpoint(bp, "/<int:user_id>", permission="users:read", response=UserDetailOut,
          summary="A staff account with sign-in history and active sessions")
def get_user(ctx: Ctx, user_id: int) -> dict[str, Any]:
    return user_service.get_user(ctx, user_id)


@endpoint(bp, "/<int:user_id>", method="PATCH", permission="users:manage", body=UserUpdateIn,
          response=UserDetailOut, summary="Update name, department, role or active status")
def update_user(ctx: Ctx, user_id: int, body: UserUpdateIn) -> dict[str, Any]:
    return user_service.update_user(ctx, user_id, body.model_dump(exclude_unset=True))


@endpoint(bp, "/<int:user_id>/password", method="POST", permission="users:manage", body=PasswordResetIn,
          status=204, rate_limit=(10, 600), summary="Set a new password for a staff account and sign it out")
def reset_password(ctx: Ctx, user_id: int, body: PasswordResetIn) -> None:
    user_service.reset_password(ctx, user_id, body.new_password)
