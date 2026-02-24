"""Database connection and operations service for MeridianFlowAI."""
import logging
from contextlib import contextmanager
from typing import Any, Generator, Optional
from uuid import uuid4

from sqlalchemy import MetaData, create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.services.source_semantics import canonical_source_type

logger = logging.getLogger(__name__)
settings = get_settings()

DEFAULT_QUALITY_PROFILES: list[dict[str, Any]] = [
    {
        "profile_id": "db_structured_v1",
        "source_type": "postgresql",
        "name": "DB Structured",
        "description": "Strict checks for relational sources.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.95, "datetime_threshold": 0.95},
            "required_id": {"enabled": True, "drop_invalid": True},
            "null_ratio": {"enabled": True, "threshold": 0.30},
        },
    },
    {
        "profile_id": "mysql_structured_v1",
        "source_type": "mysql",
        "name": "MySQL Structured",
        "description": "Strict checks for MySQL relational sources.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.95, "datetime_threshold": 0.95},
            "required_id": {"enabled": True, "drop_invalid": True},
            "null_ratio": {"enabled": True, "threshold": 0.30},
        },
    },
    {
        "profile_id": "sqlite_structured_v1",
        "source_type": "sqlite",
        "name": "SQLite Structured",
        "description": "Checks for embedded relational sources.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.95, "datetime_threshold": 0.95},
            "required_id": {"enabled": True, "drop_invalid": False},
            "null_ratio": {"enabled": True, "threshold": 0.35},
        },
    },
    {
        "profile_id": "file_tabular_v1",
        "source_type": "csv",
        "name": "File Tabular",
        "description": "Balanced checks for tabular flat files.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.90, "datetime_threshold": 0.90},
            "required_id": {"enabled": True, "drop_invalid": False},
            "null_ratio": {"enabled": True, "threshold": 0.40},
        },
    },
    {
        "profile_id": "json_semistructured_v1",
        "source_type": "json",
        "name": "JSON Semi-Structured",
        "description": "Flexible checks for JSON-like payloads.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.85, "datetime_threshold": 0.85},
            "required_id": {"enabled": False, "drop_invalid": False},
            "null_ratio": {"enabled": True, "threshold": 0.55},
        },
    },
    {
        "profile_id": "text_image_extracted_v1",
        "source_type": "text",
        "name": "Text/Image Extracted",
        "description": "Soft checks for OCR/LLM extracted content.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": False, "numeric_threshold": 0.95, "datetime_threshold": 0.95},
            "required_id": {"enabled": False, "drop_invalid": False},
            "null_ratio": {"enabled": True, "threshold": 0.80},
        },
    },
    {
        "profile_id": "api_generic_v1",
        "source_type": "rest_api",
        "name": "API Generic",
        "description": "Generic profile for API sourced data.",
        "rules": {
            "deduplicate": {"enabled": True},
            "trim_strings": {"enabled": True},
            "type_coercion": {"enabled": True, "numeric_threshold": 0.90, "datetime_threshold": 0.90},
            "required_id": {"enabled": False, "drop_invalid": False},
            "null_ratio": {"enabled": True, "threshold": 0.50},
        },
    },
]

