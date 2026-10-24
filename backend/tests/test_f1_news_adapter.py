import pytest

from app.db.enums import ErrorKind
from app.sources.base import FetchContext
from app.sources.errors import SourceError, SourceParseError
from app.sources.f1_news import F1NewsRssAdapter, parse_f1_rss
from app.sources.normalize import compute_content_hash
from tests.support import F1_HOST, FakeWeb, fixture_bytes, make_client, policy

FEED_URL = f"https://{F1_HOST}/rss/news/latest.rss"


def parse(body: bytes | str, limit: int = 100):
    if isinstance(body, str):
        body = body.encode()
    return parse_f1_rss(body, feed_url=FEED_URL, limit=limit)


def feed(*items: str) -> str:
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{"".join(items)}</channel></rss>'


def item(title="T", link="https://www.formula1.com/en/latest/article/a.1AAAAAAAAAAAA", extra="") -> str:
    return f"<item><title>{title}</title><link>{link}</link>{extra}</item>"


def test_parses_the_saved_feed_without_inventing_dates():
    result = parse(fixture_bytes("f1_news_feed.xml"))
    assert len(result.items) == 3 and result.invalid_records == 0 and result.warnings == []
    first = result.items[0]
    assert first.title == "Team confirms new floor for the Testland GP"
    assert first.canonical_url == "https://www.formula1.com/en/latest/article/team-confirms-new-floor.1AAAAAAAAAAAAAAAAAAAAA"
    assert first.published_at is None  # the feed has no pubDate: never fabricated from fetch time
    assert first.author == "Formula 1"
    assert first.item_type == "article"
    assert first.normalized_text == "The team has confirmed a revised floor will run in practice."
    assert first.content_hash == compute_content_hash(first.title, first.normalized_text)
    assert first.raw_metadata["original_url"].endswith(".1AAAAAAAAAAAAAAAAAAAAA")  # original link preserved


def test_external_id_is_the_stable_trailing_article_id_not_the_slug():
    ids = [i.external_id for i in parse(fixture_bytes("f1_news_feed.xml")).items]
    assert ids == ["1AAAAAAAAAAAAAAAAAAAAA", "2BBBBBBBBBBBBBBBBBBBBB", "3CCCCCCCCCCCCCCCCCCCCC"]
    renamed = parse(fixture_bytes("f1_news_feed_edited.xml")).items[1]
    assert renamed.external_id == "2BBBBBBBBBBBBBBBBBBBBB"  # slug changed, id did not
    assert "stewards-decision-on-turn-1-incident" in renamed.canonical_url


def test_falls_back_to_guid_when_url_has_no_trailing_id():
    result = parse(feed(item(link="https://www.formula1.com/en/latest/plain-page",
                             extra="<guid>guid-123</guid>")))
    assert result.items[0].external_id == "guid-123"


def test_edit_changes_the_content_hash_and_only_that_item():
    before = {i.external_id: i for i in parse(fixture_bytes("f1_news_feed.xml")).items}
    after = {i.external_id: i for i in parse(fixture_bytes("f1_news_feed_edited.xml")).items}
    assert before["1AAAAAAAAAAAAAAAAAAAAA"].content_hash == after["1AAAAAAAAAAAAAAAAAAAAA"].content_hash
    assert before["2BBBBBBBBBBBBBBBBBBBBB"].content_hash != after["2BBBBBBBBBBBBBBBBBBBBB"].content_hash
    assert set(after) - set(before) == {"4DDDDDDDDDDDDDDDDDDDDD"}


def test_valid_pubdate_is_parsed_to_utc_and_bad_pubdate_is_left_empty_with_warning():
    good = parse(feed(item(extra="<pubDate>Fri, 23 Oct 2026 20:47:27 +0200</pubDate>")))
    assert good.items[0].published_at.isoformat() == "2026-10-23T18:47:27+00:00"
    bad = parse(feed(item(extra="<pubDate>sometime last week</pubDate>")))
    assert bad.items[0].published_at is None and bad.invalid_records == 0
    assert any("pubDate" in w for w in bad.warnings)
    naive = parse(feed(item(extra="<pubDate>23 Oct 2026 18:47:27</pubDate>")))
    assert naive.items[0].published_at is None  # no timezone stated: not guessed


def test_malformed_items_are_counted_and_skipped_but_valid_ones_survive():
    result = parse(feed(
        item(),
        "<item><description>no title or link</description></item>",
        item(title="   "),  # blank title
        item(title="No link", link=" "),
        item(title="Off-site", link="https://evil.example/story"),
        item(title="Bad scheme", link="javascript:alert(1)"),
    ))
    assert len(result.items) == 1 and result.invalid_records == 5


def test_duplicates_inside_the_feed_are_collapsed():
    result = parse(feed(item(), item(title="Same article again")))
    assert len(result.items) == 1 and any("Duplicate" in w for w in result.warnings)


def test_a_feed_with_zero_items_is_a_valid_empty_result_not_an_error():
    result = parse(feed())
    assert result.items == [] and result.invalid_records == 0


def test_a_feed_whose_items_are_all_unusable_is_an_error_not_empty():
    with pytest.raises(SourceParseError):
        parse(feed("<item><title>x</title></item>", "<item><link>https://www.formula1.com/a.1AAAAAAAAAAAA</link></item>"))


@pytest.mark.parametrize(
    "body",
    [
        "",
        "<html><body>Please accept cookies to continue</body></html>",
        "<?xml version='1.0'?><rss version='2.0'><channel><item><title>cut off",
        "<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'></feed>",
        "<?xml version='1.0'?><rss version='2.0'></rss>",
        "not xml at all",
    ],
)
def test_non_feed_or_malformed_bodies_raise_parse_errors(body):
    with pytest.raises(SourceParseError):
        parse(body)


def test_xml_entity_attacks_are_rejected():
    bomb = ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
            "<rss version='2.0'><channel><item><title>&b;</title></item></channel></rss>")
    xxe = ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
           "<rss version='2.0'><channel><item><title>&x;</title></item></channel></rss>")
    for body in (bomb, xxe):
        with pytest.raises(SourceParseError):
            parse(body)


def test_item_limit_is_enforced_with_a_visible_warning():
    items = [item(title=f"T{i}", link=f"https://www.formula1.com/en/latest/article/a{i}.{i:0>12}") for i in range(5)]
    result = parse(feed(*items), limit=2)
    assert len(result.items) == 2 and any("only the first 2" in w for w in result.warnings)


def test_description_excerpt_is_capped():
    result = parse(feed(item(extra=f"<description>{'x' * 5000}</description>")))
    assert len(result.items[0].normalized_text) == 1000


async def test_adapter_fetches_through_the_polite_client_and_reports_request_count():
    web = FakeWeb()
    client, _ = make_client(web)
    adapter = F1NewsRssAdapter(client.bind(policy(F1_HOST, max_requests=6)), feed_url=FEED_URL)
    result = await adapter.fetch(FetchContext(since=None, limit=100))
    assert len(result.items) == 3 and result.requests_made == 1
    await client.aclose()


async def test_adapter_propagates_source_failure_instead_of_returning_an_empty_result():
    web = FakeWeb()
    web.feed_status = 503
    client, _ = make_client(web)
    adapter = F1NewsRssAdapter(client.bind(policy(F1_HOST)), feed_url=FEED_URL)
    with pytest.raises(SourceError) as excinfo:
        await adapter.fetch(FetchContext(since=None, limit=100))
    assert excinfo.value.kind == ErrorKind.HTTP_STATUS
    await client.aclose()
