from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.assets import (AlertAnalysisOut, AskIn, AskOut, AssignIn, CompleteMaintenanceIn, DeliveryIn,
                                DeliveryOut, DeliveryPage, DeliveryQuery, DeliveryStatusIn, DriverIn, DriverList,
                                DriverOut, DueList, EquipmentDetailOut, EquipmentIn, EquipmentPage, EquipmentQuery,
                                EquipmentUpdateIn, MaintenanceIn, OrderWithReturnsOut, ReturnIn, VehicleIn,
                                VehicleList, VehicleOut)
from app.services import assistant_service, operations_service as svc

equipment_bp = Blueprint("equipment", __name__, url_prefix="/api/v1/equipment")
distribution_bp = Blueprint("distribution", __name__, url_prefix="/api/v1/distribution")
returns_bp = Blueprint("returns", __name__, url_prefix="/api/v1/sales-orders")
assistant_bp = Blueprint("assistant", __name__, url_prefix="/api/v1/assistant")
analysis_bp = Blueprint("security_analysis", __name__, url_prefix="/api/v1/security")


@endpoint(equipment_bp, "", method="POST", permission="equipment:write", body=EquipmentIn, response=EquipmentDetailOut,
          status=201, summary="Register equipment with an optional service interval")
def create_equipment(ctx: Ctx, body: EquipmentIn) -> dict[str, Any]:
    return svc.create_equipment(ctx, body.model_dump())


@endpoint(equipment_bp, "", permission="equipment:read", query=EquipmentQuery, response=EquipmentPage,
          summary="Equipment")
def list_equipment(ctx: Ctx, query: EquipmentQuery) -> dict[str, Any]:
    items, total = svc.list_equipment(ctx, page=query.page, page_size=query.page_size, kind=query.kind,
                                      status=query.status)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(equipment_bp, "/maintenance-due", permission="equipment:read", response=DueList,
          summary="Equipment due or overdue for service")
def maintenance_due(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.maintenance_due(ctx)}


@endpoint(equipment_bp, "/<int:equipment_id>", permission="equipment:read", response=EquipmentDetailOut,
          summary="Equipment with maintenance history")
def get_equipment(ctx: Ctx, equipment_id: int) -> dict[str, Any]:
    return svc.get_equipment(ctx, equipment_id)


@endpoint(equipment_bp, "/<int:equipment_id>", method="PATCH", permission="equipment:write", body=EquipmentUpdateIn,
          response=EquipmentDetailOut, summary="Update equipment details or retire it")
def update_equipment(ctx: Ctx, equipment_id: int, body: EquipmentUpdateIn) -> dict[str, Any]:
    return svc.update_equipment(ctx, equipment_id, body.model_dump(exclude_unset=True))


@endpoint(equipment_bp, "/<int:equipment_id>/maintenance", method="POST", permission="equipment:write",
          body=MaintenanceIn, response=EquipmentDetailOut, status=201,
          summary="Record service, inspection, repair or a breakdown; optionally post its cost to expenses")
def record_maintenance(ctx: Ctx, equipment_id: int, body: MaintenanceIn) -> dict[str, Any]:
    return svc.record_maintenance(ctx, equipment_id, body.model_dump())


@endpoint(equipment_bp, "/<int:equipment_id>/maintenance/<int:record_id>/complete", method="POST",
          permission="equipment:write", body=CompleteMaintenanceIn, response=EquipmentDetailOut,
          summary="Close an open maintenance or breakdown record and return the equipment to service")
def complete_maintenance(ctx: Ctx, equipment_id: int, record_id: int, body: CompleteMaintenanceIn) -> dict[str, Any]:
    return svc.complete_maintenance(ctx, equipment_id, record_id, body.downtime_minutes)


@endpoint(distribution_bp, "/vehicles", method="POST", permission="distribution:write", body=VehicleIn,
          response=VehicleOut, status=201, summary="Add a delivery vehicle")
