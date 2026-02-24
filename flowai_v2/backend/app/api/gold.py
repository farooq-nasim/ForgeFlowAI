from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, GoldMaterializeRequest
from app.services.silver_gold import get_silver_gold_service

router = APIRouter(prefix="/api/v1/gold", tags=["gold"])
svc = get_silver_gold_service()


@router.post("/materialize", response_model=APIResponse)
def materialize_gold(req: GoldMaterializeRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="gold.materialize",
    )
    try:
        out = svc.materialize_gold(
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            silver_dataset=req.silver_dataset,
            gold_dataset=req.gold_dataset,
            mode=req.mode,
            selected_columns=req.selected_columns,
        )
        return APIResponse(success=True, message="gold materialized", data=out)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/datasets", response_model=APIResponse)
def list_gold_datasets(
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
        action="gold.list",
    )
    items = svc.list_layer_datasets(tenant_id=tenant_id, domain_id=domain_id, data_product_id=data_product_id, layer="gold")
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})
