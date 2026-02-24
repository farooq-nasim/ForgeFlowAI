from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.repository import get_repo

settings = get_settings()


class LLMProvider(ABC):
    @abstractmethod
    def complete_json(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> dict[str, Any]:
        raise NotImplementedError


class OllamaProvider(LLMProvider):
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def complete_json(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": "json",
            "stream": False,
        }
        timeout = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            content = data.get("message", {}).get("content", "{}")
            try:
                import json
                return json.loads(content)
            except Exception:
                return {"raw": content}


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str, base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def complete_json(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> dict[str, Any]:
        if not self.api_key:
            return {
                "error": "OPENAI_API_KEY not configured",
                "provider": "openai",
                "model": self.model,
            }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        timeout = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content")) or "{}"
            try:
                import json
                return json.loads(content)
            except Exception:
                return {"raw": content}


class LLMService:
    def __init__(self):
        self.repo = get_repo()

    def _resolve_runtime(self, tenant_id: str, agent_name: str | None = None) -> dict[str, Any]:
        cfg = self.repo.get_tenant_settings(tenant_id) if tenant_id else {}
        llm_cfg = cfg.get("llm", {}) if isinstance(cfg.get("llm", {}), dict) else {}
        agent_models = cfg.get("agent_models", {}) if isinstance(cfg.get("agent_models", {}), dict) else {}

        provider = str(llm_cfg.get("provider", settings.llm_provider)).lower()
        model = str(llm_cfg.get("model", settings.ollama_model if provider == "ollama" else settings.openai_model))
        if agent_name and isinstance(agent_models.get(agent_name), dict):
            am = agent_models[agent_name]
            if am.get("provider"):
                provider = str(am.get("provider")).lower()
            if am.get("model"):
                model = str(am.get("model"))

        return {
            "provider": provider,
            "model": model,
            "ollama_base_url": str(llm_cfg.get("ollama_base_url", settings.ollama_base_url)),
            "openai_api_key": str(llm_cfg.get("openai_api_key", settings.openai_api_key)),
            "openai_base_url": str(llm_cfg.get("openai_base_url", "https://api.openai.com/v1")),
            "openai_compatible_api_key": str(llm_cfg.get("openai_compatible_api_key", "")),
            "openai_compatible_base_url": str(llm_cfg.get("openai_compatible_base_url", "")),
        }

    def _make_provider(self, runtime: dict[str, Any]) -> LLMProvider:
        provider_name = str(runtime.get("provider", "ollama") or "ollama").strip().lower()
        model = str(runtime.get("model") or (settings.ollama_model if provider_name == "ollama" else settings.openai_model))
        if provider_name == "openai":
            return OpenAIProvider(
                str(runtime.get("openai_api_key", "") or ""),
                model,
                str(runtime.get("openai_base_url", "https://api.openai.com/v1") or "https://api.openai.com/v1"),
            )
        if provider_name == "openai_compatible":
            return OpenAIProvider(
                str(runtime.get("openai_compatible_api_key", "") or ""),
                model,
                str(runtime.get("openai_compatible_base_url", "") or ""),
            )
        return OllamaProvider(str(runtime.get("ollama_base_url", settings.ollama_base_url) or settings.ollama_base_url), model)

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float | None = None,
        tenant_id: str = "default",
        agent_name: str | None = None,
    ) -> dict[str, Any]:
        runtime = self._resolve_runtime(tenant_id, agent_name=agent_name)
        primary = self._make_provider(runtime)
        fallback = self._make_provider({"provider": "ollama", "model": settings.ollama_model, "ollama_base_url": settings.ollama_base_url}) if runtime.get("provider") != "ollama" else None
        meta: dict[str, Any] = {
            "primary_provider": runtime.get("provider"),
            "primary_model": runtime.get("model"),
            "provider_used": runtime.get("provider"),
            "model_used": runtime.get("model"),
            "fallback_used": False,
            "agent_name": agent_name or "",
        }
        try:
            result = primary.complete_json(system_prompt, user_prompt, timeout_seconds=timeout_seconds)
            return _attach_meta(result, meta)
        except Exception as e:
            if fallback is not None:
                try:
                    result = fallback.complete_json(system_prompt, user_prompt, timeout_seconds=timeout_seconds)
                    meta["provider_used"] = "ollama"
                    meta["model_used"] = settings.ollama_model
                    meta["fallback_used"] = True
                    meta["primary_error"] = str(e)
                    return _attach_meta(result, meta)
                except Exception as e2:
                    meta["fallback_used"] = True
                    meta["primary_error"] = str(e)
                    meta["fallback_error"] = str(e2)
                    return _attach_meta({"error": f"primary+fallback failed: {e}; {e2}"}, meta)
            meta["primary_error"] = str(e)
            return _attach_meta({"error": str(e)}, meta)


def get_llm_service() -> LLMService:
    return LLMService()


def _attach_meta(result: Any, meta: dict[str, Any]) -> dict[str, Any]:
    if isinstance(result, dict):
        payload = dict(result)
        payload["_llm_meta"] = meta
        return payload
    return {"raw": result, "_llm_meta": meta}