def create_vehicle(ctx: Ctx, body: VehicleIn) -> dict[str, Any]:
    return svc.create_vehicle(ctx, body.model_dump())


@endpoint(distribution_bp, "/vehicles", permission="distribution:read", response=VehicleList, summary="Vehicles")
def list_vehicles(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.list_vehicles(ctx)}


@endpoint(distribution_bp, "/drivers", method="POST", permission="distribution:write", body=DriverIn,
          response=DriverOut, status=201, summary="Add a driver")
def create_driver(ctx: Ctx, body: DriverIn) -> dict[str, Any]:
    return svc.create_driver(ctx, body.model_dump())


@endpoint(distribution_bp, "/drivers", permission="distribution:read", response=DriverList, summary="Drivers")
def list_drivers(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.list_drivers(ctx)}


@endpoint(distribution_bp, "/deliveries", method="POST", permission="distribution:write", body=DeliveryIn,
          response=DeliveryOut, status=201, summary="Schedule delivery of a confirmed order")
def schedule_delivery(ctx: Ctx, body: DeliveryIn) -> dict[str, Any]:
    return svc.schedule_delivery(ctx, body.model_dump())


@endpoint(distribution_bp, "/deliveries", permission="distribution:read", query=DeliveryQuery, response=DeliveryPage,
          summary="Deliveries")
def list_deliveries(ctx: Ctx, query: DeliveryQuery) -> dict[str, Any]:
    items, total = svc.list_deliveries(ctx, page=query.page, page_size=query.page_size, status=query.status,
                                       driver_id=query.driver_id)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(distribution_bp, "/deliveries/<int:delivery_id>", permission="distribution:read", response=DeliveryOut,
          summary="Delivery note")
def get_delivery(ctx: Ctx, delivery_id: int) -> dict[str, Any]:
    return svc.get_delivery(ctx, delivery_id)


@endpoint(distribution_bp, "/deliveries/<int:delivery_id>/assign", method="POST", permission="distribution:write",
          body=AssignIn, response=DeliveryOut, summary="Assign vehicle and driver")
def assign(ctx: Ctx, delivery_id: int, body: AssignIn) -> dict[str, Any]:
    return svc.assign_delivery(ctx, delivery_id, body.vehicle_id, body.driver_id)


@endpoint(distribution_bp, "/deliveries/<int:delivery_id>/status", method="POST", permission="distribution:write",
          body=DeliveryStatusIn, response=DeliveryOut,
          summary="Dispatch, confirm delivery (with receiver's name), mark failed, cancel or reschedule")
def delivery_status(ctx: Ctx, delivery_id: int, body: DeliveryStatusIn) -> dict[str, Any]:
    return svc.change_delivery_status(ctx, delivery_id, body.model_dump())


@endpoint(returns_bp, "/<int:order_id>/returns", method="POST", permission="distribution:write", body=ReturnIn,
          response=OrderWithReturnsOut, status=201,
          summary="Record returned bags: good bags go back to stock, damaged are written off; the invoice is credited")
def record_return(ctx: Ctx, order_id: int, body: ReturnIn) -> dict[str, Any]:
    return svc.record_return(ctx, order_id, body.model_dump())


@endpoint(assistant_bp, "/ask", method="POST", permission="assistant:use", body=AskIn, response=AskOut,
          rate_limit=(20, 60), summary="Ask the business assistant; answers use only data you are allowed to see")
def ask(ctx: Ctx, body: AskIn) -> dict[str, Any]:
    return assistant_service.ask(ctx, body.question, [t.model_dump() for t in body.history])


@endpoint(analysis_bp, "/alerts/<int:alert_id>/analysis", method="POST", permission="security:read",
          response=AlertAnalysisOut, rate_limit=(20, 60),
          summary="Rule-engine findings for an alert, plus an AI summary when configured")
def analyse(ctx: Ctx, alert_id: int) -> dict[str, Any]:
    return assistant_service.analyse_alert(ctx, alert_id)
