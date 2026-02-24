"""Application configuration for MeridianFlowAI."""
import os
from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# Lakehouse root — absolute path to the shared lakehouse (data lives here, not in project dir)
LAKEHOUSE_ROOT = "/Users/fnasim/AgenticFlow/MeridianFlowAI/lakehouse"


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    app_name: str = "MeridianFlowAI"
    app_version: str = "0.1.0"
    debug: bool = True

    # ── API ────────────────────────────────────────────────────────────────────
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3000",
        "http://localhost:8080",
    ]

    # ── Primary Warehouse DB (PostgreSQL) ──────────────────────────────────────
    # Stores: metadata catalog, business glossary, agent run history,
    #         model registry, approval queue, bronze/silver/gold relational copies
    warehouse_db_url: str = "postgresql://postgres:1234@localhost:5432/meridianflowai"

    # ── Source Databases (configured by user at runtime) ──────────────────────
    # Additional source DB URLs are stored in the warehouse DB (source_connections table)
    # and loaded dynamically. These are default/demo sources.
    south_health_db_url: Optional[str] = "postgresql://postgres:1234@localhost:5432/south_health"
    north_health_db_url: Optional[str] = "postgresql://postgres:1234@localhost:5432/north_health"
    west_health_db_url: Optional[str] = "postgresql://postgres:1234@localhost:5432/west_health"

    # ── Iceberg Lakehouse ──────────────────────────────────────────────────────
    iceberg_warehouse: str = os.path.join(LAKEHOUSE_ROOT, "warehouse")
    iceberg_catalog: str = os.path.join(LAKEHOUSE_ROOT, "catalog", "pyiceberg_catalog.db")
    iceberg_catalog_name: str = "default"
    iceberg_file_io_impl: str = "pyiceberg.io.fsspec.FsspecFileIO"

    # ── Ollama (Local LLM) ─────────────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    # qwen2.5:7b is used because qwen2.5-coder:7b does not support tool-calling via Ollama API.
    # qwen2.5:7b has native tool_calls support and works correctly with LangGraph bind_tools().
    ollama_model: str = "qwen2.5:7b"
    ollama_temperature: float = 0.1

    # ── Agent Settings ─────────────────────────────────────────────────────────
    agent_recursion_limit: int = 50
    human_loop_timeout_seconds: int = 300
    human_loop_poll_interval: int = 2
    quality_strict_ai_only: bool = True
    quality_fallback_on_ai_failure: bool = True
    quality_fail_on_zero_writes: bool = True
    quality_force_copy_on_zero_writes: bool = True
    gold_strict_ai_only: bool = True
    gold_fallback_on_ai_failure: bool = False
    gold_fail_on_zero_writes: bool = True

    # ── Human-in-the-Loop ─────────────────────────────────────────────────────
    human_loop_api_url: str = "http://localhost:8010/api/v1/human-loop"

    @property
    def demo_source_databases(self) -> dict[str, str]:
        """Return demo source database URLs (non-null only)."""
        sources = {}
        if self.south_health_db_url:
            sources["south_health"] = self.south_health_db_url
        if self.north_health_db_url:
            sources["north_health"] = self.north_health_db_url
        if self.west_health_db_url:
            sources["west_health"] = self.west_health_db_url
        return sources


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
