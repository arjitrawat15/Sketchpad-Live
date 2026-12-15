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
