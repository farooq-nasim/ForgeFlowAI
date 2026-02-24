from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib
import json
from pathlib import Path
from time import perf_counter
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, StateGraph

from app.connectors import register_builtin_connectors
from app.connectors.base import ExtractedObject
from app.connectors.registry import get_registry
from app.models.domain import (
    ApprovalRequest,
    ApprovalStatus,
    AuditEvent,
    IngestPolicy,
    IngestRequest,
    IngestRun,
    MappingStatus,
    RunStatus,
)
from app.core.config import get_settings
from app.services.audit import get_audit_service
from app.services.bronze_writer import get_bronze_writer
from app.services.lineage import build_lineage_record
from app.services.metadata_ai import extract_schema_fingerprint, get_metadata_reasoner, schema_fingerprint
from app.services.policy import PolicyEngine
from app.services.privacy_guard import get_privacy_guard, normalize_privacy_config
from app.services.quality import get_quality_service
from app.services.repository import get_repo
from app.services.schema_registry import detect_schema_breaking
from app.services.secrets import SecretsProvider


class AgentState(TypedDict, total=False):
    request: IngestRequest
    run: IngestRun
    source: dict[str, Any]
    extracted: list[ExtractedObject]
    writes: list[dict[str, Any]]
    lineage: list[dict[str, Any]]
    error: str
    approval_required: bool
    approval_reason: str
    approval_id: str
    schema_breaking: bool
    schema_diffs: dict[str, Any]
    mapping_rules: list[dict[str, Any]]
    quality_results: list[dict[str, Any]]
    contract_violations: list[str]


