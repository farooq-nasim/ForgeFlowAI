"""Project setup routes (lakehouse + LLM configuration)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.database import get_db_service
from app.services.llm import list_ollama_models, test_ollama

router = APIRouter(prefix="/api/v1/setup", tags=["setup"])
settings = get_settings()
db_service = get_db_service()


class LLMConfigPayload(BaseModel):
    provider: str = "ollama"  # ollama | openai | anthropic | azure_openai
    model: str = ""
    ollama_base_url: Optional[str] = None
    temperature: Optional[float] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    azure_openai_api_key: Optional[str] = None
    azure_openai_endpoint: Optional[str] = None
    azure_openai_api_version: Optional[str] = None


class LakehouseConfigPayload(BaseModel):
    mode: str = "on_prem"  # on_prem | cloud
    warehouse_path: str = ""
    catalog_path: str = ""
    catalog_name: str = "default"
    object_store: str = "local"  # local | s3 | adls | gcs
    s3_bucket: Optional[str] = None
    s3_region: Optional[str] = None
    s3_access_key_id: Optional[str] = None
    s3_secret_access_key: Optional[str] = None
    s3_endpoint_url: Optional[str] = None


class SetupConfigPayload(BaseModel):
    project_name: str = "MeridianFlowAI"
    llm: LLMConfigPayload = Field(default_factory=LLMConfigPayload)
    lakehouse: LakehouseConfigPayload = Field(default_factory=LakehouseConfigPayload)
    notes: dict[str, Any] = Field(default_factory=dict)


def _default_config() -> dict[str, Any]:
    return {
        "project_name": settings.app_name,
        "llm": {
            "provider": "ollama",
            "model": settings.ollama_model,
            "ollama_base_url": settings.ollama_base_url,
            "temperature": settings.ollama_temperature,
            "openai_api_key": None,
            "anthropic_api_key": None,
            "azure_openai_api_key": None,
            "azure_openai_endpoint": None,
            "azure_openai_api_version": None,
        },
        "lakehouse": {
            "mode": "on_prem",
            "warehouse_path": settings.iceberg_warehouse,
            "catalog_path": settings.iceberg_catalog,
            "catalog_name": settings.iceberg_catalog_name,
            "object_store": "local",
            "s3_bucket": None,
            "s3_region": None,
            "s3_access_key_id": None,
            "s3_secret_access_key": None,
            "s3_endpoint_url": None,
        },
        "notes": {},
    }


@router.get("/config")
async def get_setup_config():
    stored = db_service.get_app_setup_config()
    merged = _default_config()
    merged.update({k: v for k, v in stored.items() if k not in {"llm", "lakehouse"}})
    merged["llm"] = {**merged["llm"], **(stored.get("llm") or {})}
    merged["lakehouse"] = {**merged["lakehouse"], **(stored.get("lakehouse") or {})}
    return {
        "config": merged,
        "providers": ["ollama", "openai", "anthropic", "azure_openai"],
        "ollama_models": list_ollama_models(),
    }


@router.put("/config")
async def save_setup_config(body: SetupConfigPayload):
    payload = body.model_dump()
    db_service.upsert_app_setup_config(payload)
    return {
        "ok": True,
        "message": "setup configuration saved",
        "config": payload,
    }


@router.post("/validate")
async def validate_setup_config(body: SetupConfigPayload):
    cfg = body.model_dump()
    lake = cfg.get("lakehouse", {})
    llm = cfg.get("llm", {})

    checks: dict[str, Any] = {
        "warehouse_path_exists": False,
        "catalog_parent_exists": False,
        "ollama": None,
        "llm_credentials_present": True,
        "storage_credentials_present": True,
    }

    wh = Path(str(lake.get("warehouse_path") or "")).expanduser()
    cp = Path(str(lake.get("catalog_path") or "")).expanduser()
    checks["warehouse_path_exists"] = wh.exists()
    checks["catalog_parent_exists"] = cp.parent.exists()

    if llm.get("provider") == "ollama":
        checks["ollama"] = test_ollama()
    elif llm.get("provider") == "openai":
        checks["llm_credentials_present"] = bool(llm.get("openai_api_key"))
    elif llm.get("provider") == "anthropic":
        checks["llm_credentials_present"] = bool(llm.get("anthropic_api_key"))
    elif llm.get("provider") == "azure_openai":
        checks["llm_credentials_present"] = bool(llm.get("azure_openai_api_key") and llm.get("azure_openai_endpoint"))

    if lake.get("object_store") == "s3":
        checks["storage_credentials_present"] = bool(
            lake.get("s3_bucket") and lake.get("s3_region") and lake.get("s3_access_key_id") and lake.get("s3_secret_access_key")
        )

    ready = bool(
        checks["warehouse_path_exists"]
        and checks["catalog_parent_exists"]
        and checks["llm_credentials_present"]
        and checks["storage_credentials_present"]
    )
    return {
        "ok": ready,
        "checks": checks,
    }
