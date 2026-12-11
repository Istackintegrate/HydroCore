"""Audit trail. Called inside the same transaction as the change it records."""

from __future__ import annotations

import json
from typing import Any

from app.core.clock import now_iso
from app.core.context import Ctx
from app.repositories import audit as audit_repo

_REDACT = ("password", "secret", "token", "hash")


def _clean(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: ("[redacted]" if any(m in k.lower() for m in _REDACT) else _clean(v)) for k, v in data.items()}
    if isinstance(data, list):
        return [_clean(v) for v in data]
    return data


def list_logs(ctx: Ctx, **filters: Any) -> tuple[list[dict[str, Any]], int]:
    return audit_repo.list_logs(ctx.conn, **filters)


def record(ctx: Ctx, action: str, entity: str, entity_id: int | str | None, *,
           before: dict[str, Any] | None = None, after: dict[str, Any] | None = None) -> None:
    audit_repo.add(ctx.conn, {
        "actor_id": ctx.actor_id,
        "action": action,
        "entity": entity,
        "entity_id": None if entity_id is None else str(entity_id),
        "before_json": json.dumps(_clean(before), default=str) if before is not None else None,
        "after_json": json.dumps(_clean(after), default=str) if after is not None else None,
        "request_id": ctx.meta.request_id,
        "ip": ctx.meta.ip,
        "created_at": now_iso(),
    })
