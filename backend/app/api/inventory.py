from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.errors import BusinessRuleError
from app.core.routing import endpoint
from app.schemas.common import PageQuery
from app.schemas.operations import (ExpiringList, ExpiringQuery, FgAdjustIn, FgBalanceOut, FgCountIn, FgMovementPage,
                                    FgMovementQuery, FgStockList, MaterialIn, MaterialMovementIn, MaterialOut,
                                    MaterialPage, MaterialQuery, MaterialUpdateIn, MovementPage, PoIn, PoOut, PoPage,
                                    PoQuery, PoStatusIn, ReceiveIn, StockCountIn, SupplierDetailOut, SupplierIn,
                                    SupplierPage, SupplierPaymentIn, SupplierPaymentOut, SupplierUpdateIn,
                                    WarehouseIn, WarehouseList, WarehouseOut)
from app.services import inventory_service as svc

materials_bp = Blueprint("materials", __name__, url_prefix="/api/v1/materials")
suppliers_bp = Blueprint("suppliers", __name__, url_prefix="/api/v1/suppliers")
procurement_bp = Blueprint("procurement", __name__, url_prefix="/api/v1/purchase-orders")
stock_bp = Blueprint("finished_goods", __name__, url_prefix="/api/v1/inventory")


def _page(items: list[Any], total: int, query: PageQuery) -> dict[str, Any]:
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


# ---------------- materials ----------------

@endpoint(materials_bp, "", method="POST", permission="materials:write", body=MaterialIn, response=MaterialOut,
          status=201, summary="Register a raw material")
def create_material(ctx: Ctx, body: MaterialIn) -> dict[str, Any]:
    return svc.create_material(ctx, body.model_dump())


@endpoint(materials_bp, "", permission="materials:read", query=MaterialQuery, response=MaterialPage,
          summary="Raw materials with current balances; low_stock=true lists items at or below reorder level")
def list_materials(ctx: Ctx, query: MaterialQuery) -> dict[str, Any]:
    items, total = svc.list_materials(ctx, page=query.page, page_size=query.page_size, category=query.category,
                                      low_stock=query.low_stock, search=query.search)
    return _page(items, total, query)


@endpoint(materials_bp, "/expiring", permission="materials:read", query=ExpiringQuery, response=ExpiringList,
          summary="Received lots expiring within the given number of days")
def expiring(ctx: Ctx, query: ExpiringQuery) -> dict[str, Any]:
    return {"items": svc.expiring_materials(ctx, query.within_days)}


@endpoint(materials_bp, "/<int:material_id>", permission="materials:read", response=MaterialOut,
          summary="One raw material with its balance")
def get_material(ctx: Ctx, material_id: int) -> dict[str, Any]:
    return svc.get_material(ctx, material_id)


@endpoint(materials_bp, "/<int:material_id>", method="PATCH", permission="materials:write", body=MaterialUpdateIn,
          response=MaterialOut, summary="Update a raw material (cost changes only through receipts)")
def update_material(ctx: Ctx, material_id: int, body: MaterialUpdateIn) -> dict[str, Any]:
    return svc.update_material(ctx, material_id, body.model_dump(exclude_unset=True))


@endpoint(materials_bp, "/<int:material_id>/movements", permission="materials:read", query=PageQuery,
          response=MovementPage, summary="Stock ledger for one raw material")
def material_movements(ctx: Ctx, material_id: int, query: PageQuery) -> dict[str, Any]:
    items, total = svc.list_material_movements(ctx, material_id, query.page, query.page_size)
    return _page(items, total, query)


@endpoint(materials_bp, "/<int:material_id>/issues", method="POST", permission="stock:issue",
          body=MaterialMovementIn, response=MaterialOut, status=201,
          summary="Issue material out of stock (movement_type must be issue)")
def issue_material(ctx: Ctx, material_id: int, body: MaterialMovementIn) -> dict[str, Any]:
    if body.movement_type != "issue":
        raise BusinessRuleError("Use /adjustments for adjustments and damage", code="WRONG_ENDPOINT")
    return svc.record_material_movement(ctx, material_id, movement_type="issue", quantity=body.quantity,
                                        reason=body.reason)


@endpoint(materials_bp, "/<int:material_id>/adjustments", method="POST", permission="stock:adjust",
          body=MaterialMovementIn, response=MaterialOut, status=201,
          summary="Adjust stock or write off damaged material, with a reason")
def adjust_material(ctx: Ctx, material_id: int, body: MaterialMovementIn) -> dict[str, Any]:
    if body.movement_type == "issue":
        raise BusinessRuleError("Use /issues to issue material", code="WRONG_ENDPOINT")
    return svc.record_material_movement(ctx, material_id, movement_type=body.movement_type, quantity=body.quantity,
                                        reason=body.reason)


@endpoint(materials_bp, "/<int:material_id>/stock-counts", method="POST", permission="stock:adjust",
          body=StockCountIn, response=MaterialOut, status=201,
          summary="Record a physical count; the difference is posted as an adjustment")
def count_material(ctx: Ctx, material_id: int, body: StockCountIn) -> dict[str, Any]:
    return svc.count_material(ctx, material_id, body.counted_quantity, body.reason)


# ---------------- suppliers ----------------

@endpoint(suppliers_bp, "", method="POST", permission="suppliers:write", body=SupplierIn, response=SupplierDetailOut,
          status=201, summary="Register a supplier")
def create_supplier(ctx: Ctx, body: SupplierIn) -> dict[str, Any]:
    supplier = svc.create_supplier(ctx, body.model_dump())
    return svc.get_supplier(ctx, supplier["id"])


