"""Benchmark webread against the reference mcp-server-fetch on real URLs.

    uv run python bench/run.py webread > bench/out/webread.json
    uv run --no-project --with mcp-server-fetch \\
        python bench/run.py baseline > bench/out/baseline.json
    python bench/report.py  # writes bench/RESULTS.md

A URL counts as read when its expected phrase appears in the returned text.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path

URLS = json.loads((Path(__file__).parent / "urls.json").read_text())


def found(expect: str, text: str) -> bool:
    norm = lambda s: re.sub(r"\s+", " ", s.replace("*", "").replace("_", " ")).lower()  # noqa: E731
    return norm(expect) in norm(text)


async def run_webread(url: str) -> tuple[str, str]:
    from webread.fetch import FetchError, read

    try:
        page = await read(url, render="auto")
    except FetchError as exc:
        return "", f"error: {exc}"
    # Score the title and text the model receives, not the URL line.
    text = f"{page.title or ''}\n{page.text}"
    return text, f"{page.status} via {page.via}" + (f" | {page.note}" if page.note else "")


async def run_baseline(url: str) -> tuple[str, str]:
    # What the tool does by default when a model calls it: autonomous user
    # agent and a robots.txt check.
    from mcp_server_fetch import server as s

    ua = s.DEFAULT_USER_AGENT_AUTONOMOUS
    try:
        await s.check_may_autonomously_fetch_url(url, ua)
        text, prefix = await s.fetch_url(url, ua, check_robots_txt=True)
    except Exception as exc:  # the baseline reports failures as exceptions
        return "", f"error: {str(exc).splitlines()[0][:200]}"
    return text, prefix.strip()[:200] or "ok"


async def main(tool: str) -> None:
    fn = run_webread if tool == "webread" else run_baseline
    sem = asyncio.Semaphore(4)

    async def one(item: dict) -> dict:
        async with sem:
            t0 = time.monotonic()
            text, info = await fn(item["url"])
            return {
                "id": item["id"],
                "ok": found(item["expect"], text),
                "chars": len(text),
                "seconds": round(time.monotonic() - t0, 2),
                "info": info,
            }

    results = await asyncio.gather(*(one(i) for i in URLS))
    json.dump({"tool": tool, "results": results}, sys.stdout, indent=1)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
