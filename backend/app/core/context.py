"""The context every service call receives, so services never touch Flask objects."""

from __future__ import annotations

from app.core.db import Conn
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import Forbidden
from app.core.ratelimit import SlidingWindowLimiter


@dataclass(frozen=True)
class Principal:
    user_id: int
    email: str
    role: str
    permissions: frozenset[str]
    session_id: str
    mfa: bool
    company_id: int = 1
    is_platform: bool = False

    def can(self, permission: str) -> bool:
        return permission in self.permissions


@dataclass(frozen=True)
class RequestMeta:
    request_id: str | None = None
    ip: str | None = None
    user_agent: str | None = None


@dataclass
class Ctx:
    conn: Conn
    settings: Settings
    limiter: SlidingWindowLimiter
    meta: RequestMeta
    principal: Principal | None = None
    company_id: int = 1

    @property
    def actor_id(self) -> int | None:
        return self.principal.user_id if self.principal else None

    def require_principal(self) -> Principal:
        if self.principal is None:
            raise Forbidden("Authentication required")
        return self.principal
