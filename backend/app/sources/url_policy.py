"""Decide whether a discovered URL may be fetched.

Permitted news hosts only. IP literals, loopback names, and credentialed URLs are rejected
before any request is made.
"""

import ipaddress
from urllib.parse import urlsplit

from app.sources.article_body import _ALLOWED_HOSTS
from app.sources.normalize import canonicalize_url

_BLOCKED_HOSTS = frozenset({
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
})


def rejection_reason(url: str) -> str | None:
    """Return None when the URL may be fetched, otherwise a short safe reason."""
    try:
        canonical = canonicalize_url(url)
    except ValueError as exc:
        return str(exc)
    parts = urlsplit(canonical)
    if parts.scheme != "https":
        return "Only https pages are fetched."
    host = (parts.hostname or "").lower()
    if host in _BLOCKED_HOSTS or host.endswith(".localhost") or host.endswith(".local"):
        return "Local host names are not fetched."
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return "IP addresses are not fetched."
    if host not in _ALLOWED_HOSTS:
        return "Host is not a permitted news source."
    return None


def permitted_url(url: str) -> str | None:
    if rejection_reason(url) is not None:
        return None
    return canonicalize_url(url)
