"""Test doubles for the network: no test talks to a real website."""

import copy
import itertools
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from app.ai.base import LLMError, LLMResponse, ProviderStatus
from app.core.config import Settings
from app.services.item_processing import ItemProcessor
from app.services.refresh_service import RefreshService
from app.sources.http import PoliteHttpClient, RequestPolicy, RetryPolicy
from app.sources.f1_news import SLUG as NEWS_SLUG
from app.sources.jolpica import SLUG as JOLPICA_SLUG
from app.sources.registry import default_specs

FIXTURES = Path(__file__).parent / "fixtures"

JOLPICA_HOST = "api.jolpi.ca"
F1_HOST = "www.formula1.com"
EDITORIAL_HOSTS = frozenset({
    "feeds.bbci.co.uk",
    "www.motorsport.com",
    "www.autosport.com",
    "www.racefans.net",
})
EMPTY_RSS = b'<?xml version="1.0"?><rss version="2.0"><channel><title>empty</title></channel></rss>'


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def fixture_json(name: str) -> dict[str, Any]:
    return json.loads(fixture_bytes(name))


class FakeClock:
    """Deterministic time: ``sleep`` advances the clock instead of waiting."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    clock: FakeClock | None = None,
    max_retries: int = 2,
    backoff: float = 1.0,
    max_bytes: int = 5_000_000,
    retry_after_cap: float = 30.0,
) -> tuple[PoliteHttpClient, FakeClock]:
    clock = clock or FakeClock()
    client = PoliteHttpClient(
        user_agent="TestAgent/1.0",
        timeout_seconds=5,
        max_response_bytes=max_bytes,
        retry=RetryPolicy(max_retries=max_retries, backoff_seconds=backoff, max_retry_after_seconds=retry_after_cap),
        transport=httpx.MockTransport(handler),
        sleep=clock.sleep,
        monotonic=clock.monotonic,
        jitter=lambda: 0.0,
    )
    return client, clock


def policy(*hosts: str, interval: float = 0.0, max_requests: int = 20) -> RequestPolicy:
    return RequestPolicy(allowed_hosts=frozenset(hosts or ("example.test",)), min_interval_seconds=interval,
                         max_requests=max_requests)


class FakeJolpica:
    """Serves the saved Jolpica fixtures with real ``limit``/``offset`` semantics.

    Mutate ``schedule``/``results``/... to simulate upstream changes. ``fail`` maps an endpoint
    name (schedule, results, driverstandings, constructorstandings) to an HTTP status to return,
    or to an Exception to raise from the transport.
    """

    def __init__(self) -> None:
        self.schedule = fixture_json("jolpica_schedule.json")
        self.results = fixture_json("jolpica_results.json")
        self.driverstandings = fixture_json("jolpica_driverstandings.json")
        self.constructorstandings = fixture_json("jolpica_constructorstandings.json")
        self.fail: dict[str, int | Exception] = {}
        self.headers: dict[str, dict[str, str]] = {}
        self.calls: list[str] = []

    def _endpoint(self, path: str) -> str:
        last = path.rsplit("/", 1)[-1].removesuffix(".json").lower()
        return "schedule" if last.isdigit() or last == "current" else last

    def __call__(self, request: httpx.Request) -> httpx.Response | None:
        if request.url.host != JOLPICA_HOST:
            return None
        endpoint = self._endpoint(request.url.path)
        self.calls.append(endpoint)
        failure = self.fail.get(endpoint)
        if isinstance(failure, Exception):
            raise failure
        if isinstance(failure, int):
            return httpx.Response(failure, headers=self.headers.get(endpoint, {}), text="upstream failure")
        limit = int(request.url.params.get("limit", 30))
        offset = int(request.url.params.get("offset", 0))
        if endpoint == "schedule":
            body = copy.deepcopy(self.schedule)
            races = body["MRData"]["RaceTable"]["Races"]
            body["MRData"].update(total=str(len(races)), limit=str(limit), offset=str(offset))
            body["MRData"]["RaceTable"]["Races"] = races[offset : offset + limit]
        elif endpoint == "results":
            body = copy.deepcopy(self.results)
            races = body["MRData"]["RaceTable"]["Races"]
            flat = [(r, row) for r in races for row in r["Results"]]
            regrouped: list[dict[str, Any]] = []
            for race, row in flat[offset : offset + limit]:
                if not regrouped or regrouped[-1]["round"] != race["round"]:
                    regrouped.append({**{k: v for k, v in race.items() if k != "Results"}, "Results": []})
                regrouped[-1]["Results"].append(row)
            body["MRData"].update(total=str(len(flat)), limit=str(limit), offset=str(offset))
            body["MRData"]["RaceTable"]["Races"] = regrouped
        elif endpoint in ("driverstandings", "constructorstandings"):
            body = copy.deepcopy(getattr(self, endpoint))
        else:
            return httpx.Response(404, text="not found")
        return httpx.Response(200, json=body, headers=self.headers.get(endpoint, {}))


class FakeWeb:
    """Routes requests to registered handlers. Unrouted requests are 404 and recorded."""

    def __init__(self) -> None:
        self.handlers: list[Callable[[httpx.Request], httpx.Response | None]] = []
        self.requests: list[httpx.Request] = []
        self.jolpica = FakeJolpica()
        self.feed_status: int | Exception = 200
        self.feed_body: bytes = fixture_bytes("f1_news_feed.xml")
        self.feed_requests = 0
        self.editorial_status: int = 200
        self.handlers.append(self.jolpica)
        self.handlers.append(self._feed)
        self.handlers.append(self._editorial)

    def _feed(self, request: httpx.Request) -> httpx.Response | None:
        if request.url.host != F1_HOST or not request.url.path.endswith(".rss"):
            return None
        self.feed_requests += 1
        if isinstance(self.feed_status, Exception):
            raise self.feed_status
        if self.feed_status != 200:
            return httpx.Response(self.feed_status, text="upstream failure")
        return httpx.Response(200, content=self.feed_body, headers={"content-type": "text/xml"})

    def _editorial(self, request: httpx.Request) -> httpx.Response | None:
        if request.url.host not in EDITORIAL_HOSTS:
            return None
        if self.editorial_status != 200:
            return httpx.Response(self.editorial_status, text="upstream failure")
        return httpx.Response(200, content=EMPTY_RSS, headers={"content-type": "text/xml"})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for handler in self.handlers:
            response = handler(request)
            if response is not None:
                return response
        return httpx.Response(404, text="not found")


T0 = datetime(2099, 3, 1, 12, 0, tzinfo=UTC)


def make_settings(**overrides) -> Settings:
    values = dict(_env_file=None, jolpica_season="2099", refresh_manual_cooldown_seconds=0,
                  source_retry_backoff_seconds=0, database_url=None, llm_provider="none")
    return Settings(**(values | overrides))


class StepClock:
    """Each call is one minute later than the previous one (retrieval timestamps stay ordered)."""

    def __init__(self, start: datetime = T0) -> None:
        self._times = (start + timedelta(minutes=i) for i in itertools.count())

    def __call__(self) -> datetime:
        return next(self._times)


def make_service(database, web: FakeWeb, *, settings: Settings | None = None, specs=None, clock=None,
                 llm=None, process_items: bool = True) -> RefreshService:
    settings = settings or make_settings()
    clock = clock or StepClock()
    return RefreshService(
        database,
        settings,
        specs if specs is not None else [
            spec for spec in default_specs(settings) if spec.slug in {NEWS_SLUG, JOLPICA_SLUG}
        ],
        http_factory=lambda: make_client(web, clock=FakeClock(), max_retries=settings.source_max_retries)[0],
        clock=clock,
        processor=ItemProcessor(database, settings, llm, clock=clock) if process_items else None,
    )


class FakeLLM:
    """Scripted model: returns queued outputs (dicts are JSON-encoded) or raises queued errors."""

    provider = "fake"
    model = "fake-gemma"

    def __init__(self, *outputs) -> None:
        self.outputs = list(outputs)
        self.calls: list[str] = []

    async def generate_json(self, *, system: str, prompt: str, schema: dict, max_tokens: int = 700) -> LLMResponse:
        self.calls.append(prompt)
        if not self.outputs:
            raise LLMError("No scripted output left.")
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return LLMResponse(text=out if isinstance(out, str) else json.dumps(out), latency_ms=5)

    async def status(self) -> ProviderStatus:
        return ProviderStatus(self.provider, self.model, reachable=True, model_available=True)


