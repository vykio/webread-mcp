"""Read a URL: site adapters first, then HTTP, then headless Chromium if needed."""

from __future__ import annotations

import contextlib
import time
from dataclasses import replace
from typing import Literal

from . import sites
from .core import (
    BROWSER_UA,
    FetchError,
    Page,
    Raw,
    http_get,
    normalize,
    to_page,
    with_note,
)

__all__ = ["FetchError", "Page", "RenderMode", "read"]

# Below this many characters of extracted text, a page is probably an empty
# JavaScript shell and is worth rendering in a real browser engine.
THIN_TEXT = 300
CACHE_TTL = 15 * 60

RenderMode = Literal["auto", "never", "always"]

_cache: dict[tuple[str, str, bool], tuple[float, Page]] = {}


async def read(
    url: str,
    *,
    render: RenderMode = "auto",
    raw: bool = False,
    timeout: float = 30.0,
) -> Page:
    """Fetch ``url`` and return its readable content (cached for 15 minutes)."""
    url = normalize(url)
    key = (url, render, raw)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[1]

    page = await _read_uncached(url, render=render, raw=raw, timeout=timeout)
    _cache[key] = (time.monotonic(), page)
    return page


async def _read_uncached(url: str, *, render: RenderMode, raw: bool, timeout: float) -> Page:
    if not raw and render != "always" and (page := await sites.special(url, timeout)):
        return page

    target, adapter = url, None
    if not raw and (swap := sites.rewrite(url)):
        target, adapter = swap

    http_page: Page | None = None
    http_error: FetchError | None = None

    if render != "always":
        try:
            http_page = to_page(url, await http_get(target, timeout), keep_raw=raw)
            if adapter:
                http_page = replace(http_page, via=f"{http_page.via}, {adapter}")
        except FetchError as exc:
            http_error = exc
        if render == "never" or (http_page and not _worth_rendering(http_page)):
            if http_page:
                return http_page
            raise http_error  # type: ignore[misc]

    try:
        rendered = to_page(url, await _browser_get(url, timeout), keep_raw=raw)
    except _BrowserUnavailable as exc:
        if render == "always":
            raise FetchError(str(exc)) from None
        if http_page:
            if not _looks_js_only(http_page):
                return http_page  # just a short page; no need to nag
            return with_note(http_page, str(exc))
        raise FetchError(f"{http_error} {exc}") from None
    except FetchError:
        if http_page:
            return http_page
        raise

    # Keep whichever attempt actually produced more content.
    if http_page and len(http_page.text) >= len(rendered.text):
        return http_page
    return rendered


def _looks_js_only(page: Page) -> bool:
    return len(page.text) < 40 or "javascript" in page.text.lower()


def _worth_rendering(page: Page) -> bool:
    return page.status >= 400 or ("html" in page.content_type and len(page.text) < THIN_TEXT)


class _BrowserUnavailable(Exception):
    pass


async def _browser_get(url: str, timeout: float) -> Raw:
    try:
        from playwright.async_api import Error as PlaywrightError
        from playwright.async_api import async_playwright
    except ImportError:
        raise _BrowserUnavailable(
            "JavaScript rendering unavailable: install the 'browser' extra "
            "(webread[browser]) and run `playwright install chromium`."
        ) from None

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            try:
                context = await browser.new_context(user_agent=BROWSER_UA, locale="en-US")
                page = await context.new_page()
                resp = await page.goto(url, wait_until="load", timeout=timeout * 1000)
                # Long-polling pages never go idle; use what we have.
                with contextlib.suppress(PlaywrightError):
                    await page.wait_for_load_state("networkidle", timeout=5000)
                html = await page.content()
                headers = await resp.all_headers() if resp else {}
                return Raw(
                    status=resp.status if resp else 0,
                    final_url=page.url,
                    content_type="text/html; charset=utf-8",
                    body=html.encode("utf-8"),
                    headers=headers,
                    profile="browser",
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
