"""Opt-in smoke tests against the REAL sources. Skipped unless RUN_LIVE_SOURCE_TESTS=1.

They make a handful of polite requests (see the adapters' rate limits) and check only that the
live response shape still matches what the adapters expect. Never part of ordinary CI.

    RUN_LIVE_SOURCE_TESTS=1 pytest tests/test_live_sources.py -v
"""

import os

import pytest

from app.core.config import Settings
from app.services.refresh_service import default_http_factory
from app.sources.base import FetchContext
from app.sources.registry import default_specs

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_SOURCE_TESTS") != "1", reason="live source tests are opt-in (RUN_LIVE_SOURCE_TESTS=1)"
)


async def _fetch(slug: str):
    settings = Settings(_env_file=None, database_url=None)
    spec = next(s for s in default_specs(settings) if s.slug == slug)
    http = default_http_factory(settings)()
    try:
        return await spec.build(http.bind(spec.request_policy)).fetch(FetchContext(since=None, limit=100))
    finally:
        await http.aclose()


async def test_live_f1_news_feed_still_parses():
    result = await _fetch("f1-news-rss")
    assert result.items and result.invalid_records == 0
    assert all(i.canonical_url.startswith("https://www.formula1.com/") for i in result.items)


async def test_live_jolpica_schedule_and_standings_still_parse():
    result = await _fetch("jolpica-f1")
    assert result.structured.races and result.invalid_records == 0
