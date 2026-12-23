from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    internal_api_key: str = Field(..., min_length=1, validation_alias="INTERNAL_API_KEY")
    database_url: str | None = Field(default=None, validation_alias="DATABASE_URL")
    model_cache_dir: str = Field(default="/models", validation_alias="MODEL_CACHE_DIR")
    embedding_model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        validation_alias="EMBEDDING_MODEL_NAME",
    )
    ollama_base_url: str = Field(
        default="http://host.docker.internal:11434",
        validation_alias="OLLAMA_BASE_URL",
    )
    ollama_model: str = Field(default="qwen2.5:1.5b", validation_alias="OLLAMA_MODEL")
    ollama_timeout_seconds: int = Field(
        default=120,
        ge=1,
        le=600,
        validation_alias="OLLAMA_TIMEOUT_SECONDS",
    )
    rag_top_k: int = Field(default=5, ge=1, le=50, validation_alias="RAG_TOP_K")
    rag_min_similarity: float = Field(
        default=0.25,
        ge=-1.0,
        le=1.0,
        validation_alias="RAG_MIN_SIMILARITY",
    )
    redis_url: str = Field(default="redis://redis:6379/0", validation_alias="REDIS_URL")
    ai_queue_mode: str = Field(default="redis", validation_alias="AI_QUEUE_MODE")
    log_level: str = Field(default="info", validation_alias="LOG_LEVEL")
    port: int = Field(default=8000, ge=1, le=65535, validation_alias="PORT")

    @field_validator("internal_api_key")
    @classmethod
    def validate_internal_api_key(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("INTERNAL_API_KEY must be set and non-empty")
        return value

    def require_database_url(self) -> str:
        if not self.database_url or not self.database_url.strip():
            raise RuntimeError("DATABASE_URL must be set for database operations")
        return self.database_url.strip()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings, validating required env vars."""
    return Settings()
