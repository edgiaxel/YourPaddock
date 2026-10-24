"""Retry, backoff, rate limiting, budget, redirect and size rules of the polite HTTP client."""

import httpx
import pytest

from app.db.enums import ErrorKind
from app.sources.errors import SourceError, SourceParseError
from tests.support import FakeClock, make_client, policy


class Script:
    """Replies with the given outcomes in order (the last one repeats). Records requests."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.outcomes[min(len(self.requests), len(self.outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, httpx.Response):
            return outcome
        status, *rest = outcome if isinstance(outcome, tuple) else (outcome,)
        return httpx.Response(status, headers=rest[0] if rest else {}, text=f"body-{status}")


def ok(text="ok", **kw):
    return httpx.Response(200, text=text, **kw)


async def get(script, *, max_requests=20, interval=0.0, hosts=("example.test",), **client_kw):
    client, clock = make_client(script, **client_kw)
    bound = client.bind(policy(*hosts, interval=interval, max_requests=max_requests))
    try:
        return await bound.get("https://example.test/feed"), bound, clock
    finally:
        await client.aclose()


async def get_error(script, **kw) -> tuple[SourceError, Script, FakeClock]:
    client, clock = make_client(script, **{k: v for k, v in kw.items() if k in ("max_retries", "backoff", "max_bytes", "retry_after_cap")})
    bound = client.bind(policy(interval=kw.get("interval", 0.0), max_requests=kw.get("max_requests", 20)))
    with pytest.raises(SourceError) as excinfo:
        await bound.get(kw.get("url", "https://example.test/feed"))
    await client.aclose()
    return excinfo.value, script, clock


async def test_success_sends_identifying_user_agent_and_returns_body():
    script = Script(ok("hello"))
    response, bound, _ = await get(script)
    assert response.status == 200 and response.text() == "hello"
    assert script.requests[0].headers["user-agent"] == "TestAgent/1.0"
    assert bound.requests_made == 1


async def test_transient_5xx_is_retried_with_exponential_backoff_then_succeeds():
    script = Script(503, 502, ok())
    response, bound, clock = await get(script)
    assert response.status == 200
    assert len(script.requests) == 3 and bound.requests_made == 3
    assert clock.sleeps == [1.0, 2.0]  # backoff * 2**attempt (jitter pinned to 0 in tests)


async def test_retries_are_bounded_and_the_final_error_is_reported():
    err, script, clock = await get_error(Script(503))
    assert len(script.requests) == 3  # 1 attempt + 2 retries, never more
    assert err.kind == ErrorKind.HTTP_STATUS and "503" in err.message and "3 attempts" in err.message
    assert clock.sleeps == [1.0, 2.0]


async def test_timeouts_and_connection_errors_are_retried_and_classified():
    err, script, _ = await get_error(Script(httpx.ReadTimeout("slow")))
    assert err.kind == ErrorKind.TIMEOUT and len(script.requests) == 3
    err, script, _ = await get_error(Script(httpx.ConnectError("no route")))
    assert err.kind == ErrorKind.NETWORK and len(script.requests) == 3


async def test_recovery_after_a_timeout():
    script = Script(httpx.ConnectTimeout("t"), ok())
    response, _, _ = await get(script)
    assert response.status == 200 and len(script.requests) == 2


async def test_429_honours_retry_after_within_the_cap():
    script = Script((429, {"Retry-After": "2"}), ok())
    response, _, clock = await get(script)
    assert response.status == 200 and clock.sleeps == [2.0]


async def test_429_with_unreasonable_retry_after_stops_immediately():
    err, script, clock = await get_error(Script((429, {"Retry-After": "3600"})))
    assert err.kind == ErrorKind.RATE_LIMITED
    assert len(script.requests) == 1 and clock.sleeps == []  # we do not wait an hour or hammer the server


async def test_persistent_429_is_reported_as_rate_limited():
    err, _, _ = await get_error(Script(429))
    assert err.kind == ErrorKind.RATE_LIMITED


@pytest.mark.parametrize("status", [401, 403, 451])
async def test_access_refusals_are_never_retried_or_bypassed(status):
    err, script, clock = await get_error(Script(status))
    assert err.kind == ErrorKind.BLOCKED
    assert len(script.requests) == 1 and clock.sleeps == []


@pytest.mark.parametrize("status", [400, 404, 410])
async def test_other_client_errors_fail_fast_without_retry(status):
    err, script, _ = await get_error(Script(status))
    assert err.kind == ErrorKind.HTTP_STATUS and str(status) in err.message
    assert len(script.requests) == 1


async def test_error_messages_never_contain_urls_or_response_bodies():
    err, _, _ = await get_error(Script(500), url="https://example.test/feed?secret=token123")
    assert "token123" not in err.message and "body-500" not in err.message and "http" not in err.message


async def test_requests_to_one_host_are_spaced_by_the_minimum_interval():
    client, clock = make_client(Script(ok()))
    bound = client.bind(policy(interval=2.0))
    await bound.get("https://example.test/a")
    await bound.get("https://example.test/b")
    await bound.get("https://example.test/c")
    assert clock.sleeps == [2.0, 2.0]
    await client.aclose()


async def test_rate_limit_state_is_per_host():
    client, clock = make_client(Script(ok()))
    bound = client.bind(policy("one.test", "two.test", interval=5.0))
    await bound.get("https://one.test/a")
    await bound.get("https://two.test/a")
    assert clock.sleeps == []
    await client.aclose()


async def test_request_budget_counts_retries_and_stops_the_fetch():
    err, script, _ = await get_error(Script(503), max_requests=2)
    assert err.kind == ErrorKind.BUDGET and len(script.requests) == 2


async def test_budget_is_per_bound_adapter_not_shared():
    client, _ = make_client(Script(ok()))
    a, b = client.bind(policy(max_requests=1)), client.bind(policy(max_requests=1))
    await a.get("https://example.test/x")
    await b.get("https://example.test/x")  # b has its own budget
    with pytest.raises(SourceError) as excinfo:
        await a.get("https://example.test/x")
    assert excinfo.value.kind == ErrorKind.BUDGET
    await client.aclose()


async def test_same_host_redirect_is_followed():
    def handler(request):
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return ok("moved")

    client, _ = make_client(handler)
    response = await client.bind(policy()).get("https://example.test/old")
    assert response.text() == "moved" and response.url.endswith("/new")
    await client.aclose()


async def test_redirect_to_another_host_is_refused_before_any_request_is_sent():
    seen: list[str] = []

    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://evil.test/steal"})

    client, _ = make_client(handler)
    with pytest.raises(SourceError) as excinfo:
        await client.bind(policy()).get("https://example.test/a")
    assert excinfo.value.kind == ErrorKind.BLOCKED and seen == ["example.test"]
    await client.aclose()


async def test_downgrade_to_http_and_redirect_loops_are_refused():
    def to_http(request):
        return httpx.Response(302, headers={"location": "http://example.test/a"})

    client, _ = make_client(to_http)
    with pytest.raises(SourceError) as excinfo:
        await client.bind(policy()).get("https://example.test/a")
    assert excinfo.value.kind == ErrorKind.BLOCKED

    def loop(request):
        return httpx.Response(302, headers={"location": "/again"})

    client2, _ = make_client(loop)
    with pytest.raises(SourceError) as excinfo:
        await client2.bind(policy()).get("https://example.test/a")
    assert excinfo.value.kind == ErrorKind.HTTP_STATUS and "redirect" in excinfo.value.message.lower()
    await client.aclose()
    await client2.aclose()


async def test_hosts_outside_the_allowlist_and_plain_http_are_never_requested():
    script = Script(ok())
    client, _ = make_client(script)
    bound = client.bind(policy("example.test"))
    for url in ("https://other.test/x", "http://example.test/x"):
        with pytest.raises(SourceError) as excinfo:
            await bound.get(url)
        assert excinfo.value.kind == ErrorKind.BLOCKED
    assert script.requests == []
    await client.aclose()


async def test_oversized_responses_are_rejected():
    err, _, _ = await get_error(Script(ok("x" * 5000)), max_bytes=1000)
    assert err.kind == ErrorKind.PARSE and "size limit" in err.message


async def test_invalid_json_is_a_parse_error():
    response, _, _ = await get(Script(ok("<html>captcha</html>")))
    with pytest.raises(SourceParseError):
        response.json()
