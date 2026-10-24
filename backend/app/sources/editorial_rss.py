"""Editorial F1 news from public RSS feeds.

Each feed is fetched once per refresh. Stored fields are the title, a short excerpt, the
original URL, the publication time, and the feed's image URL. The article body is not stored.
"""

import re
from dataclasses import dataclass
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

_TAG = re.compile(r"<[^>]+>")
_IMAGE_TAGS = frozenset({"thumbnail", "content", "enclosure"})


@dataclass(frozen=True)
class EditorialFeed:
    slug: str
    name: str
    feed_url: str
    allowed_hosts: frozenset[str]
    attribution: str
    terms_url: str
    owner: str


FEEDS: tuple[EditorialFeed, ...] = (
    EditorialFeed(
        slug="bbc-sport-f1",
        name="BBC Sport — Formula 1",
        feed_url="https://feeds.bbci.co.uk/sport/formula1/rss.xml",
        allowed_hosts=frozenset({"www.bbc.co.uk", "www.bbc.com", "bbc.co.uk", "bbc.com"}),
        attribution="Headlines and images: BBC Sport. Each card links to the original BBC page.",
        terms_url="https://www.bbc.co.uk/usingthebbc/terms/",
        owner="BBC",
    ),
    EditorialFeed(
        slug="motorsport-f1",
        name="Motorsport.com — Formula 1",
        feed_url="https://www.motorsport.com/rss/f1/news/",
        allowed_hosts=frozenset({"www.motorsport.com", "motorsport.com"}),
        attribution="Headlines and images: Motorsport.com. Each card links to the original article.",
        terms_url="https://www.motorsport.com/info/terms-of-use/",
        owner="Motorsport Network",
    ),
    EditorialFeed(
        slug="autosport-f1",
        name="Autosport — Formula 1",
        feed_url="https://www.autosport.com/rss/f1/news/",
        allowed_hosts=frozenset({"www.autosport.com", "autosport.com"}),
        attribution="Headlines and images: Autosport. Each card links to the original article.",
        terms_url="https://www.autosport.com/info/terms-of-use/",
        owner="Motorsport Network",
    ),
    EditorialFeed(
        slug="racefans-f1",
        name="RaceFans",
        feed_url="https://www.racefans.net/feed/",
        allowed_hosts=frozenset({"www.racefans.net", "racefans.net"}),
        attribution="Headlines: RaceFans. Each card links to the original article.",
        terms_url="https://www.racefans.net/about/",
        owner="RaceFans",
    ),
)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(item: Element, name: str) -> str | None:
    for child in item:
        if _local(child.tag) == name:
            return child.text
    return None


def _image_url(item: Element) -> str | None:
    for child in item:
        if _local(child.tag) not in _IMAGE_TAGS:
            continue
        url = (child.attrib.get("url") or "").strip()
        if url.startswith("https://"):
            return url
    return None


def _excerpt(raw: str | None) -> str | None:
    if raw is None:
        return None
    return clean_text(_TAG.sub(" ", raw), max_chars=MAX_EXCERPT_CHARS)


def parse_editorial_feed(body: bytes, feed: EditorialFeed, *, limit: int) -> AdapterResult:
    try:
        root = SafeET.fromstring(body, forbid_dtd=True)
    except (SafeET.ParseError, DefusedXmlException):
        raise SourceParseError("Feed is not well-formed XML.") from None
    channel = next((child for child in root if _local(child.tag) == "channel"), None)
    if channel is None:
        raise SourceParseError("RSS feed has no channel.")
    raw_items = [child for child in channel if _local(child.tag) == "item"]
    result = AdapterResult()
    if len(raw_items) > limit:
        result.warnings.append(f"Feed has {len(raw_items)} items; only the first {limit} were read.")
        raw_items = raw_items[:limit]
    seen: set[str] = set()
    for element in raw_items:
        title = clean_text(_child_text(element, "title"))
        link = clean_text(_child_text(element, "link"))
        if not title or not link:
            result.invalid_records += 1
            continue
        try:
            canonical = canonicalize_url(link)
        except ValueError:
            result.invalid_records += 1
            continue
        host = canonical.split("/")[2].lower()
        if host not in feed.allowed_hosts or canonical in seen:
            result.invalid_records += 1
            continue
        seen.add(canonical)
        excerpt = _excerpt(_child_text(element, "description"))
        image = _image_url(element)
        result.items.append(
            NormalizedSourceItem(
                external_id=clean_text(_child_text(element, "guid")),
                canonical_url=canonical,
                title=title,
                published_at=parse_rfc822_datetime(clean_text(_child_text(element, "pubDate"))),
                normalized_text=excerpt,
                content_hash=compute_content_hash(title, excerpt),
                item_type="article",
                raw_metadata={"image_url": image, "original_url": link} if image else {"original_url": link},
            )
        )
    if raw_items and not result.items:
        raise SourceParseError("The feed has items but none could be parsed.")
    return result


class EditorialRssAdapter:
    def __init__(self, http: BoundHttp, feed: EditorialFeed) -> None:
        self.slug = feed.slug
        self._http = http
        self._feed = feed

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        response = await self._http.get(self._feed.feed_url, accept="application/rss+xml, application/xml, text/xml")
        result = parse_editorial_feed(response.body, self._feed, limit=ctx.limit)
        result.requests_made = self._http.requests_made
        return result
