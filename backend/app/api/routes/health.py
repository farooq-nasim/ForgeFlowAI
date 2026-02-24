"""Health and pipeline status routes.

Pipeline status reads layer statistics from the Iceberg lakehouse — the single
source of truth for all Bronze / Silver / Gold data.  PostgreSQL is queried
only for its own health, never for data counts.
"""
from fastapi import APIRouter
from app.services.database import get_db_service
from app.services.iceberg import get_iceberg_service
from app.services.llm import test_ollama
from app.models.schemas import DataLayer, LayerStats, TableInfo

router          = APIRouter(tags=["health"])
db_service      = get_db_service()
iceberg_service = get_iceberg_service()


@router.get("/health")
async def health():
    db_status      = db_service.test_connection("warehouse")
    iceberg_status = iceberg_service.test_connection()
    ollama_status  = test_ollama()
    healthy = db_status["status"] == "connected"
    return {
        "status":       "healthy" if healthy else "degraded",
        "warehouse_db": db_status,
        "iceberg":      iceberg_status,
        "ollama":       ollama_status,
    }


@router.get("/api/v1/pipeline/status")
async def pipeline_status():
    """Return row counts and table lists for Bronze / Silver / Gold layers.

    All counts come from the Iceberg lakehouse (Parquet files), never from
    PostgreSQL relational tables.
    """
    try:
        def _layer(namespace: str, layer: DataLayer) -> LayerStats:
            ice_tables = iceberg_service.list_tables(namespace)
            tables = []
            total  = 0
            for t in ice_tables:
                rc = t.get("row_count") or 0
                total += rc
                tables.append(TableInfo(
                    name=t["name"],
                    schema_name=namespace,
                    namespace=namespace,
                    row_count=rc,
                    columns=t.get("columns", []),
                    source="iceberg",
                ))
            return LayerStats(
                layer=layer,
                table_count=len(tables),
                total_rows=total,
                tables=tables,
            )

        bronze = _layer("bronze", DataLayer.BRONZE)
        silver = _layer("silver", DataLayer.SILVER)
        gold   = _layer("gold",   DataLayer.GOLD)
        return {"status": "ok", "bronze": bronze, "silver": silver, "gold": gold}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/api/v1/ollama/models")
async def list_models():
    from app.services.llm import list_ollama_models
    return {"models": list_ollama_models()}
