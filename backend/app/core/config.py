"""Application settings, loaded once from environment variables and validated at startup."""

from __future__ import annotations

import os
from collections.abc import Mapping
import re
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid. The app refuses to start."""


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    jwt_secret: str
    jwt_issuer: str
    access_token_minutes: int
    refresh_token_days: int
    mfa_encryption_key: str
    require_mfa_for_privileged: bool
    cors_origins: tuple[str, ...]
    password_scrypt_n: int
    login_max_failures: int
    login_window_minutes: int
    lockout_minutes: int
    login_rate_limit_per_minute: int
    large_adjustment_value_kobo: int
    business_hours_start: int
    business_hours_end: int
    business_utc_offset_hours: int
    anthropic_api_key: str | None = None
    assistant_model: str = "claude-sonnet-5-5"
    assistant_timeout_seconds: int = 30
    trusted_proxy_count: int = 0
    db_schema: str | None = None
    # One-time first-admin setup. The password is kept out of repr() so it never reaches logs.
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = field(default=None, repr=False)
    # Recovery switch: set to "true" together with the two variables above to give that admin a new password.
    bootstrap_reset_password: bool = False
    # Multi-company: platform bookkeeping schema and the name shown for the original (home) company.
    platform_schema: str = "platform"
    home_company_name: str = "Istack Integrated Solutions"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


def _int(env: Mapping[str, str], name: str, default: int, minimum: int, maximum: int) -> int:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}")
    return value


def _bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    if raw.lower() in {"1", "true", "yes"}:
        return True
    if raw.lower() in {"0", "false", "no"}:
        return False
    raise ConfigError(f"{name} must be true or false")


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env

    app_env = env.get("APP_ENV", "development")
    if app_env not in {"development", "test", "production"}:
        raise ConfigError("APP_ENV must be development, test or production")

    jwt_secret = env.get("JWT_SECRET", "")
    if len(jwt_secret) < 32:
        raise ConfigError("JWT_SECRET is required and must be at least 32 characters")

    mfa_key = env.get("MFA_ENCRYPTION_KEY", "")
    if not mfa_key:
        raise ConfigError("MFA_ENCRYPTION_KEY is required (generate with: python -m app.cli gen-key)")

    database_url = env.get("DATABASE_URL", "")
    if not database_url.startswith(("postgres://", "postgresql://")):
        raise ConfigError("DATABASE_URL is required and must be a PostgreSQL connection string")

    origins = tuple(o.strip() for o in env.get("CORS_ORIGINS", "").split(",") if o.strip())
    if "*" in origins:
        raise ConfigError("CORS_ORIGINS must list explicit origins; '*' is not allowed")

    scrypt_n = _int(env, "PASSWORD_SCRYPT_N", 2**15, 2**10, 2**20)
    if scrypt_n & (scrypt_n - 1):
        raise ConfigError("PASSWORD_SCRYPT_N must be a power of two")
    if app_env == "production" and scrypt_n < 2**15:
        raise ConfigError("PASSWORD_SCRYPT_N must be at least 32768 in production")

    start = _int(env, "BUSINESS_HOURS_START", 6, 0, 23)
    end = _int(env, "BUSINESS_HOURS_END", 20, 1, 24)
    if start >= end:
        raise ConfigError("BUSINESS_HOURS_START must be before BUSINESS_HOURS_END")

    platform_schema = env.get("PLATFORM_SCHEMA", "platform")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", platform_schema):
        raise ConfigError("PLATFORM_SCHEMA must be lowercase letters, digits and underscores")

    return Settings(
        env=app_env,
        database_url=database_url,
        jwt_secret=jwt_secret,
        jwt_issuer=env.get("JWT_ISSUER", "waterflow-ai"),
        access_token_minutes=_int(env, "ACCESS_TOKEN_MINUTES", 15, 1, 60),
        refresh_token_days=_int(env, "REFRESH_TOKEN_DAYS", 7, 1, 30),
        mfa_encryption_key=mfa_key,
        require_mfa_for_privileged=_bool(env, "REQUIRE_MFA_FOR_PRIVILEGED", True),
        cors_origins=origins,
        password_scrypt_n=scrypt_n,
        login_max_failures=_int(env, "LOGIN_MAX_FAILURES", 5, 3, 20),
        login_window_minutes=_int(env, "LOGIN_WINDOW_MINUTES", 15, 1, 1440),
        lockout_minutes=_int(env, "LOCKOUT_MINUTES", 15, 1, 1440),
        login_rate_limit_per_minute=_int(env, "LOGIN_RATE_LIMIT_PER_MINUTE", 10, 1, 1000),
        large_adjustment_value_kobo=_int(env, "LARGE_ADJUSTMENT_VALUE_KOBO", 50_000_00, 1, 10**12),
        business_hours_start=start,
        business_hours_end=end,
        business_utc_offset_hours=_int(env, "BUSINESS_UTC_OFFSET_HOURS", 1, -12, 14),
        anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
        assistant_model=env.get("ASSISTANT_MODEL", "claude-sonnet-5-5"),
        assistant_timeout_seconds=_int(env, "ASSISTANT_TIMEOUT_SECONDS", 30, 5, 120),
        trusted_proxy_count=_int(env, "TRUSTED_PROXY_COUNT", 0, 0, 5),
        db_schema=env.get("DB_SCHEMA") or None,
        bootstrap_admin_email=(env.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower() or None,
        bootstrap_admin_password=env.get("BOOTSTRAP_ADMIN_PASSWORD") or None,
        bootstrap_reset_password=(env.get("BOOTSTRAP_RESET_PASSWORD") or "").strip().lower() == "true",
        platform_schema=platform_schema,
        home_company_name=(env.get("HOME_COMPANY_NAME") or "Istack Integrated Solutions").strip()[:120],
    )