@endpoint(suppliers_bp, "", permission="suppliers:read", query=PageQuery, response=SupplierPage,
          summary="Suppliers with the balance owed to each")
def list_suppliers(ctx: Ctx, query: PageQuery) -> dict[str, Any]:
    items, total = svc.list_suppliers(ctx, query.page, query.page_size)
    return _page(items, total, query)


@endpoint(suppliers_bp, "/<int:supplier_id>", permission="suppliers:read", response=SupplierDetailOut,
          summary="Supplier with receipts and payments")
def get_supplier(ctx: Ctx, supplier_id: int) -> dict[str, Any]:
    return svc.get_supplier(ctx, supplier_id)


@endpoint(suppliers_bp, "/<int:supplier_id>", method="PATCH", permission="suppliers:write", body=SupplierUpdateIn,
          response=SupplierDetailOut, summary="Update a supplier")
def update_supplier(ctx: Ctx, supplier_id: int, body: SupplierUpdateIn) -> dict[str, Any]:
    return svc.update_supplier(ctx, supplier_id, body.model_dump(exclude_unset=True))


@endpoint(suppliers_bp, "/<int:supplier_id>/payments", method="POST", permission="supplier_payments:write",
          body=SupplierPaymentIn, response=SupplierPaymentOut, status=201,
          summary="Record a payment to a supplier (idempotent on idempotency_key)")
def pay_supplier(ctx: Ctx, supplier_id: int, body: SupplierPaymentIn) -> dict[str, Any]:
    payment, _created = svc.pay_supplier(ctx, supplier_id, **body.model_dump())
    return payment


# ---------------- purchase orders ----------------

@endpoint(procurement_bp, "", method="POST", permission="procurement:write", body=PoIn, response=PoOut, status=201,
          summary="Create a draft purchase order; totals are computed on the server")
def create_po(ctx: Ctx, body: PoIn) -> dict[str, Any]:
    return svc.create_po(ctx, body.supplier_id, [line.model_dump() for line in body.lines], body.notes)


@endpoint(procurement_bp, "", permission="procurement:read", query=PoQuery, response=PoPage,
          summary="Purchase orders")
def list_pos(ctx: Ctx, query: PoQuery) -> dict[str, Any]:
    items, total = svc.list_pos(ctx, page=query.page, page_size=query.page_size, status=query.status,
                                supplier_id=query.supplier_id)
    return _page(items, total, query)


@endpoint(procurement_bp, "/<int:po_id>", permission="procurement:read", response=PoOut,
          summary="Purchase order with lines and goods received notes")
def get_po(ctx: Ctx, po_id: int) -> dict[str, Any]:
    return svc.get_po(ctx, po_id)


@endpoint(procurement_bp, "/<int:po_id>/status", method="POST", permission="procurement:approve", body=PoStatusIn,
          response=PoOut, summary="Approve or cancel a purchase order (approver must not be the creator)")
def po_status(ctx: Ctx, po_id: int, body: PoStatusIn) -> dict[str, Any]:
    return svc.change_po_status(ctx, po_id, body.status)


@endpoint(procurement_bp, "/<int:po_id>/receipts", method="POST", permission="procurement:receive", body=ReceiveIn,
          response=PoOut, status=201, summary="Receive goods (GRN); stock and average cost update automatically")
def receive_po(ctx: Ctx, po_id: int, body: ReceiveIn) -> dict[str, Any]:
    return svc.receive_po(ctx, po_id, [line.model_dump(mode="json") for line in body.lines])


# ---------------- finished goods and warehouses ----------------

@endpoint(stock_bp, "/finished-goods", permission="inventory:read", response=FgStockList,
          summary="Finished goods by product and warehouse, valued at list price")
def fg_stock(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.finished_goods_stock(ctx)}


@endpoint(stock_bp, "/finished-goods/movements", permission="inventory:read", query=FgMovementQuery,
          response=FgMovementPage, summary="Finished goods ledger")
def fg_movements(ctx: Ctx, query: FgMovementQuery) -> dict[str, Any]:
    items, total = svc.list_fg_movements(ctx, page=query.page, page_size=query.page_size,
                                         product_id=query.product_id, movement_type=query.movement_type)
    return _page(items, total, query)


@endpoint(stock_bp, "/finished-goods/adjustments", method="POST", permission="stock:adjust", body=FgAdjustIn,
          response=FgBalanceOut, status=201, summary="Adjust finished goods or write off damaged bags")
def fg_adjust(ctx: Ctx, body: FgAdjustIn) -> dict[str, Any]:
    return svc.adjust_finished_goods(ctx, **body.model_dump())


@endpoint(stock_bp, "/finished-goods/stock-counts", method="POST", permission="stock:adjust", body=FgCountIn,
          response=FgBalanceOut, status=201, summary="Record a physical count of finished goods")
def fg_count(ctx: Ctx, body: FgCountIn) -> dict[str, Any]:
    return svc.count_finished_goods(ctx, **body.model_dump())


@endpoint(stock_bp, "/warehouses", permission="inventory:read", response=WarehouseList, summary="Warehouses")
def list_warehouses(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.list_warehouses(ctx)}


@endpoint(stock_bp, "/warehouses", method="POST", permission="products:write", body=WarehouseIn,
          response=WarehouseOut, status=201, summary="Add a warehouse")
def create_warehouse(ctx: Ctx, body: WarehouseIn) -> dict[str, Any]:
    return svc.create_warehouse(ctx, body.name, body.location)
