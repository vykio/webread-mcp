"""crates.io crate page → crates.io API + README.

The site is a JavaScript app whose HTML is empty; its public API has the
crate metadata and the rendered README.
"""

from __future__ import annotations

import json
import re
from urllib.parse import quote, urlsplit

from ..core import Page, html_to_markdown, http_get, markdown_links

NAME = "crates.io API"

_PATH = re.compile(r"^/crates/([^/]+)(?:/([^/]+))?/?$")


async def read(url: str, timeout: float) -> Page | None:
    parts = urlsplit(url)
    if parts.hostname != "crates.io" or not (m := _PATH.match(parts.path)):
        return None
    name, ver = m.groups()

    api = f"https://crates.io/api/v1/crates/{quote(name)}"
    raw = await http_get(api, timeout, accept="application/json")
    if raw.status != 200:
        return None
    crate = json.loads(raw.body)["crate"]
    ver = ver or crate.get("max_stable_version") or crate.get("max_version")

    lines = [f"# {crate['name']} {ver}", "", crate.get("description") or "", ""]
    for label, key in (
        ("Repository", "repository"),
        ("Documentation", "documentation"),
        ("Homepage", "homepage"),
    ):
        if crate.get(key):
            lines.append(f"- {label}: {crate[key]}")
    lines.append(f"- Downloads: {crate.get('downloads', 0):,}")
    if crate.get("keywords"):
        lines.append(f"- Keywords: {', '.join(crate['keywords'])}")

    readme = await http_get(f"{api}/{quote(ver)}/readme", timeout, accept="text/html")
    if readme.status == 200 and readme.body.strip():
        _, text, _ = html_to_markdown(readme.body, url)
        lines += ["", "## README", "", text]

    text = "\n".join(lines).strip()
    return Page(
        url=url,
        final_url=url,
        status=200,
        content_type="text/markdown",
        title=f"{crate['name']} - crates.io",
        text=text,
        via=NAME,
        links=markdown_links(text, url),
    )
