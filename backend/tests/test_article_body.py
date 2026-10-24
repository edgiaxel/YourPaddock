from app.sources.article_body import allowed_article_host, extract_article_text

PAGE = """
<html><body>
<nav>Home Formula 1 Teams</nav>
<div class="ad">Buy tickets now. Sponsored offer.</div>
<article>
<h1>Leclerc leads Friday practice in Austin</h1>
<p>Charles Leclerc set the fastest time in Friday practice at the United States Grand Prix,
with Kimi Antonelli second for Mercedes. The session ran in dry conditions at the Circuit of
the Americas and the top four teams finished within a few tenths of each other.</p>
<p>Ferrari brought a revised floor for this weekend. The team said the part will stay on the
car for the rest of practice while they compare the balance with the previous specification.</p>
</article>
<aside>Related videos. Newsletter signup. Advertisement.</aside>
</body></html>
"""


def test_extracts_the_article_and_drops_the_ad():
    text = extract_article_text(PAGE, url="https://www.bbc.co.uk/sport/formula1/example")
    assert text is not None
    assert "Leclerc" in text
    assert "revised floor" in text
    assert "Buy tickets" not in text
    assert "Newsletter" not in text


def test_rejects_hosts_we_do_not_ingest():
    assert allowed_article_host("https://www.bbc.co.uk/sport/formula1/1")
    assert not allowed_article_host("https://example.com/story")
    assert not allowed_article_host("http://www.bbc.co.uk/sport/formula1/1")
