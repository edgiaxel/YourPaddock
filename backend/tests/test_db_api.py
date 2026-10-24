"""HTTP-level behaviour: database health, DB-backed read endpoints, and safe failure modes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest_asyncio
from sqlalchemy.pool import NullPool

from app.db.enums import RefreshStatus, RefreshTrigger
from app.db.repositories import refresh_runs as runs_repo
from app.db.repositories import sources as sources_repo
from app.db.session import Database
from app.db.url import normalize_database_url
from app.main import create_app
from app.schemas.refresh import RefreshError, RefreshRunFinish
from app.schemas.sources import SourceUpsert
from tests.factories import T0

SECRET_PASSWORD = "hunter2-do-not-leak"
UNREACHABLE_URL = f"postgresql://leaky_user:{SECRET_PASSWORD}@127.0.0.1:1/leaky_db"


@asynccontextmanager
async def client_for(database: Database | None) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(database_factory=lambda: database)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest_asyncio.fixture
async def client(database) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(database) as c:
        yield c


@pytest_asyncio.fixture
async def unreachable_database() -> AsyncIterator[Database]:
    db = Database(
        normalize_database_url(UNREACHABLE_URL),
        connect_timeout_seconds=1,
        engine_overrides={"poolclass": NullPool},
    )
    yield db
    await db.dispose()


def assert_no_leak(response: httpx.Response) -> None:
    text = response.text.lower()
    for secret in (SECRET_PASSWORD, "leaky_user", "leaky_db", "127.0.0.1", "postgresql", "psycopg"):
        assert secret.lower() not in text


# --- database health -------------------------------------------------------------------


async def test_db_health_ok(client):
    response = await client.get("/api/v1/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["latency_ms"] >= 0
    assert set(body) == {"status", "latency_ms"}  # nothing else is exposed


async def test_db_health_not_configured():
    async with client_for(None) as client:
        response = await client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "not_configured", "latency_ms": None}


async def test_db_health_unavailable_does_not_leak_connection_details(unreachable_database):
    async with client_for(unreachable_database) as client:
        response = await client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "latency_ms": None}
    assert_no_leak(response)


async def test_liveness_does_not_touch_the_database(unreachable_database):
    async with client_for(unreachable_database) as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/api/v1/health")).status_code == 200


# --- sources and refresh endpoints -----------------------------------------------------


async def test_sources_empty_list(client):
    response = await client.get("/api/v1/sources")
    assert response.status_code == 200
    assert response.json() == []


async def test_sources_lists_status_without_secrets(client, database):
    async with database.session_scope() as session:
        source = await sources_repo.upsert_source(
            session,
            SourceUpsert(slug="fia", name="FIA", base_url="https://www.fia.example.test",
                         source_type="fia", access_method="html", attribution_text="Source: FIA"),
        )
        await sources_repo.record_source_failure(session, source.id, "HTTP 503", at=T0)

    body = (await client.get("/api/v1/sources")).json()
    assert len(body) == 1
    assert body[0]["slug"] == "fia" and body[0]["last_error"] == "HTTP 503"
    assert body[0]["last_success_at"] is None  # a failure is not a success
    assert body[0]["last_attempt_at"].endswith(("Z", "+00:00"))
    assert not {"terms_url", "owner", "rate_limit_seconds"} & set(body[0])


async def test_latest_refresh_before_any_run_is_a_clear_404(client):
    response = await client.get("/api/v1/refresh/latest")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "no_refresh_yet", "message": "No refresh has run yet."}}


async def test_latest_refresh_exposes_partial_failures(client, database):
    async with database.session_scope() as session:
        run = await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0)
        await runs_repo.finish_run(
            session, run.id,
            RefreshRunFinish(status=RefreshStatus.PARTIAL_SUCCESS, sources_attempted=2, items_new=1,
                             errors=[RefreshError(source_slug="fia", message="Timed out")]),
        )

    response = await client.get("/api/v1/refresh/latest")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partial_success" and body["items_new"] == 1
    assert body["errors"] == [{"source_slug": "fia", "message": "Timed out"}]


# --- failure modes ---------------------------------------------------------------------


async def test_db_backed_endpoints_return_503_when_not_configured():
    async with client_for(None) as client:
        for path in ("/api/v1/sources", "/api/v1/refresh/latest"):
            response = await client.get(path)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "database_not_configured"


async def test_db_backed_endpoints_return_safe_503_when_database_is_down(unreachable_database):
    async with client_for(unreachable_database) as client:
        for path in ("/api/v1/sources", "/api/v1/refresh/latest"):
            response = await client.get(path)
            assert response.status_code == 503
            assert response.json() == {
                "error": {"code": "database_unavailable", "message": "The database is temporarily unavailable."}
            }
            assert_no_leak(response)
