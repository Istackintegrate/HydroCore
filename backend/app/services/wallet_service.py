"""Company wallets: a ledger kept on the platform, so money can move between companies safely.

Every balance change is one ledger entry written in the same transaction as the balance update, and
the balance can never go below zero (a CHECK constraint backs the code up). There is no payment
gateway: deposits and withdrawals are requests that the platform owner confirms once the money has
actually moved outside the app, and the owner can also credit or debit a wallet directly.
"""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from app.core import tenancy
from app.core.clock import now_iso
from app.core.context import Ctx
from app.core.db import transaction
from app.core.errors import BusinessRuleError, Conflict, Forbidden, NotFound
from app.services import audit_service, security_service

MAX_OPERATION_KOBO = 10**11  # N1 billion in one operation
ENTRY_COLUMNS = ("id, kind, amount_kobo, balance_after_kobo, description, counterparty_company_id, "
                 "counterparty_name, request_id, created_by, created_at")
REQUEST_COLUMNS = ("id, company_id, kind, amount_kobo, reference, note, status, review_note, requested_by, "
                   "created_at, reviewed_at")


def _p(ctx: Ctx) -> str:
    return tenancy.platform(ctx.settings)


def _actor(ctx: Ctx) -> str:
    return ctx.require_principal().email


def _check_amount(amount: int) -> None:
    if amount <= 0:
        raise BusinessRuleError("The amount must be more than zero", code="INVALID_AMOUNT")
    if amount > MAX_OPERATION_KOBO:
        raise BusinessRuleError("That amount is above the limit for one transaction", code="AMOUNT_TOO_LARGE")


def _live_company(ctx: Ctx, company_id: int, *, allow_suspended: bool = False) -> tenancy.Company:
    company = tenancy.get_company(ctx.conn, ctx.settings, company_id)
    if company is None or company.status == "provisioning":
        raise NotFound("Company not found")
    if company.status == "suspended" and not allow_suspended:
        raise BusinessRuleError("This company is suspended", code="COMPANY_SUSPENDED")
    return company


def ensure_wallet(ctx: Ctx, company_id: int) -> dict[str, Any]:
    """Return the company's wallet row, creating it (with a unique 10-digit code) on first use."""
    p = _p(ctx)
    row = ctx.conn.execute(f"SELECT company_id, code, balance_kobo FROM {p}.wallets WHERE company_id = ?",
                           (company_id,)).fetchone()
    if row:
        return dict(row)
    with transaction(ctx.conn):
        for _ in range(20):
            code = "".join(secrets.choice("0123456789") for _ in range(10))
            if code[0] == "0":
                continue
            done = ctx.conn.execute(
                f"INSERT INTO {p}.wallets (company_id, code, balance_kobo, created_at) VALUES (?, ?, 0, ?) "
                "ON CONFLICT DO NOTHING RETURNING company_id", (company_id, code, now_iso())).fetchone()
            if done:
                break
            if ctx.conn.execute(f"SELECT 1 FROM {p}.wallets WHERE company_id = ?", (company_id,)).fetchone():
                break
    row = ctx.conn.execute(f"SELECT company_id, code, balance_kobo FROM {p}.wallets WHERE company_id = ?",
                           (company_id,)).fetchone()
    assert row is not None
    return dict(row)


def _lock(ctx: Ctx, company_id: int) -> dict[str, Any]:
    ensure_wallet(ctx, company_id)
    row = ctx.conn.execute(f"SELECT company_id, code, balance_kobo FROM {_p(ctx)}.wallets "
                           "WHERE company_id = ? FOR UPDATE", (company_id,)).fetchone()
    assert row is not None
    return dict(row)


