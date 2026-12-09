import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_accepts_docker_comma_separated_cors_origins(monkeypatch):
    monkeypatch.setenv(
        "VOLT_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
    )
    monkeypatch.setenv("VOLT_ENV", "production")
    monkeypatch.setenv("VOLT_LOG_LEVEL", "info")
    monkeypatch.setenv("VOLT_DATABASE_URL", "sqlite:///./data/volt.db")

    cfg = Settings(_env_file=None)
    assert cfg.cors_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert cfg.env == "production"
    assert cfg.log_level == "INFO"
    assert cfg.database_url == "sqlite:///./data/volt.db"


def test_settings_accepts_json_array_and_defaults(monkeypatch):
    monkeypatch.delenv("VOLT_CORS_ORIGINS", raising=False)
    defaults = Settings(_env_file=None)
    assert "http://localhost:3000" in defaults.cors_origins
    assert "http://localhost:5173" in defaults.cors_origins

    monkeypatch.setenv("VOLT_CORS_ORIGINS", '["http://localhost:3000", "https://volt.local/"]')
    json_cfg = Settings(_env_file=None)
    assert json_cfg.cors_origins == ["http://localhost:3000", "https://volt.local"]


@pytest.mark.parametrize(
    "bad_cors",
    [
        "",
        "   ",
        "*",
        "http://localhost:3000,*",
        "localhost:3000",
        "ftp://bad-scheme.local",
        "[not-valid-json",
    ],
)
def test_settings_rejects_invalid_or_wildcard_cors_origins(monkeypatch, bad_cors):
    monkeypatch.setenv("VOLT_CORS_ORIGINS", bad_cors)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_rejects_invalid_log_level_and_empty_db(monkeypatch):
    monkeypatch.setenv("VOLT_LOG_LEVEL", "VERBOSE_INVALID")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    monkeypatch.setenv("VOLT_LOG_LEVEL", "INFO")
    monkeypatch.setenv("VOLT_DATABASE_URL", "   ")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_normalizes_postgres_urls(monkeypatch):
    monkeypatch.setenv("VOLT_DATABASE_URL", "postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=require")
    cfg1 = Settings(_env_file=None)
    assert cfg1.database_url == "postgresql+psycopg2://user:pass@ep-demo.neon.tech/neondb?sslmode=require"

    monkeypatch.setenv("VOLT_DATABASE_URL", "postgres://user:pass@host/db")
    cfg2 = Settings(_env_file=None)
    assert cfg2.database_url == "postgresql+psycopg2://user:pass@host/db"
