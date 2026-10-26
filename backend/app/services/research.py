"""Bounded live research for Ask Paddock.

Code decides whether to search, which queries to send, and which URLs to fetch.
The model never chooses tools. Search snippets stay leads until a page is fetched and parsed.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.text import fold
from app.db.repositories import sources as sources_repo
from app.db.repositories.source_items import upsert_observed_item
from app.integrations.discovery import BrowserbaseSearchClient, DiscoveryError, DiscoveryHit, SerpApiClient
from app.schemas.sources import SourceItemUpsert
from app.sources.article_body import fetch_article_text
from app.sources.normalize import compute_content_hash
from app.sources.url_policy import permitted_url, rejection_reason

logger = logging.getLogger(__name__)

MAX_QUERIES = 3
MAX_FETCHES = 5
FETCH_BUDGET_SECONDS = 20
_LATEST = frozenset({"latest", "current", "today", "newest", "now"})
_HOST_SLUG = {
    "www.formula1.com": "f1-news-rss",
    "formula1.com": "f1-news-rss",
    "www.bbc.co.uk": "bbc-sport-f1",
    "www.bbc.com": "bbc-sport-f1",
    "bbc.co.uk": "bbc-sport-f1",
    "bbc.com": "bbc-sport-f1",
    "www.motorsport.com": "motorsport-f1",
    "motorsport.com": "motorsport-f1",
    "www.autosport.com": "autosport-f1",
    "autosport.com": "autosport-f1",
    "www.racefans.net": "racefans-f1",
    "racefans.net": "racefans-f1",
}


@dataclass
class ResearchTrace:
    status: str
    queries: list[str] = field(default_factory=list)
    provider: str | None = None
    discovered: list[dict] = field(default_factory=list)
    fetched: list[str] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    note: str | None = None

    def as_dict(self) -> dict:
        return {
            "research_status": self.status,
            "queries": self.queries,
            "provider": self.provider,
            "discovered": self.discovered,
            "fetched": self.fetched,
            "failed": self.failed,
            "evidence_ids": self.evidence_ids,
            "elapsed_ms": self.elapsed_ms,
            "note": self.note,
        }


def needs_live_research(*, question: str, stored_count: int, discover: bool) -> bool:
    folded = fold(question)
    asks_latest = any(word in folded.split() for word in _LATEST)
    if stored_count == 0:
        return True
    if asks_latest and stored_count < 2:
        return True
    return discover and stored_count < 2


def build_queries(question: str, phrases: list[str], tokens: list[str]) -> list[str]:
    seeds = [
        f"{question[:140]} Formula 1",
        " ".join([*phrases, *tokens[:4], "Formula 1"]).strip(),
        " ".join(tokens[:6]),
    ]
    queries: list[str] = []
    seen: set[str] = set()
    for seed in seeds:
        cleaned = " ".join(seed.split())
        key = fold(cleaned)
        if len(cleaned) < 3 or key in seen:
            continue
        seen.add(key)
        queries.append(cleaned[:180])
        if len(queries) == MAX_QUERIES:
            break
    return queries


def _provider(settings: Settings):
    serp = settings.serpapi_api_key.get_secret_value() if settings.serpapi_api_key else ""
    if serp.strip():
        return "serpapi", SerpApiClient(serp, max_results=5)
    browser = settings.browserbase_api_key.get_secret_value() if settings.browserbase_api_key else ""
    if browser.strip():
        return "browserbase", BrowserbaseSearchClient(browser, mode=settings.browserbase_search_mode, max_results=5)
    return None, None


async def run_research(
    session: AsyncSession,
    settings: Settings,
    *,
    question: str,
    phrases: list[str],
    tokens: list[str],
    stored_count: int,
    discover: bool,
    search=None,
    fetch=None,
) -> ResearchTrace:
    started = time.monotonic()
    trace = ResearchTrace(status="stored_only")
    if not needs_live_research(question=question, stored_count=stored_count, discover=discover):
        trace.note = "Stored articles were enough. No live search ran."
        trace.elapsed_ms = _elapsed(started)
        return trace

    if search is None:
        name, client = _provider(settings)
    else:
        name, client = getattr(search, "provider_name", "serpapi"), search
    if client is None:
        trace.status = "unavailable"
        trace.note = "Live search is not configured. This answer uses stored articles only."
        trace.elapsed_ms = _elapsed(started)
        return trace
    trace.provider = "serpapi" if isinstance(client, SerpApiClient) else (
        "browserbase" if isinstance(client, BrowserbaseSearchClient) else name
    )

    trace.queries = build_queries(question, phrases, tokens)[:MAX_QUERIES]
    hits: list[DiscoveryHit] = []
    search_error: str | None = None
    for query in trace.queries:
        try:
            hits.extend(await client.search(query))
        except DiscoveryError as exc:
            search_error = exc.message
            break

    seen: set[str] = set()
    permitted: list[tuple[str, str]] = []
    for hit in hits:
        reason = rejection_reason(hit.url)
        canonical = permitted_url(hit.url)
        trace.discovered.append({"title": hit.title[:200], "url": hit.url, "accepted": canonical is not None})
        if canonical is None or canonical in seen:
            if reason and canonical is None:
                trace.failed.append({"url": hit.url[:300], "reason": reason})
            continue
        seen.add(canonical)
        permitted.append((canonical, hit.title[:200]))
        if len(permitted) == MAX_FETCHES:
            break

    fetch_page = fetch or _default_fetch
    deadline = time.monotonic() + FETCH_BUDGET_SECONDS
    for url, title in permitted:
        if time.monotonic() >= deadline:
            trace.failed.append({"url": url, "reason": "The fetch time budget was used up."})
            continue
        try:
            text = await fetch_page(url, user_agent=settings.source_user_agent)
        except Exception:  # noqa: BLE001 - a page failure must not abort the investigation
            logger.info("Research fetch failed for a permitted host")
            text = None
        if not text:
            trace.failed.append({"url": url, "reason": "The page could not be read as an article."})
            continue
        item_id = await _persist(session, url, title, text)
        if item_id is None:
            trace.failed.append({"url": url, "reason": "The article could not be stored."})
            continue
        trace.fetched.append(url)
        trace.evidence_ids.append(item_id)

    trace.elapsed_ms = _elapsed(started)
    if search_error and not trace.fetched:
        trace.status = "failed" if stored_count == 0 else "partial_failure"
        trace.note = search_error
    elif trace.failed and trace.fetched:
        trace.status = "partial_failure"
        trace.note = "Some permitted pages could not be read. The answer uses the pages that were."
    elif search_error:
        trace.status = "partial_failure"
        trace.note = search_error
    else:
        trace.status = "live_search_completed"
        if not trace.fetched:
            trace.note = "The search returned no permitted article that could be read."
    return trace


async def _default_fetch(url: str, *, user_agent: str) -> str | None:
    return await fetch_article_text(url, user_agent=user_agent, timeout=8)


async def _persist(session: AsyncSession, url: str, title: str, text: str) -> str | None:
    from urllib.parse import urlsplit

    host = (urlsplit(url).hostname or "").lower()
    slug = _HOST_SLUG.get(host)
    if slug is None:
        return None
    source = await sources_repo.get_source_by_slug(session, slug)
    if source is None:
        return None
    excerpt = text[:1000]
    result = await upsert_observed_item(
        session,
        SourceItemUpsert(
            source_id=source.id,
            external_id=None,
            canonical_url=url,  # type: ignore[arg-type]
            title=title or url,
            content_hash=compute_content_hash(title or url, excerpt),
            normalized_text=excerpt,
            raw_metadata={"article_text": text[:4000], "research": True},
            observed_at=datetime.now(UTC),
        ),
    )
    return str(result.item.id)


def _elapsed(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
