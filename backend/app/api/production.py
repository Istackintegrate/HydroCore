from __future__ import annotations

from typing import Any

from flask import Blueprint

from app.core.context import Ctx
from app.core.routing import endpoint
from app.schemas.operations import (BatchCompleteIn, BatchIn, BatchOut, BatchPage, BatchQuery, ProductIn, ProductList,
                                    ProductOut, ProductUpdateIn, QualityTestIn, ReasonIn)
from app.services import production_service as svc

products_bp = Blueprint("products", __name__, url_prefix="/api/v1/products")
batches_bp = Blueprint("production", __name__, url_prefix="/api/v1/production/batches")


@endpoint(products_bp, "", method="POST", permission="products:write", body=ProductIn, response=ProductOut,
          status=201, summary="Create a product (sachet size, sachets per bag, price per bag)")
def create_product(ctx: Ctx, body: ProductIn) -> dict[str, Any]:
    return svc.create_product(ctx, body.model_dump())


@endpoint(products_bp, "", permission="products:read", response=ProductList, summary="Products")
def list_products(ctx: Ctx) -> dict[str, Any]:
    return {"items": svc.list_products(ctx)}


@endpoint(products_bp, "/<int:product_id>", method="PATCH", permission="products:write", body=ProductUpdateIn,
          response=ProductOut, summary="Update a product; existing batches keep their sachets-per-bag snapshot")
def update_product(ctx: Ctx, product_id: int, body: ProductUpdateIn) -> dict[str, Any]:
    return svc.update_product(ctx, product_id, body.model_dump(exclude_unset=True))


@endpoint(batches_bp, "", method="POST", permission="production:write", body=BatchIn, response=BatchOut, status=201,
          summary="Plan a production batch")
def plan_batch(ctx: Ctx, body: BatchIn) -> dict[str, Any]:
    return svc.plan_batch(ctx, body.model_dump())


@endpoint(batches_bp, "", permission="production:read", query=BatchQuery, response=BatchPage,
          summary="Production batches")
def list_batches(ctx: Ctx, query: BatchQuery) -> dict[str, Any]:
    items, total = svc.list_batches(
        ctx, page=query.page, page_size=query.page_size, status=query.status,
        date_from=query.date_from.isoformat() if query.date_from else None,
        date_to=query.date_to.isoformat() if query.date_to else None)
    return {"items": items, "page": query.page, "page_size": query.page_size, "total": total}


@endpoint(batches_bp, "/<int:batch_id>", permission="production:read", response=BatchOut,
          summary="Batch with materials consumed and quality tests")
def get_batch(ctx: Ctx, batch_id: int) -> dict[str, Any]:
    return svc.get_batch(ctx, batch_id)


@endpoint(batches_bp, "/<int:batch_id>/start", method="POST", permission="production:write", response=BatchOut,
          summary="Start a planned batch")
def start_batch(ctx: Ctx, batch_id: int) -> dict[str, Any]:
    return svc.start_batch(ctx, batch_id)


@endpoint(batches_bp, "/<int:batch_id>/complete", method="POST", permission="production:write",
          body=BatchCompleteIn, response=BatchOut,
          summary="Complete a batch: record output and consume materials; bags are calculated from sachets per bag")
def complete_batch(ctx: Ctx, batch_id: int, body: BatchCompleteIn) -> dict[str, Any]:
    return svc.complete_batch(ctx, batch_id, sachets_produced=body.sachets_produced,
                              rejected_sachets=body.rejected_sachets,
                              materials=[m.model_dump() for m in body.materials])


@endpoint(batches_bp, "/<int:batch_id>/cancel", method="POST", permission="production:write", body=ReasonIn,
          response=BatchOut, summary="Cancel a planned or running batch")
def cancel_batch(ctx: Ctx, batch_id: int, body: ReasonIn) -> dict[str, Any]:
    return svc.cancel_batch(ctx, batch_id, body.reason)


@endpoint(batches_bp, "/<int:batch_id>/quality-tests", method="POST", permission="quality:write",
          body=QualityTestIn, response=BatchOut, status=201,
          summary="Record a water quality test; pass or fail is decided on the server")
def quality_test(ctx: Ctx, batch_id: int, body: QualityTestIn) -> dict[str, Any]:
    return svc.record_quality_test(ctx, batch_id, body.model_dump())


@endpoint(batches_bp, "/<int:batch_id>/approve", method="POST", permission="quality:approve", response=BatchOut,
          summary="Approve a batch with a passing test; its bags enter finished goods stock")
def approve_batch(ctx: Ctx, batch_id: int) -> dict[str, Any]:
    return svc.approve_batch(ctx, batch_id)


@endpoint(batches_bp, "/<int:batch_id>/reject", method="POST", permission="quality:approve", body=ReasonIn,
          response=BatchOut, summary="Reject a batch; nothing enters stock")
def reject_batch(ctx: Ctx, batch_id: int, body: ReasonIn) -> dict[str, Any]:
    return svc.reject_batch(ctx, batch_id, body.reason)
