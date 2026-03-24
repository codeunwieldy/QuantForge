"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "QuantForge"
    app_version: str = "1.0.0"
    debug: bool = False
    environment: str = "development"

    # Database
    database_url: str = "postgresql+asyncpg://quantforge:quantforge@localhost:5432/quantforge"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_echo: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379"

    # Auth / JWT
    secret_key: str = "change-me-in-production-please-use-a-real-secret-key"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # CORS
    cors_origins: list[str] = Field(default=["http://localhost:3000", "http://127.0.0.1:3000"])

    # OpenAI
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-5.4"
    openai_reasoning_effort: str = "low"
    openai_text_verbosity: str = "low"
    openai_max_output_tokens: int = 1024

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Storage
    data_dir: str = "./data"
    market_data_dir: str = "./data/market"
    results_dir: str = "./data/results"
    snapshots_dir: str = "./data/snapshots"
    universes_dir: str = "./data/universes"

    # Market data providers
    polygon_api_key: Optional[str] = None
    polygon_base_url: str = "https://api.polygon.io"

    # DuckDB
    duckdb_path: str = "./data/quantforge_analytics.duckdb"

    # Engine defaults
    default_initial_capital: float = 1_000_000.0
    default_commission_per_share: float = 0.005
    default_slippage_bps: float = 5.0
    default_risk_free_rate: float = 0.05
    max_backtest_bars: int = 100_000
    max_symbols: int = 500

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("+asyncpg", "")

    @property
    def universe_dir(self) -> str:
        return self.universes_dir

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "prod", "production", "false", "0", "off", "no"}:
                return False
            if normalized in {"debug", "development", "dev", "true", "1", "on", "yes"}:
                return True
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
