"""A deliberately conservative async HTTP client for source adapters.

* Identifies itself with a configurable User-Agent.
* Hard timeouts, a response-size cap, https only, and a per-adapter host allowlist that is
  re-checked on every redirect hop (redirects are followed manually, at most 3).
* Per-host minimum interval between requests (rate limiting) and a per-adapter request budget.
* Bounded retries with exponential backoff + jitter for transient failures only (timeouts,
  connection errors, 429, 500/502/503/504). ``Retry-After`` is honoured up to a cap; if the
  server asks for longer we stop instead of waiting.
* 401/403/451 are reported as ``blocked`` and are never retried or worked around.
"""

import asyncio
import json
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from app.sources.errors import ErrorKind, SourceError, SourceParseError

MAX_REDIRECTS = 3
_RETRYABLE_STATUSES = {500, 502, 503, 504}
_BLOCKED_STATUSES = {401, 403, 451}
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 2  # retries after the first attempt
    backoff_seconds: float = 1.0  # delay before retry n is backoff * 2**n (+ jitter)
    max_backoff_seconds: float = 30.0
    max_retry_after_seconds: float = 30.0  # longer Retry-After => give up


@dataclass(frozen=True)
class RequestPolicy:
    """What one adapter is allowed to do."""

    allowed_hosts: frozenset[str]
    min_interval_seconds: float  # between request starts to the same host
    max_requests: int  # total requests (including retries) per fetch


@dataclass(frozen=True)
class FetchedResponse:
    url: str
    status: int
    headers: Mapping[str, str]
    body: bytes

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except (ValueError, UnicodeDecodeError):
            raise SourceParseError("Response body is not valid JSON.") from None


class _TooLarge(Exception):
    pass


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _retry_after_seconds(headers: Mapping[str, str]) -> float | None:
    raw = headers.get("retry-after")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None  # HTTP-date form: fall back to our own backoff


class PoliteHttpClient:
    """Shared across adapters in one run; rate-limit state is kept per host."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float,
        max_response_bytes: int,
        retry: RetryPolicy,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent},
            timeout=httpx.Timeout(timeout_seconds, connect=min(10.0, timeout_seconds)),
            follow_redirects=False,
            transport=transport,
        )
        self._max_bytes = max_response_bytes
        self._retry = retry
        self._sleep = sleep
        self._monotonic = monotonic
        self._jitter = jitter
        self._next_allowed: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def bind(self, policy: RequestPolicy) -> "BoundHttp":
        return BoundHttp(self, policy)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _throttle(self, host: str, min_interval: float) -> None:
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self._next_allowed.get(host, 0.0) - self._monotonic()
            if wait > 0:
                await self._sleep(wait)
            self._next_allowed[host] = self._monotonic() + min_interval

    async def _once(self, url: str, params: Mapping[str, Any] | None, accept: str) -> FetchedResponse:
        async with self._client.stream("GET", url, params=params, headers={"Accept": accept}) as response:
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > self._max_bytes:
                    raise _TooLarge
                chunks.append(chunk)
            return FetchedResponse(
                url=str(response.url),
                status=response.status_code,
                headers={k.lower(): v for k, v in response.headers.items()},
                body=b"".join(chunks),
            )

    async def request(
        self, url: str, params: Mapping[str, Any] | None, accept: str, bound: "BoundHttp"
    ) -> FetchedResponse:
        """One logical request: throttled, budgeted, retried on transient failure."""
        host = _host(url)
        attempts = self._retry.max_retries + 1
        for attempt in range(attempts):
            if bound.requests_made >= bound.policy.max_requests:
                raise SourceError(ErrorKind.BUDGET, f"Request budget ({bound.policy.max_requests}) exhausted.")
            bound.requests_made += 1
            await self._throttle(host, bound.policy.min_interval_seconds)

            failure: SourceError
            delay: float | None = None
            try:
                response = await self._once(url, params, accept)
            except httpx.TimeoutException:
                failure = SourceError(ErrorKind.TIMEOUT, f"Request to {host} timed out.")
            except httpx.TransportError:
                failure = SourceError(ErrorKind.NETWORK, f"Could not connect to {host}.")
            except _TooLarge:
                raise SourceError(ErrorKind.PARSE, f"Response from {host} exceeded the size limit.") from None
            else:
                status = response.status
                if status < 400:
                    return response
                if status in _BLOCKED_STATUSES:
                    raise SourceError(
                        ErrorKind.BLOCKED, f"{host} refused access (HTTP {status}); not retrying or bypassing."
                    )
                if status == 429 or status in _RETRYABLE_STATUSES:
                    retry_after = _retry_after_seconds(response.headers)
                    if retry_after is not None and retry_after > self._retry.max_retry_after_seconds:
                        raise SourceError(
                            ErrorKind.RATE_LIMITED,
                            f"{host} asked us to wait {int(retry_after)}s (HTTP {status}); not waiting that long.",
                        )
                    delay = retry_after
                    kind = ErrorKind.RATE_LIMITED if status == 429 else ErrorKind.HTTP_STATUS
                    failure = SourceError(kind, f"{host} returned HTTP {status}.")
                else:
                    raise SourceError(ErrorKind.HTTP_STATUS, f"{host} returned HTTP {status}.")

            if attempt == attempts - 1:
                suffix = "" if attempts == 1 else f" after {attempts} attempts"
                raise SourceError(failure.kind, f"{failure.message.rstrip('.')}{suffix}.")
            if delay is None:
                delay = self._retry.backoff_seconds * (2**attempt)
                delay += self._jitter() * self._retry.backoff_seconds
            await self._sleep(min(delay, self._retry.max_backoff_seconds))
        raise AssertionError("unreachable")  # pragma: no cover


@dataclass
class BoundHttp:
    """The client as seen by one adapter: its own allowlist, budget, and request counter."""

    client: PoliteHttpClient
    policy: RequestPolicy
    requests_made: int = field(default=0)

    def _check(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise SourceError(ErrorKind.BLOCKED, "Only https URLs are allowed.")
        if (parts.hostname or "").lower() not in self.policy.allowed_hosts:
            raise SourceError(ErrorKind.BLOCKED, f"Host {parts.hostname or '?'} is not allowed for this source.")

    async def get(
        self, url: str, *, params: Mapping[str, Any] | None = None, accept: str = "*/*"
    ) -> FetchedResponse:
        self._check(url)
        for _ in range(MAX_REDIRECTS + 1):
            response = await self.client.request(url, params, accept, self)
            if response.status not in _REDIRECT_STATUSES:
                return response
            location = response.headers.get("location")
            if not location:
                raise SourceError(ErrorKind.HTTP_STATUS, "Redirect without a Location header.")
            url = urljoin(url, location)
            params = None  # the redirect target already carries its query
            self._check(url)
        raise SourceError(ErrorKind.HTTP_STATUS, "Too many redirects.")
