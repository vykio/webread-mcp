"""HTTP fetching and content extraction shared by the reader and site adapters.

Request policy: webread first introduces itself honestly (its own user agent,
asking for markdown when the site offers it). Only when a site refuses that
request does it retry once with ordinary browser headers. It never consults
robots.txt (it fetches one page because a person asked for it) and never tries
to defeat anti-bot systems: no TLS fingerprint spoofing, no CAPTCHA solving, no
IP rotation.
"""

from __future__ import annotations

import io
import ipaddress
import logging
import re
import warnings
from dataclasses import dataclass, field, replace
from importlib.metadata import PackageNotFoundError, version
from urllib.parse import urljoin, urlsplit

import httpx

with warnings.catch_warnings():
    # trafilatura imports urllib3, which warns when a SOCKS proxy is set in the env.
    warnings.simplefilter("ignore")
    import trafilatura
    from trafilatura.utils import decode_file

logging.getLogger("httpx").setLevel(logging.WARNING)

try:
    VERSION = version("webread")
except PackageNotFoundError:  # running from a source checkout
    VERSION = "dev"

HOMEPAGE = "https://github.com/vykio/webread-mcp"

HONEST_HEADERS = {
    "User-Agent": f"webread/{VERSION} (+{HOMEPAGE}; fetches one page a person asked for)",
    "Accept": "text/markdown, text/html;q=0.9, application/xhtml+xml;q=0.9, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
}

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)
BROWSER_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
    "Upgrade-Insecure-Requests": "1",
}

MAX_BYTES = 15 * 1024 * 1024
MAX_LINKS = 500
# Statuses that usually mean "not you" rather than "no such page".
REFUSED = {401, 403, 406, 419, 429, 503}

CHALLENGE_NOTE = (
    "The site served an anti-bot challenge instead of the page. webread does not "
    "bypass these; open the page in a real browser (e.g. Claude in Chrome) to read it."
)

# Cloud metadata endpoints: never useful to read, dangerous to leak.
_BLOCKED_HOSTS = {"metadata.google.internal", "metadata.goog"}
_BLOCKED_NETS = [ipaddress.ip_network("169.254.0.0/16"), ipaddress.ip_network("fd00:ec2::/32")]


class FetchError(Exception):
    """The page could not be read; the message is meant for the model."""


Link = tuple[str, str]  # (text, absolute url)


@dataclass(frozen=True)
class Page:
    url: str
    final_url: str
    status: int
    content_type: str
    title: str | None
    text: str
    via: str  # "http", "http, browser headers", "browser", or an adapter name
    note: str | None = None
    links: tuple[Link, ...] = ()


@dataclass(frozen=True)
class Raw:
    status: int
    final_url: str
    content_type: str
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)
    profile: str = "http"


