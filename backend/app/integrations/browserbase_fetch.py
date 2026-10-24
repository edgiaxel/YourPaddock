"""Browserbase Fetch. One HTTP call for a page. It does not start a browser session.

Proxies stay off. The free plan does not include them, and the FIA documents index is a
public page.
"""

import httpx

from app.integrations.discovery import DiscoveryError


class BrowserbaseFetchClient:
    def __init__(self, api_key: str, *, timeout: float = 30, transport=None) -> None:
        self._key = api_key
        self._timeout = timeout
        self._transport = transport

    async def fetch_html(self, url: str) -> tuple[int, str]:
        response = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                    response = await client.post(
                        "https://api.browserbase.com/v1/fetch",
                        headers={"x-bb-api-key": self._key, "content-type": "application/json"},
                        json={"url": url, "allowRedirects": True},
                    )
            except httpx.TimeoutException as exc:
                raise DiscoveryError("Browserbase Fetch did not answer within the time limit.") from exc
            except httpx.HTTPError as exc:
                raise DiscoveryError("Browserbase Fetch could not be reached.") from exc
            if response.status_code not in (502, 503) or attempt == 1:
                break
        assert response is not None
        if response.status_code in (401, 403):
            raise DiscoveryError("Browserbase rejected the API key.")
        if response.status_code == 429:
            raise DiscoveryError("Browserbase Fetch rate limit reached. Try again later.")
        if response.status_code >= 400:
            raise DiscoveryError(f"Browserbase Fetch returned HTTP {response.status_code}.")
        try:
            body = response.json()
        except ValueError as exc:
            raise DiscoveryError("Browserbase Fetch returned a response that was not JSON.") from exc
        status = int(body.get("statusCode") or 0)
        content = body.get("content")
        if not isinstance(content, str):
            raise DiscoveryError("Browserbase Fetch did not return page text.")
        return status, content
