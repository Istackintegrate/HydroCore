from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from app.api import auth, health, security, users

    for bp in (health.bp, auth.bp, users.bp, security.bp, security.notifications_bp, security.audit_bp):
        app.register_blueprint(bp)