def _post(ctx: Ctx, company_id: int, *, kind: str, signed: int, description: str | None,
          counterparty: tuple[int, str] | None = None, request_id: int | None = None,
          group_id: str | None = None, key: str | None = None) -> dict[str, Any]:
    """Apply one signed amount to a wallet and write its ledger entry. Call inside a transaction."""
    wallet = _lock(ctx, company_id)
    new_balance = int(wallet["balance_kobo"]) + signed
    if new_balance < 0:
        raise BusinessRuleError("The wallet does not have enough money for this", code="INSUFFICIENT_FUNDS")
    p = _p(ctx)
    ctx.conn.execute(f"UPDATE {p}.wallets SET balance_kobo = ? WHERE company_id = ?", (new_balance, company_id))
    row = ctx.conn.execute(
        f"INSERT INTO {p}.wallet_entries (company_id, kind, amount_kobo, balance_after_kobo, description, "
        "counterparty_company_id, counterparty_name, request_id, group_id, idempotency_key, created_by, created_at) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING {ENTRY_COLUMNS}",
        (company_id, kind, signed, new_balance, description, counterparty[0] if counterparty else None,
         counterparty[1] if counterparty else None, request_id, group_id, key, _actor(ctx), now_iso())).fetchone()
    return dict(row)


def _replayed(ctx: Ctx, company_id: int, key: str) -> dict[str, Any] | None:
    row = ctx.conn.execute(f"SELECT {ENTRY_COLUMNS} FROM {_p(ctx)}.wallet_entries "
                           "WHERE company_id = ? AND idempotency_key = ?", (company_id, key)).fetchone()
    return dict(row) if row else None


def _event(ctx: Ctx, event: str, company_id: int, **details: Any) -> None:
    security_service.record_event(ctx, event, user_id=ctx.actor_id, resource="wallet",
                                  details={"company_id": company_id, **details})


# ---------------------------------------------------------------- company side

def summary(ctx: Ctx) -> dict[str, Any]:
    cid = ctx.company_id
    w = ensure_wallet(ctx, cid)
    p = _p(ctx)
    pending = ctx.conn.execute(
        f"SELECT COALESCE(SUM(amount_kobo) FILTER (WHERE kind = 'deposit'), 0) AS dep, "
        f"COALESCE(SUM(amount_kobo) FILTER (WHERE kind = 'withdrawal'), 0) AS wd, COUNT(*) AS n "
        f"FROM {p}.wallet_requests WHERE company_id = ? AND status = 'pending'", (cid,)).fetchone()
    return {"balance_kobo": int(w["balance_kobo"]), "code": w["code"], "pending_requests": int(pending["n"]),
            "pending_deposit_kobo": int(pending["dep"]), "pending_withdrawal_kobo": int(pending["wd"])}


