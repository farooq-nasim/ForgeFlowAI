from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    approvals_router,
    bronze_router,
    contracts_router,
    gold_router,
    ingest_router,
    mappings_router,
    quality_router,
    silver_router,
    setup_router,
    sources_router,
)
from app.core.config import get_settings
from app.services.repository import get_repo

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(setup_router)
app.include_router(sources_router)
app.include_router(ingest_router)
app.include_router(approvals_router)
app.include_router(bronze_router)
app.include_router(mappings_router)
app.include_router(quality_router)
app.include_router(contracts_router)
app.include_router(silver_router)
app.include_router(gold_router)


@app.get("/health")
def health():
    repo = get_repo()
    try:
        repo.bootstrap()
        db = "ok"
    except Exception as e:
        db = f"error: {e}"
    tenant_settings = repo.get_tenant_settings(settings.default_tenant_id) if db == "ok" else {}
    llm_cfg = tenant_settings.get("llm", {}) if isinstance(tenant_settings.get("llm", {}), dict) else {}
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "db": db,
        "llm_provider": llm_cfg.get("provider", settings.llm_provider),
        "llm_model": llm_cfg.get("model", settings.ollama_model if settings.llm_provider == "ollama" else settings.openai_model),
        "lakehouse_root": settings.lakehouse_root,
    }
