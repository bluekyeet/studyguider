import json
import urllib.error
import urllib.parse

import pytest

import research

ARTICLE = "Momentum is mass times velocity. " * 40


searched = []
STANDARD_PAGE = """<a href="/nqfdocs/ncea-resource/achievements/2017/as91027.pdf">2017</a>
<a href="/nqfdocs/ncea-resource/achievements/2019/as91027.pdf">2019</a> <a href="/nqfdocs/ncea-resource/achievements/2019/as91028.pdf">x</a>"""


def fake_get(pages):
    def get(url, headers=None):
        parts = urllib.parse.urlsplit(url)
        query = dict(urllib.parse.parse_qsl(parts.query))
        if parts.hostname == "en.wikipedia.org" and query.get("list") == "search":
            searched.append(query["srsearch"])
            return json.dumps({"query": {"search": [{"title": "Momentum (disambiguation)"}, {"title": "Stub"}, {"title": "Momentum"}]}}).encode(), "application/json", "utf-8"
        if parts.hostname == "en.wikipedia.org":
            text = "Too short." if query["titles"] == "Stub" else ARTICLE
            props = {"disambiguation": ""} if query["titles"] == "Momentum (disambiguation)" else {}
            return json.dumps({"query": {"pages": {"1": {"extract": text, "pageprops": props}}}}).encode(), "application/json", "utf-8"
        if parts.hostname == "www.nzqa.govt.nz" and parts.path.endswith(".pdf"):
            return b"%PDF-1.4 " + parts.path.encode(), "application/pdf", "utf-8"
        if parts.hostname == "www.nzqa.govt.nz":
            return STANDARD_PAGE.encode() if query["standardNumber"] == "91027" else b"<p>none</p>", "text/html", "utf-8"
        if parts.hostname == "api.search.brave.com":
            searched.append(query["q"])
            assert headers["X-Subscription-Token"] == "key"
            return json.dumps({"web": {"results": [{"title": t, "url": u} for t, u in pages]}}).encode(), "application/json", "utf-8"
        if url.endswith(".pdf"):
            return b"%PDF", "application/pdf", "utf-8"
        number = " AS91027" if "standard" in url else ""
        return f"<html><script>bad()</script><p>{ARTICLE}{number}</p></html>".encode(), "text/html", "utf-8"
    return get


def html_text(markup):
    return markup.replace("<script>bad()</script>", "").replace("<html><p>", "").replace("</p></html>", "")


def test_wikipedia_needs_no_key(monkeypatch):
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    monkeypatch.setattr(research, "_get", fake_get([]))
    searched.clear()
    pages = research.find("Momentum", "Physics", 2, [], html_text)
    # Searched by the topic alone (the subject pulls in loosely related articles); short and disambiguation pages are
    # dropped, and the page keeps its address.
    assert searched == ["Momentum"]
    assert [(p["title"], p["url"]) for p in pages] == [("Momentum", "https://en.wikipedia.org/wiki/Momentum")]
    assert pages[0]["text"].startswith("Momentum is mass")


def test_research_follows_the_topics_standard_numbers(monkeypatch):
    monkeypatch.delenv("ROUTER_SEARCH_MODEL", raising=False)
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    monkeypatch.setattr(research, "_get", fake_get([
        ("Guide", "https://notes.example/standard-guide"), ("Other", "https://notes.example/other-topic")]))
    monkeypatch.setattr(research, "_public", lambda url: True)
    searched.clear()
    pages = research.find("Algebra", "Mathematics", 1, [(91027, "Apply algebraic procedures"), (91999, "Unpublished")], html_text)
    # NZQA's newest document for each standard that has one, then only web pages naming that number; Wikipedia can't
    # be searched by number, so it is left out.
    assert pages[0]["url"] == "https://www.nzqa.govt.nz/nqfdocs/ncea-resource/achievements/2019/as91027.pdf"
    assert pages[0]["title"] == "AS91027 Apply algebraic procedures (NZQA standard)" and pages[0]["pdf"].startswith(b"%PDF")
    assert [p["url"] for p in pages[1:]] == ["https://notes.example/standard-guide"]
    assert searched == ['"91027" NCEA Apply algebraic procedures', '"91999" NCEA Unpublished']


