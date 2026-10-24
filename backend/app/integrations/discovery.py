"""Optional search. Results are leads with original URLs, not verified evidence.

SerpApi is preferred when configured. Browserbase Search is the alternative.
Neither runs unless a caller asks, and neither is given to the model as a fact.
"""

from dataclasses import dataclass

import httpx

from app.core.config import Settings

_PREFERRED_SITES = "site:formula1.com OR site:fia.com"


class DiscoveryError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class DiscoveryHit:
    title: str
    url: str
    snippet: str | None
    provider: str

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "provider": self.provider,
            "verified": False,
        }


class SerpApiClient:
    def __init__(self, api_key: str, *, max_results: int = 5, timeout: float = 15, transport=None) -> None:
        self._key = api_key
        self._max = max(1, min(max_results, 10))
        self._timeout = timeout
        self._transport = transport

    async def search(self, question: str) -> list[DiscoveryHit]:
        query = f"{question[:160]} ({_PREFERRED_SITES})"
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.get(
                    "https://serpapi.com/search.json",
                    params={
                        "engine": "google",
                        "q": query,
                        "num": self._max,
                        "api_key": self._key,
                    },
                )
        except httpx.TimeoutException as exc:
            raise DiscoveryError("SerpApi did not answer within the time limit.") from exc
        except httpx.HTTPError as exc:
            raise DiscoveryError("SerpApi could not be reached.") from exc
        if response.status_code in (401, 403):
            raise DiscoveryError("SerpApi rejected the API key.")
        if response.status_code == 429:
            raise DiscoveryError("SerpApi rate limit reached. Try again later.")
        if response.status_code >= 400:
            raise DiscoveryError(f"SerpApi returned HTTP {response.status_code}.")
        try:
            body = response.json()
        except ValueError as exc:
            raise DiscoveryError("SerpApi returned a response that was not JSON.") from exc
        if isinstance(body, dict) and body.get("error"):
            raise DiscoveryError("SerpApi refused the query.")
        hits = []
        for row in (body.get("organic_results") or [])[: self._max]:
            if not isinstance(row, dict) or not row.get("link"):
                continue
            hits.append(
                DiscoveryHit(
                    title=str(row.get("title") or row["link"])[:200],
                    url=str(row["link"]),
                    snippet=(str(row["snippet"])[:300] if row.get("snippet") else None),
                    provider="serpapi",
                )
            )
        return hits


class BrowserbaseSearchClient:
    """Browserbase Search API. This does not open a browser session."""

    def __init__(
        self,
        api_key: str,
        *,
        mode: str = "fast",
        max_results: int = 5,
        timeout: float = 20,
        transport=None,
    ) -> None:
        self._key = api_key
        self._mode = mode if mode in ("fast", "advanced") else "fast"
        self._max = max(1, min(max_results, 10))
        self._timeout = timeout
        self._transport = transport

    async def search(self, question: str) -> list[DiscoveryHit]:
        query = f"{question[:140]} formula1.com OR fia.com"[:200]
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(
                    "https://api.browserbase.com/v1/search",
                    headers={"x-bb-api-key": self._key, "content-type": "application/json"},
                    json={"query": query, "numResults": self._max, "provider": "parallel", "mode": self._mode},
                )
        except httpx.TimeoutException as exc:
            raise DiscoveryError("Browserbase search did not answer within the time limit.") from exc
        except httpx.HTTPError as exc:
            raise DiscoveryError("Browserbase search could not be reached.") from exc
        if response.status_code in (401, 403):
            raise DiscoveryError("Browserbase rejected the API key or has not enabled search for this project.")
        if response.status_code == 429:
            raise DiscoveryError("Browserbase search rate limit reached. Try again later.")
        if response.status_code >= 400:
            raise DiscoveryError(f"Browserbase search returned HTTP {response.status_code}.")
        try:
            body = response.json()
        except ValueError as exc:
            raise DiscoveryError("Browserbase search returned a response that was not JSON.") from exc
        hits = []
        for row in (body.get("results") or [])[: self._max]:
            if not isinstance(row, dict) or not row.get("url"):
                continue
            hits.append(
                DiscoveryHit(
                    title=str(row.get("title") or row["url"])[:200],
                    url=str(row["url"]),
                    snippet=None,
                    provider="browserbase",
                )
            )
        return hits


class BrowserbaseSessionClient:
    """Starts one hosted browser session. Not used by refresh or Ask Paddock.

    Configured sources are fetched with ordinary HTTP. A session also needs
    BROWSERBASE_PROJECT_ID, which is separate from the search key.
    """

    def __init__(self, api_key: str | None, project_id: str | None, *, timeout: float = 20, transport=None) -> None:
        self._key = api_key
        self._project_id = project_id
        self._timeout = timeout
        self._transport = transport

    async def open_session(self) -> str:
        if not self._key:
            raise DiscoveryError("BROWSERBASE_API_KEY is not set. Browser sessions are disabled.")
        if not self._project_id:
            raise DiscoveryError(
                "BROWSERBASE_PROJECT_ID is not set. Browser sessions are disabled; use ordinary HTTP for permitted sources."
            )
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(
                    "https://api.browserbase.com/v1/sessions",
                    headers={"x-bb-api-key": self._key, "content-type": "application/json"},
                    json={"projectId": self._project_id, "timeout": 60, "keepAlive": False},
                )
        except httpx.HTTPError as exc:
            raise DiscoveryError("Browserbase could not be reached.") from exc
        if response.status_code in (401, 403):
            raise DiscoveryError("Browserbase rejected the API key.")
        if response.status_code >= 400:
            raise DiscoveryError(f"Browserbase returned HTTP {response.status_code}.")
        try:
            session_id = response.json().get("id")
        except ValueError as exc:
            raise DiscoveryError("Browserbase returned a response that was not JSON.") from exc
        if not session_id:
            raise DiscoveryError("Browserbase did not return a session id.")
        return str(session_id)


async def discover(settings: Settings, question: str) -> tuple[list[dict], str | None]:
    serp_key = settings.serpapi_api_key.get_secret_value() if settings.serpapi_api_key else ""
    bb_key = settings.browserbase_api_key.get_secret_value() if settings.browserbase_api_key else ""
    try:
        if serp_key.strip():
            hits = await SerpApiClient(serp_key, max_results=settings.discovery_max_results).search(question)
            return [hit.as_dict() for hit in hits], None
        if bb_key.strip():
            hits = await BrowserbaseSearchClient(
                bb_key, mode=settings.browserbase_search_mode, max_results=settings.discovery_max_results,
            ).search(question)
            return [hit.as_dict() for hit in hits], None
    except DiscoveryError as exc:
        return [], exc.message
    return [], "No search provider is configured. Set SERPAPI_API_KEY or BROWSERBASE_API_KEY."
