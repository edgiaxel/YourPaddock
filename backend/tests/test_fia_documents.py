from app.sources.fia_documents import parse_fia_index

HTML = """
<html><body>
<a href="/documents">Documents</a>
<a href="/documents/fia-formula-one-world-championship-decisions-1">Stewards decision, United States Grand Prix</a>
<a href="https://www.fia.com/sites/default/files/decision_01.pdf">Decision document</a>
<a href="https://example.com/documents/other">Not FIA</a>
</body></html>
"""


def test_parser_keeps_fia_document_links_only():
    result = parse_fia_index(HTML, page_url="https://www.fia.com/documents", limit=10)
    urls = [item.canonical_url for item in result.items]
    assert any(url.endswith(".pdf") for url in urls)
    assert any("stewards" in item.title.lower() or "decision" in item.title.lower() for item in result.items)
    assert all("example.com" not in url for url in urls)
