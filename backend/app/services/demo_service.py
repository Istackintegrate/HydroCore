"""A ready-made demo company so the platform owner can sign in and see what a customer gets."""

from __future__ import annotations

import secrets
import string
from datetime import timedelta
from typing import Any

from app.core import security, tenancy
from app.core.clock import local_today, now_iso
from app.core.context import Ctx, Principal
from app.core.errors import Forbidden
from app.core.permissions import role_permissions
from app.repositories import inventory as inventory_repo
from app.repositories import users as users_repo
from app.services import (company_service, finance_service, inventory_service, operations_service,
                          production_service, sales_service)

DEMO_EMAIL = "demo@stokvia.test"
DEMO_NAME = "Demo Water Company"


def _password() -> str:
    """Strong, easy to read out: three groups of letters and digits."""
    alphabet = string.ascii_letters + string.digits
    groups = ["".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4)]
    return "-".join(groups) + "7a"  # always has letters and digits


def create_or_refresh(ctx: Ctx) -> dict[str, Any]:
    """Create the demo workspace with sample data, or give it a fresh password. Owner only."""
    owner = ctx.require_principal()
    if not owner.is_platform:
        raise Forbidden("Only the platform owner can do this")
    s = ctx.settings
    p = tenancy.platform(s)
    password = _password()
    password_hash = security.hash_password(password, s.password_scrypt_n)

    company = tenancy.company_for_email(ctx.conn, s, DEMO_EMAIL)
    if company is None:
        company = company_service._provision(ctx, name=DEMO_NAME, full_name="Demo Manager", email=DEMO_EMAIL,
                                             password_hash=password_hash)
        ctx.conn.execute(f"UPDATE {p}.companies SET demo = TRUE WHERE id = ?", (company.id,))
    home_schema = tenancy.safe_schema(s.db_schema or "public")
    try:
        tenancy.activate(ctx, company)
        admin = users_repo.get_by_email(ctx.conn, DEMO_EMAIL)
        assert admin is not None
        users_repo.set_fields(ctx.conn, admin["id"], {"password_hash": password_hash, "locked_until": None,
                                                      "updated_at": now_iso()})
        if ctx.conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 0:
            ctx.principal = Principal(user_id=admin["id"], email=DEMO_EMAIL, role="admin",
                                      permissions=role_permissions("admin", home=False), session_id="demo-seed",
                                      mfa=False, company_id=company.id, is_platform=False)
            _seed(ctx, admin["id"])
    finally:
        ctx.principal = owner
        ctx.conn.raw.execute(f"SET search_path TO {home_schema}, public")
        ctx.company_id = tenancy.HOME_ID
    return {"company_id": company.id, "company_name": company.name, "email": DEMO_EMAIL, "password": password}


