"""Pure normalization helpers shared by adapters. No I/O."""

import hashlib
import re
import unicodedata
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

HASH_SCHEME = "v1"  # bump if the hashing recipe changes; stored hashes carry it as a prefix
MAX_EXCERPT_CHARS = 1000

_WHITESPACE = re.compile(r"\s+")
_TRACKING_PARAMS = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid", "_ga", "yclid"}
_DEFAULT_PORTS = {"http": 80, "https": 443}


def collapse_whitespace(text: str) -> str:
    """NFC-normalize and collapse all whitespace runs to single spaces."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", text)).strip()


def clean_text(text: str | None, *, max_chars: int | None = None) -> str | None:
    """Trim surrounding whitespace; blank becomes None. Optionally cap length (permitted excerpt)."""
    if text is None:
        return None
    cleaned = unicodedata.normalize("NFC", text).strip()
    if not cleaned:
        return None
    if max_chars is not None and len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip()
    return cleaned


def compute_content_hash(title: str, text: str | None) -> str:
    """Fingerprint of what we store about an item: its title and excerpt.

    Whitespace-only differences do not count as edits; any wording change does.
    """
    payload = f"{collapse_whitespace(title)}\n{collapse_whitespace(text or '')}"
    return f"{HASH_SCHEME}:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def canonicalize_url(raw: str, *, base: str | None = None) -> str:
    """Return a stable form of ``raw`` for deduplication, or raise ``ValueError``.

    Lower-cases scheme/host, drops fragment, default port, tracking parameters and userinfo is
    rejected. Query parameters are sorted. The path is left untouched (it may be case-sensitive).
    """
    candidate = raw.strip()
    if not candidate:
        raise ValueError("empty URL")
    if base:
        candidate = urljoin(base, candidate)
    parts = urlsplit(candidate)

    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise ValueError("URL scheme must be http or https")
    if parts.username or parts.password:
        raise ValueError("URL must not contain credentials")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise ValueError("URL has no host")
    try:
        port = parts.port
    except ValueError:
        raise ValueError("URL has an invalid port") from None

    netloc = f"[{host}]" if ":" in host else host
    if port is not None and port != _DEFAULT_PORTS[scheme]:
        netloc = f"{netloc}:{port}"

    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(sorted(query_pairs))
    return urlunsplit((scheme, netloc, parts.path or "/", query, ""))


def parse_rfc822_datetime(value: str | None) -> datetime | None:
    """Parse an RSS ``pubDate``. Returns UTC, or None if absent/unparseable/timezone-less."""
    if not value or not value.strip():
        return None
    try:
        parsed = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError, IndexError):
        return None
    if parsed.tzinfo is None:  # no zone stated: we do not guess one
        return None
    return parsed.astimezone(UTC)


def parse_utc_instant(day: str | None, time_of_day: str | None) -> datetime | None:
    """Combine ``YYYY-MM-DD`` and ``HH:MM:SS[Z|+hh:mm]`` into UTC; None unless both are valid.

    A time without an explicit zone is rejected rather than assumed to be UTC.
    """
    if not day or not time_of_day:
        return None
    try:
        parsed = datetime.fromisoformat(f"{day}T{time_of_day}")
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
