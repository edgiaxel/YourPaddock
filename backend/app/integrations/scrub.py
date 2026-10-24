"""Strip secrets and article text from telemetry before it leaves the process."""

import re
from typing import Any

_SECRET_KEY = re.compile(r"authorization|cookie|token|password|secret|api[_-]?key|dsn|credential", re.I)
_SECRET_VALUE = re.compile(r"(sk-|sntrys_|Bearer\s+\S+|https://[^\s@]+@[^\s]+)", re.I)
_LONG_TEXT_KEYS = frozenset({
    "prompt", "excerpt", "article", "normalized_text", "question", "answer", "body", "data",
})


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("cookies", None)
        request.pop("data", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                key: "[redacted]" if _SECRET_KEY.search(key) else value
                for key, value in headers.items()
            }
        query = request.get("query_string")
        if isinstance(query, str) and query:
            request["query_string"] = "[redacted]"
    extra = event.get("extra")
    if isinstance(extra, dict):
        event["extra"] = {key: _scrub_value(key, value) for key, value in extra.items()}
    event.pop("breadcrumbs", None)
    return event


def _scrub_value(key: str, value: Any) -> Any:
    if _SECRET_KEY.search(key) or key.lower() in _LONG_TEXT_KEYS:
        return "[redacted]"
    if isinstance(value, str) and _SECRET_VALUE.search(value):
        return "[redacted]"
    if isinstance(value, str) and len(value) > 300:
        return value[:300] + "…"
    return value
