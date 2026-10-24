"""Shared test fixtures.

Safety: tests NEVER use ``DATABASE_URL`` from the environment or ``.env``. The block below
blanks it before the app is imported, and every database used here is a throwaway one on a
local PostgreSQL started by ``pixeltable-pgserver``. Each test gets its own database cloned
from a template that was built by running the real Alembic migrations.
"""

import os

# Must run before `app` is imported: real environment variables override .env files.
os.environ["DATABASE_URL"] = ""
os.environ["DATABASE_URL_DIRECT"] = ""
os.environ["APP_ENV"] = "test"
# Tests never talk to a real model server; model behaviour is tested with fakes.
os.environ["LLM_PROVIDER"] = "none"

import tempfile  # noqa: E402
import uuid  # noqa: E402
from collections.abc import AsyncIterator, Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.db.session import Database  # noqa: E402
from app.db.url import normalize_database_url  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEMPLATE_DB = "yp_template"


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["sqlalchemy_url"] = url
    return config


def make_database(server, name: str, *, template: str | None = None) -> str:
    """Create database ``name`` and return its connection URL."""
    with psycopg.connect(server.get_uri(), autocommit=True) as conn:
        suffix = f' TEMPLATE "{template}"' if template else ""
        conn.execute(f'CREATE DATABASE "{name}"{suffix}')
    return server.get_uri(database=name)


def drop_database(server, name: str) -> None:
    with psycopg.connect(server.get_uri(), autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def pg_server() -> Iterator[object]:
    import pixeltable_pgserver as pgserver

    data_dir = Path(tempfile.mkdtemp(prefix="yourpaddock-test-pg-"))
    server = pgserver.get_server(data_dir, cleanup_mode="delete")
    try:
        yield server
    finally:
        server.cleanup()


@pytest.fixture(scope="session")
def template_url(pg_server) -> str:
    """A database migrated to ``head`` by Alembic. Never connected to by tests directly."""
    url = make_database(pg_server, TEMPLATE_DB)
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def empty_database_url(pg_server) -> Iterator[str]:
    """A brand-new database with no schema, for migration tests."""
    name = f"yp_empty_{uuid.uuid4().hex[:10]}"
    url = make_database(pg_server, name)
    yield url
    drop_database(pg_server, name)


@pytest.fixture
def database_url(pg_server, template_url) -> Iterator[str]:
    """A fresh, fully migrated database for one test."""
    name = f"yp_test_{uuid.uuid4().hex[:10]}"
    url = make_database(pg_server, name, template=TEMPLATE_DB)
    yield url
    drop_database(pg_server, name)


@pytest_asyncio.fixture
async def database(database_url) -> AsyncIterator[Database]:
    db = Database(normalize_database_url(database_url), engine_overrides={"poolclass": NullPool})
    yield db
    await db.dispose()


@pytest_asyncio.fixture
async def session(database) -> AsyncIterator[AsyncSession]:
    async with database.sessionmaker() as s:
        yield s
