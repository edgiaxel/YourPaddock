"""Safe, consistent error responses. Messages never include driver text or connection details."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import exc as sa_exc

from app.schemas.common import ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


class DatabaseNotConfiguredError(RuntimeError):
    """A request needed the database but DATABASE_URL is not set."""


class AppError(Exception):
    """An expected, client-visible error with a stable machine-readable ``code``."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def _json(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, details=details))
    return JSONResponse(
        status_code=status_code, content=body.model_dump(exclude_none=True), headers=headers
    )


async def _app_error(_: Request, exc: AppError) -> JSONResponse:
    return _json(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def _database_not_configured(_: Request, exc: DatabaseNotConfiguredError) -> JSONResponse:
    return _json(503, "database_not_configured", "The database is not configured.")


async def _database_unavailable(_: Request, exc: Exception) -> JSONResponse:
    logger.error("Database unavailable: %s", type(exc).__name__)
    return _json(503, "database_unavailable", "The database is temporarily unavailable.")


async def _database_error(_: Request, exc: sa_exc.SQLAlchemyError) -> JSONResponse:
    logger.error("Database error: %s", type(exc).__name__)
    return _json(500, "database_error", "A database error occurred.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(DatabaseNotConfiguredError, _database_not_configured)
    # Connectivity-class failures (down, timeout, pool exhausted) are retryable: 503.
    for exc_type in (sa_exc.OperationalError, sa_exc.InterfaceError, sa_exc.TimeoutError):
        app.add_exception_handler(exc_type, _database_unavailable)
    # Anything else from the DB layer is a bug or constraint violation: 500, no details.
    app.add_exception_handler(sa_exc.SQLAlchemyError, _database_error)
