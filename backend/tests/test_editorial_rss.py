from app.sources.editorial_rss import FEEDS, parse_editorial_feed

BBC = FEEDS[0]

FEED = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <item>
      <title>Leclerc fastest in US GP practice</title>
      <link>https://www.bbc.co.uk/sport/formula1/articles/practice</link>
      <description>Ferrari led Friday practice. &lt;a href="https://www.bbc.co.uk"&gt;More&lt;/a&gt;</description>
      <pubDate>Fri, 24 Oct 2026 18:00:00 GMT</pubDate>
      <guid>bbc-1</guid>
      <media:thumbnail url="https://ichef.bbci.co.uk/ace/standard/240/practice.jpg"/>
    </item>
    <item>
      <title>Not a BBC link</title>
      <link>https://example.com/other</link>
      <description>Skip</description>
    </item>
  </channel>
</rss>
"""


def test_editorial_feed_keeps_image_excerpt_and_original_link():
    result = parse_editorial_feed(FEED, BBC, limit=10)
    assert len(result.items) == 1
    item = result.items[0]
    assert item.canonical_url == "https://www.bbc.co.uk/sport/formula1/articles/practice"
    assert item.raw_metadata["image_url"].endswith("practice.jpg")
    assert item.published_at is not None
    assert "<" not in (item.normalized_text or "")
    assert item.item_type == "article"