def _seed(ctx: Ctx, admin_id: int) -> None:
    today = local_today(ctx.settings.business_utc_offset_hours)

    suppliers = [inventory_service.create_supplier(ctx, d) for d in (
        {"name": "Northern Packaging Ltd", "contact_name": "Aminu Bello", "phone": "+2348031112222"},
        {"name": "AquaChem Supplies", "contact_name": "Ngozi Eze", "phone": "+2348054443333"},
        {"name": "Kano Filter House", "contact_name": "Sani Musa", "phone": "+2347065554444"},
    )]
    mats = {}
    for sku, name, cat, unit, cost, reorder in (
        ("FILM-50", "Packaging film, 50cl", "packaging_film", "roll", 1850000, 40),
        ("CHL-01", "Chlorine tablets", "treatment_chemical", "kg", 650000, 25),
        ("FLT-10", "Sediment filters", "filter", "piece", 420000, 10),
        ("CLN-01", "Cleaning detergent", "cleaning_supply", "litre", 180000, 20),
        ("FUEL-D", "Diesel for generator", "fuel", "litre", 120000, 200),
        ("SPR-BLT", "Machine belts", "spare_part", "piece", 350000, 6),
    ):
        mats[sku] = inventory_service.create_material(ctx, {
            "sku": sku, "name": name, "category": cat, "unit": unit, "unit_cost_kobo": cost, "reorder_level": reorder})

    stock = {"FILM-50": 160, "CHL-01": 80, "FLT-10": 30, "CLN-01": 60, "FUEL-D": 900, "SPR-BLT": 12}
    for supplier, skus in ((suppliers[0], ["FILM-50"]), (suppliers[1], ["CHL-01", "CLN-01", "FUEL-D"]),
                           (suppliers[2], ["FLT-10", "SPR-BLT"])):
        po = inventory_service.create_po(ctx, supplier["id"], [
            {"material_id": mats[k]["id"], "quantity": stock[k], "unit_cost_kobo": mats[k]["unit_cost_kobo"]}
            for k in skus], "Opening stock")
        inventory_repo.update_po(ctx.conn, po["id"], {"status": "approved", "approved_by": admin_id,
                                                      "updated_at": now_iso()})
        inventory_service.receive_po(ctx, po["id"], [
            {"material_id": mats[k]["id"], "quantity": stock[k]} for k in skus])
    # Use some stock so a few lines are close to their reorder level.
    for sku, qty, why in (("FILM-50", 128, "Used on this week's production runs"),
                          ("FLT-10", 22, "Replaced filters on two lines"),
                          ("CHL-01", 52, "Monthly treatment")):
        inventory_service.record_material_movement(ctx, mats[sku]["id"], movement_type="issue", quantity=qty,
                                                   reason=why)

    products = [production_service.create_product(ctx, d) for d in (
        {"sku": "PW-50CL", "name": "Pure water 50cl sachets", "sachet_volume_ml": 500, "sachets_per_bag": 20,
         "price_per_bag_kobo": 25000},
        {"sku": "PW-75CL", "name": "Pure water 75cl sachets", "sachet_volume_ml": 750, "sachets_per_bag": 20,
         "price_per_bag_kobo": 35000},
    )]
    for product, bags in zip(products, (1800, 900), strict=True):
        inventory_service.adjust_finished_goods(ctx, product_id=product["id"], warehouse_id=1,
                                                movement_type="adjustment", quantity_bags=bags,
                                                reason="Opening stock count")

    customers = [sales_service.create_customer(ctx, d) for d in (
        {"name": "Hauwa Lawal", "business_name": "Hauwa Provisions", "phone": "+2348061110000",
         "customer_type": "retail", "credit_limit_kobo": 20_000_000},
        {"name": "Emeka Obi", "business_name": "Obi and Sons Wholesale", "phone": "+2348072220000",
         "customer_type": "wholesale", "credit_limit_kobo": 150_000_000},
        {"name": "Fatima Garba", "business_name": "Garba Distribution", "phone": "+2348093330000",
         "customer_type": "distributor", "credit_limit_kobo": 400_000_000},
    )]
    plan = (
        (customers[0], "retail", [(products[0], 40)], 0.5),
        (customers[1], "wholesale", [(products[0], 220), (products[1], 90)], 0.3),
        (customers[2], "distributor", [(products[0], 480), (products[1], 150)], 0.0),
        (customers[1], "wholesale", [(products[1], 60)], 1.0),
    )
    for n, (customer, channel, lines, paid_share) in enumerate(plan):
        order = sales_service.create_order(ctx, {"customer_id": customer["id"], "channel": channel,
                                                 "warehouse_id": 1, "discount_kobo": 0,
                                                 "lines": [{"product_id": pr["id"], "quantity_bags": q}
                                                           for pr, q in lines]})
        pay = int(order["total_kobo"] * paid_share)
        sales_service.confirm_order(ctx, order["id"], {
            "amount_kobo": pay, "method": "transfer", "reference": f"DEMO-{n + 1}",
            "idempotency_key": f"demo-seed-{n + 1}"} if pay > 0 else None)

    categories = {c["name"]: c["id"] for c in finance_service.list_categories(ctx)}
    names = list(categories)
    for i, (amount, text, who) in enumerate((
            (4_500_000, "Diesel for the generator", "Total Filling Station"),
            (12_000_000, "Staff wages, first half of the month", None),
            (1_800_000, "Water quality lab test", "State Water Laboratory"),
            (2_600_000, "Line repair and servicing", "Bello Engineering"))):
        finance_service.record_expense(ctx, {"category_id": categories[names[i % len(names)]],
                                             "amount_kobo": amount, "description": text, "paid_to": who,
                                             "expense_date": today - timedelta(days=i * 3 + 1)})

    for d in ({"name": "Sachet filling machine 1", "kind": "production_machine", "location": "Production hall",
               "maintenance_interval_days": 90, "last_serviced_on": today - timedelta(days=95)},
              {"name": "Water treatment unit", "kind": "water_treatment", "location": "Treatment room",
               "maintenance_interval_days": 60, "last_serviced_on": today - timedelta(days=20)},
              {"name": "Generator 60kVA", "kind": "generator", "location": "Generator house",
               "maintenance_interval_days": 120, "last_serviced_on": today - timedelta(days=40)}):
        operations_service.create_equipment(ctx, d)
