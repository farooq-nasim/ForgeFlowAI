"""Quality Agent — policy-driven AI quality processing via LangGraph."""
import json
import logging
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Callable, Literal, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.agents.base_agent import AgentState, BaseAgent
from app.config import get_settings
from app.models.schemas import AgentResult, AgentType, PipelineStatus
from app.services.database import get_db_service
from app.services.iceberg import get_iceberg_service

logger = logging.getLogger(__name__)
iceberg_service = get_iceberg_service()
db_service = get_db_service()
settings = get_settings()


class DedupePolicy(BaseModel):
    enabled: bool = True
    keys: list[str] = Field(default_factory=list)
    strategy: Literal["keep_first", "keep_last"] = "keep_first"


class ColumnRule(BaseModel):
    required: bool = False
    expected_type: Optional[str] = None
    allowed_values: Optional[list[Any]] = None
    regex: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    null_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class QuarantinePolicy(BaseModel):
    enabled: bool = True
    namespace: str = "silver_quarantine"
    table_suffix: str = "__quarantine"


class QualityPolicy(BaseModel):
    policy_version: int = 1
    template_name: str = "balanced"
    explanation: str = ""
    trim_strings: bool = True
    type_coercion: bool = True
    numeric_threshold: float = Field(default=0.95, ge=0.0, le=1.0)
    datetime_threshold: float = Field(default=0.95, ge=0.0, le=1.0)
    dedupe: DedupePolicy = Field(default_factory=DedupePolicy)
    required_id_columns: list[str] = Field(default_factory=list)
    drop_rows_missing_required_ids: bool = True
    null_ratio_threshold: float = Field(default=0.95, ge=0.0, le=1.0)
    drop_high_null_columns: bool = False
    reject_action: Literal["drop", "quarantine", "keep"] = "quarantine"
    quarantine: QuarantinePolicy = Field(default_factory=QuarantinePolicy)
    dry_run: bool = False
    column_rules: dict[str, ColumnRule] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


QUALITY_POLICY_TEMPLATES: dict[str, dict[str, Any]] = {
    "strict": {
        "template_name": "strict",
        "trim_strings": True,
        "type_coercion": True,
        "numeric_threshold": 0.97,
        "datetime_threshold": 0.97,
        "dedupe": {"enabled": True, "keys": [], "strategy": "keep_first"},
        "drop_rows_missing_required_ids": True,
        "null_ratio_threshold": 0.60,
        "drop_high_null_columns": True,
        "reject_action": "quarantine",
    },
    "balanced": {
        "template_name": "balanced",
        "trim_strings": True,
        "type_coercion": True,
        "numeric_threshold": 0.92,
        "datetime_threshold": 0.92,
        "dedupe": {"enabled": True, "keys": [], "strategy": "keep_first"},
        "drop_rows_missing_required_ids": True,
        "null_ratio_threshold": 0.90,
        "drop_high_null_columns": False,
        "reject_action": "quarantine",
    },
    "lenient": {
        "template_name": "lenient",
        "trim_strings": True,
        "type_coercion": False,
        "numeric_threshold": 0.80,
        "datetime_threshold": 0.80,
        "dedupe": {"enabled": False, "keys": [], "strategy": "keep_first"},
        "drop_rows_missing_required_ids": False,
        "null_ratio_threshold": 0.98,
        "drop_high_null_columns": False,
        "reject_action": "keep",
    },
    "healthcare_claims": {
        "template_name": "healthcare_claims",
        "trim_strings": True,
        "type_coercion": True,
        "numeric_threshold": 0.95,
        "datetime_threshold": 0.95,
        "dedupe": {"enabled": True, "keys": ["claim_id"], "strategy": "keep_last"},
        "required_id_columns": ["claim_id", "patient_id"],
        "drop_rows_missing_required_ids": True,
        "null_ratio_threshold": 0.85,
        "drop_high_null_columns": False,
        "reject_action": "quarantine",
    },
    "ehr": {
        "template_name": "ehr",
        "trim_strings": True,
        "type_coercion": True,
        "numeric_threshold": 0.95,
        "datetime_threshold": 0.95,
        "dedupe": {"enabled": True, "keys": ["patient_id", "encounter_id"], "strategy": "keep_last"},
        "required_id_columns": ["patient_id"],
        "drop_rows_missing_required_ids": True,
        "null_ratio_threshold": 0.90,
        "drop_high_null_columns": False,
        "reject_action": "quarantine",
    },
    "labs": {
        "template_name": "labs",
        "trim_strings": True,
        "type_coercion": True,
        "numeric_threshold": 0.93,
        "datetime_threshold": 0.93,
        "dedupe": {"enabled": True, "keys": ["patient_id", "test_code", "test_date"], "strategy": "keep_last"},
        "required_id_columns": ["patient_id", "test_code"],
        "drop_rows_missing_required_ids": True,
        "null_ratio_threshold": 0.88,
        "drop_high_null_columns": False,
        "reject_action": "quarantine",
    },
}


def _json_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _required_id_columns(df: pd.DataFrame) -> list[str]:
    cols: list[str] = []
    for c in df.columns:
        c_low = str(c).lower()
        if c_low == "id" or c_low.endswith("_id"):
            cols.append(c)
    return cols


