from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import AUTHENTICATED, endpoint
from app.schemas.common import day_end_exclusive, day_start
from app.schemas.security import (AlertDetailOut, AlertPage, AlertQuery, AlertStatusIn, AuditPage, AuditQuery,
                                  CountOut, EventPage, EventQuery, NoteIn, NotificationPage, NotificationQuery,
                                  OverviewOut, RevokeSessionsIn)
from app.services import audit_service, notification_service, security_service

bp = Blueprint("security", __name__, url_prefix="/api/v1/security")
notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/v1/notifications")
audit_bp = Blueprint("audit", __name__, url_prefix="/api/v1/audit-logs")


@endpoint(bp, "/overview", permission="security:read", response=OverviewOut,
          summary="Security Command Centre status, derived from recorded events and open alerts")
def overview(ctx: Ctx) -> dict[str, Any]:
    return security_service.overview(ctx)


@endpoint(bp, "/events", permission="security:read", query=EventQuery, response=EventPage,
          summary="Security events, newest first")
def list_events(ctx: Ctx, query: EventQuery) -> dict[str, Any]:
    items, total = security_service.list_events(
        ctx, page=query.page, page_size=query.page_size, event_type=query.event_type, severity=query.severity,
        user_id=query.user_id, since=day_start(query.date_from), until=day_end_exclusive(query.date_to))
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/alerts", permission="security:read", query=AlertQuery, response=AlertPage,
          summary="Security alerts with risk level and investigation status")
def list_alerts(ctx: Ctx, query: AlertQuery) -> dict[str, Any]:
    items, total = security_service.list_alerts(
        ctx, page=query.page, page_size=query.page_size, status=query.status, risk_level=query.risk_level,
        since=day_start(query.date_from), until=day_end_exclusive(query.date_to))
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(bp, "/alerts/<int:alert_id>", permission="security:read", response=AlertDetailOut,
          summary="Alert with its events, automated actions, notes and timeline")
def get_alert(ctx: Ctx, alert_id: int) -> dict[str, Any]:
    return security_service.alert_detail(ctx, alert_id)


@endpoint(bp, "/alerts/<int:alert_id>/status", method="POST", permission="security:manage", body=AlertStatusIn,
          response=AlertDetailOut, summary="Move an alert to investigating, resolved, dismissed or back to open")
def change_status(ctx: Ctx, alert_id: int, body: AlertStatusIn) -> dict[str, Any]:
    return security_service.change_alert_status(ctx, alert_id, body.status, body.note)


@endpoint(bp, "/alerts/<int:alert_id>/notes", method="POST", permission="security:manage", body=NoteIn,
          response=AlertDetailOut, status=201, summary="Add an investigation note")
def add_note(ctx: Ctx, alert_id: int, body: NoteIn) -> dict[str, Any]:
    return security_service.add_note(ctx, alert_id, body.note)


@endpoint(bp, "/users/<int:user_id>/unlock", method="POST", permission="security:manage", status=204,
          summary="Lift a temporary sign-in lock")
def unlock(ctx: Ctx, user_id: int) -> None:
    security_service.unlock_account(ctx, user_id)


@endpoint(bp, "/users/<int:user_id>/revoke-sessions", method="POST", permission="security:manage",
          body=RevokeSessionsIn, response=CountOut, summary="Sign a user out of every session")
def revoke_sessions(ctx: Ctx, user_id: int, body: RevokeSessionsIn) -> dict[str, int]:
    return {"count": security_service.revoke_user_sessions(ctx, user_id, body.alert_id)}


@endpoint(notifications_bp, "", permission=AUTHENTICATED, query=NotificationQuery, response=NotificationPage,
          summary="Your notifications")
def my_notifications(ctx: Ctx, query: NotificationQuery) -> dict[str, Any]:
    items, total, unread = notification_service.list_mine(ctx, unread_only=query.unread_only,
                                                          page=query.page, page_size=query.page_size)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total, "unread": unread}


@endpoint(notifications_bp, "/<int:notification_id>/read", method="POST", permission=AUTHENTICATED, status=204,
          summary="Mark one of your notifications read")
def mark_read(ctx: Ctx, notification_id: int) -> None:
    notification_service.mark_read(ctx, notification_id)


@endpoint(notifications_bp, "/read-all", method="POST", permission=AUTHENTICATED, response=CountOut,
          summary="Mark all your notifications read")
def mark_all_read(ctx: Ctx) -> dict[str, int]:
    return {"count": notification_service.mark_all_read(ctx)}


@endpoint(audit_bp, "", permission="audit:read", query=AuditQuery, response=AuditPage,
          summary="Audit trail of changes, newest first")
def list_audit(ctx: Ctx, query: AuditQuery) -> dict[str, Any]:
    items, total = audit_service.list_logs(
        ctx, page=query.page, page_size=query.page_size, entity=query.entity, entity_id=query.entity_id,
        actor_id=query.actor_id, since=day_start(query.date_from), until=day_end_exclusive(query.date_to))
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}
