from datetime import UTC, datetime

import pytest

from app.sources.normalize import (
    canonicalize_url,
    clean_text,
    collapse_whitespace,
    compute_content_hash,
    parse_iso_date,
    parse_rfc822_datetime,
    parse_utc_instant,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("HTTPS://WWW.Formula1.COM/en/latest/article/x.abc#comments", "https://www.formula1.com/en/latest/article/x.abc"),
        ("https://example.test:443/a", "https://example.test/a"),
        ("http://example.test:80/a", "http://example.test/a"),
        ("https://example.test:8443/a", "https://example.test:8443/a"),
        ("https://example.test", "https://example.test/"),
        ("https://example.test./a", "https://example.test/a"),
        ("https://example.test/a?utm_source=x&b=2&a=1&fbclid=zzz", "https://example.test/a?a=1&b=2"),
        ("https://example.test/a?b=2&a=1", "https://example.test/a?a=1&b=2"),
        ("  https://example.test/Path/Case  ", "https://example.test/Path/Case"),  # path case preserved
    ],
)
def test_canonicalize_url(raw, expected):
    assert canonicalize_url(raw) == expected


def test_canonicalize_resolves_relative_links_against_base():
    assert canonicalize_url("/en/latest/a.1", base="https://www.formula1.com/rss/x.rss") == (
        "https://www.formula1.com/en/latest/a.1"
    )


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "ftp://example.test/a", "javascript:alert(1)", "https://user:pw@example.test/a", "//", "https://example.test:99999/a"],
)
def test_canonicalize_rejects_unsafe_or_invalid_urls(bad):
    with pytest.raises(ValueError):
        canonicalize_url(bad)


def test_equivalent_urls_share_one_canonical_form():
    variants = [
        "https://Example.test/a?x=1&y=2#top",
        "https://example.test:443/a?y=2&x=1",
        "https://example.test/a?utm_campaign=q&y=2&x=1",
    ]
    assert len({canonicalize_url(v) for v in variants}) == 1


def test_content_hash_ignores_whitespace_but_not_wording():
    base = compute_content_hash("Title here", "Body text")
    assert compute_content_hash("  Title   here ", "Body\n text") == base
    assert compute_content_hash("Title here", "Body text!") != base
    assert compute_content_hash("title here", "Body text") != base  # case edits are edits
    assert compute_content_hash("Title here", None) == compute_content_hash("Title here", "")
    assert base.startswith("v1:") and len(base) == 3 + 64


def test_text_helpers():
    assert collapse_whitespace(" a \n\t b  ") == "a b"
    assert clean_text("  hi  ") == "hi"
    assert clean_text("   ") is None and clean_text(None) is None
    assert clean_text("abcdef", max_chars=3) == "abc"


def test_rfc822_dates():
    assert parse_rfc822_datetime("Fri, 23 Oct 2026 18:47:27 GMT") == datetime(2026, 10, 23, 18, 47, 27, tzinfo=UTC)
    assert parse_rfc822_datetime("Fri, 23 Oct 2026 20:47:27 +0200") == datetime(2026, 10, 23, 18, 47, 27, tzinfo=UTC)


@pytest.mark.parametrize("bad", [None, "", "  ", "yesterday", "Fri, 99 Oct 2026 18:47:27 GMT", "23 Oct 2026 18:47:27"])
def test_unparseable_or_timezone_less_dates_are_none_not_guessed(bad):
    assert parse_rfc822_datetime(bad) is None


def test_utc_instants():
    assert parse_utc_instant("2026-03-08", "04:00:00Z") == datetime(2026, 3, 8, 4, 0, tzinfo=UTC)
    assert parse_utc_instant("2026-03-08", "04:00:00+01:00") == datetime(2026, 3, 8, 3, 0, tzinfo=UTC)
    assert parse_utc_instant("2026-03-08", None) is None  # date only: no time is invented
    assert parse_utc_instant("2026-03-08", "04:00:00") is None  # no zone: not assumed UTC
    assert parse_utc_instant("not-a-date", "04:00:00Z") is None
    assert parse_iso_date("2026-03-08").isoformat() == "2026-03-08"
    assert parse_iso_date("2026-13-40") is None
