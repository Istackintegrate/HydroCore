from __future__ import annotations

import sqlite3

from app.repositories.base import Row, insert, one, paginate, scalar


def add(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "notifications", values)


def list_for_user(conn: sqlite3.Connection, user_id: int, *, unread_only: bool, page: int,
                  page_size: int) -> tuple[list[Row], int]:
    where = "user_id = ?" + (" AND read_at IS NULL" if unread_only else "")
    return paginate(conn, select="id, kind, severity, title, body, link, read_at, created_at",
                    from_where=f"FROM notifications WHERE {where}", params=[user_id],
                    order_by="id DESC", page=page, page_size=page_size)


def unread_count(conn: sqlite3.Connection, user_id: int) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read_at IS NULL",
                      (user_id,)) or 0)


def get_owned(conn: sqlite3.Connection, notification_id: int, user_id: int) -> Row | None:
    return one(conn, "SELECT id, read_at FROM notifications WHERE id = ? AND user_id = ?",
               (notification_id, user_id))


def mark_read(conn: sqlite3.Connection, notification_id: int, now: str) -> None:
    conn.execute("UPDATE notifications SET read_at = ? WHERE id = ? AND read_at IS NULL", (now, notification_id))


def mark_all_read(conn: sqlite3.Connection, user_id: int, now: str) -> int:
    return conn.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL",
                        (now, user_id)).rowcount


def recent_exists(conn: sqlite3.Connection, user_id: int, kind: str, link: str, since: str) -> bool:
    return one(conn, "SELECT 1 AS x FROM notifications WHERE user_id = ? AND kind = ? AND link = ? "
                     "AND created_at >= ? LIMIT 1", (user_id, kind, link, since)) is not None
