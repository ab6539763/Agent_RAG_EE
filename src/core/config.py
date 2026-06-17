"""Application configuration loaded from environment variables via pydantic-settings."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class AppEnv(StrEnum):
    """Application deployment environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Central configuration for the Agent Platform.

    All values are loaded from environment variables or a ``.env`` file.
    Infrastructure adapters receive a ``Settings`` instance via dependency
    injection rather than reading env vars directly.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "agent-platform"
    app_env: AppEnv = AppEnv.DEVELOPMENT
    debug: bool = False
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_prefix: str = "/v1"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"],
    )

    # Security
    secret_key: str = Field(
        default="dev-secret-key-change-in-production-32chars",
        min_length=32,
    )
    api_key_header: str = "X-API-Key"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    allowed_api_keys: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["dev-local-key"],
    )

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agent_platform"
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_session_ttl: int = 86400

    # LLM
    llm_default_model: str = "openai/gpt-4o-mini"
    llm_embedding_model: str = "openai/text-embedding-3-small"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    vllm_api_base: str | None = None

    # LLM Resilience
    llm_retry_max_attempts: int = 3
    llm_retry_base_delay: float = 1.0
    llm_circuit_breaker_threshold: int = 5
    llm_circuit_breaker_timeout: int = 60

    # Agent
    agent_default_type: str = "react"
    agent_max_iterations: int = 15
    agent_short_term_memory_turns: int = 20
    agent_compress_threshold: int = 15

    # RAG
    rag_chunk_size: int = 512
    rag_chunk_overlap: int = 64
    rag_vector_top_k: int = 20
    rag_bm25_top_k: int = 20
    rag_rerank_top_k: int = 5
    embedding_dimension: int = 1536

    # Task Queue
    arq_redis_url: str = "redis://localhost:6379/1"
    arq_max_jobs: int = 10
    arq_job_timeout: int = 3600

    # Observability
    otel_enabled: bool = False
    otel_service_name: str = "agent-platform"
    otel_exporter_endpoint: str = "http://localhost:4317"
    prometheus_enabled: bool = True

    @field_validator("cors_origins", "allowed_api_keys", mode="before")
    @classmethod
    def parse_list_from_str(cls, value: object) -> list[str]:
        """Parse comma-separated or JSON list strings into Python lists."""
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("["):
                import json

                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return value
        return []

    @model_validator(mode="after")
    def validate_production_settings(self) -> Self:
        """Enforce stricter defaults in production."""
        if self.app_env == AppEnv.PRODUCTION:
            if self.debug:
                msg = "debug must be False in production"
                raise ValueError(msg)
            if self.secret_key == "change-me-to-a-random-secret-key":
                msg = "secret_key must be changed in production"
                raise ValueError(msg)
        return self

    @property
    def is_development(self) -> bool:
        """Return True when running in development mode."""
        return self.app_env == AppEnv.DEVELOPMENT


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton for dependency injection."""
    return Settings()
