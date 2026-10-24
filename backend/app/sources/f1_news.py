"""Official Formula 1 news adapter (RSS 2.0 feed published by formula1.com).

Verified 2026-10-24: ``robots.txt`` allows ``/``; the feed is served at
``/rss/news/latest.rss`` (it redirects within formula1.com) with ~10 items carrying only
``title``, ``description``, ``link``, ``guid`` and ``dc:creator``. **The feed has no publication
date**, so ``published_at`` is always NULL for these items: it is never invented from the fetch time.

Formula1.com's RSS Terms of Use (legal notices page) allow non-commercial use only, forbid
modifying feed content, and require links straight to the original page. Accordingly this adapter
keeps the title and description verbatim (whitespace-trimmed, excerpt-capped), stores nothing else
from the article, and always keeps the original link.
"""

import re
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from app.sources.base import AdapterResult, FetchContext, NormalizedSourceItem
from app.sources.errors import SourceParseError
from app.sources.http import BoundHttp
from app.sources.normalize import (
    MAX_EXCERPT_CHARS,
    canonicalize_url,
    clean_text,
    compute_content_hash,
    parse_rfc822_datetime,
)

SLUG = "f1-news-rss"
ALLOWED_LINK_HOSTS = frozenset({"www.formula1.com", "formula1.com"})

# Article URLs end in a short id after the last dot: .../article/some-slug.4RPi7TTxLPbQv2rXIDvFPk
_TRAILING_ID = re.compile(r"\.([A-Za-z0-9]{10,})$")
_ARTICLE_PATH = re.compile(r"/latest/article/")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(item: Element, name: str) -> str | None:
    for child in item:
        if _local(child.tag) == name:
            return child.text
    return None


def _external_id(canonical_url: str, guid: str | None) -> str | None:
    last_segment = canonical_url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    match = _TRAILING_ID.search(last_segment)
    if match:
        return match.group(1)  # survives a headline (slug) edit that changes the URL
    return clean_text(guid)


def parse_f1_rss(body: bytes, *, feed_url: str, limit: int) -> AdapterResult:
    try:
        root = SafeET.fromstring(body, forbid_dtd=True)
    except (SafeET.ParseError, DefusedXmlException):
        raise SourceParseError("Feed is not well-formed XML.") from None
    if _local(root.tag) != "rss":
        raise SourceParseError("Response is not an RSS feed.")
    channel = next((c for c in root if _local(c.tag) == "channel"), None)
    if channel is None:
        raise SourceParseError("RSS feed has no channel.")

    raw_items = [c for c in channel if _local(c.tag) == "item"]
    result = AdapterResult()
    if len(raw_items) > limit:
        result.warnings.append(f"Feed has {len(raw_items)} items; only the first {limit} were read.")
        raw_items = raw_items[:limit]

    seen_urls: set[str] = set()
    seen_ids: set[str] = set()
    for element in raw_items:
        title = clean_text(_child_text(element, "title"))
        link = clean_text(_child_text(element, "link"))
        if not title or not link:
            result.invalid_records += 1
            continue
        try:
            canonical = canonicalize_url(link, base=feed_url)
        except ValueError:
            result.invalid_records += 1
            continue
        host = canonical.split("//", 1)[1].split("/", 1)[0].split(":", 1)[0]
        if host not in ALLOWED_LINK_HOSTS:  # provenance: only formula1.com pages are first-party
            result.invalid_records += 1
            continue

        guid = clean_text(_child_text(element, "guid"))
        external_id = _external_id(canonical, guid)
        if canonical in seen_urls or (external_id and external_id in seen_ids):
            result.warnings.append("Duplicate item in feed ignored.")
            continue
        seen_urls.add(canonical)
        if external_id:
            seen_ids.add(external_id)

        pub_raw = clean_text(_child_text(element, "pubDate"))
        published_at = parse_rfc822_datetime(pub_raw)
        if pub_raw and published_at is None:
            result.warnings.append("An item had an unusable pubDate; published_at left empty.")

        description = clean_text(_child_text(element, "description"), max_chars=MAX_EXCERPT_CHARS)
        result.items.append(
            NormalizedSourceItem(
                external_id=external_id,
                canonical_url=canonical,
                title=title,
                author=clean_text(_child_text(element, "creator")),
                published_at=published_at,
                normalized_text=description,
                content_hash=compute_content_hash(title, description),
                item_type="article" if _ARTICLE_PATH.search(canonical) else None,
                raw_metadata={"original_url": link, "guid": guid},
            )
        )
    if raw_items and not result.items:
        # Items exist but none is usable: the feed format probably changed. That is a failure,
        # not an empty feed.
        raise SourceParseError("The feed has items but none could be parsed.")
    return result


class F1NewsRssAdapter:
    slug = SLUG

    def __init__(self, http: BoundHttp, *, feed_url: str) -> None:
        self._http = http
        self._feed_url = feed_url

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        response = await self._http.get(
            self._feed_url, accept="application/rss+xml, application/xml;q=0.9, text/xml;q=0.9"
        )
        result = parse_f1_rss(response.body, feed_url=response.url, limit=ctx.limit)
        result.requests_made = self._http.requests_made
        return result
