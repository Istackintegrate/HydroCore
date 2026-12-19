"""Schemas for equipment, maintenance, distribution, returns and the AI assistant."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import Field

from app.schemas.commerce import InvoiceOut, OrderLineOut
from app.schemas.common import Kobo, Name, OutModel, Page, PageQuery, Phone, ShortText, StrictModel

EquipmentKind = Literal["production_machine", "water_treatment", "storage_tank", "pump", "generator", "vehicle",
                        "other"]
EquipmentStatus = Literal["operational", "under_maintenance", "broken_down", "retired"]


class EquipmentIn(StrictModel):
    name: Name
    kind: EquipmentKind
    serial_number: str | None = Field(None, max_length=60)
    location: str | None = Field(None, max_length=120)
    maintenance_interval_days: int | None = Field(None, gt=0, le=3650)
    last_serviced_on: date | None = None


class EquipmentUpdateIn(StrictModel):
    name: Name | None = None
    serial_number: str | None = Field(None, max_length=60)
    location: str | None = Field(None, max_length=120)
    maintenance_interval_days: int | None = Field(None, gt=0, le=3650)
    status: Literal["retired"] | None = Field(None, description="Other statuses change through maintenance records")


class EquipmentQuery(PageQuery):
    kind: EquipmentKind | None = None
    status: EquipmentStatus | None = None


class MaintenanceIn(StrictModel):
    kind: Literal["scheduled", "breakdown", "repair", "inspection"]
    description: str = Field(min_length=3, max_length=500)
    completed: bool = False
    downtime_minutes: int = Field(0, ge=0, le=60 * 24 * 90)
    cost_kobo: Kobo = 0
    expense_category_id: int | None = Field(None, ge=1, description="Post the cost to expenses in this category")
    performed_by: Name | None = None


class CompleteMaintenanceIn(StrictModel):
    downtime_minutes: int = Field(ge=0, le=60 * 24 * 90)


class MaintenanceOut(OutModel):
    id: int
    kind: str
    description: str
    started_at: str
    completed_at: str | None
    downtime_minutes: int
    cost_kobo: int
    expense_id: int | None
    performed_by: str | None
    recorded_by: int | None


class EquipmentOut(OutModel):
    id: int
    name: str
    kind: str
    serial_number: str | None
    location: str | None
    status: str
    maintenance_interval_days: int | None
    last_serviced_on: str | None
    created_at: str


class EquipmentDetailOut(EquipmentOut):
    maintenance: list[MaintenanceOut]


class EquipmentPage(Page[EquipmentOut]):
    pass


class DueOut(OutModel):
    id: int
    name: str
    kind: str
    status: str
    maintenance_interval_days: int
    last_serviced_on: str | None
    due_on: str | None


class DueList(OutModel):
    items: list[DueOut]


class VehicleIn(StrictModel):
    plate_number: str = Field(min_length=3, max_length=15, pattern=r"^[A-Za-z0-9 -]+$")
    description: ShortText | None = None
    capacity_bags: int | None = Field(None, gt=0, le=100_000)


class VehicleOut(OutModel):
    id: int
    plate_number: str
    description: str | None
    capacity_bags: int | None
    is_active: bool


class VehicleList(OutModel):
    items: list[VehicleOut]


class DriverIn(StrictModel):
    full_name: Name
    phone: Phone | None = None
    licence_number: str | None = Field(None, max_length=30)


class DriverOut(OutModel):
    id: int
    full_name: str
    phone: str | None
    licence_number: str | None
    is_active: bool


class DriverList(OutModel):
    items: list[DriverOut]


class DeliveryIn(StrictModel):
    order_id: int = Field(ge=1)
    destination: str = Field(min_length=3, max_length=300)
    scheduled_for: date
    vehicle_id: int | None = Field(None, ge=1)
    driver_id: int | None = Field(None, ge=1)
    notes: ShortText | None = None


class AssignIn(StrictModel):
    vehicle_id: int | None = Field(None, ge=1)
    driver_id: int | None = Field(None, ge=1)


class DeliveryStatusIn(StrictModel):
    status: Literal["dispatched", "delivered", "failed", "cancelled", "scheduled"]
    received_by_name: Name | None = None
    notes: ShortText | None = None


class DeliveryQuery(PageQuery):
    status: Literal["scheduled", "dispatched", "delivered", "failed", "cancelled"] | None = None
    driver_id: int | None = Field(None, ge=1)


class ReturnOut(OutModel):
    id: int
    product_id: int
    bags: int
    condition: str
    credit_kobo: int
    reason: str
    created_at: str


class DeliverySummaryOut(OutModel):
    id: int
    delivery_number: str
    order_id: int
    order_number: str
    customer_name: str | None
    status: str
    destination: str
    scheduled_for: str
    driver_id: int | None
    vehicle_id: int | None
    delivered_at: str | None


class DeliveryPage(Page[DeliverySummaryOut]):
    pass


class DeliveryOut(DeliverySummaryOut):
    customer_id: int | None
    plate_number: str | None
    driver_name: str | None
    dispatched_at: str | None
    received_by_name: str | None
    notes: str | None
    returns: list[ReturnOut]


class ReturnLineIn(StrictModel):
    product_id: int = Field(ge=1)
    bags: int = Field(gt=0, le=10**6)
    condition: Literal["good", "damaged"]


class ReturnIn(StrictModel):
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=30)
    reason: str = Field(min_length=3, max_length=300)
    delivery_id: int | None = Field(None, ge=1)


class OrderWithReturnsOut(OutModel):
    id: int
    order_number: str
    status: str
    total_kobo: int
    lines: list[OrderLineOut]
    invoice: InvoiceOut | None
    returns: list[ReturnOut]


class ChatTurn(StrictModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class AskIn(StrictModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)  # earlier messages, so it can follow the chat


class AskOut(OutModel):
    answer: str
    mode: Literal["ai", "rules"]
    sources: list[dict[str, Any]]
    note: str | None
    generated_at: str


class AlertAnalysisOut(OutModel):
    alert_id: int
    findings: list[str]
    recommended_action: str
    ai_summary: str | None
    mode: Literal["ai", "rules"]
    generated_at: str
    note: str | None = None
