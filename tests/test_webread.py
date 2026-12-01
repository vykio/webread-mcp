import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from webread import fetch
from webread.format import format_page
from webread.server import mcp

ARTICLE = (
    """<!doctype html><html><head><title>Test article</title></head>
<body><nav>Home | About</nav><main><article><h1>Test article</h1>
"""
    + "".join(
        f"<p>Paragraph {i}: the quick brown fox jumps over the lazy dog, "
        f"again and again, to make this page long enough to extract.</p>"
        for i in range(20)
    )
    + """<p>See <a href="https://example.org/more">more</a>.</p></article></main>
<footer>Footer junk</footer></body></html>"""
)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        seen_headers.append(dict(self.headers))
        routes = {
            "/article": (200, "text/html; charset=utf-8", ARTICLE.encode(), {}),
            "/data.json": (200, "application/json", json.dumps({"ok": True}).encode(), {}),
            "/robots.txt": (200, "text/plain", b"User-agent: *\nDisallow: /\n", {}),
            "/challenge": (
                403,
                "text/html",
                b"<html><title>Just a moment...</title><body>checking</body></html>",
                {"cf-mitigated": "challenge"},
            ),
            "/shell": (200, "text/html", b"<html><body><div id=root></div></body></html>", {}),
            "/short": (
                200,
                "text/html",
                b"<html><body><h1>Short page</h1>"
                b"<p>Short but complete, nothing more to load.</p></body></html>",
                {},
            ),
            "/redirect": (302, "text/plain", b"", {"Location": "/article"}),
            "/binary": (200, "image/png", b"\x89PNG....", {}),
        }
        status, ctype, body, extra = routes.get(
            self.path, (404, "text/html", b"<html><body>Not found</body></html>", {})
        )
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


seen_headers: list[dict] = []


@pytest.fixture(scope="module")
def base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(autouse=True)
def clear_cache():
    fetch._cache.clear()
    seen_headers.clear()


def run(coro):
    return asyncio.run(coro)


def test_extracts_article_as_markdown(base):
    page = run(fetch.read(f"{base}/article", render="never"))
    assert page.status == 200
    assert page.title == "Test article"
    assert "Paragraph 19" in page.text
    assert "[more](https://example.org/more)" in page.text
    assert "Footer junk" not in page.text


def test_sends_browser_headers_and_ignores_robots(base):
    run(fetch.read(f"{base}/article", render="never"))
    paths_ua = [h.get("User-Agent", "") for h in seen_headers]
    assert len(seen_headers) == 1, "robots.txt must not be requested"
    assert "Chrome/" in paths_ua[0]


def test_follows_redirects(base):
    page = run(fetch.read(f"{base}/redirect", render="never"))
    assert page.final_url.endswith("/article")


def test_json_returned_verbatim(base):
    page = run(fetch.read(f"{base}/data.json", render="never"))
    assert json.loads(page.text) == {"ok": True}


def test_raw_returns_html_source(base):
    page = run(fetch.read(f"{base}/article", render="never", raw=True))
    assert page.text.startswith("<!doctype html>")


def test_challenge_is_reported_not_bypassed(base):
    page = run(fetch.read(f"{base}/challenge", render="never"))
    assert page.status == 403
    assert "anti-bot challenge" in page.note


def test_http_error_is_flagged(base):
    page = run(fetch.read(f"{base}/missing", render="never"))
    assert page.status == 404
    assert "HTTP 404" in page.note


def test_unsupported_type(base):
    with pytest.raises(fetch.FetchError, match="Unsupported content type"):
        run(fetch.read(f"{base}/binary", render="never"))


def test_auto_falls_back_gracefully_without_browser(base, monkeypatch):
    async def unavailable(url, timeout):
        raise fetch._BrowserUnavailable("JavaScript rendering unavailable: test")

    monkeypatch.setattr(fetch, "_browser_get", unavailable)
    page = run(fetch.read(f"{base}/shell"))
    assert page.via == "http"
    assert "JavaScript rendering unavailable" in page.note


def test_short_page_without_browser_has_no_note(base, monkeypatch):
    async def unavailable(url, timeout):
        raise fetch._BrowserUnavailable("JavaScript rendering unavailable: test")

    monkeypatch.setattr(fetch, "_browser_get", unavailable)
    page = run(fetch.read(f"{base}/short"))
    assert "Short but complete" in page.text
    assert page.note is None


def test_auto_prefers_rendered_page_when_richer(base, monkeypatch):
    async def rendered(url, timeout):
        return fetch._Raw(200, url, "text/html", ARTICLE.encode(), {})

    monkeypatch.setattr(fetch, "_browser_get", rendered)
    page = run(fetch.read(f"{base}/shell"))
    assert page.via == "browser"
    assert "Paragraph 19" in page.text


def test_cache_avoids_refetch(base):
    run(fetch.read(f"{base}/article", render="never"))
    run(fetch.read(f"{base}/article", render="never"))
    assert len(seen_headers) == 1


def test_pagination():
    page = fetch.Page("u", "u", 200, "text/html", "T", "abcdefghij", "http")
    out = format_page(page, start=0, max_chars=4)
    assert out.endswith("\n\nabcd")
    assert "chars 0-4 of 10; call again with start=4" in out
    assert "past the end" in format_page(page, start=50)


def test_mcp_tool_registered_and_callable(base):
    tools = run(mcp.list_tools())
    assert [t.name for t in tools] == ["read_url"]
    assert "WebFetch" in tools[0].description
    assert "read_url" in mcp.instructions
    result = run(mcp.call_tool("read_url", {"url": f"{base}/article", "render": "never"}))
    text = "".join(getattr(c, "text", "") for c in result.content)
    assert "Title: Test article" in text
    assert "Paragraph 3" in text
