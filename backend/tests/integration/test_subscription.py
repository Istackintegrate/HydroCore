"""Subscriptions: trial, plans, paying by bank transfer, expiry, grace, read-only lock and who may do what."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from flask.testing import FlaskClient

from app.core import tenancy
from app.core.clock import iso, utcnow
from app.core.config import Settings
from app.services import subscription_service as svc
from tests.conftest import TestUser, error_code
from tests.integration.test_tenancy import (  # noqa: F401  (register is a fixture)
    register,
    sign_in,
)

BASE = "/api/v1/subscription"


@pytest.fixture
def owner(make_user: Callable[..., TestUser], login: Callable[..., dict[str, str]]) -> dict[str, str]:
    return login(make_user("admin", email="treasurer@home.test"))


@pytest.fixture
def acme(client: FlaskClient, register: Callable[..., Any]) -> dict[str, Any]:  # noqa: F811
    resp = register("Acme Foods", "boss@acme.test")
    assert resp.status_code == 200
    return {"id": resp.get_json()["company_id"], "h": sign_in(client, "boss@acme.test")}


def set_dates(db: Any, settings: Settings, company_id: int, *, trial: timedelta | None, paid: timedelta | None,
              plan: str | None = None) -> None:
    p = tenancy.platform(settings)
    db.execute(f"UPDATE {p}.companies SET trial_ends_at = ?, paid_until = ?, plan_code = ? WHERE id = ?",
               (iso(utcnow() + trial) if trial is not None else None,
                iso(utcnow() + paid) if paid is not None else None, plan, company_id))


def status(client: FlaskClient, h: dict[str, str]) -> dict[str, Any]:
    resp = client.get(BASE, headers=h)
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def pay(client: FlaskClient, h: dict[str, str], plan: str = "starter", period: str = "monthly",
        ref: str = "TRF-0001") -> Any:
    return client.post(f"{BASE}/payments", headers=h, json={"plan_code": plan, "period": period, "reference": ref})


# ---------------- the rules, without a database ----------------

def _s(**kw: Any) -> dict[str, Any]:
    return svc.compute_state(trial_ends_at=kw.get("trial"), paid_until=kw.get("paid"), exempt=kw.get("exempt", False),
                             grace_days=kw.get("grace", 7))


def test_state_rules() -> None:
    day = timedelta(days=1)
    assert _s(trial=iso(utcnow() + 10 * day))["state"] == "trial"
    assert _s(trial=iso(utcnow() + 10 * day), paid=iso(utcnow() + 20 * day))["state"] == "active"
    grace = _s(trial=iso(utcnow() - 2 * day))
    assert grace["state"] == "grace" and not grace["locked"]
    gone = _s(trial=iso(utcnow() - 9 * day))
    assert gone["state"] == "expired" and gone["locked"]
    assert _s(trial=iso(utcnow() - 9 * day), paid=iso(utcnow() + 3 * day))["state"] == "active"
    assert _s(trial=None, paid=None)["locked"]
    assert _s(trial=iso(utcnow() - 99 * day), exempt=True) == {"state": "free", "ends_at": None, "days_left": None,
                                                                 "locked": False}
    assert not _s(trial=iso(utcnow() - 9 * day), grace=30)["locked"]


# ---------------- trial and plans ----------------

def test_new_company_gets_a_thirty_day_trial(client: FlaskClient, acme: dict[str, Any]) -> None:
    s = status(client, acme["h"])
    assert s["state"] == "trial" and 29 <= s["days_left"] <= 30 and not s["locked"]
    assert [p["code"] for p in s["plans"]] == ["starter", "business", "pro"]
    assert s["plans"][0]["monthly_kobo"] == 1_000_000 and s["plans"][2]["max_users"] is None


def test_platform_owner_workspace_is_never_charged(client: FlaskClient, owner: dict[str, str]) -> None:
    assert status(client, owner)["state"] == "free"
    assert pay(client, owner).status_code == 403  # the owner's own workspace has no way to pay
    me = client.get("/api/v1/auth/me", headers=owner).get_json()
    assert "subscription:manage" not in me["permissions"] and "platform:manage" in me["permissions"]


def test_status_needs_sign_in(client: FlaskClient) -> None:
    assert client.get(BASE).status_code == 401


# ---------------- paying ----------------

def test_payment_flow_extends_after_the_trial(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    resp = pay(client, acme["h"], "business", "yearly", "GTB-778123")
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["amount_kobo"] == 25_000_000 and body["status"] == "pending" and body["company_name"] == "Acme Foods"
    assert status(client, acme["h"])["pending_payments"] == 1
    approved = client.post(f"{BASE}/admin/payments/{body['id']}/approve", headers=owner, json={})
    assert approved.status_code == 200 and approved.get_json()["status"] == "approved"
    s = status(client, acme["h"])
    assert s["state"] == "active" and s["plan_code"] == "business" and s["pending_payments"] == 0
    assert 393 <= s["days_left"] <= 395  # the 30 trial days are kept, then 365 are added


def test_amount_comes_from_the_server_not_the_client(client: FlaskClient, acme: dict[str, Any]) -> None:
    resp = client.post(f"{BASE}/payments", headers=acme["h"],
                       json={"plan_code": "starter", "period": "monthly", "reference": "REF-1", "amount_kobo": 1})
    assert resp.status_code == 422


def test_payment_validation_and_conflicts(client: FlaskClient, acme: dict[str, Any]) -> None:
    h = acme["h"]
    assert pay(client, h, "gold").status_code == 404
    assert pay(client, h, period="weekly").status_code == 422
    assert pay(client, h, ref="x").status_code == 422
    assert pay(client, h, ref="SAME-REF").status_code == 201
    dup = pay(client, h, ref="SAME-REF")
    assert dup.status_code == 409 and error_code(dup) == "DUPLICATE_REFERENCE"
    assert pay(client, h, ref="REF-2").status_code == 201
    assert pay(client, h, ref="REF-3").status_code == 201
    assert error_code(pay(client, h, ref="REF-4")) == "TOO_MANY_PENDING"


def test_cancel_and_double_review(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    first = pay(client, acme["h"], ref="A-1").get_json()
    assert client.post(f"{BASE}/payments/{first['id']}/cancel", headers=acme["h"]).get_json()["status"] == "cancelled"
    assert client.post(f"{BASE}/payments/{first['id']}/cancel", headers=acme["h"]).status_code == 409
    assert client.post(f"{BASE}/admin/payments/{first['id']}/approve", headers=owner, json={}).status_code == 409
    second = pay(client, acme["h"], ref="A-2").get_json()
    assert client.post(f"{BASE}/admin/payments/{second['id']}/reject", headers=owner,
                       json={"note": "Not received"}).get_json()["review_note"] == "Not received"
    assert client.post(f"{BASE}/admin/payments/{second['id']}/approve", headers=owner, json={}).status_code == 409
    assert status(client, acme["h"])["state"] == "trial"  # a rejected payment changes nothing
    assert client.post(f"{BASE}/payments/9999/cancel", headers=acme["h"]).status_code == 404


def test_one_company_cannot_touch_anothers_payment(client: FlaskClient, register: Callable[..., Any],  # noqa: F811
                                                    acme: dict[str, Any]) -> None:
    assert register("Bravo Water", "boss@bravo.test").status_code == 200
    bravo = sign_in(client, "boss@bravo.test")
    pid = pay(client, acme["h"]).get_json()["id"]
    assert client.post(f"{BASE}/payments/{pid}/cancel", headers=bravo).status_code == 404
    listed = client.get(f"{BASE}/payments", headers=bravo).get_json()
    assert listed["total"] == 0


def test_permissions(client: FlaskClient, acme: dict[str, Any], as_role: Callable[[str], dict[str, str]],
                     owner: dict[str, str]) -> None:
    pid = pay(client, acme["h"]).get_json()["id"]
    # a company admin cannot approve their own payment, or reach the owner tools
    for path, body in ((f"/admin/payments/{pid}/approve", {}), (f"/admin/companies/{acme['id']}/extend",
                                                                  {"days": 5, "reason": "free"})):
        assert client.post(BASE + path, headers=acme["h"], json=body).status_code == 403
    assert client.get(f"{BASE}/admin/payments", headers=acme["h"]).status_code == 403
    assert client.patch(f"{BASE}/admin/plans/starter", headers=acme["h"], json={"name": "X"}).status_code == 403
    assert client.get(f"{BASE}/admin/settings", headers=acme["h"]).status_code == 403
    # a manager (home company, no subscription:manage) cannot submit payments either
    assert client.post(f"{BASE}/payments", headers=as_role("manager"),
                       json={"plan_code": "starter", "period": "monthly", "reference": "REF-9"}).status_code == 403
    assert client.get(f"{BASE}/admin/payments", headers=owner).get_json()["total"] == 1


# ---------------- expiry, grace and the read-only lock ----------------

def test_grace_then_lock(client: FlaskClient, acme: dict[str, Any], db: Any, settings: Settings,
                         owner: dict[str, str]) -> None:
    h = acme["h"]
    mat = {"sku": "CL-1", "name": "Chlorine tablets", "category": "other", "unit": "kg", "reorder_level": 5,
           "unit_cost_kobo": 5000}
    set_dates(db, settings, acme["id"], trial=timedelta(days=-2), paid=None)
    assert status(client, h)["state"] == "grace"
    assert client.post("/api/v1/materials", headers=h, json=mat).status_code == 201  # still works in grace

    set_dates(db, settings, acme["id"], trial=timedelta(days=-20), paid=None)
    s = status(client, h)
    assert s["state"] == "expired" and s["locked"]
    blocked = client.post("/api/v1/materials", headers=h, json={**mat, "sku": "CL-2"})
    assert blocked.status_code == 403 and error_code(blocked) == "SUBSCRIPTION_EXPIRED"
    assert client.get("/api/v1/materials", headers=h).status_code == 200  # reading stays open
    assert client.get(BASE, headers=h).status_code == 200
    assert pay(client, h, ref="LATE-1").status_code == 201  # paying stays open

    pid = client.get(f"{BASE}/payments", headers=h).get_json()["items"][0]["id"]
    client.post(f"{BASE}/admin/payments/{pid}/approve", headers=owner, json={})
    assert status(client, h)["state"] == "active"
    assert client.post("/api/v1/materials", headers=h, json={**mat, "sku": "CL-3"}).status_code == 201


def test_expired_company_can_still_sign_in(client: FlaskClient, acme: dict[str, Any], db: Any,
                                           settings: Settings) -> None:
    set_dates(db, settings, acme["id"], trial=timedelta(days=-40), paid=None)
    assert sign_in(client, "boss@acme.test")  # sign-in is never subscription-gated


def test_paying_early_stacks_on_what_is_left(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str],
                                              db: Any, settings: Settings) -> None:
    set_dates(db, settings, acme["id"], trial=timedelta(days=-1), paid=timedelta(days=10), plan="starter")
    pid = pay(client, acme["h"]).get_json()["id"]
    client.post(f"{BASE}/admin/payments/{pid}/approve", headers=owner, json={})
    assert 39 <= status(client, acme["h"])["days_left"] <= 40


# ---------------- plan staff limit ----------------

def test_plan_user_limit_applies_only_to_paying_companies(client: FlaskClient, acme: dict[str, Any], db: Any,
                                                           settings: Settings) -> None:
    h = acme["h"]
    def add(n: int) -> Any:
        return client.post("/api/v1/users", headers=h, json={"email": f"s{n}@acme.test", "full_name": f"Staff {n}",
                                                            "password": "Passw0rd!Strong", "role": "viewer"})
    assert all(add(n).status_code == 201 for n in range(1, 5))  # a trial has no cap
    set_dates(db, settings, acme["id"], trial=timedelta(days=-1), paid=timedelta(days=20), plan="starter")
    capped = add(9)
    assert capped.status_code == 422 and error_code(capped) == "PLAN_USER_LIMIT"
    set_dates(db, settings, acme["id"], trial=timedelta(days=-1), paid=timedelta(days=20), plan="pro")
    assert add(9).status_code == 201


# ---------------- owner tools ----------------

def test_extend_and_reasons(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    ok = client.post(f"{BASE}/admin/companies/{acme['id']}/extend", headers=owner, json={"days": 15, "reason": "Pilot"})
    assert ok.status_code == 200 and ok.get_json()["state"] == "active"
    assert client.post(f"{BASE}/admin/companies/{acme['id']}/extend", headers=owner,
                       json={"days": 0, "reason": "Pilot"}).status_code == 422
    assert client.post(f"{BASE}/admin/companies/{acme['id']}/extend", headers=owner,
                       json={"days": 5}).status_code == 422
    assert client.post(f"{BASE}/admin/companies/1/extend", headers=owner,
                       json={"days": 5, "reason": "Home"}).status_code == 422
    assert client.post(f"{BASE}/admin/companies/9999/extend", headers=owner,
                       json={"days": 5, "reason": "Nobody"}).status_code == 404


def test_owner_edits_plans_and_bank(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    resp = client.patch(f"{BASE}/admin/plans/starter", headers=owner, json={"monthly_kobo": 700_000, "max_users": 5})
    assert resp.status_code == 200 and resp.get_json()["monthly_kobo"] == 700_000
    assert pay(client, acme["h"]).get_json()["amount_kobo"] == 700_000
    assert client.patch(f"{BASE}/admin/plans/starter", headers=owner, json={"monthly_kobo": -5}).status_code == 422
    assert client.patch(f"{BASE}/admin/plans/starter", headers=owner, json={"colour": "red"}).status_code == 422
    assert client.patch(f"{BASE}/admin/plans/nope", headers=owner, json={"name": "X"}).status_code == 404
    client.patch(f"{BASE}/admin/plans/pro", headers=owner, json={"is_active": False})
    assert "pro" not in [p["code"] for p in status(client, acme["h"])["plans"]]
    assert error_code(pay(client, acme["h"], "pro", ref="PRO-1")) == "PLAN_UNAVAILABLE"
    for code in ("starter", "business"):
        last = client.patch(f"{BASE}/admin/plans/{code}", headers=owner, json={"is_active": False})
    assert error_code(last) == "NO_ACTIVE_PLAN"
    assert [p["code"] for p in status(client, acme["h"])["plans"]]  # the rolled-back change left a plan on offer

    ok = client.patch(f"{BASE}/admin/settings", headers=owner, json={
        "bank_name": "GTBank", "account_number": "0123456789", "account_name": "Istack Integrated Solutions Ltd",
        "grace_days": 3})
    assert ok.status_code == 200 and ok.get_json()["grace_days"] == 3
    assert status(client, acme["h"])["bank"]["account_number"] == "0123456789"
    assert client.patch(f"{BASE}/admin/settings", headers=owner, json={"account_number": "12"}).status_code == 422
    assert client.patch(f"{BASE}/admin/settings", headers=owner, json={"grace_days": 99}).status_code == 422


def test_summary_counts_waiting_payments(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    pay(client, acme["h"])
    assert client.get("/api/v1/platform/summary", headers=owner).get_json()["pending_subscription_payments"] == 1


def test_company_list_shows_each_plan_state(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    items = client.get("/api/v1/platform/companies", headers=owner).get_json()["items"]
    mine = next(c for c in items if c["id"] == acme["id"])
    assert mine["subscription_state"] == "trial" and mine["subscription_days_left"] >= 29
    assert next(c for c in items if c["is_home"])["subscription_state"] == "free"


def test_demo_company_shows_a_trial_but_is_never_locked(client: FlaskClient, owner: dict[str, str], db: Any,
                                                        settings: Settings) -> None:
    demo = client.post("/api/v1/platform/demo", headers=owner).get_json()
    h = sign_in(client, demo["email"], demo["password"])
    s = status(client, h)
    assert s["state"] == "trial" and s["days_left"] >= 29 and [p["code"] for p in s["plans"]]
    set_dates(db, settings, demo["company_id"], trial=timedelta(days=-90), paid=None)
    s = status(client, h)
    assert s["state"] == "trial" and not s["locked"]
    assert pay(client, h, ref="DEMO-1").status_code == 201


def test_owner_can_restrict_and_lift_a_company(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    url = f"{BASE}/admin/companies/{acme['id']}/restrict"
    mat = {"sku": "R-1", "name": "Salt", "category": "other", "unit": "kg", "reorder_level": 1, "unit_cost_kobo": 100}
    assert client.post("/api/v1/materials", headers=acme["h"], json=mat).status_code == 201
    r = client.post(url, headers=owner, json={"restricted": True, "reason": "Unpaid"})
    assert r.status_code == 200 and r.get_json()["state"] == "restricted" and r.get_json()["locked"]
    s = status(client, acme["h"])
    assert s["state"] == "restricted" and s["restricted_reason"] == "Unpaid"
    blocked = client.post("/api/v1/materials", headers=acme["h"], json={**mat, "sku": "R-2"})
    assert blocked.status_code == 403 and error_code(blocked) == "SUBSCRIPTION_EXPIRED"
    assert client.get("/api/v1/materials", headers=acme["h"]).status_code == 200  # still readable
    assert pay(client, acme["h"], ref="RESTR-1").status_code == 201  # and can still pay
    assert client.post(url, headers=owner, json={"restricted": True}).status_code == 409
    assert client.post(url, headers=owner, json={"restricted": False}).get_json()["state"] == "trial"
    assert client.post("/api/v1/materials", headers=acme["h"], json={**mat, "sku": "R-3"}).status_code == 201
    assert client.post(url, headers=owner, json={"restricted": False}).status_code == 409


def test_restrict_rules(client: FlaskClient, acme: dict[str, Any], owner: dict[str, str]) -> None:
    url = f"{BASE}/admin/companies/{acme['id']}/restrict"
    assert client.post(url, headers=acme["h"], json={"restricted": True}).status_code == 403
    assert client.post(url, headers=owner, json={"restricted": "yes"}).status_code == 422
    assert client.post(url, headers=owner, json={"restricted": True, "x": 1}).status_code == 422
    assert client.post(f"{BASE}/admin/companies/1/restrict", headers=owner, json={"restricted": True}).status_code == 422
    assert client.post(f"{BASE}/admin/companies/9999/restrict", headers=owner, json={"restricted": True}).status_code == 404
    demo = client.post("/api/v1/platform/demo", headers=owner).get_json()
    assert client.post(f"{BASE}/admin/companies/{demo['company_id']}/restrict", headers=owner,
                       json={"restricted": True}).status_code == 422


def test_owner_summary_counts_who_has_paid(client: FlaskClient, register: Callable[..., Any],  # noqa: F811
                                           owner: dict[str, str], db: Any, settings: Settings) -> None:
    ids = {n: register(n, f"b@{n.lower()}.test").get_json()["company_id"] for n in ("Aaa", "Bbb", "Ccc", "Ddd")}
    set_dates(db, settings, ids["Aaa"], trial=timedelta(days=-40), paid=timedelta(days=10), plan="pro")
    set_dates(db, settings, ids["Ccc"], trial=timedelta(days=-40), paid=None)
    client.post(f"{BASE}/admin/companies/{ids['Ddd']}/restrict", headers=owner, json={"restricted": True})
    s = client.get("/api/v1/platform/summary", headers=owner).get_json()
    assert (s["subscribed_companies"], s["trial_companies"], s["payment_due_companies"], s["restricted_companies"]) == (1, 1, 1, 1)


def test_each_plan_caps_staff_and_cannot_be_dodged(client: FlaskClient, acme: dict[str, Any], db: Any,
                                                   settings: Settings, owner: dict[str, str]) -> None:
    h = acme["h"]

    def add(n: int) -> Any:
        return client.post("/api/v1/users", headers=h, json={"email": f"p{n}@acme.test", "full_name": f"Staff {n}",
                                                            "password": "Passw0rd!Strong", "role": "viewer"})

    for plan, cap in (("starter", 3), ("business", 10)):
        set_dates(db, settings, acme["id"], trial=timedelta(days=-1), paid=timedelta(days=20), plan=plan)
        listed = client.get("/api/v1/users", headers=h, query_string={"page_size": 100}).get_json()
        active = sum(1 for u in listed["items"] if u["is_active"])
        for n in range(active, cap):
            assert add(100 * cap + n).status_code == 201, (plan, n)
        over = add(100 * cap + 99)
        assert over.status_code == 422 and error_code(over) == "PLAN_USER_LIMIT", plan
    # deactivating then reactivating cannot go past the cap
    users = client.get("/api/v1/users", headers=h, query_string={"page_size": 100}).get_json()["items"]
    victim = next(u for u in users if u["email"].startswith("p"))
    assert client.patch(f"/api/v1/users/{victim['id']}", headers=h, json={"is_active": False}).status_code == 200
    assert add(777).status_code == 201  # the freed seat is used
    back = client.patch(f"/api/v1/users/{victim['id']}", headers=h, json={"is_active": True})
    assert back.status_code == 422 and error_code(back) == "PLAN_USER_LIMIT"


def test_cannot_buy_a_plan_smaller_than_the_team(client: FlaskClient, acme: dict[str, Any]) -> None:
    for n in range(1, 5):
        client.post("/api/v1/users", headers=acme["h"], json={"email": f"t{n}@acme.test", "full_name": f"T {n}",
                                                             "password": "Passw0rd!Strong", "role": "viewer"})
    small = pay(client, acme["h"], "starter", ref="SMALL-1")
    assert small.status_code == 422 and error_code(small) == "PLAN_TOO_SMALL"
    assert pay(client, acme["h"], "business", ref="BIG-1").status_code == 201
