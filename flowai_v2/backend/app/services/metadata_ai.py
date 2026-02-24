from __future__ import annotations

import json
from hashlib import sha256
from typing import Any
from uuid import uuid4

from app.models.domain import AssetClass, GlossaryEntry, MappingStatus, MetadataProfile, SemanticMappingRule
from app.services.llm import get_llm_service


class MetadataReasoner:
    def __init__(self):
        self.llm = get_llm_service()

    def classify_asset(self, sample: dict[str, Any]) -> AssetClass:
        kind = sample.get("kind", "structured")
        if kind in {"video", "audio", "voice", "image"}:
            return AssetClass.MEDIA
        if kind in {"json", "event"}:
            return AssetClass.SEMI_STRUCTURED
        if kind in {"text", "document"}:
            return AssetClass.UNSTRUCTURED
        return AssetClass.STRUCTURED

    def infer_profile(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        user_prompt: str | None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> MetadataProfile:
        system_prompt = (
            "You are a data ingestion analyst. Return JSON with keys: summary,tags,inferred_keys,inferred_timestamps,pii_flags."
        )
        user_text = (
            f"dataset={dataset_name}\\nuser_prompt={user_prompt or ''}\\n"
            f"sample_schema={sample.get('schema', {})}\\n"
            f"sample_preview={sample.get('preview', [])[:5]}"
        )
        reasoning = self.llm.complete_json(system_prompt, user_text, tenant_id=tenant_id, agent_name="ingest")
        schema_fp = schema_fingerprint(sample.get("schema", {}))
        return MetadataProfile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name=dataset_name,
            asset_class=self.classify_asset(sample),
            detected_schema=sample.get("schema", {}),
            inferred_keys=_as_str_list(reasoning.get("inferred_keys", [])) if isinstance(reasoning, dict) else [],
            inferred_timestamps=_as_str_list(reasoning.get("inferred_timestamps", [])) if isinstance(reasoning, dict) else [],
            pii_flags=_as_str_list(reasoning.get("pii_flags", [])) if isinstance(reasoning, dict) else [],
            tags=_with_schema_fingerprint(_as_str_list(reasoning.get("tags", [])) if isinstance(reasoning, dict) else [], schema_fp),
            summary=(reasoning.get("summary") if isinstance(reasoning, dict) else None),
        )

    def build_glossary(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> list[GlossaryEntry]:
        columns = list(sample.get("schema", {}).keys())
        if not columns:
            return []
        system_prompt = "Return JSON with 'entries': list of {term,definition,column_name}."
        user_prompt = f"Create a business glossary for dataset={dataset_name} columns={columns}"
        output = self.llm.complete_json(system_prompt, user_prompt, tenant_id=tenant_id, agent_name="ingest")
        entries_data = output.get("entries", []) if isinstance(output, dict) else []
        entries: list[GlossaryEntry] = []
        for item in entries_data[:50]:
            term = str(item.get("term", item.get("column_name", ""))).strip()
            if not term:
                continue
            entries.append(
                GlossaryEntry(
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    term=term,
                    definition=str(item.get("definition", "")),
                    column_name=item.get("column_name"),
                )
            )
        return entries

    def infer_profile_and_glossary(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        user_prompt: str | None,
        timeout_seconds: float | None = None,
    ) -> tuple[MetadataProfile, list[GlossaryEntry], dict[str, Any]]:
        columns = list(sample.get("schema", {}).keys())
        schema_fp = schema_fingerprint(sample.get("schema", {}))
        system_prompt = (
            "You are a data ingestion analyst. Return strict JSON with keys: "
            "summary,tags,inferred_keys,inferred_timestamps,pii_flags,entries. "
            "entries must be a list of {term,definition,column_name}."
        )
        user_text = (
            f"dataset={dataset_name}\n"
            f"user_prompt={user_prompt or ''}\n"
            f"columns={columns}\n"
            f"sample_schema={sample.get('schema', {})}\n"
            f"sample_preview={sample.get('preview', [])[:5]}"
        )
        reasoning = self.llm.complete_json(
            system_prompt,
            user_text,
            timeout_seconds=timeout_seconds,
            tenant_id=tenant_id,
            agent_name="ingest",
        )
        reasoning, llm_meta = _extract_llm_meta(reasoning)
        if not isinstance(reasoning, dict) or reasoning.get("error"):
            retry_prompt = (
                f"Retry with concise output.\n"
                f"dataset={dataset_name}\n"
                f"columns={columns}\n"
                f"sample_schema={sample.get('schema', {})}"
            )
            reasoning = self.llm.complete_json(
                system_prompt,
                retry_prompt,
                timeout_seconds=max(10.0, (timeout_seconds or 30.0) * 0.5),
                tenant_id=tenant_id,
                agent_name="ingest",
            )
            reasoning, llm_meta = _extract_llm_meta(reasoning)

        if not isinstance(reasoning, dict) or reasoning.get("error"):
            profile = self._fallback_profile(
                tenant_id, run_id, dataset_name, sample, schema_fp, user_prompt, domain_id=domain_id, data_product_id=data_product_id
            )
            entries = self._fallback_glossary(
                tenant_id, run_id, dataset_name, columns, domain_id=domain_id, data_product_id=data_product_id
            )
            return profile, entries, llm_meta

        profile = MetadataProfile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name=dataset_name,
            asset_class=self.classify_asset(sample),
            detected_schema=sample.get("schema", {}),
            inferred_keys=_as_str_list(reasoning.get("inferred_keys", [])),
            inferred_timestamps=_as_str_list(reasoning.get("inferred_timestamps", [])),
            pii_flags=_as_str_list(reasoning.get("pii_flags", [])),
            tags=_with_schema_fingerprint(_as_str_list(reasoning.get("tags", [])), schema_fp),
            summary=(reasoning.get("summary") if reasoning.get("summary") is not None else "LLM metadata profile"),
        )
        entries_data = reasoning.get("entries", []) if isinstance(reasoning.get("entries", []), list) else []
        entries = _entries_from_raw(tenant_id, run_id, dataset_name, entries_data, domain_id=domain_id, data_product_id=data_product_id)
        if not entries:
            entries = self._fallback_glossary(
                tenant_id, run_id, dataset_name, columns, domain_id=domain_id, data_product_id=data_product_id
            )
        return profile, entries, llm_meta

    def infer_semantic_mappings(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        timeout_seconds: float | None = None,
    ) -> tuple[list[SemanticMappingRule], dict[str, Any]]:
        columns = list((sample.get("schema") or {}).keys())
        if not columns:
            return [], {}

        system_prompt = (
            "You are a data mapping analyst. Return strict JSON with key 'mappings' as list of "
            "{source_column,target_entity,target_column,transform_expr,confidence,reason}. "
            "confidence must be between 0 and 1."
        )
        user_prompt = (
            f"dataset={dataset_name}\n"
            f"columns={columns}\n"
            "target entities include: patient, encounter, provider, organization, claim, transaction\n"
            "Prefer conservative confidence when unsure."
        )
        reasoning = self.llm.complete_json(
            system_prompt,
            user_prompt,
            timeout_seconds=timeout_seconds,
            tenant_id=tenant_id,
            agent_name="ingest",
        )
        reasoning, llm_meta = _extract_llm_meta(reasoning)
        if not isinstance(reasoning, dict):
            return [], llm_meta

        raw = reasoning.get("mappings")
        if not isinstance(raw, list):
            return [], llm_meta

        out: list[SemanticMappingRule] = []
        for item in raw[:100]:
            if not isinstance(item, dict):
                continue
            source_column = str(item.get("source_column") or "").strip()
            target_entity = str(item.get("target_entity") or "").strip()
            target_column = str(item.get("target_column") or "").strip()
            if not source_column or not target_entity or not target_column:
                continue
            conf_raw = item.get("confidence", 0.0)
            try:
                conf = max(0.0, min(1.0, float(conf_raw)))
            except Exception:
                conf = 0.0
            out.append(
                SemanticMappingRule(
                    mapping_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    source_dataset=dataset_name,
                    source_column=source_column,
                    target_entity=target_entity,
                    target_column=target_column,
                    transform_expr=(str(item.get("transform_expr")) if item.get("transform_expr") is not None else None),
                    confidence=conf,
                    status=MappingStatus.PROPOSED,
                    reason=(str(item.get("reason")) if item.get("reason") is not None else None),
                    run_id=run_id,
                )
            )
        return out, llm_meta

    def profile_from_cached(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        cached: dict[str, Any],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> MetadataProfile:
        schema_fp = schema_fingerprint(sample.get("schema", {}))
        return MetadataProfile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name=dataset_name,
            asset_class=self.classify_asset(sample),
            detected_schema=sample.get("schema", {}),
            inferred_keys=_as_str_list(cached.get("inferred_keys", [])),
            inferred_timestamps=_as_str_list(cached.get("inferred_timestamps", [])),
            pii_flags=_as_str_list(cached.get("pii_flags", [])),
            tags=_with_schema_fingerprint(_as_str_list(cached.get("tags", [])), schema_fp),
            summary=cached.get("summary"),
        )

    def _fallback_profile(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        sample: dict[str, Any],
        schema_fp: str,
        user_prompt: str | None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> MetadataProfile:
        return MetadataProfile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name=dataset_name,
            asset_class=self.classify_asset(sample),
            detected_schema=sample.get("schema", {}),
            inferred_keys=[],
            inferred_timestamps=[],
            pii_flags=[],
            tags=["fallback_metadata", f"user_prompt:{'yes' if bool(user_prompt) else 'no'}", f"schema_fp:{schema_fp}"],
            summary="Fallback metadata profile generated after LLM timeout/error",
        )

    def _fallback_glossary(
        self,
        tenant_id: str,
        run_id: str,
        dataset_name: str,
        columns: list[str],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> list[GlossaryEntry]:
        return [
            GlossaryEntry(
                tenant_id=tenant_id,
                domain_id=domain_id,
                data_product_id=data_product_id,
                run_id=run_id,
                dataset_name=dataset_name,
                term=str(col),
                definition=f"Field '{col}' from source schema",
                column_name=str(col),
            )
            for col in columns[:50]
        ]


def get_metadata_reasoner() -> MetadataReasoner:
    return MetadataReasoner()


def _as_str_list(value: Any) -> list[str]:
    """Normalize loose LLM outputs into list[str] for stable model validation."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list):
        return [str(value)]

    out: list[str] = []
    for item in value:
        if isinstance(item, str):
            out.append(item)
            continue
        if isinstance(item, dict):
            # Common PII format: {"field": "...", "is_pii": true/false}
            field = item.get("field")
            is_pii = item.get("is_pii")
            if field is not None and is_pii is not None:
                out.append(f"{field}:{'pii' if bool(is_pii) else 'not_pii'}")
            elif field is not None:
                out.append(str(field))
            elif "name" in item:
                out.append(str(item.get("name")))
            else:
                out.append(json.dumps(item, default=str))
            continue
        out.append(str(item))
    return out


def schema_fingerprint(schema: dict[str, Any]) -> str:
    encoded = json.dumps(schema or {}, sort_keys=True, default=str)
    return sha256(encoded.encode("utf-8")).hexdigest()[:16]


def extract_schema_fingerprint(tags: list[str] | None) -> str | None:
    for tag in tags or []:
        if isinstance(tag, str) and tag.startswith("schema_fp:"):
            return tag.split("schema_fp:", 1)[1].strip() or None
    return None


def _with_schema_fingerprint(tags: list[str], schema_fp: str) -> list[str]:
    base = [t for t in tags if not (isinstance(t, str) and t.startswith("schema_fp:"))]
    base.append(f"schema_fp:{schema_fp}")
    return base


def _entries_from_raw(
    tenant_id: str,
    run_id: str,
    dataset_name: str,
    entries_data: list[Any],
    domain_id: str = "default",
    data_product_id: str = "default",
) -> list[GlossaryEntry]:
    entries: list[GlossaryEntry] = []
    for item in entries_data[:50]:
        if not isinstance(item, dict):
            continue
        term = str(item.get("term", item.get("column_name", ""))).strip()
        if not term:
            continue
            entries.append(
                GlossaryEntry(
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                dataset_name=dataset_name,
                term=term,
                definition=str(item.get("definition", f"Field '{term}' from source schema")),
                column_name=item.get("column_name"),
            )
        )
    return entries


def _extract_llm_meta(reasoning: Any) -> tuple[Any, dict[str, Any]]:
    if not isinstance(reasoning, dict):
        return reasoning, {}
    meta = dict(reasoning.get("_llm_meta") or {})
    if "_llm_meta" in reasoning:
        cleaned = dict(reasoning)
        cleaned.pop("_llm_meta", None)
        return cleaned, meta
    return reasoning, meta
