from typing import Any

import httpx
from fastapi import APIRouter

from app.core.config import get_settings
from app.models.api import APIResponse, BootstrapRequest, SetupConfigRequest, SetupValidateRequest, TenantMergeRequest
from app.models.domain import Tenant
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/setup", tags=["setup"])
settings = get_settings()


def _default_setup_config() -> dict:
    return {
        "scope": {
            "domain_id": "default",
            "domain_name": "Default Domain",
            "active_domain_id": "default",
            "domains": [{"domain_id": "default", "domain_name": "Default Domain"}],
        },
        "llm": {
            "provider": settings.llm_provider,
            "model": settings.ollama_model if settings.llm_provider == "ollama" else settings.openai_model,
            "temperature": 0.1,
            "ollama_base_url": settings.ollama_base_url,
            "openai_api_key": settings.openai_api_key,
            "openai_base_url": "https://api.openai.com/v1",
            "openai_compatible_base_url": "",
            "openai_compatible_api_key": "",
        },
        "lakehouse": {
            "mode": "on_prem",
            "warehouse_path": f"{settings.lakehouse_root}/warehouse",
            "catalog_path": f"{settings.lakehouse_root}/catalog/pyiceberg_catalog",
            "catalog_name": "default",
            "object_store": "local",
            "s3_bucket": "",
            "s3_region": "",
            "s3_endpoint": "",
        },
        "agent_models": {
            "ingest": {"provider": "", "model": ""},
            "quality": {"provider": "", "model": ""},
            "transform": {"provider": "", "model": ""},
            "gold": {"provider": "", "model": ""},
        },
        "privacy": {
            "bronze_pii_phi_mode": "off",
            "mask_strategy": "partial",
            "detect_with_llm": False,
            "pii_confidence_threshold": 0.85,
        },
    }


@router.post("/bootstrap", response_model=APIResponse)
def bootstrap(req: BootstrapRequest):
    repo = get_repo()
    repo.bootstrap()
    tenant = repo.get_tenant(req.tenant_id)
    if tenant:
        merged_settings = tenant.get("settings") if isinstance(tenant.get("settings"), dict) else {}
        if not merged_settings:
            merged_settings = _default_setup_config()
        repo.create_tenant(Tenant(tenant_id=req.tenant_id, name=req.tenant_name, settings=merged_settings))
    else:
        repo.create_tenant(Tenant(tenant_id=req.tenant_id, name=req.tenant_name, settings=_default_setup_config()))
    return APIResponse(success=True, message="bootstrap complete", data={"tenant_id": req.tenant_id})


@router.get("/tenants", response_model=APIResponse)
def list_tenants():
    repo = get_repo()
    repo.bootstrap()
    tenants = repo.list_tenants()
    return APIResponse(
        success=True,
        message="ok",
        data={
            "count": len(tenants),
            "items": [
                {
                    "tenant_id": str(t.get("tenant_id") or "default"),
                    "tenant_name": str(t.get("name") or t.get("tenant_id") or "default"),
                }
                for t in tenants
            ],
        },
    )


@router.get("/config", response_model=APIResponse)
def get_setup_config(tenant_id: str = "default"):
    repo = get_repo()
    repo.bootstrap()
    tenant = repo.get_tenant(tenant_id)
    settings_payload = repo.get_tenant_settings(tenant_id)
    defaults = _default_setup_config()
    if not settings_payload:
        repo.create_tenant(Tenant(tenant_id=tenant_id, name=tenant_id, settings=defaults))
        settings_payload = defaults
    else:
        merged = defaults
        merged.update({k: v for k, v in settings_payload.items() if isinstance(v, dict) or isinstance(v, (str, int, float, bool, list))})
        if isinstance(settings_payload.get("llm"), dict):
            merged["llm"].update(settings_payload["llm"])
        if isinstance(settings_payload.get("lakehouse"), dict):
            merged["lakehouse"].update(settings_payload["lakehouse"])
        if isinstance(settings_payload.get("agent_models"), dict):
            merged["agent_models"].update(settings_payload["agent_models"])
        if isinstance(settings_payload.get("scope"), dict):
            merged["scope"].update(settings_payload["scope"])
        if isinstance(settings_payload.get("privacy"), dict):
            merged["privacy"].update(settings_payload["privacy"])
        settings_payload = merged
    tenant_name = str((tenant or {}).get("name") or tenant_id)
    return APIResponse(success=True, message="ok", data={"tenant_id": tenant_id, "tenant_name": tenant_name, "config": settings_payload})


@router.post("/config", response_model=APIResponse)
def save_setup_config(req: SetupConfigRequest):
    repo = get_repo()
    repo.bootstrap()
    merged = _default_setup_config()
    if isinstance(req.config.get("llm"), dict):
        merged["llm"].update(req.config["llm"])
    if isinstance(req.config.get("lakehouse"), dict):
        merged["lakehouse"].update(req.config["lakehouse"])
    if isinstance(req.config.get("agent_models"), dict):
        merged["agent_models"].update(req.config["agent_models"])
    if isinstance(req.config.get("scope"), dict):
        merged["scope"].update(req.config["scope"])
    if isinstance(req.config.get("privacy"), dict):
        merged["privacy"].update(req.config["privacy"])
    saved = repo.update_tenant_settings(req.tenant_id, merged)
    return APIResponse(success=True, message="setup saved", data={"tenant_id": req.tenant_id, "config": saved})


@router.post("/validate", response_model=APIResponse)
def validate_setup(req: SetupValidateRequest):
    cfg = req.config or {}
    llm_cfg = cfg.get("llm", {}) if isinstance(cfg.get("llm", {}), dict) else {}
    provider = str(llm_cfg.get("provider", "ollama")).lower()
    details: list[str] = []
    checks: dict[str, Any] = {"provider": provider, "ok": True, "details": details}

    try:
        if provider == "ollama":
            base_url = str(llm_cfg.get("ollama_base_url", settings.ollama_base_url)).rstrip("/")
            with httpx.Client(timeout=8.0) as client:
                r = client.get(f"{base_url}/api/tags")
                r.raise_for_status()
            details.append("Ollama reachable")
        elif provider == "openai":
            if not llm_cfg.get("openai_api_key"):
                checks["ok"] = False
                details.append("Missing OpenAI API key")
            else:
                details.append("OpenAI key configured")
        elif provider == "openai_compatible":
            if not llm_cfg.get("openai_compatible_api_key"):
                checks["ok"] = False
                details.append("Missing OpenAI-compatible API key")
            if not llm_cfg.get("openai_compatible_base_url"):
                checks["ok"] = False
                details.append("Missing OpenAI-compatible base URL")
            if checks["ok"]:
                details.append("OpenAI-compatible provider configured")
        else:
            checks["ok"] = False
            details.append(f"Unsupported provider: {provider}")
    except Exception as e:
        checks["ok"] = False
        details.append(f"Validation failed: {e}")

    return APIResponse(success=bool(checks["ok"]), message="validation complete", data=checks)


@router.post("/tenants/merge", response_model=APIResponse)
def merge_tenants(req: TenantMergeRequest):
    repo = get_repo()
    repo.bootstrap()
    merged = repo.merge_tenants(
        source_tenant_id=req.source_tenant_id,
        target_tenant_id=req.target_tenant_id,
        target_tenant_name=req.target_tenant_name,
        delete_source=bool(req.delete_source),
    )
    return APIResponse(success=True, message="tenants merged", data=merged)
