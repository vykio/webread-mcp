"""GitHub file viewer → raw file.

``github.com/<owner>/<repo>/blob/<ref>/<path>`` renders the file client-side;
``raw.githubusercontent.com`` serves the file itself.
"""

from __future__ import annotations

import re

NAME = "github raw file"

_BLOB = re.compile(r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/blob/([^?#]+)")


def rewrite(url: str) -> str | None:
    if m := _BLOB.match(url):
        owner, repo, ref_and_path = m.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{ref_and_path}"
    return None
