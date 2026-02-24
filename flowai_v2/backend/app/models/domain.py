from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    POSTGRES = "postgres"
    MYSQL = "mysql"
    SQLSERVER = "sqlserver"
    ORACLE = "oracle"
    MONGODB = "mongodb"
    REST = "rest"
    FILE = "file"
    STREAM = "stream"


class AssetClass(str, Enum):
    STRUCTURED = "structured"
    SEMI_STRUCTURED = "semi_structured"
    UNSTRUCTURED = "unstructured"
    MEDIA = "media"


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    APPROVAL_REQUIRED = "approval_required"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class MappingStatus(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    AUTO_APPROVED = "auto_approved"


class QualitySeverity(str, Enum):
    INFO = "info"
    WARN = "warn"
    ERROR = "error"
    CRITICAL = "critical"


class Tenant(BaseModel):
    tenant_id: str
    name: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    settings: dict[str, Any] = Field(default_factory=dict)


class SourceConnection(BaseModel):
    source_id: str
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    name: str
    source_type: SourceType
    config: dict[str, Any] = Field(default_factory=dict)
    credentials_ref: str | None = None
    enabled: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class IngestPolicy(BaseModel):
    mode: str = "append"  # append | overwrite | merge
    incremental_key: str | None = None
    watermark: str | None = None
    partition_by: list[str] = Field(default_factory=list)
    dedupe_keys: list[str] = Field(default_factory=list)
    allow_schema_evolution: bool = True
    require_approval_on_schema_break: bool = True
    profile_enabled: bool = True
    profile_use_cache: bool = True
    quality_gate_enabled: bool = True
    quality_block_on: list[str] = Field(default_factory=lambda: ["critical", "error"])
    mapping_gate_enabled: bool = True
    mapping_auto_approve_min_confidence: float = 0.92
    contract_enforcement_enabled: bool = True


class IngestRequest(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    domain_name: str | None = None
    data_product_id: str = "default"
    source_id: str
    objects: list[str] = Field(default_factory=list)
    policy: IngestPolicy = Field(default_factory=IngestPolicy)
    user_prompt: str | None = None
    run_label: str | None = None
    approval_id: str | None = None


class IngestRun(BaseModel):
    run_id: str
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    source_id: str
    status: RunStatus = RunStatus.PENDING
    started_at: datetime = Field(default_factory=datetime.utcnow)
    ended_at: datetime | None = None
    error: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    logs: list[str] = Field(default_factory=list)


class MetadataProfile(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str
    dataset_name: str
    asset_class: AssetClass
    detected_schema: dict[str, Any] = Field(default_factory=dict)
    inferred_keys: list[str] = Field(default_factory=list)
    inferred_timestamps: list[str] = Field(default_factory=list)
    pii_flags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    summary: Any | None = None


class GlossaryEntry(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str
    dataset_name: str
    term: str
    definition: str
    column_name: str | None = None


class AuditEvent(BaseModel):
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str | None = None
    actor: str = "agent"
    action: str
    details: dict[str, Any] = Field(default_factory=dict)
    at: datetime = Field(default_factory=datetime.utcnow)


class ApprovalRequest(BaseModel):
    approval_id: str
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    source_id: str
    run_id: str
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)
    status: ApprovalStatus = ApprovalStatus.PENDING
    requested_at: datetime = Field(default_factory=datetime.utcnow)
    decided_at: datetime | None = None
    decided_by: str | None = None
    decision_note: str | None = None


class SemanticMappingRule(BaseModel):
    mapping_id: str
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    source_dataset: str
    source_column: str
    target_entity: str
    target_column: str
    transform_expr: str | None = None
    confidence: float = 0.0
    status: MappingStatus = MappingStatus.PROPOSED
    reason: str | None = None
    run_id: str | None = None
    approved_by: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class QualityCheckResult(BaseModel):
    check_id: str
    tenant_id: str
    domain_id: str = "default"
    data_product_id: str = "default"
    run_id: str
    dataset_name: str
    check_name: str
    severity: QualitySeverity = QualitySeverity.WARN
    passed: bool = True
    metric_value: Any | None = None
    threshold: Any | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class DatasetContract(BaseModel):
    contract_id: str
    tenant_id: str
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
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
