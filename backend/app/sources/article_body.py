"""Read the main text of a news article from its original page.

The HTML page is not stored. Trafilatura keeps the article and drops navigation,
ads, and comments. Only hosts we already ingest are fetched.
"""

import asyncio
import logging
from urllib.parse import urlsplit

import httpx
import trafilatura

logger = logging.getLogger(__name__)

MAX_ARTICLE_CHARS = 12_000
_ALLOWED_HOSTS = frozenset({
    "www.bbc.co.uk",
    "www.bbc.com",
    "bbc.co.uk",
    "bbc.com",
    "www.formula1.com",
    "formula1.com",
    "www.motorsport.com",
    "motorsport.com",
    "www.autosport.com",
    "autosport.com",
    "www.racefans.net",
    "racefans.net",
})


def allowed_article_host(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").lower() in _ALLOWED_HOSTS


def extract_article_text(html: str, *, url: str) -> str | None:
    """Return the article as plain text, or None when the page has no clear article."""
    extracted = trafilatura.extract(
        html,
        url=url,
        include_comments=False,
        include_tables=False,
        include_links=False,
        favor_precision=True,
    )
    if not extracted:
        return None
    text = "\n\n".join(part.strip() for part in extracted.splitlines() if part.strip())
    if len(text) < 280:
        return None
    if len(text) > MAX_ARTICLE_CHARS:
        text = text[: MAX_ARTICLE_CHARS - 1].rstrip() + "…"
    return text


async def fetch_article_text(url: str, *, user_agent: str, timeout: float = 20) -> str | None:
    if not allowed_article_host(url):
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            response = await client.get(
                url,
                headers={"User-Agent": user_agent, "Accept": "text/html"},
            )
    except httpx.HTTPError:
        logger.info("Article fetch failed for host %s", urlsplit(url).hostname)
        return None
    final_host = (response.url.host or "").lower()
    if response.status_code >= 400 or final_host not in _ALLOWED_HOSTS:
        return None
    if len(response.content) > 2_000_000:
        return None
    return await asyncio.to_thread(extract_article_text, response.text, url=str(response.url))
