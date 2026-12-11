from __future__ import annotations

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import AUTHENTICATED, PUBLIC, endpoint
from app.repositories import users as users_repo
from app.schemas.auth import (ChangePasswordIn, LoginIn, MeOut, MfaConfirmIn, MfaEnrollOut, RefreshIn,
                              TokenOut)
from app.services import auth_service

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


def _tokens(pair: auth_service.TokenPair) -> TokenOut:
    return TokenOut(access_token=pair.access_token, refresh_token=pair.refresh_token, expires_in=pair.expires_in)


@endpoint(bp, "/login", method="POST", permission=PUBLIC, body=LoginIn, response=TokenOut,
          summary="Sign in with email, password and (when enabled) a 6-digit authenticator code")
def login(ctx: Ctx, body: LoginIn) -> TokenOut:
    return _tokens(auth_service.login(ctx, body.email, body.password, body.otp))


@endpoint(bp, "/refresh", method="POST", permission=PUBLIC, body=RefreshIn, response=TokenOut,
          summary="Exchange a refresh token for a new pair; each refresh token works once")
def refresh(ctx: Ctx, body: RefreshIn) -> TokenOut:
    return _tokens(auth_service.refresh(ctx, body.refresh_token))


@endpoint(bp, "/logout", method="POST", permission=AUTHENTICATED, status=204, summary="End the current session")
def logout(ctx: Ctx) -> None:
    auth_service.logout(ctx)


@endpoint(bp, "/me", permission=AUTHENTICATED, response=MeOut, summary="The signed-in user and their permissions")
def me(ctx: Ctx) -> MeOut:
    principal = ctx.require_principal()
    user = users_repo.get(ctx.conn, principal.user_id)
    assert user is not None
    return MeOut(id=user["id"], email=user["email"], full_name=user["full_name"], role=user["role"],
                 department=user["department"], mfa_enabled=bool(user["mfa_enabled"]),
                 permissions=sorted(principal.permissions), session_mfa=principal.mfa)


@endpoint(bp, "/mfa/enroll", method="POST", permission=AUTHENTICATED, response=MfaEnrollOut,
          rate_limit=(5, 600), summary="Start two-factor enrollment; returns the secret for an authenticator app")
def mfa_enroll(ctx: Ctx) -> dict[str, str]:
    return auth_service.start_mfa_enrollment(ctx)


@endpoint(bp, "/mfa/confirm", method="POST", permission=AUTHENTICATED, body=MfaConfirmIn, status=204,
          rate_limit=(10, 600), summary="Confirm two-factor enrollment with a code from the app")
def mfa_confirm(ctx: Ctx, body: MfaConfirmIn) -> None:
    auth_service.confirm_mfa_enrollment(ctx, body.code)


@endpoint(bp, "/password", method="POST", permission=AUTHENTICATED, body=ChangePasswordIn, status=204,
          rate_limit=(5, 600), summary="Change your password; other sessions are signed out")
def change_password(ctx: Ctx, body: ChangePasswordIn) -> None:
    auth_service.change_password(ctx, body.current_password, body.new_password)