def test_web_pages_are_fetched_only_from_public_addresses(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    monkeypatch.setattr(research, "_get", fake_get([
        ("Notes", "https://notes.example/momentum"), ("Inside", "http://10.0.0.5/admin"),
        ("Paper", "https://notes.example/paper.pdf"), ("Wiki", "https://en.wikipedia.org/wiki/Momentum")]))
    monkeypatch.setattr(research, "_public", lambda url: not url.startswith("http://10."))
    pages = research.find("Momentum", "Physics", 2, [], html_text)
    assert [p["url"] for p in pages] == ["https://notes.example/momentum", "https://en.wikipedia.org/wiki/Momentum"]
    assert "bad()" not in pages[0]["text"]


def test_one_source_failing_leaves_the_other(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    def get(url, headers=None):
        if "brave" in url:
            raise urllib.error.URLError("down")
        return fake_get([])(url, headers)
    monkeypatch.setattr(research, "_get", get)
    assert [p["title"] for p in research.find("Momentum", "Physics", 2, [], html_text)] == ["Momentum"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost:5432/", "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://x/"])
def test_private_addresses_are_refused(url):
    assert not research._public(url)
    with pytest.raises(urllib.error.URLError):
        research._PublicRedirects().redirect_request(None, None, 302, "", {}, url)


def test_notes_prompt_aims_at_the_standard_and_numbers_its_sources():
    pages = [{"title": "AS91027 Algebra (NZQA standard)", "url": "https://www.nzqa.govt.nz/as91027.pdf", "text": "Criteria " * 5000},
             {"title": "Guide", "url": "https://notes.example/guide", "text": "Factorise first."}]
    system, user = research.notes_prompt("Algebra", "Mathematics", 1, [(91027, "Apply algebraic procedures")], pages)
    assert "not a coding assistant" in system["content"]
    prompt = user["content"]
    assert "AS91027 Apply algebraic procedures" in prompt and "NCEA Level 1" in prompt and "Merit and Excellence" in prompt
    assert "[1] AS91027 Algebra (NZQA standard) (https://www.nzqa.govt.nz/as91027.pdf)" in prompt
    assert "[2] Guide (https://notes.example/guide)\nFactorise first." in prompt
    assert len(prompt) < 2 * research.PROMPT_TEXT   # long sources are cut


def test_the_gateway_searches_when_given_a_search_model(monkeypatch):
    monkeypatch.setenv("ROUTER_BASE_URL", "https://gateway.example/v1/")
    monkeypatch.setenv("ROUTER_API_KEY", "secret")
    monkeypatch.setenv("ROUTER_SEARCH_MODEL", "tavily")
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    asked = []

    class Reply:
        def __init__(self, request, timeout):
            asked.append((request.full_url, request.get_header("Authorization"), json.loads(request.data)))
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def read(self, size):
            return json.dumps({"results": [{"title": "Guide", "url": "https://notes.example/standard-guide"},
                                           {"title": "Other", "url": "https://notes.example/other-topic"}]}).encode()

    monkeypatch.setattr(research.urllib.request, "urlopen", Reply)
    monkeypatch.setattr(research, "_get", fake_get([]))
    monkeypatch.setattr(research, "_public", lambda url: True)
    searched.clear()
    pages = research.find("Algebra", "Mathematics", 1, [(91027, "Apply algebraic procedures")], html_text)
    # The gateway's /search is used instead of Brave, and its results are filtered by the standard number as before.
    assert asked == [("https://gateway.example/v1/search", "Bearer secret",
                      {"model": "tavily", "query": '"91027" NCEA Apply algebraic procedures', "max_results": 10})]
    assert searched == [] and [p["url"] for p in pages[1:]] == ["https://notes.example/standard-guide"]
