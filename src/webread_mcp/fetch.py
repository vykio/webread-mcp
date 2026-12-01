"""Fetch a URL with browser-like headers and turn it into readable text.

Deliberate scope: this behaves like an ordinary browser visit. It does not
consult robots.txt (browsers and curl don't either), and it does not try to
defeat anti-bot systems (no TLS fingerprint spoofing, no CAPTCHA solving, no
IP rotation). When a site serves a challenge page, the tool says so.
"""

from __future__ import annotations

import io
import logging
import time
import warnings
from dataclasses import dataclass, replace
from typing import Literal

import httpx

with warnings.catch_warnings():
    # trafilatura imports urllib3, which warns when a SOCKS proxy is set in the env.
    warnings.simplefilter("ignore")
    import trafilatura
    from trafilatura.utils import decode_file

logging.getLogger("httpx").setLevel(logging.WARNING)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)

BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
    "Upgrade-Insecure-Requests": "1",
}

MAX_BYTES = 15 * 1024 * 1024
# Below this many characters of extracted text, a page is probably an empty
# JavaScript shell and is worth rendering in a real browser engine.
THIN_TEXT = 300
CACHE_TTL = 15 * 60

RenderMode = Literal["auto", "never", "always"]


class FetchError(Exception):
    """The page could not be read; the message is meant for the model."""


@dataclass(frozen=True)
class Page:
    url: str
    final_url: str
    status: int
    content_type: str
    title: str | None
    text: str
    via: str  # "http" or "browser"
    note: str | None = None


@dataclass(frozen=True)
class _Raw:
    status: int
    final_url: str
    content_type: str
    body: bytes
    headers: dict[str, str]


_cache: dict[tuple[str, str, bool], tuple[float, Page]] = {}


async def read(
    url: str,
    *,
    render: RenderMode = "auto",
    raw: bool = False,
    timeout: float = 30.0,
) -> Page:
    """Fetch ``url`` and return its readable content (cached for 15 minutes)."""
    url = _normalize(url)
    key = (url, render, raw)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[1]

    page = await _read_uncached(url, render=render, raw=raw, timeout=timeout)
    _cache[key] = (time.monotonic(), page)
    return page


async def _read_uncached(
    url: str, *, render: RenderMode, raw: bool, timeout: float
) -> Page:
    http_page: Page | None = None
    http_error: FetchError | None = None

    if render != "always":
        try:
            http_page = _to_page(url, await _http_get(url, timeout), "http", raw)
        except FetchError as exc:
            http_error = exc
        if render == "never" or (http_page and not _worth_rendering(http_page)):
            if http_page:
                return http_page
            raise http_error  # type: ignore[misc]

    try:
        rendered = _to_page(url, await _browser_get(url, timeout), "browser", raw)
    except _BrowserUnavailable as exc:
        if render == "always":
            raise FetchError(str(exc)) from None
        if http_page:
            if not _looks_js_only(http_page):
                return http_page  # just a short page; no need to nag
            return replace(http_page, note=_join(http_page.note, str(exc)))
        raise FetchError(_join(str(http_error), str(exc))) from None
    except FetchError:
        if http_page:
            return http_page
        raise

    # Keep whichever attempt actually produced more content.
    if http_page and len(http_page.text) >= len(rendered.text):
        return http_page
    return rendered


