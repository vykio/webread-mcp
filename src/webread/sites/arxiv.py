"""arXiv abstract page → full-text PDF.

``arxiv.org/abs/<id>`` only carries the abstract; ``arxiv.org/pdf/<id>`` is
the paper, which the normal reader extracts page by page.
"""

from __future__ import annotations

import re

NAME = "arxiv full-text PDF"

_ABS = re.compile(r"^https?://(?:www\.)?arxiv\.org/abs/([^?#]+?)/?(?:[?#].*)?$")


def rewrite(url: str) -> str | None:
    if m := _ABS.match(url):
        return f"https://arxiv.org/pdf/{m.group(1)}"
    return None
