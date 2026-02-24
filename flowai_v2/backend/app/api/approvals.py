from fastapi import APIRouter, HTTPException, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, ApprovalDecisionRequest
from app.models.domain import ApprovalStatus
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])


@router.get("", response_model=APIResponse)
def list_pending_approvals(
    request: Request,
    tenant_id: str | None = None,
    domain_id: str | None = "default",
    data_product_id: str | None = "default",
):
    repo = get_repo()
    enforce_actor_scope(
        request,
        tenant_id=tenant_id or "default",
        domain_id=domain_id or "default",
        data_product_id=data_product_id or "default",
        action="approvals.list",
    )
    items = repo.list_pending_approvals(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
    )
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.get("/{approval_id}", response_model=APIResponse)
def get_approval(approval_id: str, request: Request):
    repo = get_repo()
    item = repo.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="approval not found")
    enforce_actor_scope(
        request,
        tenant_id=str(item.get("tenant_id") or "default"),
        domain_id=str(item.get("domain_id") or "default"),
        data_product_id=str(item.get("data_product_id") or "default"),
        action="approvals.get",
    )
    return APIResponse(success=True, message="ok", data=item)


@router.post("/{approval_id}/decision", response_model=APIResponse)
def decide_approval(approval_id: str, req: ApprovalDecisionRequest, request: Request):
    repo = get_repo()
    item = repo.get_approval(approval_id)
    if not item:
        raise HTTPException(status_code=404, detail="approval not found")
    enforce_actor_scope(
        request,
        tenant_id=str(item.get("tenant_id") or "default"),
        domain_id=str(item.get("domain_id") or "default"),
        data_product_id=str(item.get("data_product_id") or "default"),
        action="approvals.decide",
    )

    status = ApprovalStatus.APPROVED if req.approved else ApprovalStatus.REJECTED
    updated = repo.update_approval(
        approval_id=approval_id,
        status=status,
        decided_by=req.decided_by,
        note=req.note,
    )
    return APIResponse(success=True, message="decision saved", data=updated or {})
