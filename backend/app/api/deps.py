from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DatabaseNotConfiguredError
from app.db.session import Database


def get_database_optional(request: Request) -> Database | None:
    return getattr(request.app.state, "database", None)


def get_database(request: Request) -> Database:
    database = get_database_optional(request)
    if database is None:
        raise DatabaseNotConfiguredError
    return database


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Request-scoped session. Read endpoints never commit; anything uncommitted is rolled back."""
    database = get_database(request)
    async with database.sessionmaker() as session:
        yield session
