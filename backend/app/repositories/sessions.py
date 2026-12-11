from __future__ import annotations

from app.core.db import Conn

from app.repositories.base import Row, all_rows, insert, one, scalar


def create_family(conn: Conn, *, family_id: str, user_id: int, mfa: bool,
                  ip: str | None, user_agent: str | None, now: str) -> None:
    insert(conn, "session_families", {
        "id": family_id, "user_id": user_id, "mfa": int(mfa), "ip": ip,
        "user_agent": (user_agent or "")[:300], "created_at": now,
    })


def add_refresh_token(conn: Conn, *, family_id: str, token_hash: str,
                      expires_at: str, now: str) -> None:
    insert(conn, "refresh_tokens", {"family_id": family_id, "token_hash": token_hash,
                                    "expires_at": expires_at, "created_at": now})


def find_refresh_token(conn: Conn, token_hash: str) -> Row | None:
    return one(conn, """
        SELECT t.id, t.family_id, t.expires_at, t.used_at, f.user_id, f.mfa, f.revoked_at
        FROM refresh_tokens t JOIN session_families f ON f.id = t.family_id
        WHERE t.token_hash = ?""", (token_hash,))


def mark_used(conn: Conn, token_id: int, now: str) -> bool:
    cur = conn.execute("UPDATE refresh_tokens SET used_at = ? WHERE id = ? AND used_at IS NULL", (now, token_id))
    return cur.rowcount == 1


def get_family(conn: Conn, family_id: str) -> Row | None:
    return one(conn, "SELECT * FROM session_families WHERE id = ?", (family_id,))


def revoke_family(conn: Conn, family_id: str, reason: str, now: str) -> None:
    conn.execute("UPDATE session_families SET revoked_at = ?, revoke_reason = ? WHERE id = ? AND revoked_at IS NULL",
                 (now, reason, family_id))


def revoke_all_for_user(conn: Conn, user_id: int, reason: str, now: str) -> int:
    cur = conn.execute(
        "UPDATE session_families SET revoked_at = ?, revoke_reason = ? WHERE user_id = ? AND revoked_at IS NULL",
        (now, reason, user_id))
    return cur.rowcount


def active_sessions(conn: Conn, user_id: int) -> list[Row]:
    return all_rows(conn, "SELECT id, ip, user_agent, mfa, created_at FROM session_families "
                          "WHERE user_id = ? AND revoked_at IS NULL ORDER BY created_at DESC", (user_id,))


def record_login_attempt(conn: Conn, *, email: str, user_id: int | None, ip: str | None,
                         success: bool, reason: str | None, now: str) -> None:
    insert(conn, "login_attempts", {"email": email, "user_id": user_id, "ip": ip,
                                    "success": int(success), "reason": reason, "created_at": now})


def failures_since(conn: Conn, user_id: int, since: str) -> int:
    """Failures since the later of `since` and the user's last successful login."""
    return int(scalar(conn, """
        SELECT COUNT(*) FROM login_attempts
        WHERE user_id = ? AND success = 0 AND created_at >= ?
          AND created_at > COALESCE((SELECT MAX(created_at) FROM login_attempts
                                     WHERE user_id = ? AND success = 1), '')""",
        (user_id, since, user_id)) or 0)


def distinct_emails_failed_from_ip(conn: Conn, ip: str, since: str) -> int:
    return int(scalar(conn, "SELECT COUNT(DISTINCT email) FROM login_attempts "
                            "WHERE ip = ? AND success = 0 AND created_at >= ?", (ip, since)) or 0)


def login_history(conn: Conn, user_id: int, limit: int = 50) -> list[Row]:
    return all_rows(conn, "SELECT id, email, ip, success, reason, created_at FROM login_attempts "
                          "WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit))
