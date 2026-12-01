"""Render a Page as text for the model or the terminal."""

from __future__ import annotations

import re

from .core import Page

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
MAX_OUTLINE = 40


def headings(text: str) -> list[tuple[int, str, int]]:
    """(level, title, offset) for each markdown heading outside code fences."""
    out, offset, fenced = [], 0, False
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and (m := _HEADING.match(line)):
            out.append((len(m.group(1)), m.group(2).strip(), offset))
        offset += len(line)
    return out


def find_section(text: str, query: str) -> str | None:
    """The text of the first heading matching ``query``, up to its next sibling."""
    hs = headings(text)
    q = query.strip().lower().lstrip("#").strip()
    match = next((h for h in hs if h[1].lower() == q), None) or next(
        (h for h in hs if q in h[1].lower()), None
    )
    if not match:
        return None
    level, _, start = match
    end = next((o for lv, _, o in hs if o > start and lv <= level), len(text))
    return text[start:end].strip()


def outline(text: str) -> str:
    hs = [h for h in headings(text) if h[0] <= 3][:MAX_OUTLINE]
    return " · ".join(title for _, title, _ in hs)


def format_page(
    page: Page,
    *,
    start: int = 0,
    max_chars: int = 20000,
    section: str | None = None,
    links: bool = False,
) -> str:
    start = max(0, start)
    max_chars = max(1, max_chars)

    lines = [f"URL: {page.final_url}"]
    if page.title:
        lines.append(f"Title: {page.title}")
    lines.append(f"Status: {page.status} ({page.content_type or 'unknown'}, via {page.via})")
    if page.note:
        lines.append(f"Note: {page.note}")

    if links:
        body = "\n".join(f"- [{text or url}]({url})" for text, url in page.links)
        lines.append(f"Links: {len(page.links)} on this page")
    elif section:
        found = find_section(page.text, section)
        if found is None:
            available = outline(page.text) or "(the page has no headings)"
            lines.append(f"Section: nothing matches {section!r}. Sections: {available}")
            return "\n".join(lines)
        body = found
        lines.append(f"Section: {section}")
    else:
        body = page.text

    total = len(body)
    chunk = body[start : start + max_chars]
    end = start + len(chunk)
    if total == 0:
        lines.append("Content: (none found)" if links else "Content: (no readable text found)")
    elif start >= total:
        lines.append(f"Content: start={start} is past the end ({total} chars).")
    elif start > 0 or end < total:
        more = f"; call again with start={end} for more" if end < total else ""
        lines.append(f"Content: chars {start}-{end} of {total}{more}")
        if not links and not section and start == 0 and (toc := outline(body)):
            lines.append(f"Sections (read one with section=...): {toc}")
    return "\n".join(lines) + "\n\n" + chunk
