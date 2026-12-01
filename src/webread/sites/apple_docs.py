"""Apple developer documentation → the JSON that feeds Apple's own page.

``developer.apple.com/documentation/<path>`` is a JavaScript app; the content
lives at ``developer.apple.com/tutorials/data/documentation/<path>.json`` in
Apple's DocC render format, which this module turns into markdown.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from ..core import Page, http_get, markdown_links

NAME = "Apple documentation data"
BASE = "https://developer.apple.com"


async def read(url: str, timeout: float) -> Page | None:
    parts = urlsplit(url)
    if parts.hostname != "developer.apple.com" or not parts.path.startswith("/documentation/"):
        return None
    data_url = f"{BASE}/tutorials/data{parts.path.rstrip('/').lower()}.json"
    raw = await http_get(data_url, timeout, accept="application/json")
    if raw.status != 200:
        return None
    doc = json.loads(raw.body)
    text = render(doc)
    title = doc.get("metadata", {}).get("title", "")
    return Page(
        url=url,
        final_url=url,
        status=200,
        content_type="text/markdown",
        title=f"{title} | Apple Developer Documentation",
        text=text,
        via=NAME,
        links=markdown_links(text, url),
    )


def render(doc: dict[str, Any]) -> str:
    """Render a DocC JSON document as markdown."""
    refs: dict[str, Any] = doc.get("references", {})
    meta = doc.get("metadata", {})
    out = [f"# {meta.get('title', '')}"]
    if meta.get("roleHeading"):
        out.append(f"*{meta['roleHeading']}*")
    if doc.get("abstract"):
        out += ["", _inline(doc["abstract"], refs)]

    for section in doc.get("primaryContentSections", []):
        if section.get("kind") == "declarations":
            for decl in section.get("declarations", []):
                code = "".join(t.get("text", "") for t in decl.get("tokens", []))
                out += ["", "```swift", code, "```"]
        elif section.get("kind") == "content":
            out += ["", *_blocks(section.get("content", []), refs)]

    for group in doc.get("topicSections", []):
        out += ["", f"## {group.get('title', 'Topics')}", ""]
        for ident in group.get("identifiers", []):
            ref = refs.get(ident, {})
            if not ref.get("title"):
                continue
            item = (
                f"- [{ref['title']}]({BASE}{ref['url']})" if ref.get("url") else f"- {ref['title']}"
            )
            abstract = _inline(ref.get("abstract", []), refs)
            out.append(f"{item}: {abstract}" if abstract else item)
    return "\n".join(out).strip()


def _inline(items: list[dict[str, Any]], refs: dict[str, Any]) -> str:
    parts = []
    for it in items:
        kind = it.get("type")
        if kind == "text":
            parts.append(it.get("text", ""))
        elif kind == "codeVoice":
            parts.append(f"`{it.get('code', '')}`")
        elif kind == "reference":
            ident = it.get("identifier", "")
            parts.append(f"`{refs.get(ident, {}).get('title') or ident.rsplit('/', 1)[-1]}`")
        elif kind in ("emphasis", "strong"):
            mark = "*" if kind == "emphasis" else "**"
            parts.append(f"{mark}{_inline(it.get('inlineContent', []), refs)}{mark}")
        elif kind == "link":
            parts.append(f"[{it.get('title', '')}]({it.get('destination', '')})")
    return "".join(parts)


def _blocks(blocks: list[dict[str, Any]], refs: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for b in blocks:
        kind = b.get("type")
        if kind == "heading":
            out += [f"{'#' * min(6, b.get('level', 2))} {b.get('text', '')}", ""]
        elif kind == "paragraph":
            out += [_inline(b.get("inlineContent", []), refs), ""]
        elif kind == "codeListing":
            out += [f"```{b.get('syntax') or ''}", *b.get("code", []), "```", ""]
        elif kind in ("unorderedList", "orderedList"):
            for i, item in enumerate(b.get("items", []), 1):
                body = " ".join(x for x in _blocks(item.get("content", []), refs) if x)
                out.append(f"{i}. {body}" if kind == "orderedList" else f"- {body}")
            out.append("")
        elif kind == "aside":
            body = " ".join(x for x in _blocks(b.get("content", []), refs) if x)
            label = b.get("name") or b.get("style", "note").title()
            out += [f"> **{label}:** {body}", ""]
    return out
