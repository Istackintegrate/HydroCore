"""WSGI entry point: `gunicorn wsgi:app` (or `flask --app wsgi run` for local development)."""

import sys

from app import create_app
from app.core.config import ConfigError

try:
    app = create_app()
except ConfigError as exc:  # fail fast with a clear message instead of a traceback
    sys.stderr.write(f"Configuration error: {exc}\n")
    raise SystemExit(2) from exc