class DatabaseService:
    """Service for managing database connections and warehouse operations."""

    def __init__(self):
        self._engines: dict[str, Engine] = {}
        self._session_factories: dict[str, sessionmaker] = {}

    # ── Engine management ─────────────────────────────────────────────────────

    def get_engine(self, db_name: str) -> Engine:
        """Get or create SQLAlchemy engine by logical name or raw URL."""
        if db_name not in self._engines:
            url = self._resolve_url(db_name)
            self._engines[db_name] = create_engine(
                url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
            )
            self._session_factories[db_name] = sessionmaker(
                bind=self._engines[db_name]
            )
        return self._engines[db_name]

    def _resolve_url(self, db_name: str) -> str:
        """Resolve a logical DB name to a connection URL."""
        if db_name == "warehouse":
            return settings.warehouse_db_url
        if db_name in settings.demo_source_databases:
            return settings.demo_source_databases[db_name]
        # Try loading from source_connections table
        try:
            url = self._get_source_url_from_db(db_name)
            if url:
                return url
        except Exception:
            pass
        raise ValueError(f"Unknown database: {db_name!r}")

    def _get_source_url_from_db(self, name: str) -> Optional[str]:
        """Look up a dynamic source connection URL from the warehouse."""
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT source_type, host, port, database, username, password FROM public.source_connections WHERE name = :n"),
                {"n": name},
            ).fetchone()
        if not row:
            return None
        st, host, port, database, user, pwd = row
        if st == "postgresql":
            return f"postgresql://{user}:{pwd}@{host}:{port or 5432}/{database}"
        if st == "mysql":
            return f"mysql+pymysql://{user}:{pwd}@{host}:{port or 3306}/{database}"
        return None

    def add_dynamic_engine(self, name: str, url: str) -> None:
        """Register a connection URL at runtime (called after source is saved)."""
        if name in self._engines:
            self._engines[name].dispose()
            del self._engines[name]
            del self._session_factories[name]
        self._engines[name] = create_engine(url, pool_size=3, max_overflow=5, pool_pre_ping=True)
        self._session_factories[name] = sessionmaker(bind=self._engines[name])

    @contextmanager
    def get_session(self, db_name: str) -> Generator[Session, None, None]:
        session = self._session_factories[db_name]()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # ── Introspection ─────────────────────────────────────────────────────────

    def test_connection(self, db_name: str) -> dict[str, Any]:
        try:
            engine = self.get_engine(db_name)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1")).fetchone()
            return {"name": db_name, "status": "connected", "message": "OK"}
        except Exception as e:
            return {"name": db_name, "status": "failed", "message": str(e)}

    def get_tables(self, db_name: str, schema: Optional[str] = None) -> list[dict[str, Any]]:
        engine = self.get_engine(db_name)
        inspector = inspect(engine)
        schemas = [schema] if schema else inspector.get_schema_names()
        tables = []
        for s in schemas:
            if s in ("information_schema", "pg_catalog"):
                continue
            for tname in inspector.get_table_names(schema=s):
                tables.append({"schema": s, "table": tname, "full_name": f"{s}.{tname}"})
        return tables

    def get_table_columns(self, db_name: str, table_name: str, schema: str = "public") -> list[dict[str, Any]]:
        engine = self.get_engine(db_name)
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name, schema=schema)
        pk = set(inspector.get_pk_constraint(table_name, schema=schema).get("constrained_columns", []))
        fk_info = inspector.get_foreign_keys(table_name, schema=schema)
        fk = set()
        for fk_entry in fk_info:
            fk.update(fk_entry.get("constrained_columns", []))
        return [
            {
                "name": c["name"],
                "type": str(c["type"]),
                "nullable": c.get("nullable", True),
                "default": str(c.get("default")) if c.get("default") else None,
                "is_primary_key": c["name"] in pk,
                "is_foreign_key": c["name"] in fk,
            }
            for c in columns
        ]

    def get_table_row_count(self, db_name: str, table_name: str, schema: str = "public") -> int:
        engine = self.get_engine(db_name)
        with engine.connect() as conn:
            result = conn.execute(text(f'SELECT COUNT(*) FROM "{schema}"."{table_name}"'))
            return result.scalar() or 0

    def get_table_sample(self, db_name: str, table_name: str, schema: str = "public", limit: int = 10) -> list[dict[str, Any]]:
        engine = self.get_engine(db_name)
        with engine.connect() as conn:
            result = conn.execute(text(f'SELECT * FROM "{schema}"."{table_name}" LIMIT {limit}'))
            cols = result.keys()
            return [dict(zip(cols, row)) for row in result.fetchall()]

    def execute_query(self, db_name: str, query: str, params: Optional[dict] = None) -> list[dict[str, Any]]:
        engine = self.get_engine(db_name)
        with engine.connect() as conn:
            result = conn.execute(text(query), params or {})
            cols = result.keys()
            return [dict(zip(cols, row)) for row in result.fetchall()]

    # ── Schema management ─────────────────────────────────────────────────────

    def create_schema_if_not_exists(self, db_name: str, schema: str) -> None:
        engine = self.get_engine(db_name)
        with engine.connect() as conn:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
            conn.commit()

    def initialise_warehouse(self) -> None:
        """Run Alembic migrations to set up the warehouse schema."""
        import os
        import subprocess

        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
        alembic_path = os.path.join(project_root, 'backend', 'venv', 'bin', 'alembic')
        alembic_ini_path = os.path.join(project_root, 'alembic.ini')

        try:
            # Ensure alembic is installed and callable
            subprocess.run([alembic_path, "-c", alembic_ini_path, "upgrade", "head"], check=True, cwd=project_root)
            logger.info("Warehouse schema initialised via Alembic migrations")
        except subprocess.CalledProcessError as e:
            logger.error(f"Alembic migration failed: {e}")
            raise
        except FileNotFoundError:
            logger.error(f"Alembic executable not found at {alembic_path}. Is Alembic installed?")
            raise

    def ensure_quality_agent_tables(self) -> None:
        """Create AI quality policy/evaluation tables if missing."""
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.quality_agent_policies (
                    id BIGSERIAL PRIMARY KEY,
                    policy_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    scope_type TEXT NOT NULL DEFAULT 'project',
                    scope_id TEXT NOT NULL DEFAULT 'default',
                    template_name TEXT NOT NULL DEFAULT 'balanced',
                    user_prompt TEXT,
                    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
                    active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (policy_id, version)
                )
            """))
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_quality_agent_policies_scope
                ON public.quality_agent_policies(scope_type, scope_id, policy_id, version DESC)
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.quality_agent_evaluations (
                    id BIGSERIAL PRIMARY KEY,
                    suite_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total INTEGER NOT NULL DEFAULT 0,
                    passed INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    details JSONB NOT NULL DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.table_metadata_profiles (
                    id BIGSERIAL PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    table_name TEXT NOT NULL,
                    description TEXT,
                    owner TEXT,
                    domain TEXT,
                    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
                    transformation_rules TEXT,
                    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (namespace, table_name)
                )
            """))
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_table_metadata_profiles_lookup
                ON public.table_metadata_profiles(namespace, table_name)
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.app_setup_config (
                    id TEXT PRIMARY KEY,
                    config JSONB NOT NULL DEFAULT '{}'::jsonb,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            conn.commit()

    def ensure_core_tables(self) -> None:
        """Create minimum core warehouse tables required by UI routes.

        Alembic should normally create these, but for clean-start isolated DBs we
        defensively ensure the base objects exist so source registration, runs,
        metadata, and approvals work immediately.
        """
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""CREATE SCHEMA IF NOT EXISTS public"""))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.source_connections (
                    id TEXT PRIMARY KEY,
                    name TEXT UNIQUE NOT NULL,
                    source_type TEXT NOT NULL,
                    host TEXT,
                    port INTEGER,
                    database TEXT,
                    username TEXT,
                    password TEXT,
                    file_path TEXT,
                    api_url TEXT,
                    extra_config JSONB NOT NULL DEFAULT '{}'::jsonb,
                    status TEXT NOT NULL DEFAULT 'unknown',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    last_tested TIMESTAMPTZ
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.agent_runs (
                    id TEXT PRIMARY KEY,
                    agent_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TIMESTAMPTZ NOT NULL,
                    completed_at TIMESTAMPTZ,
                    summary TEXT,
                    error TEXT,
                    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
                    logs JSONB NOT NULL DEFAULT '[]'::jsonb,
                    result JSONB
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.metadata_catalog (
                    id BIGSERIAL PRIMARY KEY,
                    table_name TEXT NOT NULL,
                    source_database TEXT NOT NULL,
                    column_name TEXT NOT NULL,
                    data_type TEXT,
                    description TEXT,
                    is_primary_key BOOLEAN NOT NULL DEFAULT FALSE,
                    is_nullable BOOLEAN NOT NULL DEFAULT TRUE,
                    sample_values JSONB NOT NULL DEFAULT '[]'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.business_glossary (
                    id BIGSERIAL PRIMARY KEY,
                    term TEXT UNIQUE NOT NULL,
                    definition TEXT NOT NULL,
                    source_table TEXT,
                    source_column TEXT,
                    data_type TEXT,
                    examples JSONB NOT NULL DEFAULT '[]'::jsonb,
                    related_terms JSONB NOT NULL DEFAULT '[]'::jsonb,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS public.approval_requests (
                    id TEXT PRIMARY KEY,
                    agent_type TEXT,
                    approval_type TEXT,
                    title TEXT,
                    description TEXT,
                    tool_name TEXT,
                    tool_args JSONB,
                    impact_summary TEXT,
                    affected_tables JSONB NOT NULL DEFAULT '[]'::jsonb,
                    risk_level TEXT NOT NULL DEFAULT 'medium',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    expires_at TIMESTAMPTZ,
                    approved_by TEXT,
                    approved_at TIMESTAMPTZ,
                    rejection_reason TEXT
                )
            """))
            conn.commit()

    def get_app_setup_config(self) -> dict[str, Any]:
        self.ensure_quality_agent_tables()
        rows = self.execute_query(
            "warehouse",
            """
            SELECT config
            FROM public.app_setup_config
            WHERE id='default'
            LIMIT 1
            """,
        )
        if not rows:
            return {}
        cfg = rows[0].get("config")
        return cfg if isinstance(cfg, dict) else {}

    def upsert_app_setup_config(self, config: dict[str, Any]) -> None:
        import json

        self.ensure_quality_agent_tables()
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.app_setup_config (id, config, updated_at)
                    VALUES ('default', CAST(:cfg AS JSONB), NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        config = EXCLUDED.config,
                        updated_at = NOW()
                    """
                ),
                {"cfg": json.dumps(config)},
            )
            conn.commit()

    def get_table_metadata_profile(self, namespace: str, table_name: str) -> Optional[dict[str, Any]]:
        self.ensure_quality_agent_tables()
        rows = self.execute_query(
            "warehouse",
            """
            SELECT namespace, table_name, description, owner, domain, tags,
                   transformation_rules, metadata, created_at, updated_at
            FROM public.table_metadata_profiles
            WHERE namespace=:ns AND table_name=:tbl
            LIMIT 1
            """,
            {"ns": namespace, "tbl": table_name},
        )
        return rows[0] if rows else None

    def upsert_table_metadata_profile(
        self,
        namespace: str,
        table_name: str,
        description: Optional[str],
        owner: Optional[str],
        domain: Optional[str],
        tags: list[str],
        transformation_rules: Optional[str],
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        import json

        self.ensure_quality_agent_tables()
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.table_metadata_profiles
                    (namespace, table_name, description, owner, domain, tags, transformation_rules, metadata)
                VALUES
                    (:ns, :tbl, :description, :owner, :domain, CAST(:tags AS JSONB), :rules, CAST(:metadata AS JSONB))
                ON CONFLICT (namespace, table_name) DO UPDATE SET
                    description = EXCLUDED.description,
                    owner = EXCLUDED.owner,
                    domain = EXCLUDED.domain,
                    tags = EXCLUDED.tags,
                    transformation_rules = EXCLUDED.transformation_rules,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW()
            """), {
                "ns": namespace,
                "tbl": table_name,
                "description": description,
                "owner": owner,
                "domain": domain,
                "tags": json.dumps(tags or []),
                "rules": transformation_rules,
                "metadata": json.dumps(metadata or {}),
            })
            conn.commit()
        return self.get_table_metadata_profile(namespace, table_name) or {
            "namespace": namespace,
            "table_name": table_name,
            "description": description,
            "owner": owner,
            "domain": domain,
            "tags": tags,
            "transformation_rules": transformation_rules,
            "metadata": metadata,
        }

    # ── Source connections (CRUD in warehouse) ────────────────────────────────


    def save_source_connection(self, conn_data: dict[str, Any]) -> str:
        conn_id = conn_data.get("id") or str(uuid4())[:8]
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.source_connections
                    (id, name, source_type, host, port, database, username, password,
                     file_path, api_url, extra_config)
                VALUES (:id,:name,:source_type,:host,:port,:database,:username,:password,
                        :file_path,:api_url,CAST(:extra_config AS JSONB))
                ON CONFLICT (name) DO UPDATE SET
                    source_type  = EXCLUDED.source_type,
                    host         = EXCLUDED.host,
                    port         = EXCLUDED.port,
                    database     = EXCLUDED.database,
                    username     = EXCLUDED.username,
                    password     = EXCLUDED.password,
                    file_path    = EXCLUDED.file_path,
                    api_url      = EXCLUDED.api_url,
                    extra_config = EXCLUDED.extra_config
            """), {
                "id":          conn_id,
                "name":        conn_data["name"],
                "source_type": conn_data["source_type"],
                "host":        conn_data.get("host"),
                "port":        conn_data.get("port"),
                "database":    conn_data.get("database"),
                "username":    conn_data.get("username"),
                "password":    conn_data.get("password"),
                "file_path":   conn_data.get("file_path"),
                "api_url":     conn_data.get("api_url"),
                "extra_config": "{}",
            })
            conn.commit()
        return conn_id

    def list_source_connections(self) -> list[dict[str, Any]]:
        return self.execute_query(
            "warehouse",
            "SELECT id,name,source_type,host,port,database,username,file_path,api_url,status,created_at,last_tested FROM public.source_connections ORDER BY created_at DESC"
        )

    def get_source_connection(self, conn_id: str) -> Optional[dict[str, Any]]:
        rows = self.execute_query(
            "warehouse",
            "SELECT * FROM public.source_connections WHERE id=:id",
            {"id": conn_id}
        )
        return rows[0] if rows else None

    # ── Metadata / Glossary ───────────────────────────────────────────────────

    def save_metadata_entry(self, entry: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.metadata_catalog
                    (table_name, source_database, column_name, data_type,
                     description, is_primary_key, is_nullable, sample_values)
                VALUES (:table_name,:source_database,:column_name,:data_type,
                        :description,:is_primary_key,:is_nullable,CAST(:sample_values AS JSONB))
            """), {
                **entry,
                "sample_values": json.dumps(entry.get("sample_values", [])),
            })
            conn.commit()

    def save_glossary_entry(self, entry: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.business_glossary
                    (term, definition, source_table, source_column, data_type, examples, related_terms)
                VALUES (:term,:definition,:source_table,:source_column,:data_type,
                        CAST(:examples AS JSONB), CAST(:related_terms AS JSONB))
                ON CONFLICT (term) DO UPDATE SET
                    definition    = EXCLUDED.definition,
                    updated_at    = CURRENT_TIMESTAMP
            """), {
                **entry,
                "examples":      json.dumps(entry.get("examples", [])),
                "related_terms": json.dumps(entry.get("related_terms", [])),
            })
            conn.commit()

    def get_glossary(self) -> list[dict[str, Any]]:
        return self.execute_query("warehouse", "SELECT * FROM public.business_glossary ORDER BY term")

    def get_metadata(self) -> list[dict[str, Any]]:
        return self.execute_query("warehouse", "SELECT * FROM public.metadata_catalog ORDER BY source_database,table_name,column_name")

    # ── Quality reports ───────────────────────────────────────────────────────

    def save_quality_run_result(self, entry: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.quality_run_results
                    (run_id, table_name, source_namespace, target_namespace, rows_in, rows_out,
                     duplicates_removed, null_violations, type_coercions, status, error)
                VALUES
                    (:run_id, :table_name, :source_namespace, :target_namespace, :rows_in, :rows_out,
                     :duplicates_removed, CAST(:null_violations AS JSONB), CAST(:type_coercions AS JSONB),
                     :status, :error)
            """), {
                "run_id":             entry["run_id"],
                "table_name":         entry["table_name"],
                "source_namespace":   entry["source_namespace"],
                "target_namespace":   entry["target_namespace"],
                "rows_in":            entry.get("rows_in", 0),
                "rows_out":           entry.get("rows_out", 0),
                "duplicates_removed": entry.get("duplicates_removed", 0),
                "null_violations":    json.dumps(entry.get("null_violations", [])),
                "type_coercions":     json.dumps(entry.get("type_coercions", {})),
                "status":             entry.get("status", "completed"),
                "error":              entry.get("error"),
            })
            conn.commit()

    def list_quality_run_results(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.execute_query(
            "warehouse",
            """
            SELECT id, run_id, table_name, source_namespace, target_namespace, rows_in, rows_out,
                   duplicates_removed, null_violations, type_coercions, status, error, created_at
            FROM public.quality_run_results
            ORDER BY created_at DESC
            LIMIT :lim
            """,
            {"lim": limit},
        )

    # ── Quality profiles / rule telemetry ────────────────────────────────────

    def upsert_quality_profile(self, profile: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.quality_profiles
                    (profile_id, source_type, name, description, rules, active, version)
                VALUES
                    (:profile_id, :source_type, :name, :description, CAST(:rules AS JSONB), :active, :version)
                ON CONFLICT (profile_id) DO UPDATE SET
                    source_type = EXCLUDED.source_type,
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    rules = EXCLUDED.rules,
                    active = EXCLUDED.active,
                    version = EXCLUDED.version,
                    updated_at = CURRENT_TIMESTAMP
            """), {
                "profile_id": profile["profile_id"],
                "source_type": profile["source_type"],
                "name": profile["name"],
                "description": profile.get("description"),
                "rules": json.dumps(profile.get("rules", {})),
                "active": profile.get("active", True),
                "version": profile.get("version", 1),
            })
            conn.commit()

    def seed_default_quality_profiles(self) -> None:
        # Seed idempotently at startup.
        try:
            for profile in DEFAULT_QUALITY_PROFILES:
                self.upsert_quality_profile(profile)
        except Exception as e:
            logger.warning(f"Could not seed quality profiles: {e}")

    def list_quality_profiles(self, active_only: bool = True) -> list[dict[str, Any]]:
        if active_only:
            return self.execute_query(
                "warehouse",
                "SELECT * FROM public.quality_profiles WHERE active=true ORDER BY source_type, profile_id",
            )
        return self.execute_query(
            "warehouse",
            "SELECT * FROM public.quality_profiles ORDER BY source_type, profile_id",
        )

    def get_quality_profile(self, profile_id: str) -> Optional[dict[str, Any]]:
        rows = self.execute_query(
            "warehouse",
            "SELECT * FROM public.quality_profiles WHERE profile_id=:pid",
            {"pid": profile_id},
        )
        return rows[0] if rows else None

    def get_quality_profile_for_source(self, source_type: str) -> Optional[dict[str, Any]]:
        source_type = canonical_source_type(source_type)
        rows = self.execute_query(
            "warehouse",
            """
            SELECT * FROM public.quality_profiles
            WHERE source_type=:st AND active=true
            ORDER BY version DESC, updated_at DESC
            LIMIT 1
            """,
            {"st": source_type},
        )
        if rows:
            return rows[0]
        # Fallback hierarchy by source family.
        if source_type in {"postgresql", "mysql", "sqlite"}:
            fallbacks = ["postgresql", "mysql", "sqlite", "csv"]
        elif source_type == "json":
            fallbacks = ["json", "csv"]
        elif source_type == "text":
            fallbacks = ["text", "csv"]
        elif source_type == "rest_api":
            fallbacks = ["rest_api", "json", "csv"]
        else:
            fallbacks = ["csv", "postgresql"]
        for fb in fallbacks:
            r = self.execute_query(
                "warehouse",
                "SELECT * FROM public.quality_profiles WHERE source_type=:st AND active=true ORDER BY version DESC LIMIT 1",
                {"st": fb},
            )
            if r:
                return r[0]
        return None

    def save_quality_rule_result(self, entry: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.quality_rule_results
                    (run_id, table_name, profile_id, rule_name, status, metrics, message)
                VALUES
                    (:run_id, :table_name, :profile_id, :rule_name, :status, CAST(:metrics AS JSONB), :message)
            """), {
                "run_id": entry["run_id"],
                "table_name": entry["table_name"],
                "profile_id": entry["profile_id"],
                "rule_name": entry["rule_name"],
                "status": entry.get("status", "passed"),
                "metrics": json.dumps(entry.get("metrics", {})),
                "message": entry.get("message"),
            })
            conn.commit()

    def save_quality_policy_version(
        self,
        policy_id: str,
        scope_type: str,
        scope_id: str,
        template_name: str,
        user_prompt: str,
        policy: dict[str, Any],
        active: bool = True,
    ) -> dict[str, Any]:
        import json

        self.ensure_quality_agent_tables()
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT COALESCE(MAX(version), 0) FROM public.quality_agent_policies WHERE policy_id=:pid"),
                {"pid": policy_id},
            ).fetchone()
            next_version = int((row[0] if row else 0) or 0) + 1
            conn.execute(text("""
                INSERT INTO public.quality_agent_policies
                    (policy_id, version, scope_type, scope_id, template_name, user_prompt, policy, active)
                VALUES
                    (:policy_id, :version, :scope_type, :scope_id, :template_name, :user_prompt, CAST(:policy AS JSONB), :active)
            """), {
                "policy_id": policy_id,
                "version": next_version,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "template_name": template_name,
                "user_prompt": user_prompt,
                "policy": json.dumps(policy or {}),
                "active": active,
            })
            conn.commit()
        return {
            "policy_id": policy_id,
            "version": next_version,
            "scope_type": scope_type,
            "scope_id": scope_id,
            "template_name": template_name,
            "active": active,
        }

    def list_quality_policies(
        self,
        policy_id: Optional[str] = None,
        scope_type: Optional[str] = None,
        scope_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self.ensure_quality_agent_tables()
        where = []
        params: dict[str, Any] = {"lim": limit}
        if policy_id:
            where.append("policy_id=:pid")
            params["pid"] = policy_id
        if scope_type:
            where.append("scope_type=:st")
            params["st"] = scope_type
        if scope_id:
            where.append("scope_id=:sid")
            params["sid"] = scope_id
        q = """
            SELECT id, policy_id, version, scope_type, scope_id, template_name, user_prompt, policy, active, created_at
            FROM public.quality_agent_policies
        """
        if where:
            q += " WHERE " + " AND ".join(where)
        q += " ORDER BY policy_id, version DESC LIMIT :lim"
        return self.execute_query("warehouse", q, params)

    def get_quality_policy(self, policy_id: str, version: Optional[int] = None) -> Optional[dict[str, Any]]:
        self.ensure_quality_agent_tables()
        if version is None:
            rows = self.execute_query(
                "warehouse",
                """
                SELECT id, policy_id, version, scope_type, scope_id, template_name, user_prompt, policy, active, created_at
                FROM public.quality_agent_policies
                WHERE policy_id=:pid
                ORDER BY version DESC
                LIMIT 1
                """,
                {"pid": policy_id},
            )
        else:
            rows = self.execute_query(
                "warehouse",
                """
                SELECT id, policy_id, version, scope_type, scope_id, template_name, user_prompt, policy, active, created_at
                FROM public.quality_agent_policies
                WHERE policy_id=:pid AND version=:ver
                LIMIT 1
                """,
                {"pid": policy_id, "ver": version},
            )
        return rows[0] if rows else None

    def save_quality_evaluation(self, suite_name: str, status: str, total: int, passed: int, failed: int, details: dict[str, Any]) -> None:
        import json

        self.ensure_quality_agent_tables()
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.quality_agent_evaluations
                    (suite_name, status, total, passed, failed, details)
                VALUES
                    (:suite_name, :status, :total, :passed, :failed, CAST(:details AS JSONB))
            """), {
                "suite_name": suite_name,
                "status": status,
                "total": int(total),
                "passed": int(passed),
                "failed": int(failed),
                "details": json.dumps(details or {}),
            })
            conn.commit()

    def list_quality_evaluations(self, limit: int = 20) -> list[dict[str, Any]]:
        self.ensure_quality_agent_tables()
        return self.execute_query(
            "warehouse",
            """
            SELECT id, suite_name, status, total, passed, failed, details, created_at
            FROM public.quality_agent_evaluations
            ORDER BY created_at DESC
            LIMIT :lim
            """,
            {"lim": limit},
        )

    def list_quality_rule_results(self, run_id: str) -> list[dict[str, Any]]:
        return self.execute_query(
            "warehouse",
            """
            SELECT id, run_id, table_name, profile_id, rule_name, status, metrics, message, created_at
            FROM public.quality_rule_results
            WHERE run_id=:rid
            ORDER BY created_at ASC, id ASC
            """,
            {"rid": run_id},
        )

    def upsert_quality_preference(self, pref: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.quality_preferences
                    (scope_type, scope_id, preferred_profile_id, rule_overrides, style, explanation_level, mode, active)
                VALUES
                    (:scope_type, :scope_id, :preferred_profile_id, CAST(:rule_overrides AS JSONB), :style, :explanation_level, :mode, :active)
                ON CONFLICT (scope_type, scope_id) DO UPDATE SET
                    preferred_profile_id = EXCLUDED.preferred_profile_id,
                    rule_overrides = EXCLUDED.rule_overrides,
                    style = EXCLUDED.style,
                    explanation_level = EXCLUDED.explanation_level,
                    mode = EXCLUDED.mode,
                    active = EXCLUDED.active,
                    updated_at = CURRENT_TIMESTAMP
            """), {
                "scope_type": pref["scope_type"],
                "scope_id": pref["scope_id"],
                "preferred_profile_id": pref.get("preferred_profile_id"),
                "rule_overrides": json.dumps(pref.get("rule_overrides", {})),
                "style": pref.get("style", "balanced"),
                "explanation_level": pref.get("explanation_level", "short"),
                "mode": pref.get("mode", "accuracy_optimized"),
                "active": pref.get("active", True),
            })
            conn.commit()

    def list_quality_preferences(self, scope_type: Optional[str] = None) -> list[dict[str, Any]]:
        if scope_type:
            return self.execute_query(
                "warehouse",
                """
                SELECT * FROM public.quality_preferences
                WHERE scope_type=:st
                ORDER BY scope_type, scope_id
                """,
                {"st": scope_type},
            )
        return self.execute_query(
            "warehouse",
            "SELECT * FROM public.quality_preferences ORDER BY scope_type, scope_id",
        )

    def get_quality_preference(self, scope_type: str, scope_id: str) -> Optional[dict[str, Any]]:
        rows = self.execute_query(
            "warehouse",
            """
            SELECT * FROM public.quality_preferences
            WHERE scope_type=:st AND scope_id=:sid AND active=true
            LIMIT 1
            """,
            {"st": scope_type, "sid": scope_id},
        )
        return rows[0] if rows else None

    def resolve_quality_preference(self, scope_type: Optional[str], scope_id: Optional[str]) -> Optional[dict[str, Any]]:
        """
        Resolve preference with fallback chain:
        explicit scope -> project(default) -> tenant(default) -> global(default)
        """
        if scope_type and scope_id:
            pref = self.get_quality_preference(scope_type, scope_id)
            if pref:
                return pref
        for st, sid in [("project", "default"), ("tenant", "default"), ("global", "default")]:
            pref = self.get_quality_preference(st, sid)
            if pref:
                return pref
        return None

    # ── Agent run history ─────────────────────────────────────────────────────

    def save_agent_run(self, run: dict[str, Any]) -> None:
        import json
        engine = self.get_engine("warehouse")
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO public.agent_runs
                    (id,agent_type,status,started_at,completed_at,summary,error,parameters,logs,result)
                VALUES
                    (:id,:agent_type,:status,:started_at,:completed_at,:summary,:error,
                     CAST(:parameters AS JSONB), CAST(:logs AS JSONB), CAST(:result AS JSONB))
                ON CONFLICT (id) DO UPDATE SET
                    status       = EXCLUDED.status,
                    completed_at = EXCLUDED.completed_at,
                    summary      = EXCLUDED.summary,
                    error        = EXCLUDED.error,
                    logs         = EXCLUDED.logs,
                    result       = EXCLUDED.result
            """), {
                "id":           run["id"],
                "agent_type":   run["agent_type"],
                "status":       run["status"],
                "started_at":   run["started_at"],
                "completed_at": run.get("completed_at"),
                "summary":      run.get("summary"),
                "error":        run.get("error"),
                "parameters":   json.dumps(run.get("parameters", {})),
                "logs":         json.dumps(run.get("logs", [])),
                "result":       json.dumps(run.get("result")),
            })
            conn.commit()

    def list_agent_runs(self, agent_type: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        if agent_type:
            return self.execute_query(
                "warehouse",
                "SELECT id,agent_type,status,started_at,completed_at,summary,error FROM public.agent_runs WHERE agent_type=:at ORDER BY started_at DESC LIMIT :lim",
                {"at": agent_type, "lim": limit},
            )
        return self.execute_query(
            "warehouse",
            "SELECT id,agent_type,status,started_at,completed_at,summary,error FROM public.agent_runs ORDER BY started_at DESC LIMIT :lim",
            {"lim": limit},
        )


# ── Singleton ─────────────────────────────────────────────────────────────────

_db_service: Optional[DatabaseService] = None


def get_db_service() -> DatabaseService:
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service
