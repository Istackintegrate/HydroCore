from __future__ import annotations

import sqlite3

from app.repositories.base import Row, insert, paginate


def add(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "audit_logs", values)


def list_logs(conn: sqlite3.Connection, *, page: int, page_size: int, entity: str | None,
              entity_id: str | None, actor_id: int | None, since: str | None,
              until: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("entity = ?", entity), ("entity_id = ?", entity_id), ("actor_id = ?", actor_id),
                          ("created_at >= ?", since), ("created_at < ?", until)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="id, actor_id, action, entity, entity_id, before_json, after_json, "
                                 "request_id, ip, created_at",
                    from_where=f"FROM audit_logs WHERE {' AND '.join(where)}", params=params,
                    order_by="id DESC", page=page, page_size=page_size)
