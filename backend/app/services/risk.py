"""Deterministic risk scoring and statistical anomaly detection. No external services involved."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import Settings

RISK_LEVELS: tuple[str, ...] = ("informational", "low", "medium", "high", "critical")

# Base score per detection rule, before context is applied.
BASE_SCORES: dict[str, int] = {
    "BRUTE_FORCE": 55,
    "IP_SPRAY": 55,
    "FAIL_THEN_SUCCESS": 45,
    "REFRESH_TOKEN_REUSE": 85,
    "AUTHZ_DENIED_BURST": 45,
    "PRIVILEGE_CHANGE": 35,
    "PRIVILEGE_ESCALATION": 60,
    "LARGE_STOCK_ADJUSTMENT": 55,
    "ANOMALOUS_STOCK_ADJUSTMENT": 40,
    "OFF_HOURS_LARGE_PAYMENT": 40,
    "RATE_LIMIT_ABUSE": 30,
    "ACCOUNT_DEACTIVATED": 20,
}

RESOURCE_SENSITIVITY: dict[str, int] = {
    "security": 20, "users": 15, "finance": 15, "payments": 15, "inventory": 10, "auth": 5,
}


@dataclass(frozen=True)
class RiskFactors:
    rule: str
    frequency: int = 1
    resource: str | None = None
    off_hours: bool = False
    authorized: bool = True
    actor_privileged: bool = False
    prior_alerts_30d: int = 0


def score(factors: RiskFactors) -> int:
    value = BASE_SCORES.get(factors.rule, 25)
    value += min(20, max(0, factors.frequency - 1) * 3)
    value += RESOURCE_SENSITIVITY.get(factors.resource or "", 0)
    if factors.off_hours:
        value += 10
    if not factors.authorized:
        value += 10
    if factors.actor_privileged:
        value += 5
    value += min(10, factors.prior_alerts_30d * 5)
    return max(0, min(100, value))


def level_for(score_value: int) -> str:
    if score_value >= 80:
        return "critical"
    if score_value >= 60:
        return "high"
    if score_value >= 40:
        return "medium"
    if score_value >= 20:
        return "low"
    return "informational"


def is_off_hours(moment_utc: datetime, settings: Settings) -> bool:
    local = moment_utc + timedelta(hours=settings.business_utc_offset_hours)
    return not settings.business_hours_start <= local.hour < settings.business_hours_end


def z_score(value: float, history: list[int], min_samples: int = 5) -> float | None:
    """How unusual `value` is against history. None when there is too little history to judge."""
    if len(history) < min_samples:
        return None
    mean = sum(history) / len(history)
    variance = sum((h - mean) ** 2 for h in history) / len(history)
    # A floor on spread so a perfectly uniform history does not flag every tiny deviation.
    std = max(math.sqrt(variance), mean * 0.1, 1.0)
    return (value - mean) / std
