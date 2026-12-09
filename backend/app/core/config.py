import json
from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "VOLT Derivatives Research Engine"
    app_version: str = "1.0.0"
    env: str = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./volt.db"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB CSV safety limit
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    model_config = SettingsConfigDict(
        env_prefix="VOLT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                raise ValueError("VOLT_CORS_ORIGINS cannot be empty.")
            if raw.startswith("["):
                try:
                    decoded = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"VOLT_CORS_ORIGINS contains invalid JSON array: {exc}") from exc
                if not isinstance(decoded, list):
                    raise ValueError("VOLT_CORS_ORIGINS JSON value must be a list of origin URLs.")
                origins = [str(item).strip().rstrip("/") for item in decoded if str(item).strip()]
            else:
                origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
        elif isinstance(value, list):
            origins = [str(origin).strip().rstrip("/") for origin in value if str(origin).strip()]
        else:
            raise ValueError("VOLT_CORS_ORIGINS must be a comma-separated string or list of origin URLs.")

        if not origins:
            raise ValueError("VOLT_CORS_ORIGINS must specify at least one allowed origin.")
        for origin in origins:
            if "*" in origin:
                raise ValueError("Wildcard '*' CORS origins are disabled for security; specify explicit http(s) origins.")
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin '{origin}'; expected http:// or https:// scheme.")
        return origins

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        norm = value.strip().upper()
        if norm not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"Invalid log_level '{value}'.")
        return norm

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        raw = value.strip()
        if not raw:
            raise ValueError("database_url must not be empty.")
        if raw.startswith("postgres://"):
            return "postgresql+psycopg2://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg2://" + raw[len("postgresql://") :]
        return raw


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
