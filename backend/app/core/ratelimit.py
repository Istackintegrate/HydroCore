"""In-process sliding-window rate limiter.

It is correct for a single process. Running several workers needs a shared store (Redis),
which is listed as a deployment follow-up in the README.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._blocked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int, now: float | None = None) -> tuple[bool, int]:
        """Record one hit. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            blocked = self._blocked_until.get(key)
            if blocked is not None:
                if blocked > now:
                    return False, max(1, int(blocked - now))
                del self._blocked_until[key]
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False, max(1, int(hits[0] + window_seconds - now))
            hits.append(now)
            return True, 0

    def block(self, key: str, seconds: int, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            self._blocked_until[key] = now + seconds

    def is_blocked(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            until = self._blocked_until.get(key)
            return until is not None and until > now

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._blocked_until.clear()
