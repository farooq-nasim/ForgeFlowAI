"""Stub routes for agents not yet implemented."""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
import json

router = APIRouter(tags=["stubs"])
COMING_SOON = {"status": "coming_soon", "message": "This agent is being built. Check back soon!"}


async def _coming_soon_stream():
    yield f"data: {json.dumps({'event':'error','msg':'This agent is not yet implemented','pct':0})}\n\n"


@router.get("/api/v1/ml/status")
@router.post("/api/v1/ml/train")
@router.post("/api/v1/ml/predict")
async def ml_stub():
    return COMING_SOON


@router.get("/api/v1/analytics/status")
@router.post("/api/v1/analytics/query")
async def analytics_stub():
    return COMING_SOON


@router.get("/api/v1/validator/status")
@router.post("/api/v1/validator/run")
async def validator_stub():
    return COMING_SOON
