from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    internal_api_key: str = Field(..., min_length=1, validation_alias="INTERNAL_API_KEY")
    log_level: str = Field(default="info", validation_alias="LOG_LEVEL")
    port: int = Field(default=8000, ge=1, le=65535, validation_alias="PORT")

    @field_validator("internal_api_key")
    @classmethod
    def validate_internal_api_key(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("INTERNAL_API_KEY must be set and non-empty")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings, validating required env vars."""
    return Settings()
