import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.db.session import Database
from app.db.url import DatabaseConfigError
from app.services.refresh_service import RefreshService
from app.sources.registry import default_specs

logger = logging.getLogger(__name__)


def _database_from_settings() -> Database | None:
    return Database.from_settings(settings)


def _refresh_service_from_settings(database: Database) -> RefreshService:
    return RefreshService(database, settings, default_specs(settings))


def create_app(
    database_factory: Callable[[], Database | None] = _database_from_settings,
    refresh_service_factory: Callable[[Database], RefreshService] = _refresh_service_from_settings,
) -> FastAPI:
    """Application factory. Factories are injectable so tests never touch real config or the network."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = database_factory()
        if database is None:
            if settings.app_env == "production":
                raise DatabaseConfigError("DATABASE_URL is required when APP_ENV=production.")
            logger.warning("DATABASE_URL is not set; database-backed endpoints will return 503.")
        # The engine connects lazily. No DDL runs here: schema changes go through Alembic.
        app.state.database = database
        app.state.refresh_service = refresh_service_factory(database) if database is not None else None
        try:
            yield
        finally:
            if database is not None:
                await database.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", tags=["health"])
    async def root_health():
        """Root health endpoint for hosting platforms and uptime monitors."""
        from app.api.v1.routes_health import health as v1_health

        return await v1_health()

    return app


app = create_app()
