"""Schemas for raw materials, suppliers, procurement, products, production, quality and finished goods."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.schemas.common import (Email, IdempotencyKey, Kobo, Name, OutModel, Page, PageQuery, Phone,
                                PositiveKobo, Quantity, ShortText, Sku, StrictModel)

MaterialCategory = Literal["packaging_film", "treatment_chemical", "filter", "cleaning_supply", "spare_part",
                           "fuel", "other"]
PaymentMethod = Literal["cash", "transfer", "pos", "cheque"]
Reason = Annotated[str, Field(min_length=3, max_length=500)]

# ---------------- materials ----------------


class MaterialIn(StrictModel):
    sku: Sku
    name: Name
    category: MaterialCategory
    unit: str = Field(min_length=1, max_length=20, description="Base unit for all quantities, e.g. roll, kg, litre")
    unit_cost_kobo: Kobo = 0
    reorder_level: int = Field(0, ge=0, le=10**9)


class MaterialUpdateIn(StrictModel):
    name: Name | None = None
    category: MaterialCategory | None = None
    unit: str | None = Field(None, min_length=1, max_length=20)
    reorder_level: int | None = Field(None, ge=0, le=10**9)
    is_active: bool | None = None


class MaterialQuery(PageQuery):
    category: MaterialCategory | None = None
    low_stock: bool = False
    search: str | None = Field(None, max_length=80)


class MaterialOut(OutModel):
    id: int
    sku: str
    name: str
    category: str
    unit: str
    unit_cost_kobo: int
    reorder_level: int
    is_active: bool
    balance: int
    created_at: str
    updated_at: str


class MaterialPage(Page[MaterialOut]):
    pass


class MaterialMovementIn(StrictModel):
    movement_type: Literal["issue", "adjustment", "damage"]
    quantity: int = Field(description="issue/damage: positive amount leaving stock; adjustment: signed change")
    reason: Reason | None = None

    @model_validator(mode="after")
    def _check(self) -> MaterialMovementIn:
        if self.quantity == 0 or abs(self.quantity) > 10**9:
            raise ValueError("quantity must be non-zero and within range")
        if self.movement_type in {"issue", "damage"} and self.quantity < 0:
            raise ValueError("issue and damage quantities are positive amounts leaving stock")
        if self.movement_type in {"adjustment", "damage"} and not self.reason:
            raise ValueError("a reason is required for adjustments and damage")
        return self


class StockCountIn(StrictModel):
    counted_quantity: int = Field(ge=0, le=10**9)
    reason: Reason


class MovementOut(OutModel):
    id: int
    movement_type: str
    quantity: int
    unit_cost_kobo: int
    reference_type: str | None
    reference_id: int | None
    reason: str | None
    expiry_date: str | None
    created_by: int | None
    created_at: str


class MovementPage(Page[MovementOut]):
    pass


class ExpiringQuery(StrictModel):
    within_days: int = Field(30, ge=0, le=365)


class ExpiringOut(OutModel):
    material_id: int
    name: str
    expiry_date: str
    quantity: int


class ExpiringList(OutModel):
    items: list[ExpiringOut]


# ---------------- suppliers ----------------


class SupplierIn(StrictModel):
    name: Name
    contact_name: Name | None = None
    phone: Phone | None = None
    email: Email | None = None
    address: ShortText | None = None


class SupplierUpdateIn(StrictModel):
    name: Name | None = None
    contact_name: Name | None = None
    phone: Phone | None = None
    email: Email | None = None
    address: ShortText | None = None
    is_active: bool | None = None


class SupplierOut(OutModel):
    id: int
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    is_active: bool
    balance_kobo: int
    created_at: str


class SupplierPage(Page[SupplierOut]):
    pass


class GrnSummaryOut(OutModel):
    id: int
    grn_number: str
    total_kobo: int
    created_at: str


class SupplierPaymentOut(OutModel):
    id: int
    amount_kobo: int
    method: str
    reference: str | None
    created_at: str


class SupplierDetailOut(SupplierOut):
    goods_receipts: list[GrnSummaryOut]
    payments: list[SupplierPaymentOut]


class SupplierPaymentIn(StrictModel):
    amount_kobo: PositiveKobo
    method: PaymentMethod
    reference: str | None = Field(None, max_length=80)
    idempotency_key: IdempotencyKey


# ---------------- purchase orders ----------------


class PoLineIn(StrictModel):
    material_id: int = Field(ge=1)
    quantity: Quantity
    unit_cost_kobo: Kobo


class PoIn(StrictModel):
    supplier_id: int = Field(ge=1)
    lines: list[PoLineIn] = Field(min_length=1, max_length=50)
    notes: ShortText | None = None


class PoStatusIn(StrictModel):
    status: Literal["approved", "cancelled"]


class ReceiveLineIn(StrictModel):
    material_id: int = Field(ge=1)
    quantity: Quantity
    expiry_date: date | None = None


class ReceiveIn(StrictModel):
    lines: list[ReceiveLineIn] = Field(min_length=1, max_length=50)


class PoQuery(PageQuery):
    status: Literal["draft", "approved", "partially_received", "received", "cancelled"] | None = None
    supplier_id: int | None = Field(None, ge=1)


class PoLineOut(OutModel):
    id: int
    material_id: int
    material_name: str
    unit: str
    quantity: int
    unit_cost_kobo: int
    received_quantity: int


class PoSummaryOut(OutModel):
    id: int
    po_number: str
    supplier_id: int
    supplier_name: str
    status: str
    total_kobo: int
    created_at: str


class PoPage(Page[PoSummaryOut]):
    pass


class GrnOut(OutModel):
    id: int
    grn_number: str
    total_kobo: int
    received_by: int | None
    created_at: str


class PoOut(PoSummaryOut):
    notes: str | None
    created_by: int | None
    approved_by: int | None
    lines: list[PoLineOut]
    goods_receipts: list[GrnOut]


# ---------------- products and production ----------------


class ProductIn(StrictModel):
    sku: Sku
    name: Name
    sachet_volume_ml: int = Field(gt=0, le=5000)
    sachets_per_bag: int = Field(gt=0, le=1000)
    price_per_bag_kobo: Kobo


class ProductUpdateIn(StrictModel):
    name: Name | None = None
    sachets_per_bag: int | None = Field(None, gt=0, le=1000)
    price_per_bag_kobo: Kobo | None = None
    is_active: bool | None = None


class ProductOut(OutModel):
    id: int
    sku: str
    name: str
    sachet_volume_ml: int
    sachets_per_bag: int
    price_per_bag_kobo: int
    is_active: bool


class ProductList(OutModel):
    items: list[ProductOut]


class BatchIn(StrictModel):
    product_id: int = Field(ge=1)
    planned_bags: Quantity
    shift: Literal["morning", "afternoon", "night"]
    machine: str | None = Field(None, max_length=60)
    production_date: date | None = None
    warehouse_id: int | None = Field(None, ge=1)
    supervisor_id: int | None = Field(None, ge=1)


class MaterialUseIn(StrictModel):
    material_id: int = Field(ge=1)
    quantity: Quantity


class BatchCompleteIn(StrictModel):
    sachets_produced: int = Field(ge=0, le=10**8)
    rejected_sachets: int = Field(0, ge=0, le=10**8)
    materials: list[MaterialUseIn] = Field(default_factory=list, max_length=30)


class ReasonIn(StrictModel):
    reason: Reason


class QualityTestIn(StrictModel):
    ph_x100: int = Field(ge=0, le=1400, description="pH × 100, e.g. 720 for 7.20")
    tds_mg_l: int = Field(ge=0, le=100_000)
    turbidity_x100: int = Field(ge=0, le=100_000, description="NTU × 100")
    residual_chlorine_x100: int | None = Field(None, ge=0, le=10_000, description="mg/L × 100")
    coliform_present: bool
    notes: ShortText | None = None


class BatchQuery(PageQuery):
    status: Literal["planned", "in_progress", "completed", "approved", "rejected", "cancelled"] | None = None
    date_from: date | None = None
    date_to: date | None = None


class QualityTestOut(OutModel):
    id: int
    ph_x100: int
    tds_mg_l: int
    turbidity_x100: int
    residual_chlorine_x100: int | None
    coliform_present: bool
    passed: bool
    failures: list[str]
    notes: str | None
    tested_by: int | None
    created_at: str


class MaterialUseOut(OutModel):
    material_id: int
    material_name: str
    unit: str
    quantity: int
    unit_cost_kobo: int


class BatchSummaryOut(OutModel):
    id: int
    batch_number: str
    product_id: int
    product_name: str
    production_date: str
    shift: str
    machine: str | None
    status: str
    planned_bags: int
    bags_produced: int | None
    rejected_sachets: int | None
    created_at: str


class BatchPage(Page[BatchSummaryOut]):
    pass


class BatchOut(BatchSummaryOut):
    warehouse_id: int
    supervisor_id: int | None
    sachets_per_bag: int
    sachets_produced: int | None
    loose_sachets: int | None
    material_cost_kobo: int
    started_at: str | None
    completed_at: str | None
    decided_by: int | None
    decided_at: str | None
    rejection_reason: str | None
    materials_consumed: list[MaterialUseOut]
    quality_tests: list[QualityTestOut]


# ---------------- finished goods ----------------


class FgAdjustIn(StrictModel):
    product_id: int = Field(ge=1)
    warehouse_id: int = Field(1, ge=1)
    movement_type: Literal["adjustment", "damage"]
    quantity_bags: int = Field(description="damage: positive bags written off; adjustment: signed change")
    reason: Reason

    @model_validator(mode="after")
    def _check(self) -> FgAdjustIn:
        if self.quantity_bags == 0 or abs(self.quantity_bags) > 10**8:
            raise ValueError("quantity_bags must be non-zero and within range")
        if self.movement_type == "damage" and self.quantity_bags < 0:
            raise ValueError("damage is a positive number of bags written off")
        return self


class FgCountIn(StrictModel):
    product_id: int = Field(ge=1)
    warehouse_id: int = Field(1, ge=1)
    counted_bags: int = Field(ge=0, le=10**8)
    reason: Reason


class FgBalanceOut(OutModel):
    product_id: int
    warehouse_id: int
    bags: int


class FgStockOut(OutModel):
    product_id: int
    product_name: str
    warehouse_id: int
    warehouse_name: str
    price_per_bag_kobo: int
    bags: int
    value_kobo: int


class FgStockList(OutModel):
    items: list[FgStockOut]


class FgMovementQuery(PageQuery):
    product_id: int | None = Field(None, ge=1)
    movement_type: Literal["production", "sale", "return", "adjustment", "damage"] | None = None


class FgMovementOut(OutModel):
    id: int
    product_id: int
    warehouse_id: int
    batch_id: int | None
    movement_type: str
    quantity_bags: int
    reference_type: str | None
    reference_id: int | None
    reason: str | None
    created_by: int | None
    created_at: str


class FgMovementPage(Page[FgMovementOut]):
    pass


class WarehouseIn(StrictModel):
    name: Name
    location: ShortText | None = None


class WarehouseOut(OutModel):
    id: int
    name: str
    location: str | None
    created_at: str


class WarehouseList(OutModel):
    items: list[WarehouseOut]

