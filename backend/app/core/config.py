from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    app_name: str = "Your Paddock"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    frontend_origin: str = "http://localhost:5173"
    debug: bool = False

    # Database. SecretStr keeps the URL out of repr()/logs/tracebacks.
    # database_url: pooled Neon string for runtime traffic.
    # database_url_direct: unpooled string for Alembic. Neon CLI names this DATABASE_URL_UNPOOLED.
    database_url: SecretStr | None = None
    database_url_direct: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("database_url_direct", "DATABASE_URL_DIRECT", "DATABASE_URL_UNPOOLED"),
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0)
    # Neon closes idle connections and may scale to zero, so recycle conservatively.
    db_pool_recycle_seconds: int = Field(default=300, ge=30)
    db_connect_timeout_seconds: int = Field(default=15, ge=1)

    # Source ingestion. Every adapter is bounded by these limits.
    source_user_agent: str = "YourPaddockBot/0.1 (open-source F1 briefing prototype)"
    source_http_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    source_max_retries: int = Field(default=2, ge=0, le=5)  # retries after the first attempt
    source_retry_backoff_seconds: float = Field(default=1.0, ge=0, le=30)
    source_max_response_bytes: int = Field(default=5_000_000, ge=1_000)
    source_max_items_per_run: int = Field(default=100, ge=1, le=1000)
    f1_news_feed_url: str = "https://www.formula1.com/rss/news/latest.rss"
    jolpica_base_url: str = "https://api.jolpi.ca/ergast/f1"
    jolpica_season: str = Field(default="current", pattern=r"^(current|\d{4})$")

    # Refresh orchestration.
    refresh_max_concurrent_sources: int = Field(default=3, ge=1, le=10)
    refresh_run_timeout_seconds: float = Field(default=300.0, gt=0)
    # A "running" run older than this is considered dead (process killed) and is closed as failed.
    refresh_stale_run_seconds: float = Field(default=900.0, gt=0)
    # Minimum gap between manual refreshes: protects upstream rate limits (Jolpica: 500 req/hour).
    refresh_manual_cooldown_seconds: float = Field(default=60.0, ge=0)
    # Required (as a Bearer token) for the targeted per-source refresh endpoint outside development.
    refresh_admin_token: SecretStr | None = None

    # Model provider. Selection is explicit: there is no silent fallback to a hosted model.
    # "none" disables model extraction; rule-based labels, entities and grouping still run.
    llm_provider: Literal["ollama", "gemini", "none"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    # Used only when LLM_PROVIDER=gemini. Never selected automatically.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = Field(default=420.0, gt=0, le=900)
    llm_num_ctx: int = Field(default=4096, ge=1024, le=32768)

    # Item processing after each refresh. Model extraction is slow on CPU, so it is bounded per
    # run; items left over stay "pending" and are picked up by the next run.
    processing_max_items_per_run: int = Field(default=300, ge=1, le=5000)
    extraction_max_items_per_run: int = Field(default=10, ge=0, le=500)
    extraction_time_budget_seconds: float = Field(default=240.0, gt=0, le=3600)
    extraction_max_attempts: int = Field(default=3, ge=1, le=10)

    # A news source whose last successful check is older than this is shown as stale.
    news_stale_after_seconds: float = Field(default=6 * 3600, gt=0)

    # Observability. Empty DSN disables Sentry; the app still starts.
    sentry_dsn: SecretStr | None = None
    sentry_environment: str | None = None
    sentry_release: str = "your-paddock@0.1.0"
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0, le=1)

    # Optional discovery. Neither is called unless Ask Paddock is asked to discover.
    serpapi_api_key: SecretStr | None = None
    browserbase_api_key: SecretStr | None = None
    browserbase_project_id: str | None = None
    browserbase_search_mode: Literal["fast", "advanced"] = "fast"
    discovery_max_results: int = Field(default=5, ge=1, le=10)

    # Repo-root .env is the documented location; backend/.env is also honoured.
    # Later files win, real environment variables win over both.
    model_config = {
        "env_file": (REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @field_validator(
        "database_url", "database_url_direct", "refresh_admin_token", "gemini_api_key",
        "sentry_dsn", "serpapi_api_key", "browserbase_api_key", mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


settings = Settings()


def get_settings() -> Settings:
    return settings
