from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.models.domain import (
    ApprovalRequest,
    ApprovalStatus,
    AuditEvent,
    GlossaryEntry,
    IngestRun,
    MappingStatus,
    MetadataProfile,
    DatasetContract,
    QualityCheckResult,
    SemanticMappingRule,
    SourceConnection,
    Tenant,
)

settings = get_settings()


class Repository:
    def __init__(self) -> None:
        self.engine = create_engine(settings.control_db_url, pool_pre_ping=True)

    def bootstrap(self) -> None:
        ddl = [
            """
            CREATE TABLE IF NOT EXISTS public.tenants (
                tenant_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                settings JSONB NOT NULL DEFAULT '{}'::jsonb
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.sources (
                source_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                config JSONB NOT NULL DEFAULT '{}'::jsonb,
                credentials_ref TEXT,
                enabled BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.ingest_runs (
                run_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                source_id TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TIMESTAMPTZ NOT NULL,
                ended_at TIMESTAMPTZ,
                error TEXT,
                stats JSONB NOT NULL DEFAULT '{}'::jsonb,
                logs JSONB NOT NULL DEFAULT '[]'::jsonb
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.dataset_schemas (
                id BIGSERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                dataset_name TEXT NOT NULL,
                schema_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL,
                UNIQUE (tenant_id, domain_id, data_product_id, dataset_name)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.approval_requests (
                approval_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                source_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                details JSONB NOT NULL DEFAULT '{}'::jsonb,
                status TEXT NOT NULL,
                requested_at TIMESTAMPTZ NOT NULL,
                decided_at TIMESTAMPTZ,
                decided_by TEXT,
                decision_note TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.metadata_profiles (
                id BIGSERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                run_id TEXT NOT NULL,
                dataset_name TEXT NOT NULL,
                asset_class TEXT NOT NULL,
                detected_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
                inferred_keys JSONB NOT NULL DEFAULT '[]'::jsonb,
                inferred_timestamps JSONB NOT NULL DEFAULT '[]'::jsonb,
                pii_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
                tags JSONB NOT NULL DEFAULT '[]'::jsonb,
                summary TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.glossary_entries (
                id BIGSERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                run_id TEXT NOT NULL,
                dataset_name TEXT NOT NULL,
                term TEXT NOT NULL,
                definition TEXT NOT NULL,
                column_name TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.audit_events (
                id BIGSERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                run_id TEXT,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                details JSONB NOT NULL DEFAULT '{}'::jsonb,
                at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS public.semantic_mappings (
                mapping_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                source_dataset TEXT NOT NULL,
                source_column TEXT NOT NULL,
                target_entity TEXT NOT NULL,
                target_column TEXT NOT NULL,
                transform_expr TEXT,
                confidence DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'proposed',
                reason TEXT,
                run_id TEXT,
                approved_by TEXT,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_semantic_mappings_lookup
            ON public.semantic_mappings (tenant_id, source_dataset, source_column)
            """,
            """
            CREATE TABLE IF NOT EXISTS public.quality_checks (
                check_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                run_id TEXT NOT NULL,
                dataset_name TEXT NOT NULL,
                check_name TEXT NOT NULL,
                severity TEXT NOT NULL,
                passed BOOLEAN NOT NULL,
                metric_value JSONB,
                threshold JSONB,
                details JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_quality_checks_lookup
            ON public.quality_checks (tenant_id, run_id, dataset_name)
            """,
            """
            CREATE TABLE IF NOT EXISTS public.dataset_contracts (
                contract_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                dataset_name TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                schema_contract JSONB NOT NULL DEFAULT '{}'::jsonb,
                required_columns JSONB NOT NULL DEFAULT '[]'::jsonb,
                freshness_sla_minutes INTEGER,
                dq_policy JSONB NOT NULL DEFAULT '{}'::jsonb,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                updated_by TEXT,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL,
                UNIQUE (tenant_id, domain_id, data_product_id, dataset_name)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_dataset_contracts_lookup
            ON public.dataset_contracts (tenant_id, dataset_name)
            """,
            """
            CREATE TABLE IF NOT EXISTS public.bronze_ingest_fingerprints (
                id BIGSERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                domain_id TEXT NOT NULL DEFAULT 'default',
                data_product_id TEXT NOT NULL DEFAULT 'default',
                dataset_name TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                source_id TEXT,
                first_run_id TEXT,
                first_seen_at TIMESTAMPTZ NOT NULL,
                last_run_id TEXT,
                last_seen_at TIMESTAMPTZ NOT NULL,
                seen_count INTEGER NOT NULL DEFAULT 1,
                UNIQUE (tenant_id, domain_id, data_product_id, dataset_name, fingerprint)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_bronze_fingerprints_scope
            ON public.bronze_ingest_fingerprints (tenant_id, domain_id, data_product_id, dataset_name, last_seen_at DESC)
            """,
            """
            SELECT 1
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_sources_scope
            ON public.sources (tenant_id, created_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_ingest_runs_scope
            ON public.ingest_runs (tenant_id, source_id, started_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_approvals_scope
            ON public.approval_requests (tenant_id, status, requested_at DESC)
            """,
            """
            ALTER TABLE public.sources ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.sources ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.ingest_runs ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.ingest_runs ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.approval_requests ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.approval_requests ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.metadata_profiles ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.metadata_profiles ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.glossary_entries ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.glossary_entries ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.audit_events ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.audit_events ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.semantic_mappings ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.semantic_mappings ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.quality_checks ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.quality_checks ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.dataset_contracts ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.dataset_contracts ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            ALTER TABLE public.dataset_schemas ADD COLUMN IF NOT EXISTS domain_id TEXT
            """,
            """
            ALTER TABLE public.dataset_schemas ADD COLUMN IF NOT EXISTS data_product_id TEXT
            """,
            """
            UPDATE public.sources SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.sources SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.ingest_runs SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.ingest_runs SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.approval_requests SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.approval_requests SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.metadata_profiles SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.metadata_profiles SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.glossary_entries SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.glossary_entries SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.audit_events SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.audit_events SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.semantic_mappings SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.semantic_mappings SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.quality_checks SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.quality_checks SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.dataset_contracts SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.dataset_contracts SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            UPDATE public.dataset_schemas SET domain_id='default' WHERE domain_id IS NULL OR domain_id=''
            """,
            """
            UPDATE public.dataset_schemas SET data_product_id='default' WHERE data_product_id IS NULL OR data_product_id=''
            """,
            """
            ALTER TABLE public.sources ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.sources ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.ingest_runs ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.ingest_runs ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.approval_requests ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.approval_requests ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.metadata_profiles ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.metadata_profiles ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.glossary_entries ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.glossary_entries ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.audit_events ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.audit_events ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.semantic_mappings ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.semantic_mappings ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.quality_checks ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.quality_checks ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.dataset_contracts ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.dataset_contracts ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            ALTER TABLE public.dataset_schemas ALTER COLUMN domain_id SET NOT NULL
            """,
            """
            ALTER TABLE public.dataset_schemas ALTER COLUMN data_product_id SET NOT NULL
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_dataset_schemas_scope
            ON public.dataset_schemas (tenant_id, domain_id, data_product_id, dataset_name)
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_schemas_scope
            ON public.dataset_schemas (tenant_id, domain_id, data_product_id, dataset_name)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_semantic_mappings_scope
            ON public.semantic_mappings (tenant_id, domain_id, data_product_id, source_dataset, source_column)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_quality_checks_scope
            ON public.quality_checks (tenant_id, domain_id, data_product_id, run_id, dataset_name)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_dataset_contracts_scope
            ON public.dataset_contracts (tenant_id, domain_id, data_product_id, dataset_name)
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_contracts_scope
            ON public.dataset_contracts (tenant_id, domain_id, data_product_id, dataset_name)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_sources_scope_v2
            ON public.sources (tenant_id, domain_id, data_product_id, created_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_ingest_runs_scope_v2
            ON public.ingest_runs (tenant_id, domain_id, data_product_id, source_id, started_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_approvals_scope_v2
            ON public.approval_requests (tenant_id, domain_id, data_product_id, status, requested_at DESC)
            """,
        ]
        with self.engine.begin() as conn:
            for stmt in ddl:
                conn.execute(text(stmt))

    def create_tenant(self, tenant: Tenant) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.tenants (tenant_id,name,created_at,settings)
                    VALUES (:tenant_id,:name,:created_at,CAST(:settings AS JSONB))
                    ON CONFLICT (tenant_id) DO UPDATE SET name=EXCLUDED.name, settings=EXCLUDED.settings
                    """
                ),
                {
                    "tenant_id": tenant.tenant_id,
                    "name": tenant.name,
                    "created_at": tenant.created_at,
                    "settings": json.dumps(tenant.settings),
                },
            )

    def get_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text("SELECT tenant_id,name,created_at,settings FROM public.tenants WHERE tenant_id=:tenant_id"),
                {"tenant_id": tenant_id},
            ).mappings().first()
            return dict(row) if row else None

    def list_tenants(self) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                text("SELECT tenant_id,name,created_at FROM public.tenants ORDER BY created_at ASC")
            ).mappings().all()
            return [dict(r) for r in rows]

    def get_tenant_settings(self, tenant_id: str) -> dict[str, Any]:
        tenant = self.get_tenant(tenant_id)
        if not tenant:
            return {}
        settings_value = tenant.get("settings")
        if isinstance(settings_value, dict):
            return settings_value
        return {}

    def update_tenant_settings(self, tenant_id: str, settings_payload: dict[str, Any]) -> dict[str, Any]:
        existing = self.get_tenant(tenant_id)
        if not existing:
            self.create_tenant(Tenant(tenant_id=tenant_id, name=tenant_id))
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE public.tenants
                    SET settings=CAST(:settings AS JSONB)
                    WHERE tenant_id=:tenant_id
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "settings": json.dumps(settings_payload),
                },
            )
        return self.get_tenant_settings(tenant_id)

    def _merge_settings(self, target: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
        out = dict(target or {})
        src = dict(source or {})
        for section in ("llm", "lakehouse", "agent_models", "privacy"):
            if not isinstance(out.get(section), dict):
                out[section] = {}
            if isinstance(src.get(section), dict):
                for k, v in src[section].items():
                    out[section].setdefault(k, v)

        raw_tgt_scope = out.get("scope")
        raw_src_scope = src.get("scope")
        tgt_scope: dict[str, Any] = raw_tgt_scope if isinstance(raw_tgt_scope, dict) else {}
        src_scope: dict[str, Any] = raw_src_scope if isinstance(raw_src_scope, dict) else {}
        domains: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in list(tgt_scope.get("domains") or []) + list(src_scope.get("domains") or []):
            item_dict: dict[str, Any] = item if isinstance(item, dict) else {}
            domain_id = str(item_dict.get("domain_id") or "").strip()
            if not domain_id or domain_id in seen:
                continue
            seen.add(domain_id)
            domains.append(
                {
                    "domain_id": domain_id,
                    "domain_name": str(item_dict.get("domain_name") or domain_id).strip() or domain_id,
                }
            )
        if not domains:
            domains = [{"domain_id": "default", "domain_name": "Default Domain"}]

        active_domain_id = str(tgt_scope.get("active_domain_id") or tgt_scope.get("domain_id") or "").strip()
        if not active_domain_id:
            active_domain_id = str(src_scope.get("active_domain_id") or src_scope.get("domain_id") or domains[0]["domain_id"]).strip()

        chosen = next((d for d in domains if d["domain_id"] == active_domain_id), domains[0])
        out["scope"] = {
            "domain_id": chosen["domain_id"],
            "domain_name": chosen["domain_name"],
            "active_domain_id": chosen["domain_id"],
            "domains": domains,
        }
        return out

    def merge_tenants(
        self,
        source_tenant_id: str,
        target_tenant_id: str,
        target_tenant_name: str | None = None,
        delete_source: bool = True,
    ) -> dict[str, Any]:
        source_id = str(source_tenant_id or "").strip()
        target_id = str(target_tenant_id or "").strip()
        if not source_id or not target_id:
            raise ValueError("source_tenant_id and target_tenant_id are required")
        if source_id == target_id:
            raise ValueError("source and target tenant ids must differ")

        source = self.get_tenant(source_id)
        if not source:
            raise ValueError(f"source tenant not found: {source_id}")
        target = self.get_tenant(target_id)

        raw_source_settings = source.get("settings")
        source_settings: dict[str, Any] = dict(raw_source_settings) if isinstance(raw_source_settings, dict) else {}
        raw_target_settings = target.get("settings") if isinstance(target, dict) else None
        target_settings: dict[str, Any] = dict(raw_target_settings) if isinstance(raw_target_settings, dict) else {}
        merged_settings = self._merge_settings(target_settings, source_settings)
        merged_name = str(target_tenant_name or (target or {}).get("name") or source.get("name") or target_id)

        counts: dict[str, int] = {}
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.tenants (tenant_id,name,created_at,settings)
                    VALUES (:tenant_id,:name,:created_at,CAST(:settings AS JSONB))
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        name=EXCLUDED.name,
                        settings=EXCLUDED.settings
                    """
                ),
                {
                    "tenant_id": target_id,
                    "name": merged_name,
                    "created_at": datetime.utcnow(),
                    "settings": json.dumps(merged_settings),
                },
            )

            merge_dataset_schemas = conn.execute(
                text(
                    """
                    INSERT INTO public.dataset_schemas (tenant_id,domain_id,data_product_id,dataset_name,schema_json,updated_at)
                    SELECT :target_id, domain_id, data_product_id, dataset_name, schema_json, updated_at
                    FROM public.dataset_schemas
                    WHERE tenant_id=:source_id
                    ON CONFLICT (tenant_id,domain_id,data_product_id,dataset_name) DO UPDATE SET
                        schema_json=EXCLUDED.schema_json,
                        updated_at=GREATEST(public.dataset_schemas.updated_at, EXCLUDED.updated_at)
                    """
                ),
                {"source_id": source_id, "target_id": target_id},
            )
            counts["dataset_schemas_merged"] = int(merge_dataset_schemas.rowcount or 0)
            conn.execute(text("DELETE FROM public.dataset_schemas WHERE tenant_id=:source_id"), {"source_id": source_id})

            merge_dataset_contracts = conn.execute(
                text(
                    """
                    INSERT INTO public.dataset_contracts
                    (contract_id,tenant_id,domain_id,data_product_id,dataset_name,version,schema_contract,required_columns,freshness_sla_minutes,dq_policy,active,updated_by,created_at,updated_at)
                    SELECT contract_id,:target_id,domain_id,data_product_id,dataset_name,version,schema_contract,required_columns,freshness_sla_minutes,dq_policy,active,updated_by,created_at,updated_at
                    FROM public.dataset_contracts
                    WHERE tenant_id=:source_id
                    ON CONFLICT (tenant_id,domain_id,data_product_id,dataset_name) DO UPDATE SET
                        version=GREATEST(public.dataset_contracts.version, EXCLUDED.version),
                        schema_contract=EXCLUDED.schema_contract,
                        required_columns=EXCLUDED.required_columns,
                        freshness_sla_minutes=COALESCE(EXCLUDED.freshness_sla_minutes, public.dataset_contracts.freshness_sla_minutes),
                        dq_policy=EXCLUDED.dq_policy,
                        active=(public.dataset_contracts.active OR EXCLUDED.active),
                        updated_by=COALESCE(EXCLUDED.updated_by, public.dataset_contracts.updated_by),
                        updated_at=GREATEST(public.dataset_contracts.updated_at, EXCLUDED.updated_at)
                    """
                ),
                {"source_id": source_id, "target_id": target_id},
            )
            counts["dataset_contracts_merged"] = int(merge_dataset_contracts.rowcount or 0)
            conn.execute(text("DELETE FROM public.dataset_contracts WHERE tenant_id=:source_id"), {"source_id": source_id})

            table_updates = {
                "sources_updated": "UPDATE public.sources SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "ingest_runs_updated": "UPDATE public.ingest_runs SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "approval_requests_updated": "UPDATE public.approval_requests SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "metadata_profiles_updated": "UPDATE public.metadata_profiles SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "glossary_entries_updated": "UPDATE public.glossary_entries SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "audit_events_updated": "UPDATE public.audit_events SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "semantic_mappings_updated": "UPDATE public.semantic_mappings SET tenant_id=:target_id WHERE tenant_id=:source_id",
                "quality_checks_updated": "UPDATE public.quality_checks SET tenant_id=:target_id WHERE tenant_id=:source_id",
            }
            params = {"source_id": source_id, "target_id": target_id}
            for key, stmt in table_updates.items():
                res = conn.execute(text(stmt), params)
                counts[key] = int(res.rowcount or 0)

            deleted = 0
            if delete_source:
                res = conn.execute(text("DELETE FROM public.tenants WHERE tenant_id=:source_id"), {"source_id": source_id})
                deleted = int(res.rowcount or 0)
            counts["source_tenant_deleted"] = deleted

        return {
            "source_tenant_id": source_id,
            "target_tenant_id": target_id,
            "target_tenant_name": merged_name,
            "delete_source": bool(delete_source),
            "counts": counts,
        }

    def save_source(self, source: SourceConnection) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.sources
                    (source_id,tenant_id,domain_id,data_product_id,name,source_type,config,credentials_ref,enabled,created_at,updated_at)
                    VALUES
                    (:source_id,:tenant_id,:domain_id,:data_product_id,:name,:source_type,CAST(:config AS JSONB),:credentials_ref,:enabled,:created_at,:updated_at)
                    ON CONFLICT (source_id) DO UPDATE SET
                        domain_id=EXCLUDED.domain_id,
                        data_product_id=EXCLUDED.data_product_id,
                        name=EXCLUDED.name,
                        config=EXCLUDED.config,
                        credentials_ref=EXCLUDED.credentials_ref,
                        enabled=EXCLUDED.enabled,
                        updated_at=EXCLUDED.updated_at
                    """
                ),
                {
                    "source_id": source.source_id,
                    "tenant_id": source.tenant_id,
                    "domain_id": source.domain_id,
                    "data_product_id": source.data_product_id,
                    "name": source.name,
                    "source_type": source.source_type.value,
                    "config": json.dumps(source.config),
                    "credentials_ref": source.credentials_ref,
                    "enabled": source.enabled,
                    "created_at": source.created_at,
                    "updated_at": source.updated_at,
                },
            )

    def has_bronze_fingerprint(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        dataset_name: str,
        fingerprint: str,
    ) -> bool:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT 1
                    FROM public.bronze_ingest_fingerprints
                    WHERE tenant_id=:tenant_id
                      AND domain_id=:domain_id
                      AND data_product_id=:data_product_id
                      AND dataset_name=:dataset_name
                      AND fingerprint=:fingerprint
                    LIMIT 1
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                    "fingerprint": fingerprint,
                },
            ).first()
            return bool(row)

    def record_bronze_fingerprint(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        dataset_name: str,
        fingerprint: str,
        source_id: str | None,
        run_id: str | None,
    ) -> None:
        now = datetime.utcnow()
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.bronze_ingest_fingerprints
                    (tenant_id,domain_id,data_product_id,dataset_name,fingerprint,source_id,first_run_id,first_seen_at,last_run_id,last_seen_at,seen_count)
                    VALUES
                    (:tenant_id,:domain_id,:data_product_id,:dataset_name,:fingerprint,:source_id,:run_id,:now,:run_id,:now,1)
                    ON CONFLICT (tenant_id,domain_id,data_product_id,dataset_name,fingerprint) DO UPDATE SET
                        last_run_id=EXCLUDED.last_run_id,
                        last_seen_at=EXCLUDED.last_seen_at,
                        seen_count=public.bronze_ingest_fingerprints.seen_count + 1
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                    "fingerprint": fingerprint,
                    "source_id": source_id,
                    "run_id": run_id,
                    "now": now,
                },
            )

    def list_sources(self, tenant_id: str, domain_id: str | None = None, data_product_id: str | None = None) -> list[dict[str, Any]]:
        q = """
            SELECT source_id,tenant_id,domain_id,data_product_id,name,source_type,config,credentials_ref,enabled,created_at,updated_at
            FROM public.sources
            WHERE tenant_id=:tenant_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id}
        if domain_id:
            q += " AND domain_id=:domain_id"
            params["domain_id"] = domain_id
        if data_product_id:
            q += " AND data_product_id=:data_product_id"
            params["data_product_id"] = data_product_id
        q += " ORDER BY created_at DESC"
        with self.engine.connect() as conn:
            rows = conn.execute(text(q), params).mappings().all()
            return [dict(r) for r in rows]

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text("SELECT source_id,tenant_id,domain_id,data_product_id,name,source_type,config,credentials_ref,enabled,created_at,updated_at FROM public.sources WHERE source_id=:source_id"),
                {"source_id": source_id},
            ).mappings().first()
            return dict(row) if row else None

    def delete_source(self, source_id: str) -> int:
        with self.engine.begin() as conn:
            res = conn.execute(text("DELETE FROM public.sources WHERE source_id=:source_id"), {"source_id": source_id})
            return int(res.rowcount or 0)

    def delete_sources_by_tenant(self, tenant_id: str) -> int:
        with self.engine.begin() as conn:
            res = conn.execute(text("DELETE FROM public.sources WHERE tenant_id=:tenant_id"), {"tenant_id": tenant_id})
            return int(res.rowcount or 0)

    def save_run(self, run: IngestRun) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.ingest_runs
                    (run_id,tenant_id,domain_id,data_product_id,source_id,status,started_at,ended_at,error,stats,logs)
                    VALUES
                    (:run_id,:tenant_id,:domain_id,:data_product_id,:source_id,:status,:started_at,:ended_at,:error,CAST(:stats AS JSONB),CAST(:logs AS JSONB))
                    ON CONFLICT (run_id) DO UPDATE SET
                        domain_id=EXCLUDED.domain_id,
                        data_product_id=EXCLUDED.data_product_id,
                        status=EXCLUDED.status,
                        ended_at=EXCLUDED.ended_at,
                        error=EXCLUDED.error,
                        stats=EXCLUDED.stats,
                        logs=EXCLUDED.logs
                    """
                ),
                {
                    "run_id": run.run_id,
                    "tenant_id": run.tenant_id,
                    "domain_id": run.domain_id,
                    "data_product_id": run.data_product_id,
                    "source_id": run.source_id,
                    "status": run.status.value,
                    "started_at": run.started_at,
                    "ended_at": run.ended_at,
                    "error": run.error,
                    "stats": json.dumps(run.stats),
                    "logs": json.dumps(run.logs),
                },
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text("SELECT run_id,tenant_id,domain_id,data_product_id,source_id,status,started_at,ended_at,error,stats,logs FROM public.ingest_runs WHERE run_id=:run_id"),
                {"run_id": run_id},
            ).mappings().first()
            return dict(row) if row else None

    def list_runs(
        self,
        tenant_id: str,
        source_id: str | None = None,
        domain_id: str | None = None,
        data_product_id: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        q = """
            SELECT run_id,tenant_id,domain_id,data_product_id,source_id,status,started_at,ended_at,error,stats,logs
            FROM public.ingest_runs
            WHERE tenant_id=:tenant_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id, "limit": max(1, min(int(limit or 20), 200))}
        if domain_id:
            q += " AND domain_id=:domain_id"
            params["domain_id"] = domain_id
        if data_product_id:
            q += " AND data_product_id=:data_product_id"
            params["data_product_id"] = data_product_id
        if source_id:
            q += " AND source_id=:source_id"
            params["source_id"] = source_id
        q += " ORDER BY started_at DESC LIMIT :limit"
        with self.engine.connect() as conn:
            rows = conn.execute(text(q), params).mappings().all()
            return [dict(r) for r in rows]

    def clear_run_logs(self, run_id: str) -> dict[str, Any] | None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE public.ingest_runs
                    SET logs='[]'::jsonb
                    WHERE run_id=:run_id
                    """
                ),
                {"run_id": run_id},
            )
        return self.get_run(run_id)

    def upsert_dataset_schema(
        self,
        tenant_id: str,
        dataset_name: str,
        schema_json: dict[str, Any],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.dataset_schemas (tenant_id,domain_id,data_product_id,dataset_name,schema_json,updated_at)
                    VALUES (:tenant_id,:domain_id,:data_product_id,:dataset_name,CAST(:schema_json AS JSONB),:updated_at)
                    ON CONFLICT (tenant_id,domain_id,data_product_id,dataset_name) DO UPDATE SET
                        schema_json=EXCLUDED.schema_json,
                        updated_at=EXCLUDED.updated_at
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                    "schema_json": json.dumps(schema_json),
                    "updated_at": datetime.utcnow(),
                },
            )

    def get_dataset_schema(
        self,
        tenant_id: str,
        dataset_name: str,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT schema_json FROM public.dataset_schemas "
                    "WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id AND dataset_name=:dataset_name"
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                },
            ).mappings().first()
            return dict(row["schema_json"]) if row and isinstance(row["schema_json"], dict) else (row["schema_json"] if row else None)

    def create_approval(self, approval: ApprovalRequest) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.approval_requests
                    (approval_id,tenant_id,domain_id,data_product_id,source_id,run_id,reason,details,status,requested_at,decided_at,decided_by,decision_note)
                    VALUES
                    (:approval_id,:tenant_id,:domain_id,:data_product_id,:source_id,:run_id,:reason,CAST(:details AS JSONB),:status,:requested_at,:decided_at,:decided_by,:decision_note)
                    ON CONFLICT (approval_id) DO UPDATE SET
                        status=EXCLUDED.status,
                        domain_id=EXCLUDED.domain_id,
                        data_product_id=EXCLUDED.data_product_id,
                        decided_at=EXCLUDED.decided_at,
                        decided_by=EXCLUDED.decided_by,
                        decision_note=EXCLUDED.decision_note
                    """
                ),
                {
                    "approval_id": approval.approval_id,
                    "tenant_id": approval.tenant_id,
                    "domain_id": approval.domain_id,
                    "data_product_id": approval.data_product_id,
                    "source_id": approval.source_id,
                    "run_id": approval.run_id,
                    "reason": approval.reason,
                    "details": json.dumps(approval.details),
                    "status": approval.status.value,
                    "requested_at": approval.requested_at,
                    "decided_at": approval.decided_at,
                    "decided_by": approval.decided_by,
                    "decision_note": approval.decision_note,
                },
            )

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT approval_id,tenant_id,domain_id,data_product_id,source_id,run_id,reason,details,status,requested_at,decided_at,decided_by,decision_note FROM public.approval_requests WHERE approval_id=:approval_id"
                ),
                {"approval_id": approval_id},
            ).mappings().first()
            return dict(row) if row else None

    def update_approval(self, approval_id: str, status: ApprovalStatus, decided_by: str, note: str | None = None) -> dict[str, Any] | None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE public.approval_requests
                    SET status=:status, decided_at=:decided_at, decided_by=:decided_by, decision_note=:note
                    WHERE approval_id=:approval_id
                    """
                ),
                {
                    "approval_id": approval_id,
                    "status": status.value,
                    "decided_at": datetime.utcnow(),
                    "decided_by": decided_by,
                    "note": note,
                },
            )
        return self.get_approval(approval_id)

    def list_pending_approvals(
        self,
        tenant_id: str | None = None,
        domain_id: str | None = None,
        data_product_id: str | None = None,
    ) -> list[dict[str, Any]]:
        q = "SELECT approval_id,tenant_id,domain_id,data_product_id,source_id,run_id,reason,details,status,requested_at,decided_at,decided_by,decision_note FROM public.approval_requests WHERE status='pending'"
        params: dict[str, Any] = {}
        if tenant_id:
            q += " AND tenant_id=:tenant_id"
            params["tenant_id"] = tenant_id
        if domain_id:
            q += " AND domain_id=:domain_id"
            params["domain_id"] = domain_id
        if data_product_id:
            q += " AND data_product_id=:data_product_id"
            params["data_product_id"] = data_product_id
        q += " ORDER BY requested_at DESC"
        with self.engine.connect() as conn:
            rows = conn.execute(text(q), params).mappings().all()
            return [dict(r) for r in rows]

    def save_metadata_profile(self, profile: MetadataProfile) -> None:
        summary_value = profile.summary
        if isinstance(summary_value, (dict, list)):
            summary_text = json.dumps(summary_value, default=str)
        elif summary_value is None:
            summary_text = None
        else:
            summary_text = str(summary_value)

        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.metadata_profiles
                    (tenant_id,domain_id,data_product_id,run_id,dataset_name,asset_class,detected_schema,inferred_keys,inferred_timestamps,pii_flags,tags,summary)
                    VALUES
                    (:tenant_id,:domain_id,:data_product_id,:run_id,:dataset_name,:asset_class,CAST(:detected_schema AS JSONB),CAST(:inferred_keys AS JSONB),CAST(:inferred_timestamps AS JSONB),CAST(:pii_flags AS JSONB),CAST(:tags AS JSONB),:summary)
                    """
                ),
                {
                    "tenant_id": profile.tenant_id,
                    "domain_id": profile.domain_id,
                    "data_product_id": profile.data_product_id,
                    "run_id": profile.run_id,
                    "dataset_name": profile.dataset_name,
                    "asset_class": profile.asset_class.value,
                    "detected_schema": json.dumps(profile.detected_schema),
                    "inferred_keys": json.dumps(profile.inferred_keys),
                    "inferred_timestamps": json.dumps(profile.inferred_timestamps),
                    "pii_flags": json.dumps(profile.pii_flags),
                    "tags": json.dumps(profile.tags),
                    "summary": summary_text,
                },
            )

    def save_glossary_entries(self, entries: list[GlossaryEntry]) -> None:
        if not entries:
            return
        with self.engine.begin() as conn:
            for entry in entries:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.glossary_entries
                        (tenant_id,domain_id,data_product_id,run_id,dataset_name,term,definition,column_name)
                        VALUES
                        (:tenant_id,:domain_id,:data_product_id,:run_id,:dataset_name,:term,:definition,:column_name)
                        """
                    ),
                    entry.model_dump(),
                )

    def get_latest_metadata_profile(
        self,
        tenant_id: str,
        dataset_name: str,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT tenant_id,domain_id,data_product_id,run_id,dataset_name,asset_class,detected_schema,inferred_keys,inferred_timestamps,pii_flags,tags,summary
                    FROM public.metadata_profiles
                    WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id AND dataset_name=:dataset_name
                    ORDER BY id DESC
                    LIMIT 1
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                },
            ).mappings().first()
            return dict(row) if row else None

    def get_glossary_entries_for_run(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT term,definition,column_name
                    FROM public.glossary_entries
                    WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id AND run_id=:run_id AND dataset_name=:dataset_name
                    ORDER BY id ASC
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "run_id": run_id,
                    "dataset_name": dataset_name,
                },
            ).mappings().all()
            return [dict(r) for r in rows]

    def clear_metadata_cache(
        self,
        tenant_id: str,
        dataset_name: str | None = None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, int]:
        where = "tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id"
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "domain_id": domain_id,
            "data_product_id": data_product_id,
        }
        if dataset_name:
            where += " AND dataset_name=:dataset_name"
            params["dataset_name"] = dataset_name

        with self.engine.begin() as conn:
            g = conn.execute(
                text(f"DELETE FROM public.glossary_entries WHERE {where}"),
                params,
            )
            m = conn.execute(
                text(f"DELETE FROM public.metadata_profiles WHERE {where}"),
                params,
            )
        return {
            "glossary_deleted": int(g.rowcount or 0),
            "metadata_deleted": int(m.rowcount or 0),
        }

    def append_audit(self, event: AuditEvent) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.audit_events
                    (tenant_id,domain_id,data_product_id,run_id,actor,action,details,at)
                    VALUES
                    (:tenant_id,:domain_id,:data_product_id,:run_id,:actor,:action,CAST(:details AS JSONB),:at)
                    """
                ),
                {
                    "tenant_id": event.tenant_id,
                    "domain_id": event.domain_id,
                    "data_product_id": event.data_product_id,
                    "run_id": event.run_id,
                    "actor": event.actor,
                    "action": event.action,
                    "details": json.dumps(event.details),
                    "at": event.at,
                },
            )

    def save_mapping_rules(self, rules: list[SemanticMappingRule]) -> None:
        if not rules:
            return
        with self.engine.begin() as conn:
            for rule in rules:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.semantic_mappings
                        (mapping_id,tenant_id,domain_id,data_product_id,source_dataset,source_column,target_entity,target_column,transform_expr,confidence,status,reason,run_id,approved_by,created_at,updated_at)
                        VALUES
                        (:mapping_id,:tenant_id,:domain_id,:data_product_id,:source_dataset,:source_column,:target_entity,:target_column,:transform_expr,:confidence,:status,:reason,:run_id,:approved_by,:created_at,:updated_at)
                        ON CONFLICT (mapping_id) DO UPDATE SET
                            domain_id=EXCLUDED.domain_id,
                            data_product_id=EXCLUDED.data_product_id,
                            target_entity=EXCLUDED.target_entity,
                            target_column=EXCLUDED.target_column,
                            transform_expr=EXCLUDED.transform_expr,
                            confidence=EXCLUDED.confidence,
                            status=EXCLUDED.status,
                            reason=EXCLUDED.reason,
                            run_id=EXCLUDED.run_id,
                            approved_by=EXCLUDED.approved_by,
                            updated_at=EXCLUDED.updated_at
                        """
                    ),
                    {
                        "mapping_id": rule.mapping_id,
                        "tenant_id": rule.tenant_id,
                        "domain_id": rule.domain_id,
                        "data_product_id": rule.data_product_id,
                        "source_dataset": rule.source_dataset,
                        "source_column": rule.source_column,
                        "target_entity": rule.target_entity,
                        "target_column": rule.target_column,
                        "transform_expr": rule.transform_expr,
                        "confidence": rule.confidence,
                        "status": rule.status.value,
                        "reason": rule.reason,
                        "run_id": rule.run_id,
                        "approved_by": rule.approved_by,
                        "created_at": rule.created_at,
                        "updated_at": rule.updated_at,
                    },
                )

    def list_mapping_rules(
        self,
        tenant_id: str,
        source_dataset: str | None = None,
        run_id: str | None = None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> list[dict[str, Any]]:
        q = """
            SELECT mapping_id,tenant_id,domain_id,data_product_id,source_dataset,source_column,target_entity,target_column,transform_expr,confidence,status,reason,run_id,approved_by,created_at,updated_at
            FROM public.semantic_mappings
            WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id, "domain_id": domain_id, "data_product_id": data_product_id}
        if source_dataset:
            q += " AND source_dataset=:source_dataset"
            params["source_dataset"] = source_dataset
        if run_id:
            q += " AND run_id=:run_id"
            params["run_id"] = run_id
        q += " ORDER BY updated_at DESC"
        with self.engine.connect() as conn:
            rows = conn.execute(text(q), params).mappings().all()
            return [dict(r) for r in rows]

    def get_mapping_rule(self, mapping_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT mapping_id,tenant_id,domain_id,data_product_id,source_dataset,source_column,target_entity,target_column,transform_expr,confidence,status,reason,run_id,approved_by,created_at,updated_at
                    FROM public.semantic_mappings
                    WHERE mapping_id=:mapping_id
                    """
                ),
                {"mapping_id": mapping_id},
            ).mappings().first()
            return dict(row) if row else None

    def decide_mapping_rule(self, mapping_id: str, approved: bool, decided_by: str, note: str | None = None) -> dict[str, Any] | None:
        status = MappingStatus.APPROVED.value if approved else MappingStatus.REJECTED.value
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE public.semantic_mappings
                    SET status=:status, approved_by=:approved_by, reason=COALESCE(:note, reason), updated_at=:updated_at
                    WHERE mapping_id=:mapping_id
                    """
                ),
                {
                    "mapping_id": mapping_id,
                    "status": status,
                    "approved_by": decided_by,
                    "note": note,
                    "updated_at": datetime.utcnow(),
                },
            )
        return self.get_mapping_rule(mapping_id)

    def save_quality_results(self, results: list[QualityCheckResult]) -> None:
        if not results:
            return
        with self.engine.begin() as conn:
            for r in results:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.quality_checks
                        (check_id,tenant_id,domain_id,data_product_id,run_id,dataset_name,check_name,severity,passed,metric_value,threshold,details,created_at)
                        VALUES
                        (:check_id,:tenant_id,:domain_id,:data_product_id,:run_id,:dataset_name,:check_name,:severity,:passed,CAST(:metric_value AS JSONB),CAST(:threshold AS JSONB),CAST(:details AS JSONB),:created_at)
                        ON CONFLICT (check_id) DO UPDATE SET
                            domain_id=EXCLUDED.domain_id,
                            data_product_id=EXCLUDED.data_product_id,
                            severity=EXCLUDED.severity,
                            passed=EXCLUDED.passed,
                            metric_value=EXCLUDED.metric_value,
                            threshold=EXCLUDED.threshold,
                            details=EXCLUDED.details,
                            created_at=EXCLUDED.created_at
                        """
                    ),
                    {
                        "check_id": r.check_id,
                        "tenant_id": r.tenant_id,
                        "domain_id": r.domain_id,
                        "data_product_id": r.data_product_id,
                        "run_id": r.run_id,
                        "dataset_name": r.dataset_name,
                        "check_name": r.check_name,
                        "severity": r.severity.value,
                        "passed": r.passed,
                        "metric_value": json.dumps(r.metric_value),
                        "threshold": json.dumps(r.threshold),
                        "details": json.dumps(r.details),
                        "created_at": r.created_at,
                    },
                )

    def list_quality_results(
        self,
        tenant_id: str,
        run_id: str | None = None,
        dataset_name: str | None = None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> list[dict[str, Any]]:
        q = """
            SELECT check_id,tenant_id,domain_id,data_product_id,run_id,dataset_name,check_name,severity,passed,metric_value,threshold,details,created_at
            FROM public.quality_checks
            WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id, "domain_id": domain_id, "data_product_id": data_product_id}
        if run_id:
            q += " AND run_id=:run_id"
            params["run_id"] = run_id
        if dataset_name:
            q += " AND dataset_name=:dataset_name"
            params["dataset_name"] = dataset_name
        q += " ORDER BY created_at DESC"
        with self.engine.connect() as conn:
            rows = conn.execute(text(q), params).mappings().all()
            return [dict(r) for r in rows]

    def upsert_dataset_contract(self, contract: DatasetContract) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.dataset_contracts
                    (contract_id,tenant_id,domain_id,data_product_id,dataset_name,version,schema_contract,required_columns,freshness_sla_minutes,dq_policy,active,updated_by,created_at,updated_at)
                    VALUES
                    (:contract_id,:tenant_id,:domain_id,:data_product_id,:dataset_name,:version,CAST(:schema_contract AS JSONB),CAST(:required_columns AS JSONB),:freshness_sla_minutes,CAST(:dq_policy AS JSONB),:active,:updated_by,:created_at,:updated_at)
                    ON CONFLICT (tenant_id,domain_id,data_product_id,dataset_name) DO UPDATE SET
                        version=EXCLUDED.version,
                        schema_contract=EXCLUDED.schema_contract,
                        required_columns=EXCLUDED.required_columns,
                        freshness_sla_minutes=EXCLUDED.freshness_sla_minutes,
                        dq_policy=EXCLUDED.dq_policy,
                        active=EXCLUDED.active,
                        updated_by=EXCLUDED.updated_by,
                        updated_at=EXCLUDED.updated_at
                    """
                ),
                {
                    "contract_id": contract.contract_id or str(uuid4())[:12],
                    "tenant_id": contract.tenant_id,
                    "domain_id": contract.domain_id,
                    "data_product_id": contract.data_product_id,
                    "dataset_name": contract.dataset_name,
                    "version": contract.version,
                    "schema_contract": json.dumps(contract.schema_contract),
                    "required_columns": json.dumps(contract.required_columns),
                    "freshness_sla_minutes": contract.freshness_sla_minutes,
                    "dq_policy": json.dumps(contract.dq_policy),
                    "active": contract.active,
                    "updated_by": contract.updated_by,
                    "created_at": contract.created_at,
                    "updated_at": contract.updated_at,
                },
            )

    def get_dataset_contract(
        self,
        tenant_id: str,
        dataset_name: str,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT contract_id,tenant_id,domain_id,data_product_id,dataset_name,version,schema_contract,required_columns,freshness_sla_minutes,dq_policy,active,updated_by,created_at,updated_at
                    FROM public.dataset_contracts
                    WHERE tenant_id=:tenant_id AND domain_id=:domain_id AND data_product_id=:data_product_id AND dataset_name=:dataset_name
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "domain_id": domain_id,
                    "data_product_id": data_product_id,
                    "dataset_name": dataset_name,
                },
            ).mappings().first()
            return dict(row) if row else None


_repo: Repository | None = None


def get_repo() -> Repository:
    global _repo
    if _repo is None:
        _repo = Repository()
    return _repo
