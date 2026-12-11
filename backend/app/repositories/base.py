"""Shared data-access helpers. All values travel as bound parameters; column names come from code-level allowlists."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

Row = dict[str, Any]


def one(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> Row | None:
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def all_rows(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> list[Row]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def scalar(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    return row[0] if row is not None else None


def insert(conn: sqlite3.Connection, table: str, values: Mapping[str, Any]) -> int:
    cols = list(values)
    _check_identifiers([table, *cols])
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
    cur = conn.execute(sql, [values[c] for c in cols])
    return int(cur.lastrowid or 0)


def update(conn: sqlite3.Connection, table: str, row_id: int | str, values: Mapping[str, Any],
           allowed: Iterable[str]) -> None:
    allowed_set = set(allowed)
    cols = [c for c in values if c in allowed_set]
    if not cols:
        return
    _check_identifiers([table, *cols])
    sql = f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ?"
    conn.execute(sql, [values[c] for c in cols] + [row_id])


def paginate(conn: sqlite3.Connection, *, select: str, from_where: str, params: Sequence[Any],
             order_by: str, page: int, page_size: int) -> tuple[list[Row], int]:
    total = int(scalar(conn, f"SELECT COUNT(*) {from_where}", params) or 0)
    rows = all_rows(
        conn,
        f"SELECT {select} {from_where} ORDER BY {order_by} LIMIT ? OFFSET ?",
        [*params, page_size, (page - 1) * page_size],
    )
    return rows, total


def next_number(conn: sqlite3.Connection, name: str, prefix: str, width: int = 6) -> str:
    """Gapless document numbers. Must run inside the caller's write transaction."""
    conn.execute(
        "INSERT INTO counters (name, value) VALUES (?, 1) "
        "ON CONFLICT(name) DO UPDATE SET value = value + 1",
        (name,),
    )
    value = int(scalar(conn, "SELECT value FROM counters WHERE name = ?", (name,)))
    return f"{prefix}-{value:0{width}d}"


def _check_identifiers(names: Iterable[str]) -> None:
    for name in names:
        if not name.replace("_", "").isalnum():
            raise ValueError(f"unsafe identifier: {name!r}")
