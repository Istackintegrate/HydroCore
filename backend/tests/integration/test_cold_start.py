"""Several serverless instances start at once against a database that is not set up yet."""

from __future__ import annotations

import threading

from app.core.config import Settings
from app.core.db import connect
from app.core.migrate import migrate
from app.core.tenancy import ensure_platform


def test_simultaneous_cold_starts_neither_deadlock_nor_fail(settings: Settings) -> None:
    admin = connect(settings.database_url)
    admin.raw.execute(f'CREATE SCHEMA "{settings.db_schema}"')
    admin.close()

    errors: list[BaseException] = []
    barrier = threading.Barrier(4)

    def start() -> None:
        try:
            conn = connect(settings.database_url, settings.db_schema)
            try:
                barrier.wait(timeout=10)
                migrate(conn)
                ensure_platform(conn, settings)
            finally:
                conn.close()
        except BaseException as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=start) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "a cold start hung"
    assert errors == []

    conn = connect(settings.database_url, settings.db_schema)
    try:
        assert conn.execute(f'SELECT COUNT(*) FROM "{settings.platform_schema}".companies WHERE is_home').fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM roles WHERE name = 'admin'").fetchone()[0] == 1
    finally:
        conn.close()
