"""Password hashing (scrypt), JWT access tokens, opaque refresh tokens and TOTP for MFA."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import quote

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.clock import utcnow

_SCRYPT_R = 8
_SCRYPT_P = 1
_ALGORITHM = "HS256"


# ---------- passwords ----------

def hash_password(password: str, n: int) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=_SCRYPT_R, p=_SCRYPT_P,
                            maxmem=256 * n * _SCRYPT_R, dklen=32)
    return "scrypt${}${}${}${}${}".format(
        n, _SCRYPT_R, _SCRYPT_P,
        base64.b64encode(salt).decode(), base64.b64encode(digest).decode(),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_b64, digest_b64 = encoded.split("$")
        if scheme != "scrypt":
            return False
        n, r, p = int(n_s), int(r_s), int(p_s)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, TypeError):
        return False
    actual = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p,
                            maxmem=256 * n * r, dklen=len(expected))
    return hmac.compare_digest(actual, expected)


# A fixed hash so a login for an unknown email still spends the same time hashing.
def dummy_verify(password: str, n: int) -> None:
    verify_password(password, hash_password("dummy-password-for-timing", n))


# ---------- access tokens ----------

@dataclass(frozen=True)
class AccessClaims:
    user_id: int
    session_id: str
    mfa: bool
    company_id: int = 1


def create_access_token(*, user_id: int, session_id: str, mfa: bool, secret: str,
                        issuer: str, minutes: int, company_id: int = 1) -> str:
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "sid": session_id,
        "mfa": mfa,
        "cid": company_id,
        "typ": "access",
        "iss": issuer,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, *, secret: str, issuer: str) -> AccessClaims:
    """Raises jwt.PyJWTError on any problem: bad signature, wrong algorithm, expired, missing claims."""
    data: dict[str, Any] = jwt.decode(
        token, secret, algorithms=[_ALGORITHM], issuer=issuer,
        options={"require": ["sub", "sid", "exp", "iat", "iss", "typ"]},
    )
    if data.get("typ") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return AccessClaims(user_id=int(data["sub"]), session_id=str(data["sid"]), mfa=bool(data.get("mfa")),
                        company_id=int(data.get("cid", 1)))


# ---------- refresh tokens ----------

def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---------- MFA (TOTP, RFC 6238) ----------

def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    padded = secret_b32 + "=" * (-len(secret_b32) % 8)
    key = base64.b32decode(padded, casefold=True)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp_now(secret_b32: str, at: float | None = None) -> str:
    return _hotp(secret_b32, int((at if at is not None else time.time()) // 30))


def verify_totp(secret_b32: str, code: str, at: float | None = None) -> bool:
    if not (len(code) == 6 and code.isdigit()):
        return False
    step = int((at if at is not None else time.time()) // 30)
    return any(hmac.compare_digest(_hotp(secret_b32, step + drift), code) for drift in (-1, 0, 1))


def totp_uri(secret_b32: str, account: str, issuer: str = "WATERFLOW AI") -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}"
            f"?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30")


class SecretBox:
    """Encrypts MFA secrets at rest."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("cannot decrypt secret") from exc

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode()
