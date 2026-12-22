"""Staff accounts and roles."""

from __future__ import annotations

from typing import Any

from app.core import security, tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, NotFound
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.repositories.base import Row
from app.services import audit_service, security_service, subscription_service


def _get_or_404(ctx: Ctx, user_id: int) -> Row:
    user = users_repo.get(ctx.conn, user_id)
    if user is None:
        raise NotFound("User not found")
    return user


def _role_or_422(ctx: Ctx, role: str) -> Row:
    found = users_repo.role_by_name(ctx.conn, role)
    if found is None:
        raise BusinessRuleError(f"Unknown role: {role}", code="UNKNOWN_ROLE")
    return found


def _enforce_plan_limit(ctx: Ctx) -> None:
    """A paid plan allows a fixed number of active staff accounts, counting the administrator."""
    limit = subscription_service.plan_user_limit(ctx)
    if limit is not None and int(ctx.conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]) >= limit:
        raise BusinessRuleError(f"Your plan allows {limit} staff accounts. Choose a bigger plan to add more.",
                                code="PLAN_USER_LIMIT")


def create_user(ctx: Ctx, *, email: str, full_name: str, password: str, role: str,
                department: str | None) -> Row:
    role_row = _role_or_422(ctx, role)
    password_hash = security.hash_password(password, ctx.settings.password_scrypt_n)
    _enforce_plan_limit(ctx)
    with transaction(ctx.conn):
        if users_repo.get_by_email(ctx.conn, email) is not None:
            raise Conflict("A user with this email already exists", code="EMAIL_TAKEN")
        tenancy.claim_email(ctx, email, ctx.company_id)
        now = now_iso()
        user_id = users_repo.create(ctx.conn, {
            "email": email, "full_name": full_name, "password_hash": password_hash, "role_id": role_row["id"],
            "department": department, "created_at": now, "updated_at": now,
        })
        audit_service.record(ctx, "user.created", "user", user_id,
                             after={"email": email, "role": role, "department": department})
        security_service.record_event(ctx, "user.created", user_id=user_id, resource="users",
                                      details={"role": role, "created_by": ctx.actor_id})
    return _get_or_404(ctx, user_id)


def get_user(ctx: Ctx, user_id: int) -> Row:
    user = _get_or_404(ctx, user_id)
    user["login_history"] = sessions_repo.login_history(ctx.conn, user_id, 20)
    user["active_sessions"] = sessions_repo.active_sessions(ctx.conn, user_id)
    return user


def update_user(ctx: Ctx, user_id: int, changes: dict[str, Any]) -> Row:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        user = _get_or_404(ctx, user_id)
        updates: dict[str, Any] = {}
        events: list[tuple[str, dict[str, Any]]] = []

        if "full_name" in changes:
            updates["full_name"] = changes["full_name"]
        if "department" in changes:
            updates["department"] = changes["department"]

        if "role" in changes and changes["role"] != user["role"]:
            if user_id == principal.user_id:
                raise BusinessRuleError("You cannot change your own role", code="SELF_ROLE_CHANGE")
            role_row = _role_or_422(ctx, changes["role"])
            if user["role"] == "admin" and users_repo.count_active_admins(ctx.conn) <= 1:
                raise BusinessRuleError("The last active administrator cannot be demoted", code="LAST_ADMIN")
            updates["role_id"] = role_row["id"]
            events.append(("user.role_changed", {"old_role": user["role"], "new_role": changes["role"],
                                                 "changed_by": principal.user_id}))

        if "is_active" in changes and bool(changes["is_active"]) != bool(user["is_active"]):
            if user_id == principal.user_id:
                raise BusinessRuleError("You cannot deactivate your own account", code="SELF_DEACTIVATION")
            if not changes["is_active"] and user["role"] == "admin" and users_repo.count_active_admins(ctx.conn) <= 1:
                raise BusinessRuleError("The last active administrator cannot be deactivated", code="LAST_ADMIN")
            if changes["is_active"]:
                _enforce_plan_limit(ctx)  # reactivating someone adds to the headcount too
            updates["is_active"] = int(bool(changes["is_active"]))
            events.append(("user.deactivated" if not changes["is_active"] else "user.reactivated",
                           {"changed_by": principal.user_id}))

        if not updates:
            return get_user(ctx, user_id)
        updates["updated_at"] = now_iso()
        users_repo.set_fields(ctx.conn, user_id, updates)

        if "role_id" in updates or updates.get("is_active") == 0:
            # New permissions take effect on next sign-in; a deactivated account loses access now.
            sessions_repo.revoke_all_for_user(ctx.conn, user_id, "account_changed", now_iso())

        audit_service.record(ctx, "user.updated", "user", user_id,
                             before={k: user.get(k) for k in ("full_name", "department", "role", "is_active")},
                             after={**{k: v for k, v in changes.items()}})
        for event_type, details in events:
            security_service.record_event(ctx, event_type, user_id=user_id, resource="users", details=details)
    return get_user(ctx, user_id)


def reset_password(ctx: Ctx, user_id: int, new_password: str) -> None:
    with transaction(ctx.conn):
        _get_or_404(ctx, user_id)
        users_repo.set_fields(ctx.conn, user_id, {
            "password_hash": security.hash_password(new_password, ctx.settings.password_scrypt_n),
            "locked_until": None, "updated_at": now_iso(),
        })
        sessions_repo.revoke_all_for_user(ctx.conn, user_id, "password_reset", now_iso())
        audit_service.record(ctx, "user.password_reset", "user", user_id)
        security_service.record_event(ctx, "user.password_reset", user_id=user_id, resource="users",
                                      details={"reset_by": ctx.actor_id})


def list_users(ctx: Ctx, **filters: Any) -> tuple[list[Row], int]:
    return users_repo.list_users(ctx.conn, **filters)


def list_roles(ctx: Ctx) -> list[Row]:
    return users_repo.list_roles(ctx.conn)
