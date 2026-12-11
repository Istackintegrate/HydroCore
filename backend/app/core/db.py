"""PostgreSQL access (Neon-compatible): one connection per request, explicit transactions, parameterized queries only.

`Conn` keeps the small DB-API-like surface the repositories use (`execute`, `fetchone`, `fetchall`, `rowcount`),
writes parameters as `?` and returns rows that support both `row["col"]` and `row[0]`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import psycopg
from flask import current_app, g

# One advisory lock key serializes every write transaction, matching the single-writer behaviour the stock and
# numbering logic was designed around. Reads never take it.
WRITE_LOCK_KEY = 7_203_001


class DbRow(dict[str, Any]):
    """A dict that also answers `row[0]`, `row[1]` by column position."""

    __slots__ = ("_order",)

    def __init__(self, keys: list[str], values: list[Any]) -> None:
        super().__init__(zip(keys, values, strict=True))
        self._order = keys

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return super().__getitem__(self._order[key])
        return super().__getitem__(key)


def _row_factory(cursor: Any) -> Any:
    names = [c.name for c in cursor.description] if cursor.description else []

    def make(values: Any) -> DbRow:
        return DbRow(names, [int(v) if isinstance(v, Decimal) and v == v.to_integral_value() else
                             (float(v) if isinstance(v, Decimal) else v) for v in values])

    return make


def _translate(sql: str) -> str:
    """`?` placeholders to psycopg's `%s`; literal `%` (LIKE patterns written inline) is escaped."""
    out: list[str] = []
    in_quote = False
    for ch in sql:
        if ch == "'":
            in_quote = not in_quote
            out.append(ch)
        elif ch == "%":
            out.append("%%")
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


def _param(v: Any) -> Any:
    return int(v) if isinstance(v, bool) else v


class Cursor:
    def __init__(self, cur: psycopg.Cursor[Any]) -> None:
        self._cur = cur

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    def fetchone(self) -> DbRow | None:
        row: DbRow | None = self._cur.fetchone()
        return row

    def fetchall(self) -> list[DbRow]:
        rows: list[DbRow] = self._cur.fetchall()
        return rows

    def __iter__(self) -> Iterator[DbRow]:
        return iter(self.fetchall())


class Conn:
    def __init__(self, raw: psycopg.Connection[Any]) -> None:
        self.raw = raw
        self.in_transaction = False

    def execute(self, sql: str, params: Any = ()) -> Cursor:
        text = sql.strip()
        if text.upper() in {"BEGIN", "COMMIT", "ROLLBACK"}:
            raise RuntimeError("use transaction() for transaction control")
        cur = self.raw.cursor(row_factory=_row_factory)
        cur.execute(_translate(sql), [_param(p) for p in params] if params else None)
        return Cursor(cur)

    def executemany(self, sql: str, seq: Any) -> None:
        cur = self.raw.cursor()
        cur.executemany(_translate(sql), [[_param(p) for p in row] for row in seq])

    def script(self, sql: str) -> None:
        """Run several statements with no parameters (migrations)."""
        self.raw.execute(sql)  # type: ignore[arg-type]

    def begin(self) -> None:
        self.raw.execute("BEGIN")
        self.raw.execute("SELECT pg_advisory_xact_lock(%s)", [WRITE_LOCK_KEY])
        self.in_transaction = True

    def commit(self) -> None:
        self.raw.execute("COMMIT")
        self.in_transaction = False

    def rollback(self) -> None:
        if self.in_transaction:
            self.raw.execute("ROLLBACK")
        self.in_transaction = False

    def close(self) -> None:
        try:
            self.rollback()
        finally:
            self.raw.close()


def connect(url: str, schema: str | None = None) -> Conn:
    """Open an autocommit connection. `prepare_threshold=None` keeps it safe behind Neon's pooled endpoint."""
    raw: psycopg.Connection[Any] = psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=10)
    if schema:
        raw.execute(f'SET search_path TO "{schema}", public')
    return Conn(raw)


def get_conn() -> Conn:
    if "db" not in g:
        settings = current_app.config["SETTINGS"]
        g.db = connect(settings.database_url, settings.db_schema)
    conn: Conn = g.db
    return conn


def close_conn(_exc: BaseException | None = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def transaction(conn: Conn) -> Iterator[Conn]:
    """Take the global write lock up front, so stock checks and writes cannot interleave. Nested calls join."""
    if conn.in_transaction:
        yield conn
        return
    conn.begin()
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    conn.commit()


def row_to_dict(row: dict[str, Any] | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
