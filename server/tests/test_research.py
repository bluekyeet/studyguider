import json
import urllib.error
import urllib.parse

import pytest

import research

ARTICLE = "Momentum is mass times velocity. " * 40


def fake_get(pages):
    def get(url, headers=None):
        parts = urllib.parse.urlsplit(url)
        query = dict(urllib.parse.parse_qsl(parts.query))
        if parts.hostname == "en.wikipedia.org" and query.get("list") == "search":
            return json.dumps({"query": {"search": [{"title": "Momentum"}, {"title": "Stub"}]}}).encode(), "application/json", "utf-8"
        if parts.hostname == "en.wikipedia.org":
            text = ARTICLE if query["titles"] == "Momentum" else "Too short."
            return json.dumps({"query": {"pages": {"1": {"extract": text}}}}).encode(), "application/json", "utf-8"
        if parts.hostname == "api.search.brave.com":
            assert headers["X-Subscription-Token"] == "key"
            return json.dumps({"web": {"results": [{"title": t, "url": u} for t, u in pages]}}).encode(), "application/json", "utf-8"
        if url.endswith(".pdf"):
            return b"%PDF", "application/pdf", "utf-8"
        return f"<html><script>bad()</script><p>{ARTICLE}</p></html>".encode(), "text/html", "utf-8"
    return get


def html_text(markup):
    return markup.replace("<script>bad()</script>", "").replace("<html><p>", "").replace("</p></html>", "")


def test_wikipedia_needs_no_key(monkeypatch):
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    monkeypatch.setattr(research, "_get", fake_get([]))
    pages = research.find("Momentum", "Physics", 2, html_text)
    # Short articles are dropped; the page keeps its address so the learner can check it.
    assert [(p["title"], p["url"]) for p in pages] == [("Momentum", "https://en.wikipedia.org/wiki/Momentum")]
    assert pages[0]["text"].startswith("Momentum is mass")


def test_web_pages_are_fetched_only_from_public_addresses(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    monkeypatch.setattr(research, "_get", fake_get([
        ("Notes", "https://notes.example/momentum"), ("Inside", "http://10.0.0.5/admin"),
        ("Paper", "https://notes.example/paper.pdf"), ("Wiki", "https://en.wikipedia.org/wiki/Momentum")]))
    monkeypatch.setattr(research, "_public", lambda url: not url.startswith("http://10."))
    pages = research.find("Momentum", "Physics", 2, html_text)
    assert [p["url"] for p in pages] == ["https://en.wikipedia.org/wiki/Momentum", "https://notes.example/momentum"]
    assert "bad()" not in pages[1]["text"]


def test_one_source_failing_leaves_the_other(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "key")
    def get(url, headers=None):
        if "brave" in url:
            raise urllib.error.URLError("down")
        return fake_get([])(url, headers)
    monkeypatch.setattr(research, "_get", get)
    assert [p["title"] for p in research.find("Momentum", "Physics", 2, html_text)] == ["Momentum"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost:5432/", "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://x/"])
def test_private_addresses_are_refused(url):
    assert not research._public(url)
    with pytest.raises(urllib.error.URLError):
        research._PublicRedirects().redirect_request(None, None, 302, "", {}, url)