def _normalize(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    if not url.startswith(("http://", "https://")):
        raise FetchError(f"Only http(s) URLs are supported: {url}")
    return url


def _looks_js_only(page: Page) -> bool:
    return len(page.text) < 40 or "javascript" in page.text.lower()


def _worth_rendering(page: Page) -> bool:
    return page.status >= 400 or (
        "html" in page.content_type and len(page.text) < THIN_TEXT
    )


async def _http_get(url: str, timeout: float) -> _Raw:
    try:
        async with httpx.AsyncClient(
            headers=BROWSER_HEADERS, follow_redirects=True, timeout=timeout
        ) as client:
            async with client.stream("GET", url) as resp:
                chunks, size = [], 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise FetchError(
                            f"Response larger than {MAX_BYTES // (1024 * 1024)} MB, aborted."
                        )
                    chunks.append(chunk)
                return _Raw(
                    status=resp.status_code,
                    final_url=str(resp.url),
                    content_type=resp.headers.get("content-type", ""),
                    body=b"".join(chunks),
                    headers={k.lower(): v for k, v in resp.headers.items()},
                )
    except httpx.TimeoutException:
        raise FetchError(f"Timed out after {timeout:.0f}s fetching {url}") from None
    except httpx.HTTPError as exc:
        raise FetchError(f"Could not fetch {url}: {exc}") from None


class _BrowserUnavailable(Exception):
    pass


async def _browser_get(url: str, timeout: float) -> _Raw:
    try:
        from playwright.async_api import Error as PlaywrightError
        from playwright.async_api import async_playwright
    except ImportError:
        raise _BrowserUnavailable(
            "JavaScript rendering unavailable: install the 'browser' extra "
            "(webread-mcp[browser]) and run `playwright install chromium`."
        ) from None

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            try:
                context = await browser.new_context(
                    user_agent=USER_AGENT, locale="en-US"
                )
                page = await context.new_page()
                resp = await page.goto(
                    url, wait_until="load", timeout=timeout * 1000
                )
                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except PlaywrightError:
                    pass  # long-polling pages never go idle; use what we have
                html = await page.content()
                headers = await resp.all_headers() if resp else {}
                return _Raw(
                    status=resp.status if resp else 0,
                    final_url=page.url,
                    content_type="text/html; charset=utf-8",
                    body=html.encode("utf-8"),
                    headers=headers,
                )
            finally:
                await browser.close()
    except PlaywrightError as exc:
        msg = str(exc).splitlines()[0]
        if "Executable doesn't exist" in str(exc):
            raise _BrowserUnavailable(
                "JavaScript rendering unavailable: run `playwright install chromium`."
            ) from None
        if "error while loading shared libraries" in str(exc):
            raise _BrowserUnavailable(
                "JavaScript rendering unavailable: Chromium is missing system "
                "libraries; run `playwright install-deps chromium` (needs root)."
            ) from None
        raise FetchError(f"Browser rendering failed: {msg}") from None


def _to_page(url: str, raw: _Raw, via: str, keep_raw: bool) -> Page:
    ctype = raw.content_type.split(";")[0].strip().lower()
    title: str | None = None
    note = _challenge_note(raw)

    if keep_raw:
        text = _decode(raw)
    elif ctype == "application/pdf" or raw.body.startswith(b"%PDF-"):
        title, text = _pdf_text(raw.body)
    elif "html" in ctype or (not ctype and raw.body.lstrip()[:1] == b"<"):
        title, text = _html_text(raw.body, raw.final_url)
    elif ctype.startswith("text/") or ctype.endswith(("json", "xml", "javascript")):
        text = _decode(raw)
    else:
        raise FetchError(f"Unsupported content type {ctype or 'unknown'} at {url}")

    if raw.status >= 400 and not note:
        note = f"The server answered HTTP {raw.status}; the text below is its error page."
    return Page(
        url=url,
        final_url=raw.final_url,
        status=raw.status,
        content_type=ctype,
        title=title,
        text=text.strip(),
        via=via,
        note=note,
    )


def _challenge_note(raw: _Raw) -> str | None:
    head = raw.body[:4096].lower()
    if raw.headers.get("cf-mitigated") == "challenge" or (
        raw.status in (403, 429, 503)
        and (b"just a moment" in head or b"challenge-platform" in head)
    ):
        return (
            "The site served an anti-bot challenge instead of the page. "
            "webread does not bypass these; open the page in a real browser "
            "(e.g. Claude in Chrome) to read it."
        )
    return None


def _decode(raw: _Raw) -> str:
    charset = "utf-8"
    for part in raw.content_type.split(";")[1:]:
        k, _, v = part.strip().partition("=")
        if k.lower() == "charset" and v:
            charset = v.strip("\"'")
    try:
        return raw.body.decode(charset, errors="replace")
    except LookupError:
        return raw.body.decode("utf-8", errors="replace")


def _html_text(body: bytes, url: str) -> tuple[str | None, str]:
    html = decode_file(body)
    meta = trafilatura.extract_metadata(html)
    title = meta.title if meta else None
    text = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_links=True,
        include_tables=True,
        include_formatting=True,
        include_images=False,
        favor_recall=True,
    )
    if not text:
        text = trafilatura.html2txt(html) or ""
    return title, text


def _pdf_text(body: bytes) -> tuple[str | None, str]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(body))
        title = reader.metadata.title if reader.metadata else None
        pages = [p.extract_text() or "" for p in reader.pages]
    except PdfReadError as exc:
        raise FetchError(f"Could not parse PDF: {exc}") from None
    text = "\n\n".join(f"--- page {i} ---\n{t}" for i, t in enumerate(pages, 1))
    return title, text


def _join(*parts: str | None) -> str:
    return " ".join(p for p in parts if p)
