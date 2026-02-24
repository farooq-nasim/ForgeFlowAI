"""SQLAlchemy ORM models for the MeridianFlowAI warehouse."""
from sqlalchemy import (
    Boolean,
    Column,
    create_engine,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    TIMESTAMP,
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class SourceConnection(Base):
    __tablename__ = "source_connections"
    __table_args__ = {"schema": "public"}

    id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    source_type = Column(String(50), nullable=False)
    host = Column(String(255))
    port = Column(Integer)
    database = Column(String(100))
    username = Column(String(100))
    password = Column(String(255))
    file_path = Column(Text)
    api_url = Column(Text)
    extra_config = Column(JSON, default={})
    status = Column(String(50), default="unknown")
    created_at = Column(TIMESTAMP, server_default=func.now())
    last_tested = Column(TIMESTAMP)


class MetadataCatalog(Base):
    __tablename__ = "metadata_catalog"
    __table_args__ = {"schema": "public"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    table_name = Column(String(200), nullable=False)
    source_database = Column(String(100), nullable=False)
    column_name = Column(String(200), nullable=False)
    data_type = Column(String(100))
    description = Column(Text)
    is_primary_key = Column(Boolean, default=False)
    is_nullable = Column(Boolean, default=True)
    sample_values = Column(JSON, default=[])
    created_at = Column(TIMESTAMP, server_default=func.now())


class BusinessGlossary(Base):
    __tablename__ = "business_glossary"
    __table_args__ = {"schema": "public"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    term = Column(String(200), nullable=False, unique=True)
    definition = Column(Text, nullable=False)
    source_table = Column(String(200))
    source_column = Column(String(200))
    data_type = Column(String(100))
    examples = Column(JSON, default=[])
    related_terms = Column(JSON, default=[])
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = {"schema": "public"}

    id = Column(String(50), primary_key=True)
    agent_type = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False)
    started_at = Column(TIMESTAMP, nullable=False)
    completed_at = Column(TIMESTAMP)
    summary = Column(Text)
    error = Column(Text)
    parameters = Column(JSON, default={})
    logs = Column(JSON, default=[])
    result = Column(JSON)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = {"schema": "public"}

    id = Column(String(50), primary_key=True)
    agent_type = Column(String(50))
    approval_type = Column(String(50))
    title = Column(String(200))
    description = Column(Text)
    tool_name = Column(String(100))
    tool_args = Column(JSON)
    impact_summary = Column(Text)
    affected_tables = Column(JSON, default=[])
    risk_level = Column(String(20), default="medium")
    status = Column(String(20), default="pending")
    created_at = Column(TIMESTAMP, server_default=func.now())
    expires_at = Column(TIMESTAMP)
    approved_by = Column(String(100))
    approved_at = Column(TIMESTAMP)
    rejection_reason = Column(Text)


class QualityRunResult(Base):
    __tablename__ = "quality_run_results"
    __table_args__ = {"schema": "public"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(50), nullable=False)
    table_name = Column(String(200), nullable=False)
    source_namespace = Column(String(100), nullable=False)
    target_namespace = Column(String(100), nullable=False)
    rows_in = Column(Integer, default=0)
    rows_out = Column(Integer, default=0)
    duplicates_removed = Column(Integer, default=0)
    null_violations = Column(JSON, default=[])
    type_coercions = Column(JSON, default={})
    status = Column(String(20), default="completed")
    error = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())


class QualityProfile(Base):
    __tablename__ = "quality_profiles"
    __table_args__ = {"schema": "public"}

    profile_id = Column(String(100), primary_key=True)
    source_type = Column(String(50), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    rules = Column(JSON, default={})
    active = Column(Boolean, default=True)
    version = Column(Integer, default=1)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class QualityRuleResult(Base):
    __tablename__ = "quality_rule_results"
    __table_args__ = {"schema": "public"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(50), nullable=False)
    table_name = Column(String(200), nullable=False)
    profile_id = Column(String(100), nullable=False)
    rule_name = Column(String(100), nullable=False)
    status = Column(String(20), default="passed")
    metrics = Column(JSON, default={})
    message = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())


class QualityPreference(Base):
    __tablename__ = "quality_preferences"
    __table_args__ = {"schema": "public"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    scope_type = Column(String(30), nullable=False)
    scope_id = Column(String(120), nullable=False)
    preferred_profile_id = Column(String(100))
    rule_overrides = Column(JSON, default={})
    style = Column(String(20), default="balanced")
    explanation_level = Column(String(20), default="short")
    mode = Column(String(30), default="accuracy_optimized")
    active = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    __table_args__ = {"schema": "ml_outputs"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    model_name = Column(String(100))
    version = Column(String(50))
    model_type = Column(String(50))
    features = Column(JSON)
    metrics = Column(JSON)
    trained_at = Column(TIMESTAMP)
    is_active = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())


class PredictionsLog(Base):
    __tablename__ = "predictions_log"
    __table_args__ = {"schema": "ml_outputs"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    prediction_id = Column(String(50))
    model_version = Column(String(50))
    input_features = Column(JSON)
    predicted_value = Column(Float)
    confidence_lower = Column(Float)
    confidence_upper = Column(Float)
    actual_value = Column(Float)
    created_at = Column(TIMESTAMP, server_default=func.now())
