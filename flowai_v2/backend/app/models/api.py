from typing import Any

from pydantic import BaseModel, Field


class APIResponse(BaseModel):
    success: bool
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class BootstrapRequest(BaseModel):
    tenant_id: str = "default"
    tenant_name: str = "Default Tenant"


class SetupConfigRequest(BaseModel):
    tenant_id: str = "default"
    config: dict[str, Any] = Field(default_factory=dict)


class SetupValidateRequest(BaseModel):
    tenant_id: str = "default"
    config: dict[str, Any] = Field(default_factory=dict)


class TenantMergeRequest(BaseModel):
    source_tenant_id: str
    target_tenant_id: str
    target_tenant_name: str | None = None
    delete_source: bool = True


class SourceCreateRequest(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    domain_name: str | None = None
    data_product_id: str = "default"
    name: str
    source_type: str
    config: dict[str, Any] = Field(default_factory=dict)
    credentials_ref: str | None = None


class IngestRunRequest(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    domain_name: str | None = None
    data_product_id: str = "default"
    source_id: str
    objects: list[str] = Field(default_factory=list)
    user_prompt: str | None = None
    policy: dict[str, Any] = Field(default_factory=dict)
    approval_id: str | None = None


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    decided_by: str = "user"
    note: str | None = None


class MappingProposalRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str
    source_dataset: str
    source_column: str
    target_entity: str
    target_column: str
    transform_expr: str | None = None
    confidence: float = 0.0
    reason: str | None = None


class MappingDecisionRequest(BaseModel):
    approved: bool
    decided_by: str = "user"
    note: str | None = None


class QualityValidateRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str
    dataset_name: str
    checks: list[str] = Field(default_factory=lambda: ["not_null", "unique"])
    block_on: list[str] = Field(default_factory=lambda: ["critical", "error"])


class ContractUpsertRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    dataset_name: str
    version: int = 1
    schema_contract: dict[str, Any] = Field(default_factory=dict)
    required_columns: list[str] = Field(default_factory=list)
    freshness_sla_minutes: int | None = None
    dq_policy: dict[str, Any] = Field(default_factory=dict)
    active: bool = True
    updated_by: str | None = None


class SilverMaterializeRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    bronze_dataset: str
    silver_dataset: str
    mode: str = "overwrite"


class GoldMaterializeRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    silver_dataset: str
    gold_dataset: str
    mode: str = "overwrite"
    selected_columns: list[str] = Field(default_factory=list)
