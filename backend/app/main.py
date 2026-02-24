"""FastAPI application entry point for MeridianFlowAI."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import agents, health, human_loop, ingest, quality, setup, sources, stubs, transform
from app.config import get_settings
from app.services.database import get_db_service
from app.services.iceberg import get_iceberg_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)s  %(levelname)s  %(message)s",
)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("━━━━━━ MeridianFlowAI starting ━━━━━━")

    # Initialise warehouse (idempotent DDL)
    db_service = get_db_service()
    try:
        db_service.initialise_warehouse()
        db_service.ensure_core_tables()
        db_service.ensure_quality_agent_tables()
        status = db_service.test_connection("warehouse")
        logger.info(f"Warehouse DB: {status['status']} — {settings.warehouse_db_url.split('@')[-1]}")
    except Exception as e:
        logger.error(f"Warehouse init failed: {e}")

    # Test Iceberg catalog
    iceberg = get_iceberg_service()
    try:
        ic_status = iceberg.test_connection()
        logger.info(f"Iceberg: {ic_status['status']} — namespaces: {ic_status.get('namespaces', [])}")
        for ns in ["bronze", "silver", "gold"]:
            iceberg.ensure_namespace(ns)
    except Exception as e:
        logger.warning(f"Iceberg not available: {e}")

    # Register demo source engines
    for name, url in settings.demo_source_databases.items():
        try:
            db_service.add_dynamic_engine(name, url)
            logger.info(f"Registered demo source: {name}")
        except Exception:
            pass

    logger.info("━━━━━━ MeridianFlowAI ready ━━━━━━")
    yield
    logger.info("━━━━━━ MeridianFlowAI shutting down ━━━━━━")


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
## MeridianFlowAI — Agentic Healthcare Data Platform

Local-first, AI-powered medallion lakehouse for healthcare data.

### Agents
- **Ingest Agent** — discovers and ingests source DB tables into Bronze layer
- **Quality Agent** — LangGraph AI agent for prompt-driven quality into Silver layer
- **Gold Agent** *(coming soon)* — creates dimensional models and ML features
- **ML Agent** *(coming soon)* — autonomous model training and prediction
- **Analytics Agent** *(coming soon)* — natural language to charts
- **Validator Agent** *(coming soon)* — PASSED/FAILED pipeline validation

### Storage
- **PyIceberg** lakehouse at `/Users/fnasim/lakehouse`
- **PostgreSQL** warehouse for metadata, glossary, agent history
    """,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ───────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────

app.include_router(health.router)
app.include_router(setup.router)
app.include_router(sources.router)
app.include_router(ingest.router)
app.include_router(quality.router)
app.include_router(transform.router)
app.include_router(agents.router)
app.include_router(human_loop.router)
app.include_router(stubs.router)


# ── Root ───────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name":    settings.app_name,
        "version": settings.app_version,
        "status":  "running",
        "docs":    "/docs",
        "api":     settings.api_prefix,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8010, reload=settings.debug)
