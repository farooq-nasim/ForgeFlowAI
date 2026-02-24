from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, QualityValidateRequest
from app.services.quality import get_quality_service
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/quality", tags=["quality"])
repo = get_repo()
quality = get_quality_service()


@router.post("/validate", response_model=APIResponse)
def validate_quality(req: QualityValidateRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="quality.validate",
    )
    results = quality.run_checks(
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        run_id=req.run_id,
        dataset_name=req.dataset_name,
        checks=req.checks,
    )
    repo.save_quality_results(results)
    failed = [r for r in results if not r.passed]
    blocked = any((str(r.severity.value).lower() in {s.lower() for s in req.block_on}) for r in failed)
    return APIResponse(
        success=True,
        message="quality validation complete",
        data={
            "tenant_id": req.tenant_id,
            "domain_id": req.domain_id,
            "data_product_id": req.data_product_id,
            "run_id": req.run_id,
            "dataset_name": req.dataset_name,
            "checks_total": len(results),
            "checks_failed": len(failed),
            "blocked": blocked,
            "items": [r.model_dump(mode="json") for r in results],
        },
    )


@router.get("/runs/{run_id}", response_model=APIResponse)
def list_quality_for_run(
    request: Request,
    run_id: str,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    dataset_name: str | None = None,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="quality.list",
    )
    items = repo.list_quality_results(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        run_id=run_id,
        dataset_name=dataset_name,
    )
    failed = [x for x in items if not bool(x.get("passed"))]
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items), "failed": len(failed)})
