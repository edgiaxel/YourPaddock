from pathlib import Path

from pydantic import Field, SecretStr, field_validator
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
    # database_url_direct: optional unpooled Neon string, used only by Alembic.
    database_url: SecretStr | None = None
    database_url_direct: SecretStr | None = None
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

    # Repo-root .env is the documented location; backend/.env is also honoured.
    # Later files win, real environment variables win over both.
    model_config = {
        "env_file": (REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @field_validator("database_url", "database_url_direct", "refresh_admin_token", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


settings = Settings()
