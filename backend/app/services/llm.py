"""LLM service wrapper for MeridianFlowAI (Ollama via LangChain)."""
import logging
from typing import Optional

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def get_llm(model: Optional[str] = None, temperature: Optional[float] = None):
    """Create a ChatOllama instance with the configured (or overridden) model."""
    from langchain_ollama import ChatOllama
    return ChatOllama(
        model=model or settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=temperature if temperature is not None else settings.ollama_temperature,
    )


def test_ollama() -> dict:
    """Quick connectivity test against Ollama."""
    import httpx
    try:
        resp = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=5.0)
        models = [m["name"] for m in resp.json().get("models", [])]
        return {
            "status": "connected",
            "base_url": settings.ollama_base_url,
            "available_models": models,
            "configured_model": settings.ollama_model,
            "model_available": settings.ollama_model in models,
        }
    except Exception as e:
        return {"status": "failed", "message": str(e)}


def list_ollama_models() -> list[str]:
    """Return list of locally available Ollama model names."""
    import httpx
    try:
        resp = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=5.0)
        return [m["name"] for m in resp.json().get("models", [])]
    except Exception:
        return []
