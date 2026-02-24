from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FlowAI v2"
    app_env: str = "dev"
    app_debug: bool = True
    app_port: int = 8110

    control_db_url: str = "postgresql://postgres:1234@localhost:5432/flowai_v2"

    lakehouse_root: str = "/tmp/flowai_v2/lakehouse"
    bronze_format: str = "delta"

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    llm_timeout_seconds: float = 45.0

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    default_tenant_id: str = "default"
    enable_strict_tenancy: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
