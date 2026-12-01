"""YouTube video page → title, channel, length and description.

The watch page's readable HTML is little more than the title; the details sit
in the ``ytInitialPlayerResponse`` JSON embedded in the page. The transcript is
not included.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ..core import Page, http_get, markdown_links

NAME = "YouTube page data"

_HOSTS = {"www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"}
_MARKER = "ytInitialPlayerResponse = "


def video_id(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.hostname not in _HOSTS:
        return None
    if parts.hostname == "youtu.be":
        vid = parts.path.strip("/")
    elif parts.path == "/watch":
        vid = parse_qs(parts.query).get("v", [""])[0]
    elif parts.path.startswith("/shorts/"):
        vid = parts.path.split("/")[2]
    else:
        return None
    return vid if re.fullmatch(r"[\w-]{6,20}", vid) else None


async def read(url: str, timeout: float) -> Page | None:
    if not (vid := video_id(url)):
        return None
    watch = f"https://www.youtube.com/watch?v={vid}"
    raw = await http_get(watch, timeout, accept="text/html")
    if raw.status != 200:
        return None
    player = player_response(raw.body.decode("utf-8", errors="replace"))
    if not player:
        return None
    text = render(player)
    return Page(
        url=url,
        final_url=watch,
        status=200,
        content_type="text/markdown",
        title=player["videoDetails"]["title"],
        text=text,
        via=NAME,
        note="Title, channel and description only; the transcript is not included.",
        links=markdown_links(text, watch),
    )


def player_response(html: str) -> dict[str, Any] | None:
    start = html.find(_MARKER)
    if start == -1:
        return None
    data, _ = json.JSONDecoder().raw_decode(html, start + len(_MARKER))
    return data if "videoDetails" in data else None


def render(player: dict[str, Any]) -> str:
    details = player["videoDetails"]
    micro = player.get("microformat", {}).get("playerMicroformatRenderer", {})
    minutes, seconds = divmod(int(details.get("lengthSeconds", 0)), 60)
    lines = [
        f"# {details['title']}",
        "",
        f"- Channel: {details.get('author', '?')}",
        f"- Length: {minutes}:{seconds:02d}",
        f"- Views: {int(details.get('viewCount', 0)):,}",
    ]
    if micro.get("publishDate"):
        lines.append(f"- Published: {micro['publishDate'][:10]}")
    lines += ["", "## Description", "", details.get("shortDescription", "").strip()]
    return "\n".join(lines)
