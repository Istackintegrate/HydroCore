"""In-app notifications. Email delivery is an optional adapter, not wired until SMTP is configured."""

from __future__ import annotations

from app.core.clock import ago_iso, now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import NotFound
from app.repositories import notifications as repo
from app.repositories import users as users_repo
from app.repositories.base import Row


def notify_permission_holders(ctx: Ctx, permission: str, *, kind: str, severity: str, title: str,
                              body: str, link: str, dedupe_minutes: int = 0) -> int:
    """Notify every active user holding `permission`. Returns how many notifications were created."""
    created = 0
    since = ago_iso(minutes=dedupe_minutes) if dedupe_minutes else None
    for user_id in users_repo.user_ids_with_permission(ctx.conn, permission):
        if since and repo.recent_exists(ctx.conn, user_id, kind, link, since):
            continue
        repo.add(ctx.conn, {"user_id": user_id, "kind": kind, "severity": severity, "title": title[:200],
                            "body": body[:2000], "link": link, "created_at": now_iso()})
        created += 1
    return created


def list_mine(ctx: Ctx, *, unread_only: bool, page: int, page_size: int) -> tuple[list[Row], int, int]:
    principal = ctx.require_principal()
    items, total = repo.list_for_user(ctx.conn, principal.user_id, unread_only=unread_only,
                                      page=page, page_size=page_size)
    return items, total, repo.unread_count(ctx.conn, principal.user_id)


def mark_read(ctx: Ctx, notification_id: int) -> None:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        # Ownership is part of the lookup: another user's notification is reported as not found.
        if repo.get_owned(ctx.conn, notification_id, principal.user_id) is None:
            raise NotFound("Notification not found")
        repo.mark_read(ctx.conn, notification_id, now_iso())


def mark_all_read(ctx: Ctx) -> int:
    principal = ctx.require_principal()
    with transaction(ctx.conn):
        return repo.mark_all_read(ctx.conn, principal.user_id, now_iso())
