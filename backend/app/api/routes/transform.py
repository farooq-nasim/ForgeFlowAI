"""Transform routes — AI Gold agent for Silver->Gold via SSE."""
import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.gold_agent import create_gold_agent
from app.config import get_settings
from app.services.iceberg import get_iceberg_service

router = APIRouter(prefix="/api/v1/transform", tags=["transform"])
iceberg_service = get_iceberg_service()
settings = get_settings()


class TransformRunRequest(BaseModel):
    source_namespace: str = "silver"
    target_namespace: str = "gold"
    tables: Optional[list[str]] = None
    user_prompt: str = (
        "Create useful analytics-ready Gold outputs. "
        "If possible, build group aggregates with meaningful dimensions and metrics."
    )
    llm_model: Optional[str] = None
    human_loop_enabled: bool = False
    overwrite: bool = True
    recursion_limit: int = Field(default=60, ge=10, le=200)


@router.post("/run")
async def run_transform(body: TransformRunRequest):
    agent = create_gold_agent(
        model=body.llm_model,
        human_loop_enabled=body.human_loop_enabled,
    )
    stream = agent.run_streaming(
        source_namespace=body.source_namespace,
        target_namespace=body.target_namespace,
        tables=body.tables,
        user_prompt=body.user_prompt,
        overwrite=body.overwrite,
        recursion_limit=body.recursion_limit,
    )
    return StreamingResponse(stream, media_type="text/event-stream")


@router.get("/status")
async def transform_status():
    try:
        silver = await asyncio.to_thread(iceberg_service.list_tables, "silver")
        gold = await asyncio.to_thread(iceberg_service.list_tables, "gold")
        return {
            "status": "ready",
            "engine": "langgraph_ai_gold_agent",
            "strict_ai_only": bool(settings.gold_strict_ai_only),
            "fallback_on_ai_failure": bool(settings.gold_fallback_on_ai_failure) and not bool(settings.gold_strict_ai_only),
            "fail_on_zero_writes": bool(settings.gold_fail_on_zero_writes),
            "silver_tables": len(silver),
            "gold_tables": len(gold),
        }
    except Exception as e:
        raise HTTPException(500, str(e))
