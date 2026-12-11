from __future__ import annotations

import sqlite3

from app.repositories.base import Row, all_rows, insert, one, paginate, scalar, update

_USER_SELECT = """
    u.id, u.email, u.full_name, u.password_hash, u.role_id, r.name AS role, u.department,
    u.is_active, u.locked_until, u.mfa_enabled, u.mfa_secret_enc, u.last_login_at,
    u.created_at, u.updated_at
"""
_UPDATABLE = {"full_name", "department", "role_id", "is_active", "locked_until", "mfa_enabled",
              "mfa_secret_enc", "last_login_at", "password_hash", "updated_at"}


def get(conn: sqlite3.Connection, user_id: int) -> Row | None:
    return one(conn, f"SELECT {_USER_SELECT} FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = ?",
               (user_id,))


def get_by_email(conn: sqlite3.Connection, email: str) -> Row | None:
    return one(conn, f"SELECT {_USER_SELECT} FROM users u JOIN roles r ON r.id = u.role_id WHERE u.email = ?",
               (email,))


def create(conn: sqlite3.Connection, values: dict[str, object]) -> int:
    return insert(conn, "users", values)


def set_fields(conn: sqlite3.Connection, user_id: int, values: dict[str, object]) -> None:
    update(conn, "users", user_id, values, _UPDATABLE)


def list_users(conn: sqlite3.Connection, *, page: int, page_size: int, role: str | None,
               search: str | None) -> tuple[list[Row], int]:
    where, params = ["1 = 1"], list[object]()
    if role:
        where.append("r.name = ?")
        params.append(role)
    if search:
        where.append("(u.email LIKE ? ESCAPE '\\' OR u.full_name LIKE ? ESCAPE '\\')")
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params += [pattern, pattern]
    return paginate(conn, select=_USER_SELECT,
                    from_where=f"FROM users u JOIN roles r ON r.id = u.role_id WHERE {' AND '.join(where)}",
                    params=params, order_by="u.id", page=page, page_size=page_size)


def role_by_name(conn: sqlite3.Connection, name: str) -> Row | None:
    return one(conn, "SELECT id, name, description FROM roles WHERE name = ?", (name,))


def list_roles(conn: sqlite3.Connection) -> list[Row]:
    roles = all_rows(conn, "SELECT id, name, description FROM roles ORDER BY id")
    for role in roles:
        role["permissions"] = permissions_for_role(conn, role["id"])
    return roles


def permissions_for_role(conn: sqlite3.Connection, role_id: int) -> list[str]:
    return [r["permission"] for r in all_rows(
        conn, "SELECT permission FROM role_permissions WHERE role_id = ? ORDER BY permission", (role_id,))]


def user_ids_with_permission(conn: sqlite3.Connection, permission: str) -> list[int]:
    return [r["id"] for r in all_rows(
        conn,
        "SELECT u.id FROM users u JOIN role_permissions rp ON rp.role_id = u.role_id "
        "WHERE rp.permission = ? AND u.is_active = 1",
        (permission,),
    )]


def count_active_admins(conn: sqlite3.Connection) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM users u JOIN roles r ON r.id = u.role_id "
                            "WHERE r.name = 'admin' AND u.is_active = 1") or 0)