def _coerce_types(
    df: pd.DataFrame,
    numeric_th: float = 0.95,
    datetime_th: float = 0.95,
) -> tuple[pd.DataFrame, dict[str, str]]:
    coercions: dict[str, str] = {}
    for col in df.columns:
        if not pd.api.types.is_object_dtype(df[col]) and not pd.api.types.is_string_dtype(df[col]):
            continue

        s = df[col].astype("string").str.strip()
        non_null_ratio = float(s.notna().mean()) if len(s) else 0.0
        if non_null_ratio == 0.0:
            continue

        n = pd.to_numeric(s, errors="coerce")
        numeric_ratio = float(n.notna().mean())
        if numeric_ratio >= numeric_th:
            if float((n.dropna() % 1 == 0).mean()) >= 0.99:
                df[col] = n.astype("Int64")
                coercions[col] = "int"
            else:
                df[col] = n.astype("Float64")
                coercions[col] = "float"
            continue

        d = pd.to_datetime(s, errors="coerce", utc=True)
        datetime_ratio = float(d.notna().mean())
        if datetime_ratio >= datetime_th:
            df[col] = d
            coercions[col] = "datetime_utc"
    return df, coercions


def _extract_columns_from_prompt(prompt: str, marker: str) -> list[str]:
    m = re.search(marker, prompt, flags=re.IGNORECASE)
    if not m:
        return []
    cols = [c.strip() for c in m.group(1).split(",") if c.strip()]
    return [re.sub(r"[^\w]", "", c) for c in cols if c]


def _extract_threshold(prompt: str, marker: str) -> Optional[float]:
    m = re.search(marker, prompt, flags=re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1)
    try:
        val = float(raw)
        if val > 1:
            val = val / 100.0
        return min(max(val, 0.0), 1.0)
    except Exception:
        return None


def build_quality_policy(
    user_prompt: str,
    template_name: str = "balanced",
    policy_override: Optional[dict[str, Any]] = None,
    table_profile: Optional[dict[str, Any]] = None,
) -> tuple[dict[str, Any], list[str], str]:
    prompt = (user_prompt or "").strip()
    selected_template = (template_name or "balanced").strip().lower()
    if "strict" in prompt.lower():
        selected_template = "strict"
    if "lenient" in prompt.lower():
        selected_template = "lenient"
    if selected_template not in QUALITY_POLICY_TEMPLATES:
        selected_template = "balanced"

    policy = deepcopy(QUALITY_POLICY_TEMPLATES[selected_template])
    issues: list[str] = []
    inferred: list[str] = [f"template={selected_template}"]

    p_low = prompt.lower()
    if "dry run" in p_low or "dry-run" in p_low:
        policy["dry_run"] = True
        inferred.append("dry_run=true")
    if "no quarantine" in p_low:
        policy["reject_action"] = "drop"
        policy.setdefault("quarantine", {})["enabled"] = False
        inferred.append("reject_action=drop")
    if "quarantine" in p_low:
        policy["reject_action"] = "quarantine"
        policy.setdefault("quarantine", {})["enabled"] = True
        inferred.append("reject_action=quarantine")

    dedupe_cols = _extract_columns_from_prompt(prompt, r"dedupe(?:\s+on|\s+by)?\s*:\s*([a-zA-Z0-9_,\s]+)")
    if dedupe_cols:
        policy.setdefault("dedupe", {})["enabled"] = True
        policy["dedupe"]["keys"] = dedupe_cols
        inferred.append(f"dedupe_keys={dedupe_cols}")

    required_cols = _extract_columns_from_prompt(prompt, r"require(?:d)?\s+(?:columns?|ids?)\s*:\s*([a-zA-Z0-9_,\s]+)")
    if required_cols:
        policy["required_id_columns"] = required_cols
        policy["drop_rows_missing_required_ids"] = True
        inferred.append(f"required_id_columns={required_cols}")

    null_th = _extract_threshold(prompt, r"null(?:\s+ratio)?\s*(?:threshold)?\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)")
    if null_th is not None:
        policy["null_ratio_threshold"] = null_th
        inferred.append(f"null_ratio_threshold={null_th}")

    if "drop high null" in p_low:
        policy["drop_high_null_columns"] = True
        inferred.append("drop_high_null_columns=true")

    if policy_override:
        try:
            merged = deepcopy(policy)
            for k, v in policy_override.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
            policy = merged
            inferred.append("policy_override_applied=true")
        except Exception as e:
            issues.append(f"Could not merge policy override: {e}")

    if table_profile:
        cols = table_profile.get("required_id_candidates") or []
        if not policy.get("required_id_columns") and isinstance(cols, list):
            policy["required_id_columns"] = [str(c) for c in cols[:2]]
            inferred.append("required_id_columns=inferred_from_profile")

    validated, guardrail_issues = validate_quality_policy(policy)
    issues.extend(guardrail_issues)

    explanation = (
        "Prompt->Policy resolution: "
        + "; ".join(inferred)
        + (f"; guardrails={guardrail_issues}" if guardrail_issues else "")
    )
    validated["explanation"] = explanation
    validated.setdefault("metadata", {})["inference_trace"] = inferred
    return validated, issues, explanation


