from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, SilverMaterializeRequest
from app.services.silver_gold import get_silver_gold_service

router = APIRouter(prefix="/api/v1/silver", tags=["silver"])
svc = get_silver_gold_service()


@router.post("/materialize", response_model=APIResponse)
def materialize_silver(req: SilverMaterializeRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="silver.materialize",
    )
    try:
        out = svc.materialize_silver(
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            bronze_dataset=req.bronze_dataset,
            silver_dataset=req.silver_dataset,
            mode=req.mode,
        )
        return APIResponse(success=True, message="silver materialized", data=out)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/datasets", response_model=APIResponse)
def list_silver_datasets(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="silver.list",
    )
    items = svc.list_layer_datasets(tenant_id=tenant_id, domain_id=domain_id, data_product_id=data_product_id, layer="silver")
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})
