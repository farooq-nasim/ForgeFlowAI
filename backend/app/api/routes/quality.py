"""Quality routes — AI quality agent with policy customization APIs."""
import asyncio
import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.quality_agent import (
    QUALITY_POLICY_TEMPLATES,
    build_quality_policy,
    create_quality_agent,
    run_quality_evaluation_suite,
    validate_quality_policy,
)
from app.config import get_settings
from app.services.database import get_db_service
from app.services.iceberg import get_iceberg_service

router = APIRouter(prefix="/api/v1/quality", tags=["quality"])
iceberg_service = get_iceberg_service()
db_service = get_db_service()
settings = get_settings()


class QualityRunRequest(BaseModel):
    source_namespace: str = "bronze"
    target_namespace: str = "silver"
    tables: Optional[list[str]] = None
    user_prompt: str = "Apply balanced data quality improvements."
    template_name: str = "balanced"
    policy_json: dict = Field(default_factory=dict)
    policy_id: Optional[str] = None
    policy_version: Optional[int] = None
    save_policy: bool = False
    scope_type: str = "project"
    scope_id: str = "default"
    llm_model: Optional[str] = None
    human_loop_enabled: bool = False
    overwrite: bool = True
    recursion_limit: int = Field(default=60, ge=10, le=200)
    force_copy_on_zero_writes: Optional[bool] = None


class PolicyPreviewRequest(BaseModel):
    user_prompt: str
    template_name: str = "balanced"
    policy_json: dict = Field(default_factory=dict)
    table_profile: dict = Field(default_factory=dict)


class PolicySaveRequest(BaseModel):
    scope_type: str = "project"
    scope_id: str = "default"
    template_name: str = "balanced"
    user_prompt: str = ""
    policy_json: dict
    active: bool = True


class EvaluateRequest(BaseModel):
    persist_report: bool = True


@router.get("/templates")
async def list_quality_templates():
    return {"templates": QUALITY_POLICY_TEMPLATES, "total": len(QUALITY_POLICY_TEMPLATES)}


@router.post("/policy/preview")
async def preview_policy(body: PolicyPreviewRequest):
    policy, issues, explanation = build_quality_policy(
        user_prompt=body.user_prompt,
        template_name=body.template_name,
        policy_override=body.policy_json,
        table_profile=body.table_profile,
    )
    return {
        "policy": policy,
        "issues": issues,
        "explanation": explanation,
        "template_name": policy.get("template_name"),
    }


@router.put("/policies/{policy_id}")
async def save_policy(policy_id: str, body: PolicySaveRequest):
    safe, issues = validate_quality_policy(body.policy_json)
    saved = await asyncio.to_thread(
        db_service.save_quality_policy_version,
        policy_id,
        body.scope_type,
        body.scope_id,
        body.template_name,
        body.user_prompt,
        safe,
        body.active,
    )
    return {"saved": saved, "guardrail_issues": issues}


@router.get("/policies")
async def list_policies(
    policy_id: Optional[str] = None,
    scope_type: Optional[str] = None,
    scope_id: Optional[str] = None,
    limit: int = 100,
):
    rows = await asyncio.to_thread(db_service.list_quality_policies, policy_id, scope_type, scope_id, limit)
    return {"policies": rows, "total": len(rows)}


@router.get("/policies/{policy_id}")
async def get_policy(policy_id: str, version: Optional[int] = None):
    row = await asyncio.to_thread(db_service.get_quality_policy, policy_id, version)
    if not row:
        raise HTTPException(404, f"Policy {policy_id!r} not found")
    return row


@router.post("/evaluate")
async def evaluate_quality(body: EvaluateRequest):
    report = run_quality_evaluation_suite()
    if body.persist_report:
        await asyncio.to_thread(
            db_service.save_quality_evaluation,
            report["suite"],
            report["status"],
            report["total"],
            report["passed"],
            report["failed"],
            report,
        )
    return report


@router.get("/evaluations")
async def list_evaluations(limit: int = 20):
    rows = await asyncio.to_thread(db_service.list_quality_evaluations, limit)
    return {"evaluations": rows, "total": len(rows)}


