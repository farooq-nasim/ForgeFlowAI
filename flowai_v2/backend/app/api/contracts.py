from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Request

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, ContractUpsertRequest
from app.models.domain import DatasetContract
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/contracts", tags=["contracts"])
repo = get_repo()


@router.put("/{dataset_name}", response_model=APIResponse)
def upsert_contract(dataset_name: str, req: ContractUpsertRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="contracts.upsert",
    )
    now = datetime.utcnow()
    contract = DatasetContract(
        contract_id=str(uuid4())[:12],
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        dataset_name=dataset_name,
        version=req.version,
        schema_contract=req.schema_contract,
        required_columns=req.required_columns,
        freshness_sla_minutes=req.freshness_sla_minutes,
        dq_policy=req.dq_policy,
        active=req.active,
        updated_by=req.updated_by,
        created_at=now,
        updated_at=now,
    )
    repo.upsert_dataset_contract(contract)
    saved = repo.get_dataset_contract(
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        dataset_name=dataset_name,
    )
    return APIResponse(success=True, message="contract saved", data={"contract": saved or contract.model_dump(mode="json")})


@router.get("/{dataset_name}", response_model=APIResponse)
def get_contract(
    request: Request,
    dataset_name: str,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="contracts.get",
    )
    item = repo.get_dataset_contract(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        dataset_name=dataset_name,
    )
    return APIResponse(success=True, message="ok", data={"contract": item})
