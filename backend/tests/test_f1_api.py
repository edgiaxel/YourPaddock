"""Tests for Race Centre API endpoints: calendar, race details, results, standings, overview."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from app.core.config import Settings
from app.db.repositories import f1_data
from app.main import create_app
from tests.factories import T0, make_source
from tests.support import FakeJolpica, FakeWeb, make_client, make_service, policy
from app.sources.base import FetchContext
from app.sources.jolpica import JolpicaAdapter

JOLPICA_HOST = "api.jolpi.ca"


@asynccontextmanager
async def api_client(database, web: FakeWeb | None = None, settings: Settings | None = None) -> AsyncIterator[httpx.AsyncClient]:
    fake_web = web or FakeWeb()
    app = create_app(
        database_factory=lambda: database,
        refresh_service_factory=lambda db: make_service(db, fake_web, settings=settings),
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def populate_f1_data(session, season: str = "2099"):
    source = await make_source(session, slug="jolpica-f1", name="Jolpica-F1")
    web = FakeWeb()
    fake = FakeJolpica()
    web.jolpica = fake
    web.handlers[0] = fake
    client, _ = make_client(web, max_retries=0)
    adapter = JolpicaAdapter(
        client.bind(policy(JOLPICA_HOST)),
        base_url=f"https://{JOLPICA_HOST}/ergast/f1",
        season=season,
    )
    result = await adapter.fetch(FetchContext(since=None, limit=100))
    await client.aclose()
    await f1_data.persist_snapshot(session, result.structured, source_id=source.id, fetched_at=T0)
    await session.commit()
    return source


async def test_races_empty_database_returns_empty_calendar(database):
    async with api_client(database) as client:
        res = await client.get("/api/v1/races")
        assert res.status_code == 200
        data = res.json()
        assert "races" in data
        assert data["races"] == []
        assert data["next_race_id"] is None
        assert "Data via Jolpica-F1" in data["source_attribution"]


async def test_races_calendar_returns_ordered_races_with_circuits_and_sessions(database):
    async with database.sessionmaker() as session:
        await populate_f1_data(session, season="2099")

    async with api_client(database) as client:
        res = await client.get("/api/v1/races?season=2099")
        assert res.status_code == 200
        data = res.json()
        assert data["season"] == 2099
        assert len(data["races"]) == 3
        # Check chronological round order
        rounds = [r["round_number"] for r in data["races"]]
        assert rounds == [1, 2, 3]

        # Check round 1 details
        r1 = data["races"][0]
        assert r1["name"] == "Testland Grand Prix"
        assert r1["circuit"]["name"] == "Test Ring"
        assert r1["circuit"]["country"] == "Testland"
        assert float(r1["circuit"]["latitude"]) == 10.5
        assert r1["has_results"] is True
        assert len(r1["sessions"]) >= 3
        assert any(s["session_type"] == "fp1" for s in r1["sessions"])
        assert any(s["session_type"] == "race" for s in r1["sessions"])

        # Check next_race_id is set
        assert data["next_race_id"] is not None


async def test_race_detail_and_results_endpoint(database):
    async with database.sessionmaker() as session:
        await populate_f1_data(session, season="2099")
        races = await f1_data.get_races(session, 2099)
        r1_id = races[0].id

    async with api_client(database) as client:
        # 1. Race detail
        res = await client.get(f"/api/v1/races/{r1_id}")
        assert res.status_code == 200
        detail = res.json()
        assert detail["id"] == str(r1_id)
        assert detail["name"] == "Testland Grand Prix"
        assert detail["source_name"] == "Jolpica-F1"
        assert len(detail["results"]) == 4

        # Winner check: Pos 1 driver
        p1 = detail["results"][0]
        assert p1["position"] == 1
        assert float(p1["points"]) == 25.0
        assert p1["driver"]["full_name"] == "Alpha Driver"
        assert p1["constructor"]["name"] == "Red Test Racing"

        # 2. Race results sub-endpoint
        results_res = await client.get(f"/api/v1/races/{r1_id}/results")
        assert results_res.status_code == 200
        results_data = results_res.json()
        assert len(results_data) == 4
        assert results_data[0]["position"] == 1
        assert results_data[0]["driver"]["code"] == "ALP"


async def test_race_detail_not_found(database):
    async with api_client(database) as client:
        fake_id = uuid4()
        res = await client.get(f"/api/v1/races/{fake_id}")
        assert res.status_code == 404
        data = res.json()
        assert data["error"]["code"] == "race_not_found"


async def test_driver_standings_endpoint(database):
    async with database.sessionmaker() as session:
        await populate_f1_data(session, season="2099")

    async with api_client(database) as client:
        res = await client.get("/api/v1/standings/drivers?season=2099")
        assert res.status_code == 200
        data = res.json()
        assert data["season"] == 2099
        assert data["round_number"] == 2
        assert len(data["items"]) == 4

        # Ordered by position
        positions = [item["position"] for item in data["items"]]
        assert positions == [1, 2, 3, 4]

        # Top driver has correct points and driver name
        leader = data["items"][0]
        assert leader["position"] == 1
        assert float(leader["points"]) == 43.0
        assert leader["wins"] == 1
        assert leader["driver"]["code"] == "ALP"
        assert leader["source_name"] == "Jolpica-F1"


async def test_constructor_standings_endpoint(database):
    async with database.sessionmaker() as session:
        await populate_f1_data(session, season="2099")

    async with api_client(database) as client:
        res = await client.get("/api/v1/standings/constructors?season=2099")
        assert res.status_code == 200
        data = res.json()
        assert data["season"] == 2099
        assert len(data["items"]) == 2

        # Top constructor
        leader = data["items"][0]
        assert leader["position"] == 1
        assert float(leader["points"]) == 86.0
        assert leader["constructor"]["name"] == "Red Test Racing"


async def test_overview_endpoint(database):
    async with database.sessionmaker() as session:
        await populate_f1_data(session, season="2099")

    async with api_client(database) as client:
        res = await client.get("/api/v1/overview")
        assert res.status_code == 200
        data = res.json()
        assert data["season"] == 2099
        assert data["next_race"] is not None
        assert len(data["top_drivers"]) >= 1
        assert len(data["top_constructors"]) >= 1
        assert data["top_drivers"][0]["position"] == 1
        assert data["top_constructors"][0]["position"] == 1
