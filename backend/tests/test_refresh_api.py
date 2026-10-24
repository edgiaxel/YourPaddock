"""Manual refresh endpoints: start, poll, protect, and surface failures."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import pytest

from app.api.v1 import routes_refresh
from app.core.config import Settings
from app.db.enums import RefreshTrigger
from app.db.repositories import refresh_runs as runs_repo
from app.db.repositories import sources as sources_repo
from app.main import create_app
from tests.support import T0, FakeWeb, make_service, make_settings

NEWS = "f1-news-rss"
JOLPICA = "jolpica-f1"


@asynccontextmanager
async def api(database, web: FakeWeb, settings: Settings | None = None) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        database_factory=lambda: database,
        refresh_service_factory=lambda db: make_service(db, web, settings=settings),
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


async def test_post_refresh_returns_202_with_a_run_id_and_the_run_completes(database, web):
    async with api(database, web) as client:
        response = await client.post("/api/v1/refresh")
        assert response.status_code == 202
        body = response.json()
        assert body["status"] == "running" and set(body) == {"run_id", "status"}

        run = (await client.get(f"/api/v1/refresh/{body['run_id']}")).json()
    assert run["id"] == body["run_id"] and run["status"] == "success"
    assert run["trigger_type"] == "manual" and run["items_new"] == 30 and run["finished_at"]
    assert {s["source_slug"]: s["status"] for s in run["sources"]} == {NEWS: "success", JOLPICA: "success"}


async def test_latest_refresh_includes_per_source_outcomes(database, web):
    async with api(database, web) as client:
        assert (await client.get("/api/v1/refresh/latest")).status_code == 404
        await client.post("/api/v1/refresh")
        latest = (await client.get("/api/v1/refresh/latest")).json()
    assert latest["status"] == "success" and len(latest["sources"]) == 2
    news = next(s for s in latest["sources"] if s["source_slug"] == NEWS)
    assert news["source_name"] and news["items_new"] == 3 and news["error_message"] is None


async def test_failures_are_visible_through_the_api_and_distinct_from_no_changes(database, web):
    async with api(database, web) as client:
        await client.post("/api/v1/refresh")
        web.feed_status = 503
        run_id = (await client.post("/api/v1/refresh")).json()["run_id"]
        run = (await client.get(f"/api/v1/refresh/{run_id}")).json()
        sources = {s["source_slug"]: s for s in run["sources"]}
        listed = {s["slug"]: s for s in (await client.get("/api/v1/sources")).json()}

    assert run["status"] == "partial_success"
    assert sources[NEWS]["status"] == "failed" and sources[NEWS]["error_kind"] == "http_status"
    assert "503" in sources[NEWS]["error_message"]
    assert sources[JOLPICA]["status"] == "no_changes"
    assert run["errors"] == [{"source_slug": NEWS, "message": sources[NEWS]["error_message"]}]
    assert listed[NEWS]["last_error"] and listed[NEWS]["last_success_at"]  # failure shown next to last success
    assert listed[JOLPICA]["last_error"] is None
    assert "://" not in sources[NEWS]["error_message"] and "?" not in sources[NEWS]["error_message"]  # no URLs


async def test_a_second_refresh_while_one_is_running_gets_409_with_the_run_id(database, web):
    async with database.session_scope() as session:  # the service clock in tests starts at T0
        running = await runs_repo.start_run(session, RefreshTrigger.SCHEDULED, started_at=T0)
    async with api(database, web) as client:
        response = await client.post("/api/v1/refresh")
    assert response.status_code == 409
    assert response.json() == {"error": {"code": "refresh_in_progress", "message": "A refresh is already running.",
                                         "details": {"run_id": str(running.id)}}}
    assert web.requests == []  # no upstream traffic


async def test_manual_cooldown_returns_429_with_retry_after(database, web):
    settings = make_settings(refresh_manual_cooldown_seconds=600)
    async with api(database, web, settings) as client:
        first = await client.post("/api/v1/refresh")
        second = await client.post("/api/v1/refresh")
    assert first.status_code == 202
    assert second.status_code == 429 and 0 < int(second.headers["retry-after"]) <= 601
    error = second.json()["error"]
    assert error["code"] == "refresh_too_soon" and error["details"]["run_id"] == first.json()["run_id"]


async def test_unknown_runs_404_and_malformed_ids_422(database, web):
    async with api(database, web) as client:
        missing = await client.get(f"/api/v1/refresh/{uuid4()}")
        bad = await client.get("/api/v1/refresh/not-a-uuid")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "run_not_found"
    assert bad.status_code == 422


async def test_refresh_endpoints_return_503_without_a_database():
    app = create_app(database_factory=lambda: None)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            post = await client.post("/api/v1/refresh")
            get = await client.get(f"/api/v1/refresh/{uuid4()}")
    for response in (post, get):
        assert response.status_code == 503 and response.json()["error"]["code"] == "database_not_configured"


# --- targeted per-source refresh and its protection -------------------------------------


async def _source_id(client, slug: str) -> str:
    return next(s["id"] for s in (await client.get("/api/v1/sources")).json() if s["slug"] == slug)


async def _seeded_api(database, web):
    """Run a first refresh through the service so the sources exist, then serve the API."""
    service = make_service(database, web)
    await service.run(RefreshTrigger.SCHEDULED)
    web.requests.clear()
    web.feed_requests = 0
    return api(database, web)


async def test_targeted_refresh_runs_only_that_source_in_development(database, web, monkeypatch):
    monkeypatch.setattr(routes_refresh, "settings", Settings(_env_file=None, app_env="development", refresh_admin_token=None))
    async with await _seeded_api(database, web) as client:
        source_id = await _source_id(client, JOLPICA)
        response = await client.post(f"/api/v1/sources/{source_id}/refresh")
        assert response.status_code == 202
        run = (await client.get(f"/api/v1/refresh/{response.json()['run_id']}")).json()
    assert [s["source_slug"] for s in run["sources"]] == [JOLPICA] and web.feed_requests == 0


async def test_targeted_refresh_requires_the_admin_token_when_configured(database, web, monkeypatch):
    monkeypatch.setattr(routes_refresh, "settings", Settings(_env_file=None, app_env="production", refresh_admin_token="s3cret"))
    async with await _seeded_api(database, web) as client:
        source_id = await _source_id(client, NEWS)
        url = f"/api/v1/sources/{source_id}/refresh"
        missing = await client.post(url)
        wrong = await client.post(url, headers={"Authorization": "Bearer nope"})
        right = await client.post(url, headers={"Authorization": "Bearer s3cret"})
    assert missing.status_code == wrong.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer" and "s3cret" not in missing.text + wrong.text
    assert right.status_code == 202


async def test_targeted_refresh_is_disabled_in_production_without_a_token(database, web, monkeypatch):
    monkeypatch.setattr(routes_refresh, "settings", Settings(_env_file=None, app_env="production", refresh_admin_token=None))
    async with await _seeded_api(database, web) as client:
        source_id = await _source_id(client, NEWS)
        response = await client.post(f"/api/v1/sources/{source_id}/refresh")
    assert response.status_code == 403 and response.json()["error"]["code"] == "admin_token_required"
    assert web.requests == []


async def test_targeted_refresh_of_an_unknown_source_is_404(database, web, monkeypatch):
    monkeypatch.setattr(routes_refresh, "settings", Settings(_env_file=None, app_env="development", refresh_admin_token=None))
    async with api(database, web) as client:
        response = await client.post(f"/api/v1/sources/{uuid4()}/refresh")
    assert response.status_code == 404 and response.json()["error"]["code"] == "source_not_found"
