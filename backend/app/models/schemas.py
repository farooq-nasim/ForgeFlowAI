"""Pydantic schemas for MeridianFlowAI API request/response models."""
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────────────

class PipelineStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DataLayer(str, Enum):
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"


class AgentType(str, Enum):
    INGEST = "ingest"
    QUALITY = "quality"
    TRANSFORM = "transform"   # Silver → Gold
    ML = "ml"
    ANALYTICS = "analytics"
    EXPORT = "export"
    VALIDATOR = "validator"


class SourceType(str, Enum):
    POSTGRESQL = "postgresql"
    MYSQL = "mysql"
    SQLITE = "sqlite"
    CSV = "csv"
    TSV = "tsv"
    PARQUET = "parquet"
    PQ = "pq"
    JSON = "json"
    JSONL = "jsonl"
    NDJSON = "ndjson"
    AVRO = "avro"
    EXCEL = "excel"
    TEXT = "text"
    IMAGE = "image"
    REST_API = "rest_api"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalType(str, Enum):
    TOOL_EXECUTION = "tool_execution"
    SCHEMA_CHANGE = "schema_change"
    MODEL_DEPLOYMENT = "model_deployment"
    DATA_MODIFICATION = "data_modification"
    CRITICAL_OPERATION = "critical_operation"


# ── Base ──────────────────────────────────────────────────────────────────────

class BaseResponse(BaseModel):
    success: bool
    message: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ── Source Connection ──────────────────────────────────────────────────────────

class SourceConnectionCreate(BaseModel):
    name: str
    source_type: SourceType
    host: Optional[str] = None
    port: Optional[int] = None
    database: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    file_path: Optional[str] = None
    api_url: Optional[str] = None
    extra_config: dict[str, Any] = {}


class SourceConnection(BaseModel):
    id: str
    name: str
    source_type: SourceType
    host: Optional[str] = None
    port: Optional[int] = None
    database: Optional[str] = None
    username: Optional[str] = None
    file_path: Optional[str] = None
    api_url: Optional[str] = None
    status: str = "unknown"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_tested: Optional[datetime] = None


# ── Ingest ────────────────────────────────────────────────────────────────────

class IngestRequest(BaseModel):
    source_id: str                              # SourceConnection id
    tables: Optional[list[str]] = None          # None = all tables
    target_namespace: str = "bronze"            # Iceberg namespace
    target_schema: str = "bronze"               # Postgres schema
    incremental: bool = False
    timestamp_column: Optional[str] = None
    generate_metadata: bool = True
    generate_glossary: bool = True
    llm_model: Optional[str] = None            # override default Ollama model


class IngestResult(BaseModel):
    source: str
    tables_ingested: int
    rows_ingested: int
    metadata_extracted: bool
    glossary_terms_generated: int
    duration_seconds: float
    bronze_tables: list[str] = []
    errors: list[str] = []


# ── Agent ─────────────────────────────────────────────────────────────────────

class AgentRunRequest(BaseModel):
    agent_type: AgentType
    parameters: dict[str, Any] = {}


class AgentResult(BaseModel):
    agent_type: AgentType
    status: PipelineStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    logs: list[str] = []


class AgentRunRecord(BaseModel):
    """Stored record of a completed agent run."""
    id: str
    agent_type: AgentType
    status: PipelineStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    summary: Optional[str] = None
    error: Optional[str] = None
    parameters: dict[str, Any] = {}


# ── Pipeline / Layer Stats ────────────────────────────────────────────────────

class TableInfo(BaseModel):
    name: str
    schema_name: Optional[str] = None
    namespace: Optional[str] = None     # Iceberg namespace
    row_count: Optional[int] = None
    columns: list[dict[str, Any]] = []
    source: str = "postgres"            # "postgres" | "iceberg"


class LayerStats(BaseModel):
    layer: DataLayer
    table_count: int
    total_rows: int
    tables: list[TableInfo] = []


class PipelineStatus2(BaseModel):
    """Overall pipeline health and layer stats."""
    status: str
    bronze: LayerStats
    silver: LayerStats
    gold: LayerStats
    last_updated: datetime = Field(default_factory=datetime.utcnow)


# ── Metadata & Glossary ───────────────────────────────────────────────────────

class MetadataEntry(BaseModel):
    table_name: str
    source_database: str
    column_name: str
    data_type: str
    description: Optional[str] = None
    is_primary_key: bool = False
    is_nullable: bool = True
    sample_values: list[str] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)


class GlossaryEntry(BaseModel):
    term: str
    definition: str
    source_table: str
    source_column: Optional[str] = None
    data_type: Optional[str] = None
    examples: list[str] = []
    related_terms: list[str] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ── Human-in-the-Loop ─────────────────────────────────────────────────────────

class HumanApprovalRequest(BaseModel):
    approval_id: str
    agent_type: AgentType
    approval_type: ApprovalType
    title: str
    description: str
    tool_name: Optional[str] = None
    tool_args: Optional[dict[str, Any]] = None
    impact_summary: Optional[str] = None
    affected_tables: list[str] = []
    risk_level: str = "medium"          # low | medium | high | critical
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None


class ApprovalDecision(BaseModel):
    approved: bool
    reason: Optional[str] = None
    modified_args: Optional[dict[str, Any]] = None


# ── SSE Event ─────────────────────────────────────────────────────────────────

class SSEEvent(BaseModel):
    """Standard SSE progress event emitted by agents."""
    event: str          # start | log | tool_call | tool_result | done | error
    msg: str
    pct: int = 0        # 0-100 progress
    data: dict[str, Any] = {}


# ── ML ────────────────────────────────────────────────────────────────────────

class ModelMetrics(BaseModel):
    model_name: str
    version: str
    model_type: str
    mae: float
    rmse: float
    r2_score: float
    trained_at: datetime
    features: list[str] = []


class PredictionRequest(BaseModel):
    features: dict[str, Any]
    model_version: Optional[str] = None


class PredictionResponse(BaseModel):
    prediction_id: str
    predicted_value: float
    confidence_interval: tuple[float, float]
    model_version: str
    input_features: dict[str, Any]
