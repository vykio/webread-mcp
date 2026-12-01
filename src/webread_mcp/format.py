"""Render a Page as text for the model or the terminal."""

from __future__ import annotations

from .fetch import Page


def format_page(page: Page, *, start: int = 0, max_chars: int = 20000) -> str:
    start = max(0, start)
    max_chars = max(1, max_chars)
    total = len(page.text)
    chunk = page.text[start : start + max_chars]
    end = start + len(chunk)

    lines = [f"URL: {page.final_url}"]
    if page.title:
        lines.append(f"Title: {page.title}")
    lines.append(f"Status: {page.status} ({page.content_type or 'unknown'}, via {page.via})")
    if page.note:
        lines.append(f"Note: {page.note}")
    if total == 0:
        lines.append("Content: (no readable text found)")
    elif start >= total:
        lines.append(f"Content: start={start} is past the end ({total} chars).")
    elif start > 0 or end < total:
        more = f"; call again with start={end} for more" if end < total else ""
        lines.append(f"Content: chars {start}-{end} of {total}{more}")
    return "\n".join(lines) + "\n\n" + chunk