@router.post("/run")
async def run_quality(body: QualityRunRequest):
    policy_override = body.policy_json or {}
    if body.policy_id:
        row = await asyncio.to_thread(db_service.get_quality_policy, body.policy_id, body.policy_version)
        if not row:
            # Allow first-time policy IDs during save-on-run flows.
            if not body.save_policy:
                raise HTTPException(404, f"Policy {body.policy_id!r} not found")
            row = None
        if row:
            stored_policy = row.get("policy")
            if isinstance(stored_policy, str):
                try:
                    stored_policy = json.loads(stored_policy)
                except Exception:
                    stored_policy = {}
            if isinstance(stored_policy, dict):
                merged = dict(stored_policy)
                merged.update(policy_override)
                policy_override = merged

    force_copy_on_zero_writes = (
        bool(body.force_copy_on_zero_writes)
        if body.force_copy_on_zero_writes is not None
        else bool(settings.quality_force_copy_on_zero_writes)
    )
    if bool(settings.quality_strict_ai_only):
        force_copy_on_zero_writes = False

    agent = create_quality_agent(
        model=body.llm_model,
        human_loop_enabled=body.human_loop_enabled,
    )
    stream = agent.run_streaming(
        source_namespace=body.source_namespace,
        target_namespace=body.target_namespace,
        tables=body.tables,
        user_prompt=body.user_prompt,
        template_name=body.template_name,
        policy_override=policy_override,
        policy_id=body.policy_id,
        policy_version=body.policy_version,
        save_policy=body.save_policy,
        scope_type=body.scope_type,
        scope_id=body.scope_id,
        overwrite=body.overwrite,
        recursion_limit=body.recursion_limit,
        force_copy_on_zero_writes=force_copy_on_zero_writes,
    )
    return StreamingResponse(stream, media_type="text/event-stream")


@router.get("/status")
async def quality_status():
    try:
        silver = await asyncio.to_thread(iceberg_service.list_tables, "silver")
        bronze = await asyncio.to_thread(iceberg_service.list_tables, "bronze")
        quarantine = await asyncio.to_thread(iceberg_service.list_tables, "silver_quarantine")
        strict = bool(settings.quality_strict_ai_only)
        fallback_on_ai_failure = bool(settings.quality_fallback_on_ai_failure) and not strict
        force_copy_on_zero_writes = bool(settings.quality_force_copy_on_zero_writes) and not strict
        return {
            "status": "ready",
            "engine": "langgraph_ai_policy_agent",
            "strict_ai_only": strict,
            "fallback_on_ai_failure": fallback_on_ai_failure,
            "fail_on_zero_writes": bool(settings.quality_fail_on_zero_writes),
            "force_copy_on_zero_writes": force_copy_on_zero_writes,
            "bronze_tables": len(bronze),
            "silver_tables": len(silver),
            "quarantine_tables": len(quarantine),
        }
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/runs")
async def quality_runs(limit: int = 50):
    rows = await asyncio.to_thread(db_service.list_agent_runs, "quality", limit)
    return {"runs": rows, "total": len(rows)}


@router.get("/runs/{run_id}/decision-log")
async def quality_run_decision_log(run_id: str):
    rows = await asyncio.to_thread(
        db_service.execute_query,
        "warehouse",
        "SELECT logs, result, error FROM public.agent_runs WHERE id=:id AND agent_type='quality'",
        {"id": run_id},
    )
    if not rows:
        raise HTTPException(404, f"Quality run {run_id!r} not found")
    row = rows[0]

    logs = row.get("logs") or []
    if isinstance(logs, str):
        try:
            logs = json.loads(logs)
        except Exception:
            logs = [logs]

    result = row.get("result")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except Exception:
            result = {"raw": result}

    return {"run_id": run_id, "logs": logs, "result": result, "error": row.get("error")}


@router.get("/profiles")
async def quality_profiles(active_only: bool = True):
    rows = await asyncio.to_thread(db_service.list_quality_policies, None, None, None, 200)
    return {
        "deprecated": True,
        "message": "Rule profiles replaced by AI quality policies. Use /api/v1/quality/templates and /api/v1/quality/policies.",
        "profiles": rows,
        "total": len(rows),
    }


@router.get("/preferences")
async def quality_preferences(scope_type: Optional[str] = None, scope_id: Optional[str] = None):
    rows = await asyncio.to_thread(db_service.list_quality_policies, None, scope_type, scope_id, 200)
    return {
        "deprecated": True,
        "message": "Rule preferences replaced by policy scopes. Use /api/v1/quality/policies with scope_type/scope_id.",
        "preferences": rows,
        "total": len(rows),
    }