def list_entries(ctx: Ctx, company_id: int, *, page: int, page_size: int,
                 kind: str | None) -> tuple[list[dict[str, Any]], int]:
    p = _p(ctx)
    where, params = ["company_id = ?"], list[Any]([company_id])
    if kind:
        where.append("kind = ?")
        params.append(kind)
    clause = " AND ".join(where)
    total = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.wallet_entries WHERE {clause}", params).fetchone()[0])
    rows = ctx.conn.execute(
        f"SELECT {ENTRY_COLUMNS} FROM {p}.wallet_entries WHERE {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        [*params, page_size, (page - 1) * page_size]).fetchall()
    return [dict(r) for r in rows], total


def lookup(ctx: Ctx, code: str) -> dict[str, Any]:
    """Who owns this wallet code? Only the company name is shown, so a sender can check before paying."""
    p = _p(ctx)
    row = ctx.conn.execute(
        f"SELECT c.id, c.name, c.status FROM {p}.wallets w JOIN {p}.companies c ON c.id = w.company_id "
        "WHERE w.code = ?", (code,)).fetchone()
    if not row or row["status"] != "active":
        raise NotFound("No active wallet has that code")
    return {"company_name": row["name"], "is_self": int(row["id"]) == ctx.company_id}


def transfer(ctx: Ctx, *, code: str, amount_kobo: int, note: str | None, key: str) -> dict[str, Any]:
    _check_amount(amount_kobo)
    sender = ctx.company_id
    p = _p(ctx)
    target = ctx.conn.execute(
        f"SELECT c.id, c.name, c.status FROM {p}.wallets w JOIN {p}.companies c ON c.id = w.company_id "
        "WHERE w.code = ?", (code,)).fetchone()
    if not target or target["status"] != "active":
        raise NotFound("No active wallet has that code")
    if int(target["id"]) == sender:
        raise BusinessRuleError("You cannot send money to your own wallet", code="SELF_TRANSFER")
    me = _live_company(ctx, sender)
    with transaction(ctx.conn):
        again = _replayed(ctx, sender, key)
        if again:
            return again
        group = uuid.uuid4().hex
        first, second = sorted((sender, int(target["id"])))  # lock in a fixed order: no deadlocks
        _lock(ctx, first)
        _lock(ctx, second)
        out = _post(ctx, sender, kind="transfer_out", signed=-amount_kobo, description=note,
                    counterparty=(int(target["id"]), target["name"]), group_id=group, key=key)
        _post(ctx, int(target["id"]), kind="transfer_in", signed=amount_kobo, description=note,
              counterparty=(me.id, me.name), group_id=group)
        audit_service.record(ctx, "wallet.transfer", "wallet", sender,
                             after={"to": target["name"], "amount_kobo": amount_kobo, "group": group})
        _event(ctx, "wallet.transfer", sender, to_company_id=int(target["id"]), amount_kobo=amount_kobo)
    return out


def create_request(ctx: Ctx, *, kind: str, amount_kobo: int, reference: str | None,
                   note: str | None) -> dict[str, Any]:
    _check_amount(amount_kobo)
    cid = ctx.company_id
    _live_company(ctx, cid)
    p = _p(ctx)
    with transaction(ctx.conn):
        w = _lock(ctx, cid)
        if kind == "withdrawal":
            held = int(ctx.conn.execute(
                f"SELECT COALESCE(SUM(amount_kobo), 0) FROM {p}.wallet_requests "
                "WHERE company_id = ? AND kind = 'withdrawal' AND status = 'pending'", (cid,)).fetchone()[0])
            if amount_kobo + held > int(w["balance_kobo"]):
                raise BusinessRuleError("The wallet does not have enough money for this withdrawal",
                                        code="INSUFFICIENT_FUNDS")
        if int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.wallet_requests WHERE company_id = ? "
                                "AND status = 'pending'", (cid,)).fetchone()[0]) >= 20:
            raise BusinessRuleError("Too many requests are waiting. Wait for some to be reviewed.",
                                    code="TOO_MANY_PENDING")
        row = ctx.conn.execute(
            f"INSERT INTO {p}.wallet_requests (company_id, kind, amount_kobo, reference, note, requested_by, "
            f"created_at) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING {REQUEST_COLUMNS}",
            (cid, kind, amount_kobo, reference, note, _actor(ctx), now_iso())).fetchone()
        audit_service.record(ctx, f"wallet.{kind}_requested", "wallet_request", row["id"],
                             after={"amount_kobo": amount_kobo, "reference": reference})
    return dict(row)


