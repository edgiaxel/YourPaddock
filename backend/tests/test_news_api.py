"""News feed, stories, overview consistency, freshness states, and AI status."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app.core.config import Settings
from app.db.enums import RefreshTrigger, SourceType
from app.db.models import Source
from app.main import create_app
from tests.support import FakeWeb, make_service, make_settings

T0 = datetime(2099, 3, 1, 12, 0, tzinfo=UTC)


@asynccontextmanager
async def api_client(database, web: FakeWeb | None = None, settings: Settings | None = None) -> AsyncIterator[httpx.AsyncClient]:
    fake_web = web or FakeWeb()
    settings = settings or make_settings()
    app = create_app(
        database_factory=lambda: database,
        refresh_service_factory=lambda db: make_service(db, fake_web, settings=settings),
        llm_provider_factory=lambda: None,
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def ingest(database, web: FakeWeb | None = None):
    service = make_service(database, web or FakeWeb())
    await service.run(RefreshTrigger.MANUAL)


async def test_news_empty_database(database):
    async with api_client(database) as client:
        res = await client.get("/api/v1/news")
        assert res.status_code == 200
        data = res.json()
        assert data["items"] == []
        assert data["total"] == 0
        assert data["latest_refresh"] is None

        stories = await client.get("/api/v1/stories")
        assert stories.json()["items"] == []

        missing = await client.get("/api/v1/stories/00000000-0000-0000-0000-000000000001")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "story_not_found"


async def test_news_after_refresh_has_source_links_and_labels(database):
    await ingest(database)
    async with api_client(database) as client:
        res = await client.get("/api/v1/news")
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 3
        urls = {item["url"] for item in data["items"]}
        assert all(url.startswith("https://www.formula1.com/") for url in urls)
        labels = {item["label"] for item in data["items"]}
        assert "analysis" in labels  # "Preview: what to expect..."
        assert "official" in labels or "confirmed" in labels
        assert all(item["source"]["slug"] == "f1-news-rss" for item in data["items"])
        assert all(item["story"] is not None for item in data["items"])


async def test_news_filters_and_search(database):
    await ingest(database)
    async with api_client(database) as client:
        analysis = await client.get("/api/v1/news", params={"label": "analysis"})
        assert analysis.status_code == 200
        assert analysis.json()["total"] == 1
        assert "Preview" in analysis.json()["items"][0]["title"]

        search = await client.get("/api/v1/news", params={"q": "floor"})
        assert search.json()["total"] == 1
        assert "floor" in search.json()["items"][0]["title"].lower()

        none = await client.get("/api/v1/news", params={"q": "no-such-development-xyz"})
        assert none.json()["items"] == []

        facets = await client.get("/api/v1/news/facets")
        keys = {row["key"] for row in facets.json()["labels"]}
        assert "analysis" in keys


async def test_story_timeline_is_chronological_and_keeps_original_links(database):
    await ingest(database)
    async with api_client(database) as client:
        stories = (await client.get("/api/v1/stories")).json()["items"]
        assert stories
        detail = (await client.get(f"/api/v1/stories/{stories[0]['id']}")).json()
        event_ats = [item["event_at"] for item in detail["items"]]
        assert event_ats == sorted(event_ats)
        assert all(item["url"].startswith("https://") for item in detail["items"])
        assert detail["lead_item"] is not None


async def test_duplicate_articles_do_not_create_duplicate_visible_developments(database):
    from app.db.repositories.source_items import upsert_observed_item
    from app.schemas.sources import SourceItemUpsert
    from tests.factories import make_source
    from app.services.item_processing import ItemProcessor

    text = "The team has confirmed a revised floor will run in Friday practice at the Testland Grand Prix."
    async with database.session_scope() as session:
        source = await make_source(session, source_type=SourceType.EDITORIAL.value)
        for i, title in enumerate(
            ("Ferrari brings new floor upgrade to Bahrain", "Ferrari bring new floor upgrades to Bahrain")
        ):
            await upsert_observed_item(
                session,
                SourceItemUpsert(
                    source_id=source.id,
                    canonical_url=f"https://editorial.example.test/{i}",
                    title=title,
                    normalized_text=text,
                    content_hash=f"hash-{i}",
                    observed_at=T0,
                    published_at=T0,
                ),
            )
    await ItemProcessor(database, make_settings(), None).process()

    async with api_client(database) as client:
        stories = (await client.get("/api/v1/stories")).json()
        assert stories["total"] == 1
        collapsed = (await client.get("/api/v1/news", params={"one_per_story": "true"})).json()
        assert collapsed["total"] == 1
        listing = (await client.get("/api/v1/news")).json()
        assert listing["total"] == 2


async def test_overview_uses_the_same_records_as_detail_pages(database):
    await ingest(database)
    async with api_client(database) as client:
        overview = (await client.get("/api/v1/overview")).json()
        news = (await client.get("/api/v1/news", params={"one_per_story": "true", "min_importance": 3})).json()
        stories = (await client.get("/api/v1/stories", params={"page_size": 8})).json()
        changes = (await client.get("/api/v1/news/changes")).json()

        assert {item["id"] for item in overview["top_news"]} == {item["id"] for item in news["items"]}
        assert {item["id"] for item in overview["timeline"]} == {item["id"] for item in stories["items"]}
        assert overview["changes"]["total"] == changes["total"]
        assert overview["next_race"] is not None


async def test_source_freshness_never_stale_and_failed(database):
    await ingest(database)
    async with database.session_scope() as session:
        source = await session.scalar(select(Source).where(Source.slug == "f1-news-rss"))
        assert source is not None
        now = datetime.now(UTC)
        source.last_success_at = now - timedelta(hours=20)
        source.last_attempt_at = now - timedelta(hours=20)
        source.last_error = None

    async with api_client(database) as client:
        stale = (await client.get("/api/v1/news")).json()
        states = {s["slug"]: s["state"] for s in stale["sources"]}
        assert states["f1-news-rss"] == "stale"

    async with database.session_scope() as session:
        source = await session.scalar(select(Source).where(Source.slug == "f1-news-rss"))
        now = datetime.now(UTC)
        source.last_error = "Timed out talking to www.formula1.com."
        source.last_attempt_at = now
        source.last_success_at = now - timedelta(hours=1)

    async with api_client(database) as client:
        failed = (await client.get("/api/v1/news")).json()
        states = {s["slug"]: s["state"] for s in failed["sources"]}
        assert states["f1-news-rss"] == "failed"


async def test_changes_on_first_import_lists_new_items(database):
    await ingest(database)
    async with api_client(database) as client:
        changes = (await client.get("/api/v1/news/changes")).json()
        assert changes["since"] is None
        assert changes["total"] == 3
        assert all(item["kind"] == "new" for item in changes["items"])


async def test_ai_status_disabled_when_provider_is_none(database):
    async with api_client(database) as client:
        res = await client.get("/api/v1/ai/status")
        assert res.status_code == 200
        data = res.json()
        assert data["enabled"] is False
        assert data["provider"] == "none"
        assert data["reachable"] is False
