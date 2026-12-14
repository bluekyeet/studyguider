"""Web research for a topic: finds pages about it and returns their text, which the caller saves as ordinary study files.

Wikipedia is always searched (its API needs no key). With BRAVE_API_KEY set, the open web is searched as well and the
result pages are fetched, but only from public addresses, so a result or redirect can never reach this server's network.
"""
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

AGENT = "StudyGuider/1.0 (finding study material for a learner's topic)"
MAX_BYTES = 2_000_000      # of a fetched page
MIN_TEXT = 400             # shorter pages are menus, paywalls or error pages
MAX_TEXT = 60_000          # of the text kept per page
TIMEOUT = 10


def _public(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except (OSError, UnicodeError):
        return False
    return bool(infos) and all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in infos)


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public(newurl):
            raise urllib.error.URLError("redirected to a non-public address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_PublicRedirects)


def _get(url, headers=None):
    """The body (at most MAX_BYTES) and content type of a GET."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, **(headers or {})})
    with _opener.open(request, timeout=TIMEOUT) as response:
        return response.read(MAX_BYTES), response.headers.get_content_type(), response.headers.get_content_charset() or "utf-8"


def _tidy(text):
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", text).strip()[:MAX_TEXT]


def wikipedia(query, count=2):
    api = "https://en.wikipedia.org/w/api.php?"
    found = json.loads(_get(api + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query,
                                                           "srlimit": count, "format": "json"}))[0])
    pages = []
    for hit in found.get("query", {}).get("search", []):
        title = hit["title"]
        body = json.loads(_get(api + urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1,
                                                             "titles": title, "format": "json", "redirects": 1}))[0])
        text = _tidy(next(iter(body.get("query", {}).get("pages", {}).values()), {}).get("extract", ""))
        if len(text) >= MIN_TEXT:
            pages.append({"title": title, "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                          "text": text})
    return pages


def web(query, html_text, count=3):
    key = os.environ.get("BRAVE_API_KEY", "")
    if not key:
        return []
    found = json.loads(_get("https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode({"q": query, "count": 10}),
                            {"Accept": "application/json", "X-Subscription-Token": key})[0])
    results = [r for r in found.get("web", {}).get("results", []) if "wikipedia.org" not in r.get("url", "")][:8]

    def fetch(result):
        try:
            if not _public(result["url"]):
                return None
            data, kind, charset = _get(result["url"])
            if kind not in ("text/html", "text/plain"):
                return None
            text = data.decode(charset, "replace")
            text = _tidy(html_text(text) if kind == "text/html" else text)
            return {"title": result.get("title") or result["url"], "url": result["url"], "text": text} if len(text) >= MIN_TEXT else None
        except (OSError, LookupError, ValueError):
            return None

    with ThreadPoolExecutor(4) as pool:
        return [page for page in pool.map(fetch, results) if page][:count]


def find(topic, subject, level, html_text):
    """Pages about a topic, each {"title", "url", "text"}: Wikipedia first, then the open web when a key is set."""
    pages = []
    for search in (lambda: wikipedia(f"{topic} {subject}"), lambda: web(f"{topic} {subject} NCEA Level {level}", html_text)):
        try:
            pages += search()
        except (OSError, ValueError, KeyError):
            pass   # one source being down leaves the other's pages
    seen = set()
    return [p for p in pages if not (p["url"] in seen or seen.add(p["url"]))]
