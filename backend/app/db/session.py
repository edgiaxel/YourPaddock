"""Engine, session factory, and lifecycle for the application database.

Transaction convention: repositories only ``flush``; the caller owns the transaction.
Use :meth:`Database.session_scope` (commit on success, roll back on any exception) or the
request-scoped ``get_session`` dependency, which never commits implicitly.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.db.url import DatabaseConfigError, connect_args_for, normalize_database_url

logger = logging.getLogger(__name__)

HEALTH_CHECK_TIMEOUT_SECONDS = 5.0


class DatabaseStatus(StrEnum):
    OK = "ok"
    UNAVAILABLE = "unavailable"
    NOT_CONFIGURED = "not_configured"


@dataclass(frozen=True)
class DatabaseHealth:
    status: DatabaseStatus
    latency_ms: float | None = None


class Database:
    """Owns one async engine. Create once at startup, dispose at shutdown."""

    def __init__(
        self,
        url: URL,
        *,
        pool_size: int = 5,
        max_overflow: int = 5,
        pool_timeout_seconds: float = 10.0,
        pool_recycle_seconds: int = 300,
        connect_timeout_seconds: int = 15,
        engine_overrides: Mapping[str, Any] | None = None,
    ) -> None:
        engine_kwargs: dict[str, Any] = {
            "pool_size": pool_size,
            "max_overflow": max_overflow,
            "pool_timeout": pool_timeout_seconds,
            "pool_recycle": pool_recycle_seconds,
            # Neon may suspend compute or close idle connections; validate before use.
            "pool_pre_ping": True,
            # Never log bound parameters (could contain scraped content).
            "hide_parameters": True,
            "connect_args": connect_args_for(url, connect_timeout_seconds=connect_timeout_seconds),
        }
        if engine_overrides:
            if "poolclass" in engine_overrides:
                # e.g. NullPool in tests: queue-pool sizing options are not accepted.
                for key in ("pool_size", "max_overflow", "pool_timeout"):
                    engine_kwargs.pop(key)
            engine_kwargs.update(engine_overrides)
        self.engine: AsyncEngine = create_async_engine(url, **engine_kwargs)
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    @classmethod
    def from_settings(cls, settings: Settings) -> "Database | None":
        """Build from configuration; ``None`` when no DATABASE_URL is set."""
        if settings.database_url is None:
            return None
        url = normalize_database_url(settings.database_url.get_secret_value())
        return cls(
            url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout_seconds=settings.db_pool_timeout_seconds,
            pool_recycle_seconds=settings.db_pool_recycle_seconds,
            connect_timeout_seconds=settings.db_connect_timeout_seconds,
        )

    @asynccontextmanager
    async def session_scope(self) -> AsyncIterator[AsyncSession]:
        """Unit of work: commit if the block succeeds, roll back if it raises."""
        async with self.sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        await self.engine.dispose()


async def check_database(database: Database | None) -> DatabaseHealth:
    """Run ``SELECT 1``. Reports status only: never connection details or driver messages."""
    if database is None:
        return DatabaseHealth(DatabaseStatus.NOT_CONFIGURED)

    started = time.perf_counter()
    try:
        async with asyncio.timeout(HEALTH_CHECK_TIMEOUT_SECONDS):
            async with database.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any failure means "unavailable"
        # Log the exception type only; driver messages can include host and user names.
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return DatabaseHealth(DatabaseStatus.UNAVAILABLE)
    return DatabaseHealth(DatabaseStatus.OK, round((time.perf_counter() - started) * 1000, 1))


__all__ = [
    "Database",
    "DatabaseConfigError",
    "DatabaseHealth",
    "DatabaseStatus",
    "check_database",
]