def normalize(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    if not url.startswith(("http://", "https://")):
        raise FetchError(f"Only http(s) URLs are supported: {url}")
    host = (urlsplit(url).hostname or "").lower()
    if not host:
        raise FetchError(f"No host in URL: {url}")
    if host in _BLOCKED_HOSTS or _in_blocked_net(host):
        raise FetchError(f"Refusing to read cloud metadata endpoint {host}.")
    return url


def _in_blocked_net(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return any(ip in net for net in _BLOCKED_NETS)


async def http_get(url: str, timeout: float = 30.0, *, accept: str | None = None) -> Raw:
    """GET ``url`` politely, falling back to browser headers if refused."""
    headers = dict(HONEST_HEADERS, **({"Accept": accept} if accept else {}))
    first = await _get(url, headers, timeout, "http")
    if first.status not in REFUSED and not is_challenge(first):
        return first
    try:
        second = await _get(url, BROWSER_HEADERS, timeout, "http, browser headers")
    except FetchError:
        return first
    if second.status < 400 and not is_challenge(second):
        return second
    return first


async def _get(url: str, headers: dict[str, str], timeout: float, profile: str) -> Raw:
    try:
        async with (
            httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=timeout) as client,
            client.stream("GET", url) as resp,
        ):
            chunks, size = [], 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise FetchError(
                        f"Response larger than {MAX_BYTES // (1024 * 1024)} MB, aborted."
                    )
                chunks.append(chunk)
            return Raw(
                status=resp.status_code,
                final_url=str(resp.url),
                content_type=resp.headers.get("content-type", ""),
                body=b"".join(chunks),
                headers={k.lower(): v for k, v in resp.headers.items()},
                profile=profile,
            )
    except httpx.TimeoutException:
        raise FetchError(f"Timed out after {timeout:.0f}s fetching {url}") from None
    except httpx.HTTPError as exc:
        raise FetchError(f"Could not fetch {url}: {exc}") from None


def is_challenge(raw: Raw) -> bool:
    head = raw.body[:4096].lower()
    return raw.headers.get("cf-mitigated") == "challenge" or (
        raw.status in REFUSED and (b"just a moment" in head or b"challenge-platform" in head)
    )


def to_page(url: str, raw: Raw, *, keep_raw: bool = False) -> Page:
    """Turn a response into a Page, extracting readable text from it."""
    ctype = raw.content_type.split(";")[0].strip().lower()
    title: str | None = None
    links: tuple[Link, ...] = ()
    note = CHALLENGE_NOTE if is_challenge(raw) else None

    if keep_raw:
        text = decode(raw)
    elif ctype == "application/pdf" or raw.body.startswith(b"%PDF-"):
        title, text = pdf_text(raw.body)
    elif "html" in ctype or (not ctype and raw.body.lstrip()[:1] == b"<"):
        title, text, links = html_to_markdown(raw.body, raw.final_url)
    elif ctype in ("text/markdown", "text/x-markdown") or (
        ctype == "text/plain" and _looks_like_markdown(raw.body)
    ):
        text = _strip_front_matter(decode(raw))
        title = _first_heading(text) or _front_matter_title(decode(raw))
        links = markdown_links(text, raw.final_url)
        ctype = "text/markdown"
    elif ctype.startswith("text/") or ctype.endswith(("json", "xml", "javascript")):
        text = decode(raw)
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
        via=raw.profile,
        note=note,
        links=links,
    )


def with_note(page: Page, note: str) -> Page:
    return replace(page, note=f"{page.note} {note}" if page.note else note)


def decode(raw: Raw) -> str:
    charset = "utf-8"
    for part in raw.content_type.split(";")[1:]:
        k, _, v = part.strip().partition("=")
        if k.lower() == "charset" and v:
            charset = v.strip("\"'")
    try:
        return raw.body.decode(charset, errors="replace")
    except LookupError:
        return raw.body.decode("utf-8", errors="replace")


def html_to_markdown(body: bytes | str, url: str) -> tuple[str | None, str, tuple[Link, ...]]:
    html = body if isinstance(body, str) else decode_file(body)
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
    return title, text, html_links(html, url)


def html_links(html: str, base: str) -> tuple[Link, ...]:
    from lxml import html as lxml_html

    try:
        doc = lxml_html.fromstring(html)
    except Exception:  # lxml raises several types on odd markup
        return ()
    seen: dict[str, str] = {}
    for a in doc.iter("a"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        target = urljoin(base, href).split("#")[0]
        if not target.startswith(("http://", "https://")) or target in seen:
            continue
        seen[target] = " ".join(a.text_content().split())[:120]
        if len(seen) >= MAX_LINKS:
            break
    return tuple((text, link) for link, text in seen.items())


_MD_LINK = re.compile(r"\[([^\]\n]{1,200})\]\(([^)\s]+)\)")


def markdown_links(text: str, base: str) -> tuple[Link, ...]:
    seen: dict[str, str] = {}
    for label, href in _MD_LINK.findall(text):
        target = urljoin(base, href).split("#")[0]
        if target.startswith(("http://", "https://")) and target not in seen:
            seen[target] = label
    return tuple((t, u) for u, t in list(seen.items())[:MAX_LINKS])


def _looks_like_markdown(body: bytes) -> bool:
    head = body[:2000].lstrip()
    return head.startswith((b"---\n", b"# ")) or b"\n## " in head


def _strip_front_matter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            return text[end + 4 :].lstrip("\n")
    return text


def _front_matter_title(text: str) -> str | None:
    m = re.match(r"---\n(?:.*\n)*?title:\s*\"?([^\"\n]+)\"?\n", text)
    return m.group(1).strip() if m else None


def _first_heading(text: str) -> str | None:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else None


def pdf_text(body: bytes) -> tuple[str | None, str]:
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
