"""Sign-in, token refresh with rotation and reuse detection, sign-out, MFA and password changes."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt

from app.core import security, tenancy
from app.core.clock import ago_iso, iso, now_iso, parse_iso, utcnow
from app.core.context import Ctx, Principal
from app.core.db import transaction
from app.core.permissions import PLATFORM_ONLY
from app.core.errors import AppError, BusinessRuleError, Forbidden, Locked, TooManyRequests, Unauthorized
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.repositories.base import Row
from app.services import audit_service, company_service, security_service


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


class MfaRequired(AppError):
    status = 401
    code = "MFA_REQUIRED"


def _is_locked(user: Row) -> bool:
    return bool(user["locked_until"]) and parse_iso(user["locked_until"]) > utcnow()


def _issue(ctx: Ctx, user_id: int, family_id: str, mfa: bool) -> TokenPair:
    s = ctx.settings
    # The company id travels in front of the random part so a refresh can find the right schema first.
    refresh = f"{ctx.company_id}.{security.new_refresh_token()}"
    now = utcnow()
    sessions_repo.add_refresh_token(ctx.conn, family_id=family_id, token_hash=security.hash_token(refresh),
                                    expires_at=iso(now + timedelta(days=s.refresh_token_days)), now=iso(now))
    access = security.create_access_token(user_id=user_id, session_id=family_id, mfa=mfa, secret=s.jwt_secret,
                                          issuer=s.jwt_issuer, minutes=s.access_token_minutes,
                                          company_id=ctx.company_id)
    return TokenPair(access, refresh, s.access_token_minutes * 60)


def _enforce_login_rate_limit(ctx: Ctx) -> None:
    ip = ctx.meta.ip or "unknown"
    if ctx.limiter.is_blocked(f"ip:{ip}"):
        security_service.record_event(ctx, "api.rate_limited", resource="auth", details={"limit": "ip_block"})
        raise TooManyRequests("Too many attempts. Try again later.", retry_after=60)
    allowed, retry = ctx.limiter.hit(f"login:{ip}", ctx.settings.login_rate_limit_per_minute, 60)
    if not allowed:
        security_service.record_event(ctx, "api.rate_limited", resource="auth", details={"limit": "login"})
        raise TooManyRequests("Too many sign-in attempts. Try again later.", retry_after=retry)


def _fail(ctx: Ctx, email: str, user_id: int | None, reason: str) -> None:
    with transaction(ctx.conn):
        sessions_repo.record_login_attempt(ctx.conn, email=email, user_id=user_id, ip=ctx.meta.ip,
                                           success=False, reason=reason, now=now_iso())
        security_service.record_event(ctx, "auth.login_failed", user_id=user_id, resource="auth",
                                      details={"reason": reason})


def login(ctx: Ctx, email: str, password: str, otp: str | None) -> TokenPair:
    _enforce_login_rate_limit(ctx)
    invalid = Unauthorized("Email or password is incorrect", code="INVALID_CREDENTIALS")

    company = tenancy.company_for_email(ctx.conn, ctx.settings, email) or \
        tenancy.get_company(ctx.conn, ctx.settings, tenancy.HOME_ID)
    assert company is not None
    if company.status != "provisioning":
        tenancy.activate(ctx, company)
    user = users_repo.get_by_email(ctx.conn, email) if company.status != "provisioning" else None
    if user is None:
        pending = company_service.application_for_login(ctx, email) if company.is_home else None
        if pending is not None and security.verify_password(password, pending["password_hash"]):
            # Only revealed to someone who already knows the password they applied with.
            if pending["status"] == "pending":
                raise Forbidden("Your application is still being reviewed. You will be able to sign in once it "
                                "is approved.", code="APPLICATION_PENDING")
            if pending["status"] == "rejected":
                raise Forbidden("Your application was not approved. Contact HydroCore support if you think this "
                                "is a mistake.", code="APPLICATION_REJECTED")
        else:
            security.dummy_verify(password, ctx.settings.password_scrypt_n)
        _fail(ctx, email, None, "unknown_email")
        raise invalid
    if not security.verify_password(password, user["password_hash"]):
        _fail(ctx, email, user["id"], "bad_password")
        raise invalid
    if not user["is_active"]:
        _fail(ctx, email, user["id"], "inactive")
        raise invalid
    if company.status != "active":
        # Only revealed to someone who already knows the password.
        raise Forbidden("This company's account is suspended. Contact HydroCore support.", code="COMPANY_SUSPENDED")
    if _is_locked(user):
        # Only revealed to someone who already knows the password.
        security_service.record_event(ctx, "auth.login_locked_account", user_id=user["id"], resource="auth")
        raise Locked("This account is temporarily locked after repeated failed sign-ins. Try again later.")

    mfa_used = False
    if user["mfa_enabled"]:
        if not otp:
            raise MfaRequired("Enter the 6-digit code from your authenticator app")
        secret = security.SecretBox(ctx.settings.mfa_encryption_key).decrypt(user["mfa_secret_enc"])
        if not security.verify_totp(secret, otp):
            _fail(ctx, email, user["id"], "bad_mfa_code")
            raise Unauthorized("The authentication code is incorrect", code="INVALID_MFA_CODE")
        mfa_used = True

    with transaction(ctx.conn):
        prior_failures = sessions_repo.failures_since(
            ctx.conn, user["id"], ago_iso(minutes=ctx.settings.login_window_minutes))
        now = now_iso()
        sessions_repo.record_login_attempt(ctx.conn, email=email, user_id=user["id"], ip=ctx.meta.ip,
                                           success=True, reason=None, now=now)
        users_repo.set_fields(ctx.conn, user["id"], {"last_login_at": now})
        family_id = uuid.uuid4().hex
        sessions_repo.create_family(ctx.conn, family_id=family_id, user_id=user["id"], mfa=mfa_used,
                                    ip=ctx.meta.ip, user_agent=ctx.meta.user_agent, now=now)
        pair = _issue(ctx, user["id"], family_id, mfa_used)
        security_service.record_event(ctx, "auth.login_succeeded", user_id=user["id"], resource="auth",
                                      details={"prior_failures": prior_failures, "mfa": mfa_used})
    return pair


def refresh(ctx: Ctx, refresh_token: str) -> TokenPair:
    invalid = Unauthorized("Session expired. Sign in again.", code="INVALID_REFRESH_TOKEN")
    prefix, dot, _rest = refresh_token.partition(".")
    company_id = int(prefix) if dot and prefix.isdigit() and len(prefix) <= 9 else tenancy.HOME_ID
    company = tenancy.get_company(ctx.conn, ctx.settings, company_id)
    if company is None or company.status != "active":
        raise invalid
    tenancy.activate(ctx, company)
    token = sessions_repo.find_refresh_token(ctx.conn, security.hash_token(refresh_token))
    if token is None:
        security_service.record_event(ctx, "auth.invalid_refresh", resource="auth")
        raise invalid
    if token["used_at"] is not None:
        # The same refresh token was exchanged twice: assume theft and end every session for the user.
        with transaction(ctx.conn):
            sessions_repo.revoke_family(ctx.conn, token["family_id"], "refresh_token_reuse", now_iso())
            security_service.record_event(ctx, "auth.refresh_reuse", user_id=token["user_id"], resource="auth",
                                          details={"family_id": token["family_id"]})
        raise invalid
    if token["revoked_at"] is not None or parse_iso(token["expires_at"]) <= utcnow():
        raise invalid
    with transaction(ctx.conn):
        if not sessions_repo.mark_used(ctx.conn, token["id"], now_iso()):
            raise invalid
        user = users_repo.get(ctx.conn, token["user_id"])
        if user is None or not user["is_active"] or _is_locked(user):
            sessions_repo.revoke_family(ctx.conn, token["family_id"], "account_unavailable", now_iso())
            raise invalid
        return _issue(ctx, token["user_id"], token["family_id"], bool(token["mfa"]))


def logout(ctx: Ctx) -> None:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        sessions_repo.revoke_family(ctx.conn, principal.session_id, "logout", now_iso())


def resolve_principal(ctx: Ctx, bearer_token: str) -> Principal:
    unauthenticated = Unauthorized("Authentication required")
    try:
        claims = security.decode_access_token(bearer_token, secret=ctx.settings.jwt_secret,
                                              issuer=ctx.settings.jwt_issuer)
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("Access token expired", code="TOKEN_EXPIRED") from exc
    except jwt.PyJWTError as exc:
        security_service.record_event(ctx, "auth.invalid_token", resource="auth", details={"error": type(exc).__name__})
        raise unauthenticated from exc
    company = tenancy.get_company(ctx.conn, ctx.settings, claims.company_id)
    if company is None:
        raise unauthenticated
    if company.status != "active":
        raise tenancy.CompanySuspended("This company's account is suspended. Contact HydroCore support.")
    tenancy.activate(ctx, company)
    family = sessions_repo.get_family(ctx.conn, claims.session_id)
    if family is None or family["revoked_at"] is not None or family["user_id"] != claims.user_id:
        raise Unauthorized("Session has ended. Sign in again.", code="SESSION_REVOKED")
    user = users_repo.get(ctx.conn, claims.user_id)
    if user is None or not user["is_active"]:
        raise unauthenticated
    permissions = frozenset(users_repo.permissions_for_role(ctx.conn, user["role_id"]))
    if not company.is_home:
        permissions = frozenset(p for p in permissions if p not in PLATFORM_ONLY)
    else:  # the platform owner runs the service; the owner's own workspace never pays
        permissions = frozenset(p for p in permissions if p != "subscription:manage")
    return Principal(
        user_id=user["id"], email=user["email"], role=user["role"], permissions=permissions,
        session_id=family["id"], mfa=bool(family["mfa"]), company_id=company.id, is_platform=company.is_home,
    )


# ---------------- MFA ----------------

def start_mfa_enrollment(ctx: Ctx) -> dict[str, str]:
    principal = ctx.require_principal()
    user = users_repo.get(ctx.conn, principal.user_id)
    assert user is not None
    if user["mfa_enabled"]:
        raise BusinessRuleError("Two-factor authentication is already on", code="MFA_ALREADY_ENABLED")
    secret = security.new_totp_secret()
    with transaction(ctx.conn):
        users_repo.set_fields(ctx.conn, principal.user_id, {
            "mfa_secret_enc": security.SecretBox(ctx.settings.mfa_encryption_key).encrypt(secret),
            "updated_at": now_iso(),
        })
    return {"secret": secret, "otpauth_uri": security.totp_uri(secret, user["email"])}


def confirm_mfa_enrollment(ctx: Ctx, code: str) -> None:
    principal = ctx.require_principal()
    user = users_repo.get(ctx.conn, principal.user_id)
    assert user is not None
    if user["mfa_enabled"]:
        raise BusinessRuleError("Two-factor authentication is already on", code="MFA_ALREADY_ENABLED")
    if not user["mfa_secret_enc"]:
        raise BusinessRuleError("Start enrollment first", code="MFA_NOT_STARTED")
    secret = security.SecretBox(ctx.settings.mfa_encryption_key).decrypt(user["mfa_secret_enc"])
    if not security.verify_totp(secret, code):
        raise BusinessRuleError("The authentication code is incorrect", code="INVALID_MFA_CODE")
    with transaction(ctx.conn):
        users_repo.set_fields(ctx.conn, principal.user_id, {"mfa_enabled": 1, "updated_at": now_iso()})
        # The current session has just proven possession of the second factor.
        ctx.conn.execute("UPDATE session_families SET mfa = 1 WHERE id = ?", (principal.session_id,))
        audit_service.record(ctx, "auth.mfa_enabled", "user", principal.user_id)
        security_service.record_event(ctx, "auth.mfa_enabled", user_id=principal.user_id, resource="auth")


def change_password(ctx: Ctx, current_password: str, new_password: str) -> None:
    principal = ctx.require_principal()
    user = users_repo.get(ctx.conn, principal.user_id)
    assert user is not None
    if not security.verify_password(current_password, user["password_hash"]):
        raise Unauthorized("Current password is incorrect", code="INVALID_CREDENTIALS")
    if current_password == new_password:
        raise BusinessRuleError("The new password must be different", code="PASSWORD_REUSED")
    with transaction(ctx.conn):
        users_repo.set_fields(ctx.conn, principal.user_id, {
            "password_hash": security.hash_password(new_password, ctx.settings.password_scrypt_n),
            "updated_at": now_iso(),
        })
        # Sign out every other session; keep the one that made the change.
        ctx.conn.execute(
            "UPDATE session_families SET revoked_at = ?, revoke_reason = 'password_changed' "
            "WHERE user_id = ? AND id <> ? AND revoked_at IS NULL",
            (now_iso(), principal.user_id, principal.session_id))
        audit_service.record(ctx, "auth.password_changed", "user", principal.user_id)
        security_service.record_event(ctx, "auth.password_changed", user_id=principal.user_id, resource="auth")