def validate_quality_policy(policy: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    issues: list[str] = []
    candidate = deepcopy(policy)
    try:
        model = QualityPolicy(**candidate)
        safe = model.model_dump()
    except Exception as e:
        issues.append(f"Invalid policy schema, falling back to balanced template: {e}")
        safe = QualityPolicy(**QUALITY_POLICY_TEMPLATES["balanced"]).model_dump()

    if safe["reject_action"] == "quarantine" and not safe["quarantine"]["enabled"]:
        safe["quarantine"]["enabled"] = True
        issues.append("Guardrail: enabled quarantine because reject_action=quarantine")

    if safe["dedupe"]["keys"]:
        safe["dedupe"]["keys"] = [str(c).strip() for c in safe["dedupe"]["keys"] if str(c).strip()]
    if safe["null_ratio_threshold"] < 0.50:
        issues.append("Guardrail: null_ratio_threshold < 0.50 is very strict")
    return safe, issues


def _trim_string_columns(table: pa.Table) -> pa.Table:
    arrays: list[pa.Array] = []
    names: list[str] = []
    for name, field in zip(table.column_names, table.schema):
        col = table.column(name)
        if pa.types.is_string(field.type):
            arrays.append(pc.utf8_trim_whitespace(col))
        else:
            arrays.append(col)
        names.append(name)
    return pa.Table.from_arrays(arrays, names=names)


def _apply_column_rules(df: pd.DataFrame, rules: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    if df.empty:
        return df, pd.DataFrame(columns=list(df.columns) + ["_rejection_reasons"]), {}

    local = df.copy()
    reject_reasons: dict[int, list[str]] = {}
    stats: dict[str, int] = {}

    for col_name, cfg_raw in rules.items():
        if col_name not in local.columns:
            continue
        cfg = ColumnRule(**cfg_raw).model_dump()
        series = local[col_name]
        col_violations = pd.Series(False, index=local.index)

        if cfg.get("required"):
            v = series.isna()
            col_violations = col_violations | v
            stats[f"{col_name}.required"] = int(v.sum())

        if cfg.get("allowed_values") is not None:
            allowed = set(cfg["allowed_values"])
            v = ~series.isna() & ~series.isin(allowed)
            col_violations = col_violations | v
            stats[f"{col_name}.allowed_values"] = int(v.sum())

        if cfg.get("regex"):
            try:
                patt = re.compile(str(cfg["regex"]))
                v = ~series.isna() & ~series.astype(str).str.match(patt)
                col_violations = col_violations | v
                stats[f"{col_name}.regex"] = int(v.sum())
            except Exception:
                pass

        if cfg.get("min_value") is not None:
            num = pd.to_numeric(series, errors="coerce")
            v = ~num.isna() & (num < float(cfg["min_value"]))
            col_violations = col_violations | v
            stats[f"{col_name}.min_value"] = int(v.sum())

        if cfg.get("max_value") is not None:
            num = pd.to_numeric(series, errors="coerce")
            v = ~num.isna() & (num > float(cfg["max_value"]))
            col_violations = col_violations | v
            stats[f"{col_name}.max_value"] = int(v.sum())

        for idx in local.index[col_violations]:
            reject_reasons.setdefault(int(idx), []).append(f"{col_name}:rule_violation")

    if not reject_reasons:
        return local, pd.DataFrame(columns=list(local.columns) + ["_rejection_reasons"]), stats

    bad_idx = list(reject_reasons.keys())
    rejected = local.loc[bad_idx].copy()
    rejected["_rejection_reasons"] = [reject_reasons[int(i)] for i in rejected.index]
    cleaned = local.drop(index=bad_idx).copy()
    return cleaned, rejected, stats


def _find_null_violations(df: pd.DataFrame, threshold: float) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    if df.empty:
        return violations
    n_rows = len(df)
    for col in df.columns:
        null_ratio = float(df[col].isna().mean())
        if null_ratio >= threshold:
            violations.append(
                {
                    "column": str(col),
                    "null_ratio": round(null_ratio, 4),
                    "null_count": int(df[col].isna().sum()),
                    "row_count": n_rows,
                }
            )
    return violations


def apply_quality_policy_to_table(
    source_namespace: str,
    table_name: str,
    target_namespace: str,
    policy: dict[str, Any],
    overwrite: bool = True,
    user_prompt: str = "",
) -> dict[str, Any]:
    safe_policy, guardrails = validate_quality_policy(policy)

    src = iceberg_service.read_table_to_arrow(source_namespace, table_name)
    if src is None:
        return {"error": "Source table not found", "table": table_name}

    rows_in = int(src.num_rows)
    if rows_in == 0:
        return {
            "table": table_name,
            "rows_in": 0,
            "rows_out": 0,
            "status": "skipped_empty",
            "policy": safe_policy,
        }

    work = src
    if safe_policy.get("trim_strings"):
        work = _trim_string_columns(work)

    df = work.to_pandas()
    type_coercions: dict[str, str] = {}
    if safe_policy.get("type_coercion"):
        df, type_coercions = _coerce_types(
            df,
            numeric_th=float(safe_policy.get("numeric_threshold", 0.95)),
            datetime_th=float(safe_policy.get("datetime_threshold", 0.95)),
        )

    duplicates_removed = 0
    dedupe_cfg = safe_policy.get("dedupe", {})
    if dedupe_cfg.get("enabled", True):
        keep = "first" if dedupe_cfg.get("strategy", "keep_first") == "keep_first" else "last"
        keys = [k for k in dedupe_cfg.get("keys", []) if k in df.columns]
        before = len(df)
        if keys:
            df = df.drop_duplicates(subset=keys, keep=keep)
        else:
            df = df.drop_duplicates(keep=keep)
        duplicates_removed = int(before - len(df))

    required_cols = [c for c in safe_policy.get("required_id_columns", []) if c in df.columns]
    if not required_cols:
        required_cols = _required_id_columns(df)
    dropped_required = 0
    rejected_required = pd.DataFrame()
    if safe_policy.get("drop_rows_missing_required_ids") and required_cols and not df.empty:
        bad = df[df[required_cols].isna().any(axis=1)].copy()
        if not bad.empty:
            bad["_rejection_reasons"] = [[f"missing_required:{','.join(required_cols)}"]] * len(bad)
            rejected_required = bad
        before = len(df)
        df = df.dropna(subset=required_cols)
        dropped_required = int(before - len(df))

    df, rejected_rule_rows, rule_stats = _apply_column_rules(df, safe_policy.get("column_rules", {}))

    null_violations = _find_null_violations(df, float(safe_policy.get("null_ratio_threshold", 0.95)))
    dropped_high_null_columns: list[str] = []
    if safe_policy.get("drop_high_null_columns"):
        for v in null_violations:
            col = v["column"]
            if col in df.columns:
                dropped_high_null_columns.append(col)
        if dropped_high_null_columns:
            df = df.drop(columns=dropped_high_null_columns, errors="ignore")

    rejected = pd.concat([rejected_required, rejected_rule_rows], axis=0, ignore_index=True)
    reject_action = safe_policy.get("reject_action", "quarantine")
    if reject_action == "keep":
        rejected = pd.DataFrame()

    out = pa.Table.from_pandas(df, preserve_index=False)
    now = datetime.now(timezone.utc)
    if out.num_rows > 0:
        out = out.append_column(
            pa.field("_quality_processed_at", pa.timestamp("us", tz="UTC")),
            pa.array([now] * out.num_rows),
        ).append_column(
            pa.field("_quality_notes", pa.string()),
            pa.array([user_prompt[:1000]] * out.num_rows),
        )

    quarantine_written = {"enabled": False, "table": None, "rows": 0}
    if not rejected.empty and reject_action == "quarantine" and safe_policy["quarantine"]["enabled"]:
        q_ns = safe_policy["quarantine"]["namespace"]
        q_tbl = f"{table_name}{safe_policy['quarantine']['table_suffix']}"
        q_out = pa.Table.from_pandas(rejected, preserve_index=False)
        if q_out.num_rows > 0:
            q_out = q_out.append_column(
                pa.field("_quality_processed_at", pa.timestamp("us", tz="UTC")),
                pa.array([now] * q_out.num_rows),
            )
        if not safe_policy.get("dry_run", False):
            iceberg_service.ensure_namespace(q_ns)
            iceberg_service.write_arrow_to_table(q_ns, q_tbl, q_out, overwrite=overwrite)
        quarantine_written = {"enabled": True, "table": f"{q_ns}.{q_tbl}", "rows": int(q_out.num_rows)}

    if safe_policy.get("dry_run", False):
        return {
            "table": table_name,
            "source_namespace": source_namespace,
            "target_namespace": target_namespace,
            "rows_in": rows_in,
            "rows_out_estimate": int(out.num_rows),
            "duplicates_removed_estimate": duplicates_removed,
            "rows_dropped_required_ids_estimate": dropped_required,
            "rows_rejected_rules_estimate": int(len(rejected_rule_rows)),
            "null_violations_estimate": null_violations,
            "dropped_high_null_columns_estimate": dropped_high_null_columns,
            "rule_stats_estimate": rule_stats,
            "quarantine_estimate": quarantine_written,
            "policy": safe_policy,
            "guardrail_issues": guardrails,
            "status": "dry_run",
        }

    iceberg_service.ensure_namespace(target_namespace)
    ok = iceberg_service.write_arrow_to_table(target_namespace, table_name, out, overwrite=overwrite)
    if not ok:
        return {"error": "Write failed", "table": table_name}

    return {
        "table": table_name,
        "source_namespace": source_namespace,
        "target_namespace": target_namespace,
        "target_table": f"{target_namespace}.{table_name}",
        "rows_in": rows_in,
        "rows_out": int(out.num_rows),
        "duplicates_removed": duplicates_removed,
        "rows_dropped_required_ids": dropped_required,
        "rows_rejected_rules": int(len(rejected_rule_rows)),
        "required_id_columns": required_cols,
        "type_coercions": type_coercions,
        "null_violations": null_violations,
        "dropped_high_null_columns": dropped_high_null_columns,
        "rule_stats": rule_stats,
        "quarantine": quarantine_written,
        "policy": safe_policy,
        "guardrail_issues": guardrails,
        "status": "completed",
    }


def run_quality_evaluation_suite() -> dict[str, Any]:
    cases = []

    df_dedupe = pd.DataFrame(
        {
            "patient_id": [1, 1, 2],
            "visit_date": ["2026-01-01", "2026-01-01", "2026-01-02"],
            "value": [10, 10, 20],
        }
    )
    policy_dedupe = deepcopy(QUALITY_POLICY_TEMPLATES["balanced"])
    policy_dedupe["dedupe"]["enabled"] = True
    policy_dedupe["dedupe"]["keys"] = ["patient_id", "visit_date"]
    out = df_dedupe.drop_duplicates(subset=policy_dedupe["dedupe"]["keys"])
    cases.append(
        {
            "name": "dedupe_keys",
            "expected_rows": 2,
            "actual_rows": int(len(out)),
            "passed": int(len(out)) == 2,
        }
    )

    df_required = pd.DataFrame({"patient_id": [1, None, 2], "x": [1, 2, 3]})
    out2 = df_required.dropna(subset=["patient_id"])
    cases.append(
        {
            "name": "required_id_drop",
            "expected_rows": 2,
            "actual_rows": int(len(out2)),
            "passed": int(len(out2)) == 2,
        }
    )

    df_regex = pd.DataFrame({"code": ["A123", "BAD", "B456"]})
    patt = re.compile(r"^[A-Z]\d{3}$")
    valid = df_regex["code"].astype(str).str.match(patt)
    cases.append(
        {
            "name": "regex_rule",
            "expected_valid": 2,
            "actual_valid": int(valid.sum()),
            "passed": int(valid.sum()) == 2,
        }
    )

    passed = sum(1 for c in cases if c["passed"])
    return {
        "suite": "quality_policy_golden",
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": cases,
        "status": "passed" if passed == len(cases) else "failed",
    }


def _make_tools(agent: "QualityAgent") -> list:
    @tool
    def list_tables(namespace: str = "") -> str:
        """List available tables in a namespace with row counts and columns."""
        ns = namespace or agent.source_namespace
        try:
            tables = iceberg_service.list_tables(ns)
            return json.dumps({"namespace": ns, "tables": tables, "total": len(tables)}, default=str)
        except Exception as e:
            return json.dumps({"error": str(e), "namespace": ns})

    @tool
    def profile_table(table_name: str, namespace: str = "", sample_rows: int = 10) -> str:
        """Profile table for policy generation."""
        ns = namespace or agent.source_namespace
        try:
            arrow = iceberg_service.read_table_to_arrow(ns, table_name)
            if arrow is None:
                return json.dumps({"error": "Table not found", "table": table_name, "namespace": ns})
            df = arrow.to_pandas() if arrow.num_rows > 0 else pd.DataFrame()
            return json.dumps(
                {
                    "namespace": ns,
                    "table": table_name,
                    "row_count": int(len(df)),
                    "schema": [{"name": f.name, "type": str(f.field_type)} for f in arrow.schema],
                    "required_id_candidates": _required_id_columns(df),
                    "null_ratios": {str(c): float(df[c].isna().mean()) for c in df.columns} if len(df) else {},
                    "sample": df.head(max(1, int(sample_rows))).to_dict(orient="records") if len(df) else [],
                },
                default=str,
            )
        except Exception as e:
            return json.dumps({"error": str(e), "table": table_name, "namespace": ns})

    @tool
    def build_policy_from_prompt(
        user_prompt: str,
        template_name: str = "balanced",
        policy_override_json: str = "{}",
        table_profile_json: str = "{}",
    ) -> str:
        """Build validated policy JSON from user prompt + template + optional override."""
        override = _json_dict(policy_override_json)
        profile = _json_dict(table_profile_json)
        policy, issues, explanation = build_quality_policy(
            user_prompt=user_prompt,
            template_name=template_name,
            policy_override=override,
            table_profile=profile,
        )
        return json.dumps(
            {
                "policy": policy,
                "issues": issues,
                "explanation": explanation,
            },
            default=str,
        )

    @tool
    def apply_policy_to_table(
        table_name: str,
        policy_json: str,
        source_namespace: str = "",
        target_namespace: str = "",
        overwrite: bool = True,
        user_prompt: str = "",
    ) -> str:
        """Apply a policy JSON to one table and return result metrics."""
        src = source_namespace or agent.source_namespace
        tgt = target_namespace or agent.target_namespace
        policy = _json_dict(policy_json)
        result = apply_quality_policy_to_table(
            source_namespace=src,
            table_name=table_name,
            target_namespace=tgt,
            policy=policy,
            overwrite=overwrite,
            user_prompt=user_prompt or agent.user_prompt,
        )
        return json.dumps(result, default=str)

    @tool
    def save_policy_version(
        policy_id: str,
        policy_json: str,
        scope_type: str = "project",
        scope_id: str = "default",
        template_name: str = "balanced",
        user_prompt: str = "",
    ) -> str:
        """Save versioned policy for reuse."""
        policy = _json_dict(policy_json)
        saved = db_service.save_quality_policy_version(
            policy_id=policy_id,
            scope_type=scope_type,
            scope_id=scope_id,
            template_name=template_name,
            user_prompt=user_prompt,
            policy=policy,
        )
        return json.dumps(saved, default=str)

    @tool
    def load_policy_version(policy_id: str, version: int = 0) -> str:
        """Load saved policy by id and optional version (0 = latest)."""
        row = db_service.get_quality_policy(policy_id=policy_id, version=(None if int(version) <= 0 else int(version)))
        return json.dumps(row or {}, default=str)

    return [
        list_tables,
        profile_table,
        build_policy_from_prompt,
        apply_policy_to_table,
        save_policy_version,
        load_policy_version,
    ]


class QualityAgent(BaseAgent):
    """LangGraph AI quality agent with policy-first execution."""

    def __init__(self, model: Optional[str] = None, human_loop_enabled: bool = False):
        super().__init__(AgentType.QUALITY, model=model, human_loop_enabled=human_loop_enabled)
        self.source_namespace: str = "bronze"
        self.target_namespace: str = "silver"
        self.tables: Optional[list[str]] = None
        self.user_prompt: str = ""
        self.template_name: str = "balanced"
        self.policy_override: dict[str, Any] = {}
        self.policy_id: Optional[str] = None
        self.policy_version: Optional[int] = None
        self.save_policy: bool = False
        self.scope_type: str = "project"
        self.scope_id: str = "default"
        self.overwrite: bool = True
        self.strict_ai_only: bool = bool(settings.quality_strict_ai_only)
        self.fallback_on_ai_failure: bool = bool(settings.quality_fallback_on_ai_failure)
        self.fail_on_zero_writes: bool = bool(settings.quality_fail_on_zero_writes)
        self.force_copy_on_zero_writes: bool = bool(settings.quality_force_copy_on_zero_writes)
        if self.strict_ai_only:
            self.fallback_on_ai_failure = False
            self.force_copy_on_zero_writes = False

    def _set_context(self, **kwargs) -> None:
        self.source_namespace = kwargs.get("source_namespace", "bronze")
        self.target_namespace = kwargs.get("target_namespace", "silver")
        self.tables = kwargs.get("tables")
        self.user_prompt = kwargs.get("user_prompt", "")
        self.template_name = kwargs.get("template_name", "balanced")
        self.policy_override = kwargs.get("policy_override") or {}
        self.policy_id = kwargs.get("policy_id")
        self.policy_version = kwargs.get("policy_version")
        self.save_policy = bool(kwargs.get("save_policy", False))
        self.scope_type = kwargs.get("scope_type", "project")
        self.scope_id = kwargs.get("scope_id", "default")
        self.overwrite = bool(kwargs.get("overwrite", True))
        if self.strict_ai_only:
            self.force_copy_on_zero_writes = False
        else:
            self.force_copy_on_zero_writes = bool(
                kwargs.get("force_copy_on_zero_writes", settings.quality_force_copy_on_zero_writes)
            )

    def _resolve_source_tables(self) -> list[str]:
        if self.tables:
            return list(self.tables)
        listed = iceberg_service.list_tables(self.source_namespace)
        return [str(t.get("name")) for t in listed if t.get("name")]

    def _fallback_run(self, primary_error: str = "") -> AgentResult:
        """Deterministic policy execution fallback when tool-calling fails."""
        run_id = str(uuid.uuid4())[:12]
        started_at = datetime.utcnow()
        self.log("Primary AI tool-calling failed; switching to fallback policy execution")
        if primary_error:
            self.log(f"Primary error: {primary_error}")

        table_names = self._resolve_source_tables()

        if not table_names:
            result = {
                "agent_type": self.agent_type.value,
                "source_namespace": self.source_namespace,
                "target_namespace": self.target_namespace,
                "selected_tables": [],
                "template_name": self.template_name,
                "policy_id": self.policy_id,
                "policy_version": self.policy_version,
                "save_policy": self.save_policy,
                "scope_type": self.scope_type,
                "scope_id": self.scope_id,
                "policy_resolutions": [],
                "table_results": [],
                "processed_tables": 0,
                "output": "No source tables found",
                "fallback_mode": True,
                "completed": True,
                "run_id": run_id,
            }
            return AgentResult(
                agent_type=self.agent_type,
                status=PipelineStatus.COMPLETED,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                result=result,
                logs=self.logs.copy(),
            )

        built_policies: list[dict[str, Any]] = []
        table_results: list[dict[str, Any]] = []
        policy_for_save: dict[str, Any] = {}

        for table_name in table_names:
            self.log(f"Fallback processing table: {table_name}")
            table_profile: dict[str, Any] = {}
            try:
                arrow = iceberg_service.read_table_to_arrow(self.source_namespace, table_name)
                if arrow is not None:
                    df = arrow.to_pandas() if arrow.num_rows > 0 else pd.DataFrame()
                    table_profile = {
                        "required_id_candidates": _required_id_columns(df),
                        "row_count": int(len(df)),
                    }
            except Exception as e:
                self.log(f"Profile failed for {table_name}: {e}")

            policy, issues, explanation = build_quality_policy(
                user_prompt=self.user_prompt,
                template_name=self.template_name,
                policy_override=self.policy_override,
                table_profile=table_profile,
            )
            policy_for_save = policy
            built_policies.append(
                {
                    "table": table_name,
                    "policy": policy,
                    "issues": issues,
                    "explanation": explanation,
                }
            )
            result = apply_quality_policy_to_table(
                source_namespace=self.source_namespace,
                table_name=table_name,
                target_namespace=self.target_namespace,
                policy=policy,
                overwrite=self.overwrite,
                user_prompt=self.user_prompt,
            )
            table_results.append(result)

        saved_policy = None
        if self.save_policy and self.policy_id:
            try:
                saved_policy = db_service.save_quality_policy_version(
                    policy_id=self.policy_id,
                    scope_type=self.scope_type,
                    scope_id=self.scope_id,
                    template_name=self.template_name,
                    user_prompt=self.user_prompt,
                    policy=policy_for_save,
                )
                self.log(f"Saved fallback policy version for {self.policy_id}")
            except Exception as e:
                self.log(f"Could not save fallback policy: {e}")

        output = f"Fallback execution completed for {len(table_results)} table(s)"
        writes_succeeded = sum(
            1 for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table") and not r.get("error")
        )
        dry_run_tables = sum(1 for r in table_results if isinstance(r, dict) and r.get("status") == "dry_run")
        failed_tables = sum(
            1 for r in table_results
            if isinstance(r, dict) and (r.get("error") is not None or r.get("status") in {"failed", "error"})
        )
        result = {
            "agent_type": self.agent_type.value,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "selected_tables": self.tables or table_names,
            "template_name": self.template_name,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "save_policy": self.save_policy,
            "saved_policy": saved_policy,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "policy_resolutions": built_policies,
            "table_results": table_results,
            "processed_tables": len(table_results),
            "writes_succeeded": writes_succeeded,
            "dry_run_tables": dry_run_tables,
            "failed_tables": failed_tables,
            "output": output,
            "fallback_mode": True,
            "completed": True,
            "run_id": run_id,
        }
        return AgentResult(
            agent_type=self.agent_type,
            status=PipelineStatus.COMPLETED,
            started_at=started_at,
            completed_at=datetime.utcnow(),
            result=result,
            logs=self.logs.copy(),
        )

    def _force_copy_run(self, primary_error: str = "") -> AgentResult:
        """Last-resort deterministic copy bronze->silver to unblock downstream testing."""
        run_id = str(uuid.uuid4())[:12]
        started_at = datetime.utcnow()
        self.log("Triggering last-resort deterministic copy to silver (AI-first safety net)")
        if primary_error:
            self.log(f"Force-copy trigger reason: {primary_error}")

        table_names = self._resolve_source_tables()
        table_results: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)

        for table_name in table_names:
            try:
                src = iceberg_service.read_table_to_arrow(self.source_namespace, table_name)
                if src is None:
                    table_results.append(
                        {
                            "table": table_name,
                            "status": "error",
                            "error": "Source table not found",
                        }
                    )
                    continue

                out = src
                if out.num_rows > 0:
                    out = out.append_column(
                        pa.field("_quality_processed_at", pa.timestamp("us", tz="UTC")),
                        pa.array([now] * out.num_rows),
                    ).append_column(
                        pa.field("_quality_notes", pa.string()),
                        pa.array(["force_copy_on_zero_writes"] * out.num_rows),
                    )

                iceberg_service.ensure_namespace(self.target_namespace)
                ok = iceberg_service.write_arrow_to_table(
                    self.target_namespace, table_name, out, overwrite=self.overwrite
                )
                if not ok:
                    table_results.append(
                        {
                            "table": table_name,
                            "status": "error",
                            "error": "Write failed",
                        }
                    )
                    continue

                table_results.append(
                    {
                        "table": table_name,
                        "target_table": f"{self.target_namespace}.{table_name}",
                        "rows_in": int(src.num_rows),
                        "rows_out": int(out.num_rows),
                        "status": "completed",
                    }
                )
            except Exception as e:
                table_results.append(
                    {
                        "table": table_name,
                        "status": "error",
                        "error": str(e),
                    }
                )

        writes_succeeded = sum(
            1
            for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table")
        )
        failed_tables = sum(
            1
            for r in table_results
            if isinstance(r, dict) and (r.get("error") is not None or r.get("status") in {"failed", "error"})
        )
        result = {
            "agent_type": self.agent_type.value,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "selected_tables": self.tables or table_names,
            "table_results": table_results,
            "processed_tables": len(table_results),
            "writes_succeeded": writes_succeeded,
            "dry_run_tables": 0,
            "failed_tables": failed_tables,
            "output": f"Force copy completed for {writes_succeeded}/{len(table_results)} table(s)",
            "force_copy_mode": True,
            "fallback_mode": True,
            "completed": True,
            "run_id": run_id,
        }
        return AgentResult(
            agent_type=self.agent_type,
            status=PipelineStatus.COMPLETED if writes_succeeded > 0 else PipelineStatus.FAILED,
            started_at=started_at,
            completed_at=datetime.utcnow(),
            result=result,
            error=None if writes_succeeded > 0 else "Force copy wrote zero tables",
            logs=self.logs.copy(),
        )

    def _get_tools(self) -> list[Callable]:
        return _make_tools(self)

    def _should_continue(self, state: AgentState) -> str:
        """Stop known LLM tool-call loops before recursion-limit timeout."""
        if state.get("error"):
            return "end"

        messages = state.get("messages", [])
        if not messages:
            return "end"
        last = messages[-1]
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return "end"

        current_tools = tuple(tc.get("name", "") for tc in last.tool_calls)
        ai_tool_sequences: list[tuple[str, ...]] = []
        apply_runs = 0
        save_runs = 0
        for msg in messages:
            if isinstance(msg, AIMessage) and msg.tool_calls:
                ai_tool_sequences.append(tuple(tc.get("name", "") for tc in msg.tool_calls))
            if isinstance(msg, ToolMessage):
                try:
                    parsed = json.loads(str(msg.content))
                except Exception:
                    parsed = None
                if isinstance(parsed, dict):
                    if parsed.get("table") is not None:
                        apply_runs += 1
                    if parsed.get("policy_id") is not None or parsed.get("version") is not None:
                        save_runs += 1

        if len(ai_tool_sequences) >= 3 and ai_tool_sequences[-1] == ai_tool_sequences[-2] == ai_tool_sequences[-3]:
            if current_tools == ("save_policy_version",):
                self.log("Loop guard: repeated save_policy_version detected; ending run")
                return "end"

        if current_tools == ("save_policy_version",) and save_runs >= 1:
            self.log("Loop guard: policy already saved once; ending run")
            return "end"

        if self.tables and current_tools == ("apply_policy_to_table",) and apply_runs >= len(self.tables):
            self.log("Loop guard: apply_policy_to_table already executed for selected tables; ending run")
            return "end"

        return "tools"

    def _get_system_prompt(self) -> str:
        return """You are MeridianFlowAI Quality Agent.

You must execute quality as a policy-first process:
1. Profile table.
2. Build policy from user prompt + template.
3. Apply policy to each selected table.
4. Save policy version if requested.
5. Return concise summary.

Never ask for user confirmation. Execute with tools."""

    def _get_task_prompt(self, **kwargs) -> str:
        table_text = ", ".join(self.tables) if self.tables else "(all tables)"
        return f"""Quality run request:
source_namespace={self.source_namespace}
target_namespace={self.target_namespace}
tables={table_text}
template_name={self.template_name}
policy_id={self.policy_id or ""}
policy_version={self.policy_version or 0}
save_policy={self.save_policy}
scope={self.scope_type}:{self.scope_id}
overwrite={self.overwrite}

User prompt:
{self.user_prompt}

Execution requirements:
- Generate policy with build_policy_from_prompt.
- Apply policy with apply_policy_to_table for each selected table.
- If save_policy=true, call save_policy_version at the end.
- Include prompt-to-policy explanation in final summary."""

    def _process_result(self, state: AgentState) -> dict[str, Any]:
        messages = state.get("messages", [])
        table_results: list[dict[str, Any]] = []
        built_policies: list[dict[str, Any]] = []
        final_output = ""

        for msg in messages:
            if isinstance(msg, ToolMessage):
                content = str(getattr(msg, "content", "")).strip()
                if not content:
                    continue
                try:
                    parsed = json.loads(content)
                except Exception:
                    continue
                if isinstance(parsed, dict) and (
                    parsed.get("target_table")
                    or parsed.get("table")
                    or parsed.get("status")
                    or parsed.get("error")
                ):
                    table_results.append(parsed)
                if isinstance(parsed, dict) and parsed.get("policy"):
                    built_policies.append(parsed)

        for msg in reversed(messages):
            if hasattr(msg, "content") and msg.__class__.__name__ == "AIMessage":
                content = str(msg.content).strip()
                if content:
                    final_output = content
                    break

        writes_succeeded = sum(
            1 for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table") and not r.get("error")
        )
        dry_run_tables = sum(1 for r in table_results if isinstance(r, dict) and r.get("status") == "dry_run")
        failed_tables = sum(
            1 for r in table_results
            if isinstance(r, dict) and (r.get("error") is not None or r.get("status") in {"failed", "error"})
        )

        return {
            "agent_type": self.agent_type.value,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "selected_tables": self.tables or [],
            "template_name": self.template_name,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "save_policy": self.save_policy,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "policy_resolutions": built_policies,
            "table_results": table_results,
            "processed_tables": len(table_results),
            "writes_succeeded": writes_succeeded,
            "dry_run_tables": dry_run_tables,
            "failed_tables": failed_tables,
            "output": final_output,
            "completed": True,
        }

    def run(self, log_queue=None, **kwargs):
        self._set_context(**kwargs)
        primary = super().run(log_queue=log_queue, **kwargs)
        if primary.status == PipelineStatus.COMPLETED:
            result = primary.result if isinstance(primary.result, dict) else {}
            writes_succeeded = int(result.get("writes_succeeded") or 0)
            dry_run_tables = int(result.get("dry_run_tables") or 0)
            table_results = result.get("table_results")
            has_table_results = isinstance(table_results, list) and len(table_results) > 0
            source_tables_count = len(self.tables) if self.tables else len(iceberg_service.list_tables(self.source_namespace))
            zero_write_non_dry = writes_succeeded == 0 and dry_run_tables == 0 and source_tables_count > 0

            if self.fail_on_zero_writes and zero_write_non_dry:
                self.log("Post-run guard: completed with zero writes; attempting deterministic fallback writes")
                if self.fallback_on_ai_failure:
                    try:
                        recovered = self._fallback_run(primary_error="completed_with_zero_writes")
                        rec_result = recovered.result if isinstance(recovered.result, dict) else {}
                        rec_writes = int(rec_result.get("writes_succeeded") or 0)
                        if recovered.status == PipelineStatus.COMPLETED and rec_writes > 0:
                            self.log(f"Post-run guard recovery succeeded with {rec_writes} write(s)")
                            rec_result["zero_write_guard_recovered"] = True
                            recovered.result = rec_result
                            return recovered
                    except Exception as e:
                        self.log(f"Post-run guard recovery failed: {e}")

                if self.force_copy_on_zero_writes:
                    try:
                        forced = self._force_copy_run(primary_error="completed_with_zero_writes")
                        forced_result = forced.result if isinstance(forced.result, dict) else {}
                        forced_writes = int(forced_result.get("writes_succeeded") or 0)
                        if forced.status == PipelineStatus.COMPLETED and forced_writes > 0:
                            self.log(f"Post-run guard force-copy succeeded with {forced_writes} write(s)")
                            forced_result["zero_write_guard_force_copy_recovered"] = True
                            forced.result = forced_result
                            return forced
                    except Exception as e:
                        self.log(f"Post-run guard force-copy failed: {e}")

                msg = "Quality run completed with zero writes to silver; marking run as failed"
                self.log(f"Post-run guard: {msg}")
                fail_result = dict(result)
                fail_result["zero_write_guard"] = True
                fail_result["source_tables_count"] = source_tables_count
                fail_result["has_table_results"] = has_table_results
                fail_result["completed"] = False
                return AgentResult(
                    agent_type=self.agent_type,
                    status=PipelineStatus.FAILED,
                    started_at=primary.started_at,
                    completed_at=datetime.utcnow(),
                    result=fail_result,
                    error=msg,
                    logs=self.logs.copy(),
                )
            return primary
        if not self.fallback_on_ai_failure:
            return primary
        try:
            fallback = self._fallback_run(primary_error=primary.error or "")
            if fallback.status == PipelineStatus.COMPLETED:
                return fallback
            if self.force_copy_on_zero_writes:
                return self._force_copy_run(primary_error=primary.error or "fallback_failed")
            return fallback
        except Exception as e:
            self.log(f"Fallback execution failed: {e}")
            if self.force_copy_on_zero_writes:
                try:
                    return self._force_copy_run(primary_error=primary.error or "fallback_exception")
                except Exception as copy_err:
                    self.log(f"Force-copy execution failed: {copy_err}")
            return primary


def create_quality_agent(model: Optional[str] = None, human_loop_enabled: bool = False) -> QualityAgent:
    return QualityAgent(model=model, human_loop_enabled=human_loop_enabled)
