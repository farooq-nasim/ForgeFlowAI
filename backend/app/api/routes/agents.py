"""Agent history and status routes."""
from fastapi import APIRouter
from app.services.database import get_db_service
from app.services.llm import list_ollama_models
from app.config import get_settings

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])
db_service = get_db_service()
settings = get_settings()

AGENT_REGISTRY = [
    {"type": "ingest",    "name": "Ingest Agent",    "status": "ready",       "endpoint": "/api/v1/ingest/run"},
    {"type": "quality",   "name": "Quality Agent",   "status": "ready",       "endpoint": "/api/v1/quality/run"},
    {"type": "transform", "name": "Gold Agent",      "status": "ready",       "endpoint": "/api/v1/transform/run"},
    {"type": "ml",        "name": "ML Agent",        "status": "coming_soon", "endpoint": "/api/v1/ml/train"},
    {"type": "analytics", "name": "Analytics Agent", "status": "coming_soon", "endpoint": "/api/v1/analytics/query"},
    {"type": "validator", "name": "Validator Agent", "status": "coming_soon", "endpoint": "/api/v1/validator/run"},
]


@router.get("")
async def list_agents():
    """List all available agents with their status."""
    models = list_ollama_models()
    return {
        "agents": AGENT_REGISTRY,
        "default_model": settings.ollama_model,
        "available_models": models,
    }


@router.get("/runs")
async def all_runs(limit: int = 50):
    """Get all recent agent runs across all agent types."""
    runs = db_service.list_agent_runs(limit=limit)
    return {"runs": runs, "total": len(runs)}


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    rows = db_service.execute_query("warehouse", "SELECT * FROM public.agent_runs WHERE id=:id", {"id": run_id})
    if not rows:
        from fastapi import HTTPException
        raise HTTPException(404, "Run not found")
    return rows[0]
