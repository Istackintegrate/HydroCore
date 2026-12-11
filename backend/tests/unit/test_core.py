from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import jwt
import pytest

from app.core import security
from app.core.config import ConfigError, load_settings
from app.core.ratelimit import SlidingWindowLimiter
from app.services import risk
from tests.conftest import make_settings

VALID_ENV = {
    "DATABASE_URL": "postgresql://u:p@localhost:5432/db",
    "JWT_SECRET": "x" * 40,
    "MFA_ENCRYPTION_KEY": "k",
}


class TestConfig:
    def test_missing_jwt_secret_fails_fast(self) -> None:
        with pytest.raises(ConfigError, match="JWT_SECRET"):
            load_settings({**VALID_ENV, "JWT_SECRET": "short"})

    def test_wildcard_cors_is_rejected(self) -> None:
        with pytest.raises(ConfigError, match="CORS"):
            load_settings({**VALID_ENV, "CORS_ORIGINS": "*"})

    def test_weak_scrypt_cost_rejected_in_production(self) -> None:
        with pytest.raises(ConfigError, match="SCRYPT"):
            load_settings({**VALID_ENV, "APP_ENV": "production", "PASSWORD_SCRYPT_N": "1024"})

    def test_non_integer_setting_rejected(self) -> None:
        with pytest.raises(ConfigError, match="ACCESS_TOKEN_MINUTES"):
            load_settings({**VALID_ENV, "ACCESS_TOKEN_MINUTES": "abc"})

    def test_defaults_load(self) -> None:
        s = load_settings(VALID_ENV)
        assert s.access_token_minutes == 15 and s.require_mfa_for_privileged is True


class TestPasswords:
    def test_hash_verifies_and_rejects_wrong_password(self) -> None:
        encoded = security.hash_password("Secret-password-1", 1024)
        assert encoded.startswith("scrypt$")
        assert "Secret-password-1" not in encoded
        assert security.verify_password("Secret-password-1", encoded)
        assert not security.verify_password("Secret-password-2", encoded)

    def test_same_password_gets_different_salts(self) -> None:
        assert security.hash_password("Same-password-1", 1024) != security.hash_password("Same-password-1", 1024)

    def test_malformed_hash_is_rejected_not_raised(self) -> None:
        assert not security.verify_password("anything", "not-a-hash")


class TestTokens:
    def test_access_token_round_trip(self) -> None:
        token = security.create_access_token(user_id=7, session_id="s1", mfa=True, secret="k" * 40,
                                             issuer="iss", minutes=5)
        claims = security.decode_access_token(token, secret="k" * 40, issuer="iss")
        assert (claims.user_id, claims.session_id, claims.mfa) == (7, "s1", True)

    def test_wrong_secret_rejected(self) -> None:
        token = security.create_access_token(user_id=1, session_id="s", mfa=False, secret="a" * 40,
                                             issuer="iss", minutes=5)
        with pytest.raises(jwt.PyJWTError):
            security.decode_access_token(token, secret="b" * 40, issuer="iss")

    def test_none_algorithm_rejected(self) -> None:
        forged = jwt.encode({"sub": "1", "sid": "s", "typ": "access", "iss": "iss", "iat": 1, "exp": 9999999999},
                            key=None, algorithm="none")
        with pytest.raises(jwt.PyJWTError):
            security.decode_access_token(forged, secret="a" * 40, issuer="iss")

    def test_expired_token_rejected(self) -> None:
        token = security.create_access_token(user_id=1, session_id="s", mfa=False, secret="a" * 40,
                                             issuer="iss", minutes=-1)
        with pytest.raises(jwt.ExpiredSignatureError):
            security.decode_access_token(token, secret="a" * 40, issuer="iss")


class TestTotp:
    def test_rfc6238_reference_vector(self) -> None:
        # RFC 6238 appendix B, SHA-1, T=59 -> 94287082 (8 digits); the 6-digit form is the last six.
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # base32 of "12345678901234567890"
        assert security.totp_now(secret, at=59) == "287082"

    def test_accepts_adjacent_step_and_rejects_far_codes(self) -> None:
        secret = security.new_totp_secret()
        now = time.time()
        assert security.verify_totp(secret, security.totp_now(secret, now - 30), at=now)
        assert not security.verify_totp(secret, security.totp_now(secret, now - 120), at=now)
        assert not security.verify_totp(secret, "12ab56", at=now)

    def test_secret_box_round_trip(self) -> None:
        box = security.SecretBox(security.SecretBox.generate_key())
        assert box.decrypt(box.encrypt("JBSWY3DP")) == "JBSWY3DP"


class TestRateLimiter:
    def test_blocks_after_limit_and_recovers(self) -> None:
        limiter = SlidingWindowLimiter()
        assert all(limiter.hit("k", 3, 60, now=100 + i)[0] for i in range(3))
        allowed, retry = limiter.hit("k", 3, 60, now=103)
        assert not allowed and retry > 0
        assert limiter.hit("k", 3, 60, now=161)[0]

    def test_block_expires(self) -> None:
        limiter = SlidingWindowLimiter()
        limiter.block("ip:1", 10, now=0)
        assert limiter.is_blocked("ip:1", now=5)
        assert not limiter.is_blocked("ip:1", now=11)


class TestRisk:
    def test_levels_at_boundaries(self) -> None:
        assert [risk.level_for(v) for v in (0, 19, 20, 39, 40, 59, 60, 79, 80, 100)] == [
            "informational", "informational", "low", "low", "medium", "medium", "high", "high",
            "critical", "critical"]

    def test_context_raises_score_and_is_capped(self) -> None:
        base = risk.score(risk.RiskFactors("BRUTE_FORCE"))
        worse = risk.score(risk.RiskFactors("BRUTE_FORCE", frequency=10, resource="security", off_hours=True,
                                            authorized=False, actor_privileged=True, prior_alerts_30d=5))
        assert base == 55 and worse == 100

    def test_refresh_reuse_is_critical_on_its_own(self) -> None:
        assert risk.level_for(risk.score(risk.RiskFactors("REFRESH_TOKEN_REUSE"))) == "critical"

    def test_z_score_needs_history(self) -> None:
        assert risk.z_score(100, [1, 2, 3]) is None

    def test_z_score_flags_outlier_not_normal_value(self) -> None:
        history = [10, 12, 9, 11, 10, 13, 8]
        assert risk.z_score(11, history) < 1
        assert risk.z_score(200, history) > 3

    def test_off_hours_uses_business_offset(self, tmp_path: Path) -> None:
        s = make_settings(tmp_path, business_hours_start=6, business_hours_end=20, business_utc_offset_hours=1)
        assert not risk.is_off_hours(datetime(2026, 1, 5, 9, 0, tzinfo=UTC), s)   # 10:00 local
        assert risk.is_off_hours(datetime(2026, 1, 5, 20, 0, tzinfo=UTC), s)      # 21:00 local
        assert risk.is_off_hours(datetime(2026, 1, 5, 4, 30, tzinfo=UTC), s)      # 05:30 local
