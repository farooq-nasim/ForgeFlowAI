from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, MappingDecisionRequest, MappingProposalRequest
from app.models.domain import MappingStatus, SemanticMappingRule
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/mappings", tags=["mappings"])
repo = get_repo()


@router.get("", response_model=APIResponse)
def list_mappings(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    dataset: str | None = None,
    run_id: str | None = None,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="mappings.list",
    )
    items = repo.list_mapping_rules(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        source_dataset=dataset,
        run_id=run_id,
    )
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.post("/propose", response_model=APIResponse)
def propose_mapping(req: MappingProposalRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="mappings.propose",
    )
    mapping = SemanticMappingRule(
        mapping_id=str(uuid4())[:12],
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        source_dataset=req.source_dataset,
        source_column=req.source_column,
        target_entity=req.target_entity,
        target_column=req.target_column,
        transform_expr=req.transform_expr,
        confidence=float(req.confidence or 0.0),
        status=MappingStatus.PROPOSED,
        reason=req.reason,
        run_id=req.run_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    repo.save_mapping_rules([mapping])
    return APIResponse(success=True, message="mapping proposed", data={"mapping": mapping.model_dump(mode="json")})


@router.post("/{mapping_id}/approve", response_model=APIResponse)
def approve_mapping(mapping_id: str, req: MappingDecisionRequest, request: Request):
    row = repo.get_mapping_rule(mapping_id)
    if not row:
        raise HTTPException(status_code=404, detail="mapping not found")
    enforce_actor_scope(
        request,
        tenant_id=str(row.get("tenant_id") or "default"),
        domain_id=str(row.get("domain_id") or "default"),
        data_product_id=str(row.get("data_product_id") or "default"),
        action="mappings.approve",
    )
    updated = repo.decide_mapping_rule(mapping_id=mapping_id, approved=req.approved, decided_by=req.decided_by, note=req.note)
    return APIResponse(success=True, message="mapping decision saved", data=updated or {})
