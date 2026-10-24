"""Optional partners stay off unless configured, and telemetry is scrubbed."""

import httpx
import pytest

from app.integrations.discovery import (
    BrowserbaseSearchClient,
    BrowserbaseSessionClient,
    DiscoveryError,
    SerpApiClient,
)
from app.integrations.scrub import scrub_event
from app.integrations.sentry import init_sentry
from app.main import create_app
from tests.support import make_settings


def test_scrub_removes_secrets_and_article_text():
    event = {
        "request": {
            "url": "https://api.example.test/ask",
            "cookies": {"session": "secret"},
            "data": {"question": "full question text"},
            "query_string": "api_key=secret",
            "headers": {"Authorization": "Bearer secret", "content-type": "application/json"},
        },
        "extra": {
            "prompt": "full prompt",
            "excerpt": "full article",
            "note": "sk-live-abcdefghijklmnopqrstuvwxyz",
            "provider": "ollama",
        },
        "breadcrumbs": [{"message": "prompt text"}],
    }
    cleaned = scrub_event(event)
    assert "cookies" not in cleaned["request"]
    assert "data" not in cleaned["request"]
    assert cleaned["request"]["query_string"] == "[redacted]"
    assert cleaned["request"]["headers"]["Authorization"] == "[redacted]"
    assert cleaned["request"]["headers"]["content-type"] == "application/json"
    assert cleaned["extra"]["prompt"] == "[redacted]"
    assert cleaned["extra"]["excerpt"] == "[redacted]"
    assert cleaned["extra"]["note"] == "[redacted]"
    assert cleaned["extra"]["provider"] == "ollama"
    assert "breadcrumbs" not in cleaned


def test_sentry_stays_off_during_tests():
    assert init_sentry(make_settings(app_env="test", sentry_dsn="https://public@o1.ingest.sentry.io/1")) is False


def test_app_starts_without_optional_credentials():
    app = create_app(database_factory=lambda: None, llm_provider_factory=lambda: None)
    assert app is not None


@pytest.mark.asyncio
async def test_serpapi_normalizes_links_and_hides_key_on_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["api_key"] == "test-key"
        return httpx.Response(200, json={
            "organic_results": [
                {"title": "Floor update", "link": "https://www.formula1.com/en/latest/floor", "snippet": "A short line."},
            ],
        })

    hits = await SerpApiClient("test-key", transport=httpx.MockTransport(handler)).search("floor upgrade")
    assert hits[0].url == "https://www.formula1.com/en/latest/floor"
    assert hits[0].provider == "serpapi"
    assert hits[0].as_dict()["verified"] is False


@pytest.mark.asyncio
async def test_serpapi_reports_a_rejected_key_without_the_secret():
    secret = "serp-secret-value"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=secret)

    with pytest.raises(DiscoveryError) as caught:
        await SerpApiClient(secret, transport=httpx.MockTransport(handler)).search("floor")
    assert secret not in caught.value.message
    assert "rejected" in caught.value.message


@pytest.mark.asyncio
async def test_browserbase_search_keeps_original_urls():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-bb-api-key"] == "bb-test"
        body = request.read()
        assert b"advanced" not in body
        return httpx.Response(200, json={
            "requestId": "req-1",
            "query": "floor",
            "results": [{"id": "1", "url": "https://www.formula1.com/en/latest/floor", "title": "Floor"}],
        })

    hits = await BrowserbaseSearchClient("bb-test", mode="fast", transport=httpx.MockTransport(handler)).search("floor")
    assert hits[0].url.startswith("https://www.formula1.com/")
    assert hits[0].snippet is None


@pytest.mark.asyncio
async def test_browser_session_requires_a_project_id():
    client = BrowserbaseSessionClient("bb-test", None)
    with pytest.raises(DiscoveryError, match="BROWSERBASE_PROJECT_ID"):
        await client.open_session()


@pytest.mark.asyncio
async def test_integrations_status_does_not_require_a_database():
    app = create_app(database_factory=lambda: None, llm_provider_factory=lambda: None)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/integrations/status")
            assert res.status_code == 200
            body = res.json()["integrations"]
            assert set(body) == {"sentry", "serpapi", "browserbase_search", "browserbase_sessions"}
            assert all(isinstance(value, bool) for value in body.values())
            assert "postgresql://" not in res.text
            assert "@" not in res.text
