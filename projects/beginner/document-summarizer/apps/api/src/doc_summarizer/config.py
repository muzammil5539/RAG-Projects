"""Application configuration via pydantic-settings.

All values come from environment variables (or `.env` in development).
Real secrets must never be committed; see `.env.example`.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Runtime
    environment: Environment = "development"
    debug: bool = True
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8001
    api_base_url: str = "http://localhost:8001"
    cors_origins: str = "http://localhost:3000"

    # Auth
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # Database
    database_url: PostgresDsn
    database_url_sync: PostgresDsn
    postgres_user: str = "docsum"
    postgres_password: str = "docsum"
    postgres_db: str = "docsum"

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    # Chroma
    chroma_host: str = "chromadb"
    chroma_port: int = 8000

    # LLMs
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    default_intermediate_model: str = "gpt-4o-mini"
    default_final_model: str = "gpt-4o"
    default_embedding_model: str = "text-embedding-3-small"
    zero_data_retention: bool = True

    # Budget guards
    max_tokens_per_request: int = 12000
    max_requests_per_user_per_day: int = 100
    max_cost_per_user_per_day_usd: float = 5.00
    max_doc_bytes: int = 52_428_800  # 50 MB
    max_chunks_per_doc: int = 2000

    # Retention
    retention_weeks: int = 12

    # Observability
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "document-summarizer"
    sentry_dsn: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def retention_days(self) -> int:
        return self.retention_weeks * 7


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
