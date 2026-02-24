from .setup import router as setup_router
from .sources import router as sources_router
from .ingest import router as ingest_router
from .approvals import router as approvals_router
from .bronze import router as bronze_router
from .mappings import router as mappings_router
from .quality import router as quality_router
from .contracts import router as contracts_router
from .silver import router as silver_router
from .gold import router as gold_router

__all__ = [
    "setup_router",
    "sources_router",
    "ingest_router",
    "approvals_router",
    "bronze_router",
    "mappings_router",
    "quality_router",
    "contracts_router",
    "silver_router",
    "gold_router",
]