class IngestAgent:
    def __init__(self):
        self.settings = get_settings()
        register_builtin_connectors()
        self.repo = get_repo()
        self.audit = get_audit_service()
        self.policy = PolicyEngine()
        self.reasoner = get_metadata_reasoner()
        self.quality = get_quality_service()
        self.privacy = get_privacy_guard()
        self.writer = get_bronze_writer()
        self.secrets = SecretsProvider()
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(AgentState)
        g.add_node("load_source", self._load_source)
        g.add_node("extract", self._extract)
        g.add_node("policy_gate", self._policy_gate)
        g.add_node("write_bronze", self._write_bronze)
        g.add_node("propose_mappings", self._propose_mappings)
        g.add_node("quality_gate", self._quality_gate)
        g.add_node("contract_gate", self._contract_gate)
        g.add_node("profile", self._profile)
        g.add_node("finalize", self._finalize)

        g.set_entry_point("load_source")
        g.add_edge("load_source", "extract")
        g.add_edge("extract", "policy_gate")
        g.add_conditional_edges(
            "policy_gate",
            self._route_after_policy,
            {
                "approval": "finalize",
                "write": "write_bronze",
            },
        )
        g.add_edge("write_bronze", "propose_mappings")
        g.add_conditional_edges(
            "propose_mappings",
            self._route_after_mappings,
            {
                "approval": "finalize",
                "next": "quality_gate",
            },
        )
        g.add_conditional_edges(
            "quality_gate",
            self._route_after_quality,
            {
                "approval": "finalize",
                "next": "contract_gate",
            },
        )
        g.add_conditional_edges(
            "contract_gate",
            self._route_after_contract,
            {
                "approval": "finalize",
                "next": "profile",
            },
        )
        g.add_edge("profile", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    def _dataset_name(self, source_name: str, obj_name: str) -> str:
        return f"{source_name}__{obj_name}".replace(" ", "_")

    def _hash_file(self, path_value: str) -> str:
        h = hashlib.sha256()
        p = Path(path_value).expanduser().resolve()
        with p.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    def _fingerprint_rows(self, rows: list[dict[str, Any]]) -> str:
        row_hashes: list[str] = []
        for row in rows:
            try:
                payload = json.dumps(row, sort_keys=True, default=str, separators=(",", ":"))
            except Exception:
                payload = str(row)
            row_hashes.append(hashlib.sha256(payload.encode("utf-8")).hexdigest())
        row_hashes.sort()
        h = hashlib.sha256()
        for rh in row_hashes:
            h.update(rh.encode("utf-8"))
        h.update(f"|count={len(row_hashes)}".encode("utf-8"))
        return h.hexdigest()

    def _object_fingerprint(self, obj: dict[str, Any]) -> str | None:
        meta = obj.get("metadata", {}) if isinstance(obj.get("metadata"), dict) else {}
        kind = str(obj.get("kind") or "")
        if kind in {"video", "audio", "voice", "image", "document"}:
            blob_refs = [str(x) for x in (obj.get("blob_refs") or []) if isinstance(x, str)]
            if not blob_refs:
                return None
            h = hashlib.sha256()
            for ref in sorted(blob_refs):
                h.update(ref.encode("utf-8"))
            return h.hexdigest()
        if str(meta.get("format") or "").lower() == "parquet" and meta.get("path"):
            try:
                return self._hash_file(str(meta.get("path")))
            except Exception:
                pass
        rows = obj.get("rows", [])
        if isinstance(rows, list) and rows:
            return self._fingerprint_rows(rows)
        return None

    def run(self, req: IngestRequest, run_id: str | None = None) -> IngestRun:
        run = IngestRun(
            run_id=run_id or str(uuid4())[:12],
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            source_id=req.source_id,
            status=RunStatus.RUNNING,
            logs=["Starting ingest agent"],
        )
        self.repo.save_run(run)
        self._set_progress(run, 2, "Ingest started")

        state: AgentState = {
            "request": req,
            "run": run,
            "writes": [],
            "lineage": [],
            "schema_diffs": {},
        }
        result = self.graph.invoke(state)
        final = result.get("run", run)
        self.repo.save_run(final)
        return final

    def _set_progress(self, run: IngestRun, pct: int, note: str | None = None) -> None:
        run.stats["progress_pct"] = max(0, min(100, int(pct)))
        if note:
            run.logs.append(note)
        self.repo.save_run(run)

    def _record_stage_timing(self, run: IngestRun, stage: str, started_at: float) -> None:
        elapsed = round(max(0.0, perf_counter() - started_at), 3)
        stage_seconds = dict(run.stats.get("stage_seconds") or {})
        stage_seconds[stage] = elapsed
        run.stats["stage_seconds"] = stage_seconds
        run.logs.append(f"Stage timing: {stage}={elapsed}s")
        self.repo.save_run(run)

    def _load_source(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = self.repo.get_source(req.source_id)
        if not source:
            run.status = RunStatus.FAILED
            run.error = f"source {req.source_id} not found"
            run.ended_at = datetime.utcnow()
            run.logs.append(run.error)
            self._record_stage_timing(run, "load_source", t0)
            return {**state, "run": run, "error": run.error}

        if source.get("tenant_id") != req.tenant_id:
            run.status = RunStatus.FAILED
            run.error = "tenant/source mismatch"
            run.ended_at = datetime.utcnow()
            run.logs.append(run.error)
            self._record_stage_timing(run, "load_source", t0)
            return {**state, "run": run, "error": run.error}
        if str(source.get("domain_id") or "default") != req.domain_id or str(source.get("data_product_id") or "default") != req.data_product_id:
            run.status = RunStatus.FAILED
            run.error = "scope/source mismatch"
            run.ended_at = datetime.utcnow()
            run.logs.append(run.error)
            self._record_stage_timing(run, "load_source", t0)
            return {**state, "run": run, "error": run.error}

        self._set_progress(run, 10, f"Source loaded: {source['name']} ({source['source_type']})")
        self._record_stage_timing(run, "load_source", t0)
        return {**state, "source": source, "run": run}

    def _extract(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        source = state["source"]
        req = state["request"]
        cfg = dict(source.get("config") or {})
        cfg = self.secrets.resolve(source.get("credentials_ref"), cfg)

        connector = get_registry().resolve(source["source_type"])
        extracted = connector.extract(cfg, req.objects or None)

        self._set_progress(run, 25, f"Extracted objects: {len(extracted)}")
        self.audit.log(
            AuditEvent(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                run_id=run.run_id,
                action="extract.completed",
                details={"source_id": req.source_id, "objects": len(extracted)},
            )
        )
        self._record_stage_timing(run, "extract", t0)
        return {**state, "extracted": extracted, "run": run}

    def _policy_gate(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]

        policy = IngestPolicy(**(req.policy.model_dump() if isinstance(req.policy, IngestPolicy) else req.policy))

        schema_breaking = False
        schema_diffs: dict[str, Any] = {}
        for obj in state.get("extracted", []):
            if obj.get("kind") in {"video", "audio", "voice", "image", "document"}:
                continue
            dataset_name = self._dataset_name(source["name"], obj["name"])
            prev = self.repo.get_dataset_schema(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                dataset_name=dataset_name,
            )
            curr = obj.get("schema", {})
            brk, diff = detect_schema_breaking(prev, curr)
            schema_diffs[dataset_name] = diff
            if brk:
                schema_breaking = True

        decision = self.policy.evaluate_ingest(policy=policy, schema_breaking=schema_breaking)
        if decision.requires_approval:
            approval = None
            if req.approval_id:
                approval = self.repo.get_approval(req.approval_id)
                if (
                    approval
                    and approval.get("status") == ApprovalStatus.APPROVED.value
                    and approval.get("tenant_id") == req.tenant_id
                    and approval.get("domain_id") == req.domain_id
                    and approval.get("data_product_id") == req.data_product_id
                    and approval.get("source_id") == req.source_id
                ):
                    self._set_progress(run, 35, f"Approval granted: {req.approval_id}")
                    self._record_stage_timing(run, "policy_gate", t0)
                    return {**state, "run": run, "approval_required": False, "schema_breaking": schema_breaking, "schema_diffs": schema_diffs}

            approval_id = req.approval_id or str(uuid4())[:12]
            new_approval = ApprovalRequest(
                approval_id=approval_id,
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                source_id=req.source_id,
                run_id=run.run_id,
                reason=decision.reason or "policy_gate",
                details={"schema_breaking": schema_breaking, "schema_diffs": schema_diffs},
                status=ApprovalStatus.PENDING,
            )
            self.repo.create_approval(new_approval)

            run.status = RunStatus.APPROVAL_REQUIRED
            run.stats["approval_id"] = approval_id
            self._set_progress(run, 35, f"Approval required: {decision.reason}; approval_id={approval_id}")
            self.audit.log(
                AuditEvent(
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    run_id=run.run_id,
                    action="approval.requested",
                    details={"approval_id": approval_id, "schema_diffs": schema_diffs},
                )
            )
            return {
                **state,
                "run": run,
                "approval_required": True,
                "approval_reason": decision.reason or "policy",
                "approval_id": approval_id,
                "schema_breaking": schema_breaking,
                "schema_diffs": schema_diffs,
            }

        self._set_progress(run, 35, "Policy gate passed")
        self._record_stage_timing(run, "policy_gate", t0)
        return {**state, "run": run, "approval_required": False, "schema_breaking": schema_breaking, "schema_diffs": schema_diffs}

    def _route_after_policy(self, state: AgentState) -> str:
        return "approval" if state.get("approval_required") else "write"

    def _write_bronze(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]
        writes = []
        lineage = []
        extracted_written: list[ExtractedObject] = []
        tenant_settings = self.repo.get_tenant_settings(req.tenant_id)
        privacy_cfg = normalize_privacy_config((tenant_settings.get("privacy") if isinstance(tenant_settings, dict) else {}) or {})
        privacy_mode = str(privacy_cfg.get("bronze_pii_phi_mode") or "off")
        mask_strategy = str(privacy_cfg.get("mask_strategy") or "partial")
        run.stats["privacy_mode"] = privacy_mode
        run.stats["privacy_mask_strategy"] = mask_strategy

        pii_phi_columns_detected = 0
        pii_phi_values_masked = 0
        pii_phi_datasets_affected = 0
        writes_skipped_duplicates = 0
        writes_executed = 0

        objects = state.get("extracted", [])
        total = max(1, len(objects))
        for idx, obj in enumerate(objects, start=1):
            dataset_name = self._dataset_name(source["name"], obj["name"])
            run.logs.append(f"Writing bronze dataset: {dataset_name}")
            self.repo.save_run(run)
            obj_meta = obj.get("metadata", {}) if isinstance(obj.get("metadata", {}), dict) else {}
            fingerprint = self._object_fingerprint(obj)
            if fingerprint:
                exists = self.repo.has_bronze_fingerprint(
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    dataset_name=dataset_name,
                    fingerprint=fingerprint,
                )
                self.repo.record_bronze_fingerprint(
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    dataset_name=dataset_name,
                    fingerprint=fingerprint,
                    source_id=req.source_id,
                    run_id=run.run_id,
                )
                if exists:
                    writes_skipped_duplicates += 1
                    writes.append(
                        {
                            "dataset": dataset_name,
                            "skipped": True,
                            "reason": "duplicate_payload",
                            "fingerprint": fingerprint,
                        }
                    )
                    run.logs.append(f"Skipped bronze write (duplicate payload): {dataset_name}")
                    self.repo.save_run(run)
                    self._set_progress(run, 35 + int((idx / total) * 35))
                    continue
            if obj.get("kind") in {"video", "audio", "voice", "image", "document"}:
                w = self.writer.write_media_manifest(
                    req.tenant_id,
                    dataset_name,
                    obj.get("blob_refs", []),
                    obj.get("metadata", {}),
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                )
                writes.append({"dataset": dataset_name, **w})
                lineage.append(build_lineage_record(source["name"], obj["name"], w["path"], w["format"]))
                writes_executed += 1
                extracted_written.append(obj)
                run.logs.append(f"Wrote media manifest: {dataset_name}")
                self.repo.save_run(run)
                self._set_progress(run, 35 + int((idx / total) * 35))
                continue

            obj_rows = obj.get("rows", [])
            privacy_detection: dict[str, Any] = {"columns": {}, "column_count": 0, "categories": []}
            if privacy_mode != "off" and isinstance(obj_rows, list) and obj_rows:
                privacy_detection = self.privacy.detect(obj_rows)
                detected_cols = int(privacy_detection.get("column_count") or 0)
                if detected_cols > 0:
                    pii_phi_columns_detected += detected_cols
                    pii_phi_datasets_affected += 1
                    cats = ",".join(privacy_detection.get("categories") or []) or "unknown"
                    run.logs.append(f"PII/PHI detected: {dataset_name} (columns={detected_cols}, categories={cats})")
                    self.audit.log(
                        AuditEvent(
                            tenant_id=req.tenant_id,
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                            run_id=run.run_id,
                            action="privacy.detected",
                            details={
                                "dataset": dataset_name,
                                "columns_detected": detected_cols,
                                "categories": privacy_detection.get("categories") or [],
                            },
                        )
                    )

            if str(obj_meta.get("format", "")).lower() == "parquet" and obj_meta.get("path"):
                if privacy_mode == "mask_on_write":
                    rows_to_write: list[dict[str, Any]]
                    try:
                        import pyarrow.parquet as pq  # type: ignore[import-untyped]

                        table = pq.read_table(str(obj_meta.get("path")))
                        full_rows = table.to_pylist()
                    except Exception:
                        full_rows = list(obj_rows) if isinstance(obj_rows, list) else []

                    detection_for_mask = self.privacy.detect(full_rows) if full_rows else privacy_detection
                    masked_rows, masked_count = self.privacy.mask_rows(
                        full_rows,
                        detection_for_mask,
                        strategy=mask_strategy,
                    )
                    if int(detection_for_mask.get("column_count") or 0) > 0 and privacy_detection.get("column_count", 0) == 0:
                        pii_phi_columns_detected += int(detection_for_mask.get("column_count") or 0)
                        pii_phi_datasets_affected += 1
                    pii_phi_values_masked += masked_count
                    rows_to_write = masked_rows if masked_count > 0 else full_rows

                    if masked_count > 0:
                        run.logs.append(f"Masked PII/PHI on write: {dataset_name} (values={masked_count}, strategy={mask_strategy})")
                        self.audit.log(
                            AuditEvent(
                                tenant_id=req.tenant_id,
                                domain_id=req.domain_id,
                                data_product_id=req.data_product_id,
                                run_id=run.run_id,
                                action="privacy.masking.applied",
                                details={
                                    "dataset": dataset_name,
                                    "masked_values": masked_count,
                                    "strategy": mask_strategy,
                                },
                            )
                        )
                    if rows_to_write:
                        w = self.writer.write_rows(
                            req.tenant_id,
                            dataset_name,
                            rows_to_write,
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                        )
                        writes.append({"dataset": dataset_name, **w})
                        lineage.append(build_lineage_record(source["name"], obj["name"], w["path"], w["format"]))
                        writes_executed += 1
                        extracted_written.append(obj)
                        total_rows = len(rows_to_write)
                        sample_rows = int(obj_meta.get("sample_rows") or len(obj_rows))
                        run.logs.append(
                            f"Wrote masked parquet rows: {dataset_name} (rows={total_rows}, profile_sample={sample_rows})"
                        )
                        # Keep extracted payload aligned for downstream profile/mapping steps.
                        obj["rows"] = rows_to_write[:sample_rows]
                    else:
                        w = self.writer.write_parquet_copy(
                            req.tenant_id,
                            dataset_name,
                            str(obj_meta.get("path")),
                            expected_rows=int(obj_meta.get("rows") or 0),
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                        )
                        writes.append({"dataset": dataset_name, **w})
                        lineage.append(build_lineage_record(source["name"], obj["name"], w["path"], w["format"]))
                        writes_executed += 1
                        extracted_written.append(obj)
                        sample_rows = int(obj_meta.get("sample_rows") or len(obj_rows))
                        total_rows = int(obj_meta.get("rows") or 0)
                        run.logs.append(f"Wrote parquet copy: {dataset_name} (rows={total_rows}, profile_sample={sample_rows})")
                    self.repo.save_run(run)
                    self._set_progress(run, 35 + int((idx / total) * 35))
                    continue

                w = self.writer.write_parquet_copy(
                    req.tenant_id,
                    dataset_name,
                    str(obj_meta.get("path")),
                    expected_rows=int(obj_meta.get("rows") or 0),
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                )
                writes.append({"dataset": dataset_name, **w})
                lineage.append(build_lineage_record(source["name"], obj["name"], w["path"], w["format"]))
                writes_executed += 1
                extracted_written.append(obj)
                sample_rows = int(obj_meta.get("sample_rows") or len(obj.get("rows", [])))
                total_rows = int(obj_meta.get("rows") or 0)
                run.logs.append(f"Wrote parquet copy: {dataset_name} (rows={total_rows}, profile_sample={sample_rows})")
                self.repo.save_run(run)
                self._set_progress(run, 35 + int((idx / total) * 35))
                continue

            rows = obj_rows
            if privacy_mode == "mask_on_write" and isinstance(rows, list) and rows:
                rows, masked_count = self.privacy.mask_rows(rows, privacy_detection, strategy=mask_strategy)
                pii_phi_values_masked += masked_count
                if masked_count > 0:
                    run.logs.append(f"Masked PII/PHI on write: {dataset_name} (values={masked_count}, strategy={mask_strategy})")
                    self.audit.log(
                        AuditEvent(
                            tenant_id=req.tenant_id,
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                            run_id=run.run_id,
                            action="privacy.masking.applied",
                            details={
                                "dataset": dataset_name,
                                "masked_values": masked_count,
                                "strategy": mask_strategy,
                            },
                        )
                    )
                obj["rows"] = rows
            w = self.writer.write_rows(
                req.tenant_id,
                dataset_name,
                rows,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
            )
            writes.append({"dataset": dataset_name, **w})
            lineage.append(build_lineage_record(source["name"], obj["name"], w["path"], w["format"]))
            writes_executed += 1
            extracted_written.append(obj)
            run.logs.append(f"Wrote rows: {dataset_name} ({len(rows)})")
            self.repo.save_run(run)
            self._set_progress(run, 35 + int((idx / total) * 35))

        run.logs.append(f"Bronze writes completed: {writes_executed}; skipped_duplicates={writes_skipped_duplicates}")
        run.stats.update(
            {
                "objects_processed": len(extracted_written),
                "writes": writes_executed,
                "writes_skipped_duplicates": writes_skipped_duplicates,
                "pii_phi_columns_detected": pii_phi_columns_detected,
                "pii_phi_values_masked": pii_phi_values_masked,
                "pii_phi_datasets_affected": pii_phi_datasets_affected,
            }
        )
        self._set_progress(run, 70)
        self.audit.log(
            AuditEvent(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                run_id=run.run_id,
                action="bronze.write.completed",
                details={"writes": writes},
            )
        )
        self._record_stage_timing(run, "write_bronze", t0)
        return {**state, "run": run, "writes": writes, "lineage": lineage, "extracted": extracted_written}

    def _propose_mappings(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]
        policy = req.policy if isinstance(req.policy, IngestPolicy) else IngestPolicy(**dict(req.policy or {}))
        if not policy.mapping_gate_enabled:
            run.logs.append("Mapping gate skipped (disabled)")
            run.stats["mapping_rules_proposed"] = 0
            run.stats["mapping_rules_blocked"] = 0
            self._record_stage_timing(run, "propose_mappings", t0)
            return {**state, "run": run, "mapping_rules": []}

        all_rules = []
        low_conf = []
        llm_primary_errors: list[str] = []
        llm_providers_used: set[str] = set()
        llm_models_used: set[str] = set()
        llm_fallback_used = False
        llm_calls = 0
        for obj in state.get("extracted", []):
            if obj.get("kind") in {"video", "audio", "voice", "image", "document"}:
                continue
            dataset_name = self._dataset_name(source["name"], obj["name"])
            rules, llm_meta = self.reasoner.infer_semantic_mappings(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                run_id=run.run_id,
                dataset_name=dataset_name,
                sample=obj,
                timeout_seconds=30.0,
            )
            for r in rules:
                if r.confidence >= policy.mapping_auto_approve_min_confidence:
                    r.status = MappingStatus.AUTO_APPROVED
                    r.approved_by = "agent"
                else:
                    r.status = MappingStatus.PROPOSED
                    low_conf.append(r)
            all_rules.extend(rules)
            if isinstance(llm_meta, dict):
                llm_calls += 1
                provider_used = str(llm_meta.get("provider_used") or "").strip()
                model_used = str(llm_meta.get("model_used") or "").strip()
                if provider_used:
                    llm_providers_used.add(provider_used)
                if model_used:
                    llm_models_used.add(model_used)
                llm_fallback_used = llm_fallback_used or bool(llm_meta.get("fallback_used"))
                if llm_meta.get("primary_error"):
                    llm_primary_errors.append(str(llm_meta.get("primary_error"))[:240])

        self.repo.save_mapping_rules(all_rules)
        run.stats["mapping_rules_proposed"] = len(all_rules)
        run.stats["mapping_rules_blocked"] = len(low_conf)
        run.stats["mapping_llm_provider_used"] = ",".join(sorted(llm_providers_used)) if llm_providers_used else "none"
        run.stats["mapping_llm_model_used"] = ",".join(sorted(llm_models_used)) if llm_models_used else "none"
        run.stats["mapping_llm_fallback_used"] = bool(llm_fallback_used)
        run.stats["mapping_llm_calls"] = llm_calls
        # Keep generic keys populated so trace header remains informative before profile stage.
        run.stats["llm_provider_used"] = run.stats.get("llm_provider_used") or run.stats["mapping_llm_provider_used"]
        run.stats["llm_model_used"] = run.stats.get("llm_model_used") or run.stats["mapping_llm_model_used"]
        run.stats["llm_fallback_used"] = bool(run.stats.get("llm_fallback_used")) or bool(llm_fallback_used)
        run.stats["llm_calls"] = int(run.stats.get("llm_calls") or 0) + llm_calls
        if llm_primary_errors:
            run.stats["mapping_llm_primary_error"] = llm_primary_errors[0]
            run.stats["llm_primary_error"] = run.stats.get("llm_primary_error") or llm_primary_errors[0]
        run.logs.append(f"Mappings proposed: total={len(all_rules)} low_confidence={len(low_conf)}")
        run.logs.append(
            f"Mapping LLM usage: provider={run.stats['mapping_llm_provider_used']} model={run.stats['mapping_llm_model_used']} "
            f"calls={run.stats['mapping_llm_calls']} fallback={run.stats['mapping_llm_fallback_used']}"
        )

        if low_conf:
            if req.approval_id:
                approval = self.repo.get_approval(req.approval_id)
                if (
                    approval
                    and approval.get("status") == ApprovalStatus.APPROVED.value
                    and approval.get("tenant_id") == req.tenant_id
                    and approval.get("domain_id") == req.domain_id
                    and approval.get("data_product_id") == req.data_product_id
                    and approval.get("source_id") == req.source_id
                ):
                    run.logs.append(f"Mapping approval granted: {req.approval_id}")
                    self._set_progress(run, 78)
                    self._record_stage_timing(run, "propose_mappings", t0)
                    return {**state, "run": run, "approval_required": False}
            approval_id = str(uuid4())[:12]
            self.repo.create_approval(
                ApprovalRequest(
                    approval_id=approval_id,
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    source_id=req.source_id,
                    run_id=run.run_id,
                    reason="mapping_conflict",
                    details={
                        "count": len(low_conf),
                        "threshold": policy.mapping_auto_approve_min_confidence,
                        "items": [
                            {
                                "mapping_id": x.mapping_id,
                                "dataset": x.source_dataset,
                                "source_column": x.source_column,
                                "target_column": x.target_column,
                                "confidence": x.confidence,
                            }
                            for x in low_conf[:25]
                        ],
                    },
                    status=ApprovalStatus.PENDING,
                )
            )
            run.status = RunStatus.APPROVAL_REQUIRED
            run.stats["approval_id"] = approval_id
            run.logs.append(f"Approval required: mapping_conflict; approval_id={approval_id}")
            self._record_stage_timing(run, "propose_mappings", t0)
            return {**state, "run": run, "approval_required": True, "approval_reason": "mapping_conflict", "approval_id": approval_id}

        self._set_progress(run, 78, "Mapping gate passed")
        self._record_stage_timing(run, "propose_mappings", t0)
        return {**state, "run": run, "approval_required": False}

    def _route_after_mappings(self, state: AgentState) -> str:
        return "approval" if state.get("approval_required") else "next"

    def _quality_gate(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]
        policy = req.policy if isinstance(req.policy, IngestPolicy) else IngestPolicy(**dict(req.policy or {}))
        if not policy.quality_gate_enabled:
            run.logs.append("Quality gate skipped (disabled)")
            run.stats["quality_checks_total"] = 0
            run.stats["quality_checks_failed"] = 0
            self._record_stage_timing(run, "quality_gate", t0)
            return {**state, "run": run, "quality_results": []}

        checks_total = 0
        checks_failed = 0
        blocked_items = []
        all_results = []
        block_levels = {str(x).lower() for x in policy.quality_block_on}
        checked_datasets: list[str] = []

        for obj in state.get("extracted", []):
            if obj.get("kind") in {"video", "audio", "voice", "image", "document"}:
                continue
            dataset_name = self._dataset_name(source["name"], obj["name"])
            checked_datasets.append(dataset_name)
            results = self.quality.run_checks(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                run_id=run.run_id,
                dataset_name=dataset_name,
                checks=["not_null", "unique", "regex_match", "value_in_set", "identity_consistency"],
            )
            self.repo.save_quality_results(results)
            all_results.extend([r.model_dump(mode="json") for r in results])
            checks_total += len(results)
            failed = [r for r in results if not r.passed]
            checks_failed += len(failed)
            for r in failed:
                if r.severity.value.lower() in block_levels:
                    blocked_items.append(
                        {
                            "dataset": dataset_name,
                            "check": r.check_name,
                            "severity": r.severity.value,
                            "details": r.details,
                        }
                    )

        cross_results = self.quality.run_cross_dataset_identity_checks(
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            run_id=run.run_id,
            dataset_names=checked_datasets,
        )
        if cross_results:
            self.repo.save_quality_results(cross_results)
            all_results.extend([r.model_dump(mode="json") for r in cross_results])
            checks_total += len(cross_results)
            cross_failed = [r for r in cross_results if not r.passed]
            checks_failed += len(cross_failed)
            for r in cross_failed:
                if r.severity.value.lower() in block_levels:
                    blocked_items.append(
                        {
                            "dataset": r.dataset_name,
                            "check": r.check_name,
                            "severity": r.severity.value,
                            "details": r.details,
                        }
                    )

        run.stats["quality_checks_total"] = checks_total
        run.stats["quality_checks_failed"] = checks_failed
        run.stats["quality_gate_blocked"] = bool(blocked_items)
        run.logs.append(f"Quality gate results: total={checks_total} failed={checks_failed} blocked={len(blocked_items)}")
        if blocked_items:
            if req.approval_id:
                approval = self.repo.get_approval(req.approval_id)
                if (
                    approval
                    and approval.get("status") == ApprovalStatus.APPROVED.value
                    and approval.get("tenant_id") == req.tenant_id
                    and approval.get("domain_id") == req.domain_id
                    and approval.get("data_product_id") == req.data_product_id
                    and approval.get("source_id") == req.source_id
                ):
                    run.logs.append(f"Quality override approved: {req.approval_id}")
                    self._set_progress(run, 84)
                    self._record_stage_timing(run, "quality_gate", t0)
                    return {**state, "run": run, "approval_required": False, "quality_results": all_results}
            approval_id = str(uuid4())[:12]
            self.repo.create_approval(
                ApprovalRequest(
                    approval_id=approval_id,
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    source_id=req.source_id,
                    run_id=run.run_id,
                    reason="quality_override",
                    details={"blocked_items": blocked_items[:50], "block_on": sorted(block_levels)},
                    status=ApprovalStatus.PENDING,
                )
            )
            run.status = RunStatus.APPROVAL_REQUIRED
            run.stats["approval_id"] = approval_id
            run.logs.append(f"Approval required: quality_override; approval_id={approval_id}")
            self._record_stage_timing(run, "quality_gate", t0)
            return {**state, "run": run, "approval_required": True, "approval_reason": "quality_override", "approval_id": approval_id, "quality_results": all_results}

        self._set_progress(run, 84, "Quality gate passed")
        self._record_stage_timing(run, "quality_gate", t0)
        return {**state, "run": run, "approval_required": False, "quality_results": all_results}

    def _route_after_quality(self, state: AgentState) -> str:
        return "approval" if state.get("approval_required") else "next"

    def _contract_gate(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]
        policy = req.policy if isinstance(req.policy, IngestPolicy) else IngestPolicy(**dict(req.policy or {}))
        if not policy.contract_enforcement_enabled:
            run.logs.append("Contract gate skipped (disabled)")
            run.stats["contract_violations"] = 0
            self._record_stage_timing(run, "contract_gate", t0)
            return {**state, "run": run, "contract_violations": []}

        violations = []
        now = datetime.utcnow()
        for obj in state.get("extracted", []):
            if obj.get("kind") in {"video", "audio", "voice", "image", "document"}:
                continue
            dataset_name = self._dataset_name(source["name"], obj["name"])
            contract = self.repo.get_dataset_contract(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                dataset_name=dataset_name,
            )
            if not contract or not bool(contract.get("active", True)):
                continue

            schema = obj.get("schema", {}) if isinstance(obj.get("schema", {}), dict) else {}
            required = contract.get("required_columns") or []
            missing = [c for c in required if c not in schema]
            if missing:
                violations.append(f"{dataset_name}:missing_required_columns={missing}")

            schema_contract = contract.get("schema_contract") or {}
            if isinstance(schema_contract, dict) and schema_contract:
                mismatched = [k for k, v in schema_contract.items() if k in schema and str(schema.get(k)) != str(v)]
                if mismatched:
                    violations.append(f"{dataset_name}:schema_mismatch={mismatched}")

            sla = contract.get("freshness_sla_minutes")
            if sla is not None:
                scoped_dir = (
                    Path(self.settings.lakehouse_root).expanduser().resolve()
                    / req.tenant_id
                    / req.domain_id
                    / req.data_product_id
                    / "bronze"
                    / dataset_name
                )
                legacy_dir = Path(self.settings.lakehouse_root).expanduser().resolve() / req.tenant_id / "bronze" / dataset_name
                ds_dir = scoped_dir if scoped_dir.exists() or not legacy_dir.exists() else legacy_dir
                if ds_dir.exists():
                    files = sorted(ds_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
                    if files:
                        age_minutes = (now.timestamp() - files[0].stat().st_mtime) / 60.0
                        if age_minutes > float(sla):
                            violations.append(f"{dataset_name}:freshness_sla_breach age_min={round(age_minutes,1)} sla_min={sla}")

        run.stats["contract_violations"] = len(violations)
        run.logs.append(f"Contract gate checked: violations={len(violations)}")
        if violations:
            if req.approval_id:
                approval = self.repo.get_approval(req.approval_id)
                if (
                    approval
                    and approval.get("status") == ApprovalStatus.APPROVED.value
                    and approval.get("tenant_id") == req.tenant_id
                    and approval.get("domain_id") == req.domain_id
                    and approval.get("data_product_id") == req.data_product_id
                    and approval.get("source_id") == req.source_id
                ):
                    run.logs.append(f"Contract override approved: {req.approval_id}")
                    self._set_progress(run, 90)
                    self._record_stage_timing(run, "contract_gate", t0)
                    return {**state, "run": run, "approval_required": False, "contract_violations": violations}
            approval_id = str(uuid4())[:12]
            self.repo.create_approval(
                ApprovalRequest(
                    approval_id=approval_id,
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    source_id=req.source_id,
                    run_id=run.run_id,
                    reason="contract_violation_override",
                    details={"violations": violations[:100]},
                    status=ApprovalStatus.PENDING,
                )
            )
            run.status = RunStatus.APPROVAL_REQUIRED
            run.stats["approval_id"] = approval_id
            run.logs.append(f"Approval required: contract_violation_override; approval_id={approval_id}")
            self._record_stage_timing(run, "contract_gate", t0)
            return {**state, "run": run, "approval_required": True, "approval_reason": "contract_violation_override", "approval_id": approval_id, "contract_violations": violations}

        self._set_progress(run, 90, "Contract gate passed")
        self._record_stage_timing(run, "contract_gate", t0)
        return {**state, "run": run, "approval_required": False, "contract_violations": []}

    def _route_after_contract(self, state: AgentState) -> str:
        return "approval" if state.get("approval_required") else "next"

    def _profile(self, state: AgentState) -> AgentState:
        t0 = perf_counter()
        run = state["run"]
        req = state["request"]
        source = state["source"]

        policy = req.policy if isinstance(req.policy, IngestPolicy) else IngestPolicy(**dict(req.policy or {}))
        if not policy.profile_enabled:
            run.logs.append("Profiling skipped (bronze-only mode)")
            run.stats["glossary_entries"] = 0
            self._set_progress(run, 95)
            self._record_stage_timing(run, "profile", t0)
            return {**state, "run": run}

        objects = state.get("extracted", [])
        total = max(1, len(objects))
        max_workers = max(1, min(3, len(objects)))
        glossary_total = 0
        completed = 0
        profile_timeout = 45.0
        llm_providers_used: set[str] = set()
        llm_models_used: set[str] = set()
        llm_fallback_used = False
        llm_calls = 0
        llm_primary_errors: list[str] = []

        for obj in objects:
            dataset_name = self._dataset_name(source["name"], obj["name"])
            run.logs.append(f"Queue profiling: {dataset_name}")
        self.repo.save_run(run)

        def _process_obj(obj: dict[str, Any]) -> dict[str, Any]:
            dataset_name = self._dataset_name(source["name"], obj["name"])
            schema = obj.get("schema", {})
            fp = schema_fingerprint(schema)
            cached = self.repo.get_latest_metadata_profile(
                tenant_id=req.tenant_id,
                domain_id=req.domain_id,
                data_product_id=req.data_product_id,
                dataset_name=dataset_name,
            )
            cache_hit = False
            llm_meta: dict[str, Any] = {}

            if cached and policy.profile_use_cache:
                cached_fp = extract_schema_fingerprint(cached.get("tags") if isinstance(cached.get("tags"), list) else [])
                if cached_fp and cached_fp == fp:
                    cache_hit = True
                    profile = self.reasoner.profile_from_cached(
                        req.tenant_id,
                        run.run_id,
                        dataset_name,
                        obj,
                        cached,
                        domain_id=req.domain_id,
                        data_product_id=req.data_product_id,
                    )
                    cached_entries_raw = self.repo.get_glossary_entries_for_run(
                        tenant_id=req.tenant_id,
                        domain_id=req.domain_id,
                        data_product_id=req.data_product_id,
                        run_id=str(cached.get("run_id")),
                        dataset_name=dataset_name,
                    )
                    from app.models.domain import GlossaryEntry  # local import to avoid cycle in type checker

                    entries = [
                        GlossaryEntry(
                            tenant_id=req.tenant_id,
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                            run_id=run.run_id,
                            dataset_name=dataset_name,
                            term=str(item.get("term", "")),
                            definition=str(item.get("definition", "")),
                            column_name=item.get("column_name"),
                        )
                        for item in cached_entries_raw
                        if item.get("term")
                    ]
                    if not entries:
                        entries = self.reasoner.build_glossary(
                            req.tenant_id,
                            run.run_id,
                            dataset_name,
                            obj,
                            domain_id=req.domain_id,
                            data_product_id=req.data_product_id,
                        )
                else:
                    profile, entries, llm_meta = self.reasoner.infer_profile_and_glossary(
                        tenant_id=req.tenant_id,
                        domain_id=req.domain_id,
                        data_product_id=req.data_product_id,
                        run_id=run.run_id,
                        dataset_name=dataset_name,
                        sample=obj,
                        user_prompt=req.user_prompt,
                        timeout_seconds=profile_timeout,
                    )
            else:
                profile, entries, llm_meta = self.reasoner.infer_profile_and_glossary(
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    run_id=run.run_id,
                    dataset_name=dataset_name,
                    sample=obj,
                    user_prompt=req.user_prompt,
                    timeout_seconds=profile_timeout,
                )

            self.repo.save_metadata_profile(profile)
            self.repo.save_glossary_entries(entries)
            if schema:
                self.repo.upsert_dataset_schema(
                    tenant_id=req.tenant_id,
                    domain_id=req.domain_id,
                    data_product_id=req.data_product_id,
                    dataset_name=dataset_name,
                    schema_json=schema,
                )
            return {
                "dataset_name": dataset_name,
                "glossary_count": len(entries),
                "cache_hit": cache_hit,
                "llm_meta": llm_meta,
            }

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_process_obj, obj) for obj in objects]
            for future in as_completed(futures):
                completed += 1
                try:
                    result = future.result()
                    glossary_total += int(result.get("glossary_count", 0))
                    llm_meta = result.get("llm_meta") if isinstance(result, dict) else {}
                    if isinstance(llm_meta, dict) and llm_meta:
                        llm_calls += 1
                        provider_used = str(llm_meta.get("provider_used") or "").strip()
                        model_used = str(llm_meta.get("model_used") or "").strip()
                        if provider_used:
                            llm_providers_used.add(provider_used)
                        if model_used:
                            llm_models_used.add(model_used)
                        llm_fallback_used = llm_fallback_used or bool(llm_meta.get("fallback_used"))
                        primary_error = str(llm_meta.get("primary_error") or "").strip()
                        if primary_error:
                            llm_primary_errors.append(primary_error[:240])
                    if result.get("cache_hit"):
                        run.logs.append(f"Profiled dataset (cache): {result['dataset_name']}; glossary={result['glossary_count']}")
                    else:
                        run.logs.append(f"Profiled dataset: {result['dataset_name']}; glossary={result['glossary_count']}")
                except Exception as e:
                    run.logs.append(f"Profile failed for one dataset: {e}")
                self.repo.save_run(run)
                self._set_progress(run, 70 + int((completed / total) * 25))

        run.logs.append(f"Metadata+glossary completed. glossary_entries={glossary_total}")
        if not policy.profile_use_cache:
            run.logs.append("Profile cache disabled: forced fresh LLM profiling")
        run.stats["glossary_entries"] = glossary_total
        run.stats["llm_provider_used"] = ",".join(sorted(llm_providers_used)) if llm_providers_used else "none"
        run.stats["llm_model_used"] = ",".join(sorted(llm_models_used)) if llm_models_used else "none"
        run.stats["llm_fallback_used"] = bool(llm_fallback_used)
        run.stats["llm_calls"] = llm_calls
        if llm_primary_errors:
            run.stats["llm_primary_error"] = llm_primary_errors[0]
            run.logs.append(f"LLM primary error: {llm_primary_errors[0]}")
        self._set_progress(run, 95)
        self._record_stage_timing(run, "profile", t0)
        return {**state, "run": run}

    def _finalize(self, state: AgentState) -> AgentState:
        run = state["run"]
        if state.get("error"):
            run.status = RunStatus.FAILED
            run.error = state["error"]
        elif run.status == RunStatus.APPROVAL_REQUIRED:
            pass
        else:
            run.status = RunStatus.COMPLETED
        run.ended_at = datetime.utcnow()
        run.stats["progress_pct"] = 100 if run.status == RunStatus.COMPLETED else run.stats.get("progress_pct", 95)
        self.repo.save_run(run)
        return {**state, "run": run}


def create_ingest_agent() -> IngestAgent:
    return IngestAgent()
