"""The registry wires adapters in and survives a broken one."""

import asyncio
import inspect

from webread import sites
from webread.core import FetchError


def test_rewrite_dispatch():
    assert sites.rewrite("https://arxiv.org/abs/1706.03762") == (
        "https://arxiv.org/pdf/1706.03762",
        "arxiv full-text PDF",
    )
    assert sites.rewrite("https://example.com/") is None


def test_failing_reader_falls_back(monkeypatch):
    async def boom(url, timeout):
        raise FetchError("network down")

    async def broken_json(url, timeout):
        raise KeyError("crate")

    monkeypatch.setattr(sites.crates_io, "read", boom)
    monkeypatch.setattr(sites.apple_docs, "read", broken_json)
    assert asyncio.run(sites.special("https://crates.io/crates/serde", 5)) is None


def test_every_adapter_module_has_the_right_shape():
    for mod in sites.REWRITERS:
        assert isinstance(mod.NAME, str) and callable(mod.rewrite)
    for mod in sites.READERS:
        assert isinstance(mod.NAME, str) and inspect.iscoroutinefunction(mod.read)
