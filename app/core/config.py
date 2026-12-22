"""Application settings loaded from environment variables (and an optional .env file)."""

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET = "dev-only-insecure-secret-change-me-before-deploying"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Cloud Task API"
    environment: str = "development"
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./cloud_tasks.db"
    auto_create_tables: bool = True

    jwt_secret_key: str = Field(default=DEFAULT_DEV_SECRET, min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, gt=0, le=60 * 24 * 7)
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    log_level: str = "INFO"
    log_json: bool = True
    cors_origins: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_real_secret_in_production(self) -> "Settings":
        if self.environment.lower() == "production" and self.jwt_secret_key == DEFAULT_DEV_SECRET:
            raise ValueError("JWT_SECRET_KEY must be set to a strong random value in production")
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
