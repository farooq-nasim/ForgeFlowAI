"""Gold Agent — AI-first Silver->Gold modeling and aggregation via LangGraph."""
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import pandas as pd
import pyarrow as pa
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from app.agents.base_agent import AgentState, BaseAgent
from app.config import get_settings
from app.models.schemas import AgentResult, AgentType, PipelineStatus
from app.services.database import get_db_service
from app.services.iceberg import get_iceberg_service

logger = logging.getLogger(__name__)
iceberg_service = get_iceberg_service()
db_service = get_db_service()
settings = get_settings()


_METRIC_MAP = {
    "sum": "sum",
    "avg": "mean",
    "mean": "mean",
    "min": "min",
    "max": "max",
    "count": "count",
    "nunique": "nunique",
    "median": "median",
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


def _safe_identifier(raw: str, fallback: str = "table") -> str:
    txt = re.sub(r"[^a-zA-Z0-9_]+", "_", (raw or "").strip())
    txt = re.sub(r"_+", "_", txt).strip("_")
    if not txt:
        txt = fallback
    return txt[:120]


def _split_csv(raw: str) -> list[str]:
    return [x.strip() for x in (raw or "").split(",") if x and x.strip()]


def _standardize_strings(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_string_dtype(df[c]):
            df[c] = df[c].astype("string").str.strip()
    return df


def _to_arrow_with_meta(df: pd.DataFrame, user_prompt: str) -> pa.Table:
    out = pa.Table.from_pandas(df, preserve_index=False)
    if out.num_rows > 0:
        now = datetime.now(timezone.utc)
        out = out.append_column(
            pa.field("_gold_generated_at", pa.timestamp("us", tz="UTC")),
            pa.array([now] * out.num_rows),
        ).append_column(
            pa.field("_gold_prompt", pa.string()),
            pa.array([(user_prompt or "")[:1000]] * out.num_rows),
        )
    return out


def _build_summary(df: pd.DataFrame, source_table: str, user_prompt: str) -> pd.DataFrame:
    row_count = int(len(df))
    col_count = int(len(df.columns))
    null_cells = int(df.isna().sum().sum()) if row_count > 0 else 0
    total_cells = int(row_count * col_count) if col_count > 0 else 0
    null_ratio = (null_cells / total_cells) if total_cells > 0 else 0.0
    id_cols = [c for c in df.columns if str(c).lower() == "id" or str(c).lower().endswith("_id")]
    id_distincts = {c: int(df[c].nunique(dropna=True)) for c in id_cols[:20]}

    return pd.DataFrame(
        {
            "source_table": [source_table],
            "row_count": [row_count],
            "column_count": [col_count],
            "null_cell_ratio": [float(round(null_ratio, 6))],
            "id_distinct_counts_json": [json.dumps(id_distincts)],
            "note": [(user_prompt or "")[:500]],
        }
    )


def _aggregate_df(
    df: pd.DataFrame,
    group_by: list[str],
    metrics: dict[str, str],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    usable_group = [c for c in group_by if c in df.columns]
    usable_metrics: dict[str, str] = {}
    agg_spec: dict[str, str] = {}

    for col, metric in (metrics or {}).items():
        c = str(col)
        m = str(metric).strip().lower()
        if c not in df.columns:
            continue
        if m not in _METRIC_MAP:
            continue
        agg_spec[c] = _METRIC_MAP[m]
        usable_metrics[c] = m

    if usable_group and agg_spec:
        out = (
            df.groupby(usable_group, dropna=False)
            .agg(agg_spec)
            .reset_index()
        )
        renamed: dict[str, str] = {}
        for c, m in usable_metrics.items():
            renamed[c] = f"{c}__{m}"
        out = out.rename(columns=renamed)
        return out, {
            "mode": "group_aggregate",
            "group_by": usable_group,
            "metrics": usable_metrics,
        }

    return _build_summary(df, "unknown", ""), {
        "mode": "summary",
        "group_by": [],
        "metrics": {},
    }


def create_gold_table_impl(
    source_namespace: str,
    target_namespace: str,
    table_name: str,
    target_table_name: str,
    user_prompt: str,
    group_by_columns: list[str],
    metrics: dict[str, str],
    dedupe_keys: list[str],
    dedupe_keep: str,
    fill_nulls: dict[str, Any],
    standardize_strings: bool,
    overwrite: bool,
) -> dict[str, Any]:
    src = iceberg_service.read_table_to_arrow(source_namespace, table_name)
    if src is None:
        return {"table": table_name, "status": "error", "error": "Source table not found"}

    rows_in = int(src.num_rows)
    df = src.to_pandas() if rows_in > 0 else pd.DataFrame(columns=[f.name for f in src.schema])

    if standardize_strings and not df.empty:
        df = _standardize_strings(df)

    dedupe_keys = [k for k in dedupe_keys if k in df.columns]
    duplicates_removed = 0
    if dedupe_keys and not df.empty:
        keep = "last" if str(dedupe_keep).strip().lower() == "keep_last" else "first"
        before = len(df)
        df = df.drop_duplicates(subset=dedupe_keys, keep=keep)
        duplicates_removed = int(before - len(df))

    fill_applied: list[str] = []
    if fill_nulls and not df.empty:
        for col, val in fill_nulls.items():
            if col in df.columns:
                df[col] = df[col].fillna(val)
                fill_applied.append(col)

    used_mode = "summary"
    plan_details: dict[str, Any] = {}

    if rows_in > 0 and (group_by_columns or metrics):
        agg_df, plan_details = _aggregate_df(df, group_by_columns, metrics)
        if plan_details.get("mode") == "group_aggregate":
            out_df = agg_df
            used_mode = "group_aggregate"
        else:
            out_df = _build_summary(df, table_name, user_prompt)
            used_mode = "summary"
    else:
        out_df = _build_summary(df, table_name, user_prompt)

    if used_mode == "summary":
        out_df["source_table"] = table_name

    target_table = _safe_identifier(target_table_name or f"summary_{table_name}")
    out_arrow = _to_arrow_with_meta(out_df, user_prompt)

    iceberg_service.ensure_namespace(target_namespace)
    ok = iceberg_service.write_arrow_to_table(target_namespace, target_table, out_arrow, overwrite=overwrite)
    if not ok:
        return {
            "table": table_name,
            "target_table": f"{target_namespace}.{target_table}",
            "status": "error",
            "error": "Iceberg write failed",
        }

    return {
        "table": table_name,
        "source_namespace": source_namespace,
        "target_namespace": target_namespace,
        "target_table": f"{target_namespace}.{target_table}",
        "status": "completed",
        "mode": used_mode,
        "rows_in": rows_in,
        "rows_out": int(out_arrow.num_rows),
        "duplicates_removed": duplicates_removed,
        "fill_nulls_columns": fill_applied,
        "group_by": plan_details.get("group_by", []),
        "metrics": plan_details.get("metrics", {}),
    }


def create_joined_gold_table_impl(
    source_namespace: str,
    target_namespace: str,
    left_table: str,
    right_table: str,
    join_keys: list[str],
    how: str,
    target_table_name: str,
    user_prompt: str,
    overwrite: bool,
) -> dict[str, Any]:
    left_arrow = iceberg_service.read_table_to_arrow(source_namespace, left_table)
    right_arrow = iceberg_service.read_table_to_arrow(source_namespace, right_table)
    if left_arrow is None or right_arrow is None:
        return {
            "status": "error",
            "error": "Left or right source table not found",
            "left_table": left_table,
            "right_table": right_table,
        }

    left_df = left_arrow.to_pandas() if left_arrow.num_rows > 0 else pd.DataFrame()
    right_df = right_arrow.to_pandas() if right_arrow.num_rows > 0 else pd.DataFrame()

    keys = [k for k in join_keys if k in left_df.columns and k in right_df.columns]
    if not keys:
        return {
            "status": "error",
            "error": "No valid join keys found in both tables",
            "left_table": left_table,
            "right_table": right_table,
        }

    mode = str(how or "inner").strip().lower()
    if mode not in {"inner", "left", "right", "outer"}:
        mode = "inner"

    joined = pd.merge(left_df, right_df, on=keys, how=mode, suffixes=("__left", "__right"))
    if joined.empty:
        joined = pd.DataFrame({"join_result": ["empty"], "left_table": [left_table], "right_table": [right_table]})

    target_table = _safe_identifier(target_table_name or f"join_{left_table}_{right_table}")
    out_arrow = _to_arrow_with_meta(joined, user_prompt)

    iceberg_service.ensure_namespace(target_namespace)
    ok = iceberg_service.write_arrow_to_table(target_namespace, target_table, out_arrow, overwrite=overwrite)
    if not ok:
        return {
            "status": "error",
            "error": "Iceberg write failed",
            "target_table": f"{target_namespace}.{target_table}",
        }

    return {
        "status": "completed",
        "mode": "join",
        "left_table": left_table,
        "right_table": right_table,
        "join_keys": keys,
        "join_type": mode,
        "target_table": f"{target_namespace}.{target_table}",
        "rows_out": int(out_arrow.num_rows),
    }


def _make_tools(agent: "GoldAgent") -> list:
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
    def profile_table(table_name: str, namespace: str = "", sample_rows: int = 20) -> str:
        """Profile one source table to choose Gold modeling strategy."""
        ns = namespace or agent.source_namespace
        try:
            arrow = iceberg_service.read_table_to_arrow(ns, table_name)
            if arrow is None:
                return json.dumps({"error": "Table not found", "table": table_name, "namespace": ns})
            df = arrow.to_pandas() if arrow.num_rows > 0 else pd.DataFrame()
            numeric_cols = [str(c) for c in df.columns if pd.api.types.is_numeric_dtype(df[c])] if len(df) else []
            categorical_cols = [str(c) for c in df.columns if (pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_string_dtype(df[c]))] if len(df) else []
            dt_cols = [str(c) for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])] if len(df) else []

            return json.dumps(
                {
                    "namespace": ns,
                    "table": table_name,
                    "row_count": int(len(df)),
                    "schema": [{"name": f.name, "type": str(f.field_type)} for f in arrow.schema],
                    "numeric_columns": numeric_cols[:50],
                    "categorical_columns": categorical_cols[:50],
                    "datetime_columns": dt_cols[:50],
                    "id_like_columns": [str(c) for c in df.columns if str(c).lower() == "id" or str(c).lower().endswith("_id")][:50],
                    "null_ratios": {str(c): float(df[c].isna().mean()) for c in df.columns} if len(df) else {},
                    "sample": df.head(max(1, int(sample_rows))).to_dict(orient="records") if len(df) else [],
                },
                default=str,
            )
        except Exception as e:
            return json.dumps({"error": str(e), "table": table_name, "namespace": ns})

    @tool
    def get_table_metadata_profile(table_name: str, namespace: str = "") -> str:
        """Fetch saved metadata and transformation rules for a table, if available."""
        ns = namespace or agent.source_namespace
        try:
            row = db_service.get_table_metadata_profile(ns, table_name) or {}
            return json.dumps({"namespace": ns, "table": table_name, "metadata_profile": row}, default=str)
        except Exception as e:
            return json.dumps({"error": str(e), "namespace": ns, "table": table_name})

    @tool
    def create_gold_table(
        table_name: str,
        target_table_name: str = "",
        source_namespace: str = "",
        target_namespace: str = "",
        user_prompt: str = "",
        group_by_columns_csv: str = "",
        metrics_json: str = "{}",
        dedupe_keys_csv: str = "",
        dedupe_strategy: str = "keep_first",
        fill_nulls_json: str = "{}",
        standardize_strings: bool = True,
        overwrite: bool = True,
    ) -> str:
        """Create one Gold table via summary or group-by aggregation for a source table."""
        src = source_namespace or agent.source_namespace
        tgt = target_namespace or agent.target_namespace
        metrics = _json_dict(metrics_json)
        fill_nulls = _json_dict(fill_nulls_json)
        result = create_gold_table_impl(
            source_namespace=src,
            target_namespace=tgt,
            table_name=table_name,
            target_table_name=target_table_name,
            user_prompt=user_prompt or agent.user_prompt,
            group_by_columns=_split_csv(group_by_columns_csv),
            metrics={str(k): str(v) for k, v in metrics.items()},
            dedupe_keys=_split_csv(dedupe_keys_csv),
            dedupe_keep=dedupe_strategy,
            fill_nulls=fill_nulls,
            standardize_strings=bool(standardize_strings),
            overwrite=bool(overwrite),
        )
        return json.dumps(result, default=str)

    @tool
    def create_joined_gold_table(
        left_table: str,
        right_table: str,
        join_keys_csv: str,
        target_table_name: str = "",
        source_namespace: str = "",
        target_namespace: str = "",
        join_type: str = "inner",
        user_prompt: str = "",
        overwrite: bool = True,
    ) -> str:
        """Create one Gold table by joining two source tables on selected keys."""
        src = source_namespace or agent.source_namespace
        tgt = target_namespace or agent.target_namespace
        result = create_joined_gold_table_impl(
            source_namespace=src,
            target_namespace=tgt,
            left_table=left_table,
            right_table=right_table,
            join_keys=_split_csv(join_keys_csv),
            how=join_type,
            target_table_name=target_table_name,
            user_prompt=user_prompt or agent.user_prompt,
            overwrite=bool(overwrite),
        )
        return json.dumps(result, default=str)

    return [
        list_tables,
        profile_table,
        get_table_metadata_profile,
        create_gold_table,
        create_joined_gold_table,
    ]


class GoldAgent(BaseAgent):
    """LangGraph AI agent for Silver->Gold modeling and aggregation."""

    def __init__(self, model: Optional[str] = None, human_loop_enabled: bool = False):
        super().__init__(AgentType.TRANSFORM, model=model, human_loop_enabled=human_loop_enabled)
        self.source_namespace: str = "silver"
        self.target_namespace: str = "gold"
        self.tables: Optional[list[str]] = None
        self.user_prompt: str = ""
        self.overwrite: bool = True
        self.strict_ai_only: bool = bool(settings.gold_strict_ai_only)
        self.fallback_on_ai_failure: bool = bool(settings.gold_fallback_on_ai_failure)
        self.fail_on_zero_writes: bool = bool(settings.gold_fail_on_zero_writes)
        if self.strict_ai_only:
            self.fallback_on_ai_failure = False

    def _set_context(self, **kwargs) -> None:
        self.source_namespace = kwargs.get("source_namespace", "silver")
        self.target_namespace = kwargs.get("target_namespace", "gold")
        self.tables = kwargs.get("tables")
        self.user_prompt = kwargs.get("user_prompt", "")
        self.overwrite = bool(kwargs.get("overwrite", True))

    def _resolve_source_tables(self) -> list[str]:
        if self.tables:
            return list(self.tables)
        listed = iceberg_service.list_tables(self.source_namespace)
        return [str(t.get("name")) for t in listed if t.get("name")]

    def _fallback_run(self, primary_error: str = "") -> AgentResult:
        run_id = str(uuid.uuid4())[:12]
        started_at = datetime.utcnow()
        self.log("Primary AI tool-calling failed; switching to deterministic fallback transform")
        if primary_error:
            self.log(f"Primary error: {primary_error}")

        table_names = self._resolve_source_tables()
        if not table_names:
            result = {
                "agent_type": self.agent_type.value,
                "source_namespace": self.source_namespace,
                "target_namespace": self.target_namespace,
                "selected_tables": [],
                "table_results": [],
                "processed": 0,
                "failed": 0,
                "writes_succeeded": 0,
                "fallback_mode": True,
                "output": "No source tables found",
                "run_id": run_id,
                "completed": True,
            }
            return AgentResult(
                agent_type=self.agent_type,
                status=PipelineStatus.COMPLETED,
                started_at=started_at,
                completed_at=datetime.utcnow(),
                result=result,
                logs=self.logs.copy(),
            )

        table_results: list[dict[str, Any]] = []
        for table_name in table_names:
            self.log(f"Fallback transform for table: {table_name}")
            table_results.append(
                create_gold_table_impl(
                    source_namespace=self.source_namespace,
                    target_namespace=self.target_namespace,
                    table_name=table_name,
                    target_table_name=f"summary_{table_name}",
                    user_prompt=self.user_prompt,
                    group_by_columns=[],
                    metrics={},
                    dedupe_keys=[],
                    dedupe_keep="keep_first",
                    fill_nulls={},
                    standardize_strings=True,
                    overwrite=self.overwrite,
                )
            )

        writes_succeeded = sum(
            1
            for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table")
        )
        failed_tables = sum(
            1
            for r in table_results
            if isinstance(r, dict) and (r.get("status") in {"error", "failed"} or r.get("error") is not None)
        )

        result = {
            "agent_type": self.agent_type.value,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "selected_tables": self.tables or table_names,
            "table_results": table_results,
            "processed": len(table_results),
            "failed": failed_tables,
            "writes_succeeded": writes_succeeded,
            "table_count": writes_succeeded,
            "created_tables": [r.get("target_table") for r in table_results if isinstance(r, dict) and r.get("target_table")],
            "fallback_mode": True,
            "output": f"Fallback transform completed for {writes_succeeded}/{len(table_results)} table(s)",
            "run_id": run_id,
            "completed": True,
        }
        return AgentResult(
            agent_type=self.agent_type,
            status=PipelineStatus.COMPLETED if writes_succeeded > 0 else PipelineStatus.FAILED,
            started_at=started_at,
            completed_at=datetime.utcnow(),
            result=result,
            error=None if writes_succeeded > 0 else "Fallback wrote zero tables",
            logs=self.logs.copy(),
        )

    def _get_tools(self) -> list[Callable]:
        return _make_tools(self)

    def _should_continue(self, state: AgentState) -> str:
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
        write_runs = 0

        for msg in messages:
            if isinstance(msg, AIMessage) and msg.tool_calls:
                ai_tool_sequences.append(tuple(tc.get("name", "") for tc in msg.tool_calls))
            if isinstance(msg, ToolMessage):
                try:
                    parsed = json.loads(str(msg.content))
                except Exception:
                    parsed = None
                if isinstance(parsed, dict) and parsed.get("target_table") and parsed.get("status") == "completed":
                    write_runs += 1

        if len(ai_tool_sequences) >= 3 and ai_tool_sequences[-1] == ai_tool_sequences[-2] == ai_tool_sequences[-3]:
            self.log("Loop guard: repeated tool-call pattern detected; ending run")
            return "end"

        expected = len(self.tables) if self.tables else 0
        if expected > 0 and current_tools == ("create_gold_table",) and write_runs >= expected:
            self.log("Loop guard: writes already executed for selected tables; ending run")
            return "end"

        return "tools"

    def _get_system_prompt(self) -> str:
        return """You are MeridianFlowAI Gold Agent.

You are an AI reasoning agent for Silver->Gold modeling.
Goal: choose and execute useful gold outputs based on data profiles + user prompt.

Execution protocol:
1. Call list_tables for source namespace.
2. For each selected table, call profile_table (and metadata profile if helpful).
3. Decide modeling strategy:
   - If user asks aggregates, use create_gold_table with group_by_columns_csv + metrics_json.
   - If user asks combined view and two tables share keys, use create_joined_gold_table.
   - Otherwise create summary gold tables with create_gold_table.
4. Write outputs to target namespace.
5. Return concise summary with created tables and reasoning.

Rules:
- Do not ask user for confirmation.
- Prefer deterministic, valid operations.
- If uncertain, produce summary tables rather than failing.
"""

    def _get_task_prompt(self, **kwargs) -> str:
        table_text = ", ".join(self.tables) if self.tables else "(all tables)"
        return f"""Transform run request:
source_namespace={self.source_namespace}
target_namespace={self.target_namespace}
tables={table_text}
overwrite={self.overwrite}

User prompt:
{self.user_prompt}

Execution requirements:
- Use tool calls to inspect schema/profile first.
- Use create_gold_table and/or create_joined_gold_table to materialize outputs.
- Ensure at least one Gold table is created when source tables exist.
- Include reasoning summary in final output.
"""

    def _process_result(self, state: AgentState) -> dict[str, Any]:
        messages = state.get("messages", [])
        table_results: list[dict[str, Any]] = []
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
                    or parsed.get("status")
                    or parsed.get("error")
                    or parsed.get("table")
                ):
                    table_results.append(parsed)

        for msg in reversed(messages):
            if hasattr(msg, "content") and msg.__class__.__name__ == "AIMessage":
                content = str(msg.content).strip()
                if content:
                    final_output = content
                    break

        writes_succeeded = sum(
            1
            for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table")
        )
        failed_tables = sum(
            1
            for r in table_results
            if isinstance(r, dict) and (r.get("status") in {"failed", "error"} or r.get("error") is not None)
        )
        created_tables = [
            str(r.get("target_table"))
            for r in table_results
            if isinstance(r, dict) and r.get("status") == "completed" and r.get("target_table")
        ]

        return {
            "agent_type": self.agent_type.value,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "selected_tables": self.tables or [],
            "table_results": table_results,
            "processed": len(table_results),
            "failed": failed_tables,
            "writes_succeeded": writes_succeeded,
            "table_count": writes_succeeded,
            "created_tables": created_tables,
            "tables": table_results,
            "output": final_output,
            "completed": True,
        }

    def run(self, log_queue=None, **kwargs):
        self._set_context(**kwargs)
        primary = super().run(log_queue=log_queue, **kwargs)
        if primary.status == PipelineStatus.COMPLETED:
            result = primary.result if isinstance(primary.result, dict) else {}
            writes_succeeded = int(result.get("writes_succeeded") or 0)
            source_tables_count = len(self.tables) if self.tables else len(iceberg_service.list_tables(self.source_namespace))
            if self.fail_on_zero_writes and writes_succeeded == 0 and source_tables_count > 0:
                if self.fallback_on_ai_failure:
                    self.log("Post-run guard: zero writes detected; attempting fallback transform")
                    try:
                        recovered = self._fallback_run(primary_error="completed_with_zero_writes")
                        rec_result = recovered.result if isinstance(recovered.result, dict) else {}
                        rec_writes = int(rec_result.get("writes_succeeded") or 0)
                        if recovered.status == PipelineStatus.COMPLETED and rec_writes > 0:
                            rec_result["zero_write_guard_recovered"] = True
                            recovered.result = rec_result
                            return recovered
                    except Exception as e:
                        self.log(f"Fallback recovery failed: {e}")
                fail_result = dict(result)
                fail_result["completed"] = False
                fail_result["zero_write_guard"] = True
                return AgentResult(
                    agent_type=self.agent_type,
                    status=PipelineStatus.FAILED,
                    started_at=primary.started_at,
                    completed_at=datetime.utcnow(),
                    result=fail_result,
                    error="Transform completed with zero writes to gold; marking run as failed",
                    logs=self.logs.copy(),
                )
            return primary

        if not self.fallback_on_ai_failure:
            return primary
        try:
            return self._fallback_run(primary_error=primary.error or "")
        except Exception as e:
            self.log(f"Fallback execution failed: {e}")
            return primary


def create_gold_agent(model: Optional[str] = None, human_loop_enabled: bool = False) -> GoldAgent:
    return GoldAgent(model=model, human_loop_enabled=human_loop_enabled)
