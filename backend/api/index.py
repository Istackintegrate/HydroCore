"""Vercel serverless entry point. Vercel's Python runtime serves the WSGI `app` found here."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.core.db import connect  # noqa: E402
from app.core.migrate import migrate  # noqa: E402
from app.core.bootstrap import bootstrap_admin  # noqa: E402
from app.core.config import load_settings  # noqa: E402
from app.core.tenancy import ensure_platform  # noqa: E402

_settings = load_settings()
# Apply any pending migrations on cold start (guarded by an advisory lock, safe if several start at once).
_conn = connect(_settings.database_url, _settings.db_schema)
try:
    migrate(_conn)
    bootstrap_admin(_conn, _settings)  # no-op unless BOOTSTRAP_ADMIN_* are set and no users exist
    try:
        ensure_platform(_conn, _settings)  # company list and email directory; registers the home company
    except Exception:  # never take the whole API down for the company tables; the error is in the logs
        import logging

        logging.getLogger("app.startup").exception("ensure_platform failed")
finally:
    _conn.close()

app = create_app(_settings)
