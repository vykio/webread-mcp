"""Site adapters: better sources for pages whose HTML is a poor read.

There are two kinds of adapter, one module each:

* **Rewriters** swap a URL for a cleaner equivalent before the normal reader
  fetches it (a raw file instead of GitHub's file viewer, the full PDF instead
  of an arXiv abstract). A rewriter module defines ``NAME`` and
  ``rewrite(url) -> str | None``.
* **Readers** build the page themselves from a site's public data, for
  JavaScript apps whose HTML holds almost no text. A reader module defines
  ``read(url, timeout) -> Page | None`` (async).

Both return None when the URL isn't theirs, and a reader that fails falls back
to the normal path. To add an adapter, write a module next to this one, add it
to ``REWRITERS`` or ``READERS`` below, and add a test file under
``tests/sites/``.
"""

from __future__ import annotations

import json
import logging

from ..core import FetchError, Page
from . import apple_docs, arxiv, crates_io, github, youtube

REWRITERS = (github, arxiv)
READERS = (crates_io, apple_docs, youtube)

log = logging.getLogger(__name__)


def rewrite(url: str) -> tuple[str, str] | None:
    """Return (better_url, adapter_name), or None to read ``url`` as is."""
    for adapter in REWRITERS:
        if better := adapter.rewrite(url):
            return better, adapter.NAME
    return None


async def special(url: str, timeout: float) -> Page | None:
    """Return a page built by a reader adapter, or None to use the normal path."""
    for adapter in READERS:
        try:
            page = await adapter.read(url, timeout)
        except (FetchError, KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            log.debug("adapter %s failed on %s: %s", adapter.__name__, url, exc)
            continue
        if page:
            return page
    return None
