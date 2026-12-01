import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from webread import fetch
from webread.core import FetchError, Page, Raw, normalize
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


DOC_MD = """---
title: Install guide
---

# Install guide

Intro text with a [link](/next).

## Linux

Use the package manager.

### Debian

apt install thing

## macOS

Use brew.
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        seen_headers.append(dict(self.headers))
        ua = self.headers.get("User-Agent", "")
        wants_md = "text/markdown" in self.headers.get("Accept", "")
        routes = {
            # Turns away anything that doesn't look like a browser.
            "/bot-filter": (200, "text/html", ARTICLE.encode(), {})
            if "Chrome/" in ua
            else (403, "text/html", b"<html><body>Forbidden</body></html>", {}),
            # Serves markdown to clients that ask for it.
            "/doc": (200, "text/markdown; charset=utf-8", DOC_MD.encode(), {})
            if wants_md
            else (200, "text/html", ARTICLE.encode(), {}),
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


def test_introduces_itself_honestly_and_ignores_robots(base):
    run(fetch.read(f"{base}/article", render="never"))
    assert len(seen_headers) == 1, "robots.txt must not be requested"
    assert seen_headers[0]["User-Agent"].startswith("webread/")
    assert "text/markdown" in seen_headers[0]["Accept"]


def test_falls_back_to_browser_headers_when_refused(base):
    page = run(fetch.read(f"{base}/bot-filter", render="never"))
    assert page.status == 200
    assert page.via == "http, browser headers"
    assert "Paragraph 19" in page.text
    assert [h["User-Agent"][:8] for h in seen_headers] == ["webread/", "Mozilla/"]


def test_markdown_served_when_offered(base):
    page = run(fetch.read(f"{base}/doc", render="never"))
    assert page.content_type == "text/markdown"
    assert page.title == "Install guide"
    assert page.text.startswith("# Install guide")  # front matter stripped
    assert ("link", f"{base}/next") in page.links


def test_links_collected_from_html(base):
    page = run(fetch.read(f"{base}/article", render="never"))
    assert ("more", "https://example.org/more") in page.links


def test_cloud_metadata_refused():
    for url in ("http://169.254.169.254/latest/meta-data/", "http://metadata.google.internal/"):
        with pytest.raises(FetchError, match="metadata"):
            normalize(url)
    assert normalize("localhost:8000/x") == "https://localhost:8000/x"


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
    with pytest.raises(FetchError, match="Unsupported content type"):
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
        return Raw(200, url, "text/html", ARTICLE.encode(), {}, profile="browser")

    monkeypatch.setattr(fetch, "_browser_get", rendered)
    page = run(fetch.read(f"{base}/shell"))
    assert page.via == "browser"
    assert "Paragraph 19" in page.text


def test_cache_avoids_refetch(base):
    run(fetch.read(f"{base}/article", render="never"))
    run(fetch.read(f"{base}/article", render="never"))
    assert len(seen_headers) == 1


def test_pagination():
    page = Page("u", "u", 200, "text/html", "T", "abcdefghij", "http")
    out = format_page(page, start=0, max_chars=4)
    assert out.endswith("\n\nabcd")
    assert "chars 0-4 of 10; call again with start=4" in out
    assert "past the end" in format_page(page, start=50)


def test_section_and_outline(base):
    page = run(fetch.read(f"{base}/doc", render="never"))
    linux = format_page(page, section="linux")
    assert "Section: linux" in linux
    assert (
        "## Linux" in linux and "### Debian" in linux and "macOS" not in linux.split("\n\n", 1)[1]
    )
    debian = format_page(page, section="### debian")
    assert debian.endswith("### Debian\n\napt install thing")
    missing = format_page(page, section="windows")
    assert "nothing matches 'windows'" in missing
    assert "Install guide · Linux · Debian · macOS" in missing
    truncated = format_page(page, max_chars=20)
    assert "Sections (read one with section=...): Install guide · Linux" in truncated


def test_heading_ids_stripped_and_outline_capped():
    text = "## Using Hooks {/*using-hooks*/}\nx\n## Install {#install}\ny\n"
    text += "".join(f"## Heading number {i}\nz\n" for i in range(100))
    page = Page("u", "u", 200, "text/markdown", None, text, "http")
    out = format_page(page, max_chars=10)
    assert "Sections (read one with section=...): Using Hooks · Install · Heading" in out
    sections = next(line for line in out.split("\n") if line.startswith("Sections"))
    assert sections.endswith(" · …")
    assert "Hooks are" not in format_page(page, section="using hooks")


def test_headings_inside_code_fences_ignored():
    text = "# Real\n\n```sh\n# not a heading\n```\n\n## Also real\nx"
    page = Page("u", "u", 200, "text/markdown", None, text, "http")
    out = format_page(page, section="not a heading")
    assert "nothing matches" in out


def test_links_listing(base):
    page = run(fetch.read(f"{base}/article", render="never"))
    out = format_page(page, links=True)
    assert "Links: 1 on this page" in out
    assert out.endswith("- [more](https://example.org/more)")


def test_mcp_tool_registered_and_callable(base):
    tools = run(mcp.list_tools())
    assert [t.name for t in tools] == ["read_url"]
    assert "WebFetch" in tools[0].description
    assert "read_url" in mcp.instructions
    result = run(mcp.call_tool("read_url", {"url": f"{base}/article", "render": "never"}))
    text = "".join(getattr(c, "text", "") for c in result.content)
    assert "Title: Test article" in text
    assert "Paragraph 3" in text
    result = run(mcp.call_tool("read_url", {"url": f"{base}/doc", "section": "macOS"}))
    assert "Use brew." in result.content[0].text
