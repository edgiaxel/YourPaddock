"""FIA documents index, read with one Browserbase Fetch call.

The official site has no news feed for these documents. This adapter reads the public
documents index only: titles and original links, not the PDF bodies. It does not use a
browser session or a proxy.
"""

import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from app.db.enums import ErrorKind
from app.integrations.browserbase_fetch import BrowserbaseFetchClient
from app.integrations.discovery import DiscoveryError
from app.sources.base import AdapterResult, FetchContext, NormalizedSourceItem
from app.sources.errors import SourceError
from app.sources.normalize import canonicalize_url, clean_text, compute_content_hash

SLUG = "fia-documents"
INDEX_URL = "https://www.fia.com/documents"
_ALLOWED_HOSTS = frozenset({"www.fia.com", "fia.com"})
_DOC_PATH = re.compile(r"(/documents/|\.pdf$)", re.I)


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if href:
            self._href = href
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._parts)))
            self._href = None
            self._parts = []


def parse_fia_index(html: str, *, page_url: str, limit: int) -> AdapterResult:
    parser = _LinkParser()
    parser.feed(html)
    result = AdapterResult()
    seen: set[str] = set()
    for href, text in parser.links:
        absolute = urljoin(page_url, href.strip())
        try:
            canonical = canonicalize_url(absolute)
        except ValueError:
            result.invalid_records += 1
            continue
        host = (urlsplit(canonical).hostname or "").lower()
        if host not in _ALLOWED_HOSTS or not _DOC_PATH.search(canonical):
            continue
        if canonical.rstrip("/") == INDEX_URL.rstrip("/"):
            continue
        flat = " ".join(text.split())
        published = None
        if "Published on" in flat:
            name, _, when = flat.partition("Published on")
            title = clean_text(name, max_chars=200)
            published = clean_text("Published on " + when, max_chars=80)
        else:
            title = clean_text(flat, max_chars=200)
        if not title or len(title) < 8:
            continue
        if canonical in seen:
            continue
        seen.add(canonical)
        result.items.append(
            NormalizedSourceItem(
                canonical_url=canonical,
                title=title,
                normalized_text=published,
                content_hash=compute_content_hash(title, None),
                item_type="document",
                raw_metadata={"index_url": page_url},
            )
        )
        if len(result.items) >= limit:
            break
    if parser.links and not result.items:
        raise SourceError(ErrorKind.PARSE, "The FIA documents page had links, but none were document links.")
    return result


class FiaDocumentsAdapter:
    slug = SLUG

    def __init__(self, client: BrowserbaseFetchClient, *, index_url: str = INDEX_URL) -> None:
        self._client = client
        self._index_url = index_url

    async def fetch(self, ctx: FetchContext) -> AdapterResult:
        try:
            status, html = await self._client.fetch_html(self._index_url)
        except DiscoveryError as exc:
            raise SourceError(ErrorKind.NETWORK, exc.message) from exc
        if status in (401, 403):
            raise SourceError(ErrorKind.BLOCKED, "FIA documents refused the request. It was not retried.")
        if status >= 400:
            raise SourceError(ErrorKind.HTTP_STATUS, f"FIA documents returned HTTP {status}.")
        result = parse_fia_index(html, page_url=self._index_url, limit=ctx.limit)
        result.requests_made = 1
        return result