def list_requests(ctx: Ctx, company_id: int | None, *, page: int, page_size: int,
                  status: str | None) -> tuple[list[dict[str, Any]], int]:
    """Requests of one company, or of every company when company_id is None (owner view)."""
    p = _p(ctx)
    where, params = ["TRUE"], list[Any]()
    if company_id is not None:
        where.append("r.company_id = ?")
        params.append(company_id)
    if status:
        where.append("r.status = ?")
        params.append(status)
    clause = " AND ".join(where)
    total = int(ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.wallet_requests r WHERE {clause}", params).fetchone()[0])
    cols = ", ".join("r." + c.strip() for c in REQUEST_COLUMNS.split(","))
    rows = ctx.conn.execute(
        f"SELECT {cols}, c.name AS company_name FROM {p}.wallet_requests r JOIN {p}.companies c "
        f"ON c.id = r.company_id WHERE {clause} ORDER BY (r.status = 'pending') DESC, r.id DESC LIMIT ? OFFSET ?",
        [*params, page_size, (page - 1) * page_size]).fetchall()
    return [dict(r) for r in rows], total


def cancel_request(ctx: Ctx, request_id: int) -> dict[str, Any]:
    p = _p(ctx)
    with transaction(ctx.conn):
        row = ctx.conn.execute(f"SELECT {REQUEST_COLUMNS} FROM {p}.wallet_requests "
                               "WHERE id = ? AND company_id = ? FOR UPDATE", (request_id, ctx.company_id)).fetchone()
        if not row:
            raise NotFound("Request not found")
        if row["status"] != "pending":
            raise Conflict(f"This request is already {row['status']}")
        updated = ctx.conn.execute(
            f"UPDATE {p}.wallet_requests SET status = 'cancelled', reviewed_at = ? WHERE id = ? "
            f"RETURNING {REQUEST_COLUMNS}", (now_iso(), request_id)).fetchone()
        audit_service.record(ctx, "wallet.request_cancelled", "wallet_request", request_id)
    return dict(updated)


# ---------------------------------------------------------------- owner side

def _owner_only(ctx: Ctx) -> None:
    if not ctx.require_principal().is_platform:
        raise Forbidden("Only the platform owner can do this")


def owner_totals(ctx: Ctx) -> dict[str, int]:
    _owner_only(ctx)
    p = _p(ctx)
    row = ctx.conn.execute(f"SELECT COALESCE(SUM(balance_kobo), 0) AS total FROM {p}.wallets").fetchone()
    pending = ctx.conn.execute(f"SELECT COUNT(*) FROM {p}.wallet_requests WHERE status = 'pending'").fetchone()[0]
    return {"wallet_total_kobo": int(row["total"]), "pending_wallet_requests": int(pending)}


def balances(ctx: Ctx, company_ids: list[int]) -> dict[int, int]:
    if not company_ids:
        return {}
    rows = ctx.conn.execute(
        f"SELECT company_id, balance_kobo FROM {_p(ctx)}.wallets WHERE company_id = ANY(?)", (company_ids,)).fetchall()
    return {int(r["company_id"]): int(r["balance_kobo"]) for r in rows}


def owner_adjust(ctx: Ctx, company_id: int, *, direction: str, amount_kobo: int, reason: str,
                 key: str | None) -> dict[str, Any]:
    """The platform owner adds money to, or takes money from, a company's wallet. A reason is always kept."""
    _owner_only(ctx)
    _check_amount(amount_kobo)
    company = _live_company(ctx, company_id, allow_suspended=True)
    credit = direction == "credit"
    with transaction(ctx.conn):
        if key:
            again = _replayed(ctx, company_id, key)
            if again:
                return again
        entry = _post(ctx, company_id, kind="adjustment_credit" if credit else "adjustment_debit",
                      signed=amount_kobo if credit else -amount_kobo, description=reason, key=key)
        audit_service.record(ctx, f"wallet.owner_{direction}", "wallet", company_id,
                             after={"company": company.name, "amount_kobo": amount_kobo, "reason": reason})
        _event(ctx, f"wallet.owner_{direction}", company_id, amount_kobo=amount_kobo)
    return entry


def review_request(ctx: Ctx, request_id: int, *, approve: bool, note: str | None) -> dict[str, Any]:
    """Approve (the money moved outside the app, so the ledger now matches) or reject a request."""
    _owner_only(ctx)
    p = _p(ctx)
    with transaction(ctx.conn):
        row = ctx.conn.execute(f"SELECT {REQUEST_COLUMNS} FROM {p}.wallet_requests WHERE id = ? FOR UPDATE",
                               (request_id,)).fetchone()
        if not row:
            raise NotFound("Request not found")
        if row["status"] != "pending":
            raise Conflict(f"This request is already {row['status']}")
        company_id = int(row["company_id"])
        if approve:
            _live_company(ctx, company_id, allow_suspended=True)
            signed = int(row["amount_kobo"]) * (1 if row["kind"] == "deposit" else -1)
            _post(ctx, company_id, kind=row["kind"], signed=signed,
                  description=row["note"] or row["reference"], request_id=request_id)
        updated = ctx.conn.execute(
            f"UPDATE {p}.wallet_requests SET status = ?, review_note = ?, reviewed_at = ? WHERE id = ? "
            f"RETURNING {REQUEST_COLUMNS}", ("approved" if approve else "rejected", note, now_iso(), request_id)).fetchone()
        audit_service.record(ctx, f"wallet.request_{'approved' if approve else 'rejected'}", "wallet_request",
                             request_id, after={"company_id": company_id, "amount_kobo": int(row["amount_kobo"])})
        _event(ctx, "wallet.request_reviewed", company_id, request_id=request_id, approved=approve)
    return dict(updated)
