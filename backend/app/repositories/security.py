from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar, update


def add_event(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "security_events", values)


def count_events(conn: sqlite3.Connection, *, event_type: str, since: str, user_id: int | None = None,
                 ip: str | None = None) -> int:
    sql = "SELECT COUNT(*) FROM security_events WHERE event_type = ? AND created_at >= ?"
    params: list[object] = [event_type, since]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    if ip is not None:
        sql += " AND ip = ?"
        params.append(ip)
    return int(scalar(conn, sql, params) or 0)


def list_events(conn: sqlite3.Connection, *, page: int, page_size: int, event_type: str | None,
                severity: str | None, user_id: int | None, since: str | None,
                until: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("event_type = ?", event_type), ("severity = ?", severity), ("user_id = ?", user_id),
                          ("created_at >= ?", since), ("created_at < ?", until)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="id, event_type, severity, user_id, ip, resource, details_json, request_id, created_at",
                    from_where=f"FROM security_events WHERE {' AND '.join(where)}", params=params,
                    order_by="id DESC", page=page, page_size=page_size)


def find_open_alert(conn: sqlite3.Connection, dedupe_key: str, since: str) -> Row | None:
    return one(conn, "SELECT * FROM security_alerts WHERE dedupe_key = ? AND status IN ('open','investigating') "
                     "AND created_at >= ? ORDER BY id DESC LIMIT 1", (dedupe_key, since))


def add_alert(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "security_alerts", values)


def update_alert(conn: sqlite3.Connection, alert_id: int, values: dict[str, object]) -> None:
    update(conn, "security_alerts", alert_id, values,
           {"status", "risk_score", "risk_level", "updated_at", "resolved_at", "resolved_by", "reason"})


def link_event(conn: sqlite3.Connection, alert_id: int, event_id: int) -> None:
    conn.execute("INSERT OR IGNORE INTO security_alert_events (alert_id, event_id) VALUES (?, ?)", (alert_id, event_id))


def get_alert(conn: sqlite3.Connection, alert_id: int) -> Row | None:
    return one(conn, "SELECT * FROM security_alerts WHERE id = ?", (alert_id,))


def list_alerts(conn: sqlite3.Connection, *, page: int, page_size: int, status: str | None,
                risk_level: str | None, since: str | None, until: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    for clause, value in (("status = ?", status), ("risk_level = ?", risk_level),
                          ("created_at >= ?", since), ("created_at < ?", until)):
        if value is not None:
            where.append(clause)
            params.append(value)
    return paginate(conn, select="*", from_where=f"FROM security_alerts WHERE {' AND '.join(where)}",
                    params=params, order_by="id DESC", page=page, page_size=page_size)


def alert_events(conn: sqlite3.Connection, alert_id: int) -> list[Row]:
    return all_rows(conn, """
        SELECT e.id, e.event_type, e.severity, e.user_id, e.ip, e.resource, e.details_json, e.created_at
        FROM security_alert_events ae JOIN security_events e ON e.id = ae.event_id
        WHERE ae.alert_id = ? ORDER BY e.id""", (alert_id,))


def alert_notes(conn: sqlite3.Connection, alert_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, author_id, note, created_at FROM security_alert_notes "
                          "WHERE alert_id = ? ORDER BY id", (alert_id,))


def add_note(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "security_alert_notes", values)


def add_action(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "security_actions", values)


def alert_actions(conn: sqlite3.Connection, alert_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, action, target_user_id, target_ip, performed_by, details_json, "
                          "expires_at, created_at FROM security_actions WHERE alert_id = ? ORDER BY id", (alert_id,))


def recent_actions(conn: sqlite3.Connection, limit: int) -> list[Row]:
    return all_rows(conn, "SELECT id, alert_id, action, target_user_id, target_ip, performed_by, details_json, "
                          "expires_at, created_at FROM security_actions ORDER BY id DESC LIMIT ?", (limit,))


def event_counts_by_type(conn: sqlite3.Connection, since: str) -> dict[str, int]:
    rows = all_rows(conn, "SELECT event_type, COUNT(*) AS n FROM security_events WHERE created_at >= ? "
                          "GROUP BY event_type", (since,))
    return {r["event_type"]: r["n"] for r in rows}


def open_alert_counts_by_level(conn: sqlite3.Connection) -> dict[str, int]:
    rows = all_rows(conn, "SELECT risk_level, COUNT(*) AS n FROM security_alerts "
                          "WHERE status IN ('open','investigating') GROUP BY risk_level")
    return {r["risk_level"]: r["n"] for r in rows}


def historical_adjustment_magnitudes(conn: sqlite3.Connection, material_id: int, limit: int = 100) -> list[int]:
    rows = all_rows(conn, "SELECT ABS(quantity) AS q FROM material_movements WHERE material_id = ? "
                          "AND movement_type IN ('adjustment','damage') ORDER BY id DESC LIMIT ?",
                    (material_id, limit))
    return [r["q"] for r in rows]
