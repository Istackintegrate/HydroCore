from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.schemas.common import DateRangeQuery, OutModel, Page, PageQuery, StrictModel

RiskLevel = Literal["informational", "low", "medium", "high", "critical"]
AlertStatus = Literal["open", "investigating", "resolved", "dismissed"]


class EventQuery(DateRangeQuery):
    event_type: str | None = Field(None, max_length=60, pattern=r"^[a-z_.]+$")
    severity: RiskLevel | None = None
    user_id: int | None = Field(None, ge=1)


class AlertQuery(DateRangeQuery):
    status: AlertStatus | None = None
    risk_level: RiskLevel | None = None


class EventOut(OutModel):
    id: int
    event_type: str
    severity: str
    user_id: int | None
    ip: str | None
    resource: str | None
    details: dict[str, Any]
    created_at: str


class EventPage(Page[EventOut]):
    pass


class AlertOut(OutModel):
    id: int
    rule: str
    title: str
    reason: str
    recommended_action: str
    risk_score: int
    risk_level: str
    status: str
    affected_user_id: int | None
    resource: str | None
    created_at: str
    updated_at: str
    resolved_at: str | None
    resolved_by: int | None


class AlertPage(Page[AlertOut]):
    pass


class ActionOut(OutModel):
    id: int
    action: str
    target_user_id: int | None
    target_ip: str | None
    performed_by: int | None
    details: dict[str, Any]
    expires_at: str | None
    created_at: str


class NoteOut(OutModel):
    id: int
    author_id: int
    note: str
    created_at: str


class TimelineItem(OutModel):
    at: str
    kind: str
    summary: str


class AlertDetailOut(AlertOut):
    events: list[EventOut]
    actions: list[ActionOut]
    notes: list[NoteOut]
    timeline: list[TimelineItem]


class AlertStatusIn(StrictModel):
    status: AlertStatus
    note: str | None = Field(None, min_length=1, max_length=2000)


class NoteIn(StrictModel):
    note: str = Field(min_length=1, max_length=2000)


class RevokeSessionsIn(StrictModel):
    alert_id: int | None = Field(None, ge=1)


class OverviewOut(OutModel):
    status: Literal["normal", "monitoring", "suspicious", "high_risk", "critical"]
    open_alerts_by_level: dict[str, int]
    last_24h: dict[str, int]
    recent_actions: list[ActionOut]
    generated_at: str


class NotificationQuery(PageQuery):
    unread_only: bool = False


class NotificationOut(OutModel):
    id: int
    kind: str
    severity: str
    title: str
    body: str
    link: str | None
    read_at: str | None
    created_at: str


class NotificationPage(Page[NotificationOut]):
    unread: int


class AuditQuery(DateRangeQuery):
    entity: str | None = Field(None, max_length=40, pattern=r"^[a-z_]+$")
    entity_id: str | None = Field(None, max_length=40)
    actor_id: int | None = Field(None, ge=1)


class AuditOut(OutModel):
    id: int
    actor_id: int | None
    action: str
    entity: str
    entity_id: str | None
    before_json: str | None
    after_json: str | None
    request_id: str | None
    ip: str | None
    created_at: str


class AuditPage(Page[AuditOut]):
    pass


class CountOut(OutModel):
    count: int
