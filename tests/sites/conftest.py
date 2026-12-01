"""Shared helpers for adapter tests: fake the network per adapter module."""

import json

import pytest

from webread.core import Raw


def raw(body, status=200, content_type="application/json", url="https://example.test/"):
    if isinstance(body, (dict, list)):
        body = json.dumps(body)
    if isinstance(body, str):
        body = body.encode()
    return Raw(status=status, final_url=url, content_type=content_type, body=body)


@pytest.fixture
def fake_http(monkeypatch):
    """fake_http(module, {url: Raw}) makes module.http_get serve those responses."""

    def install(module, responses):
        calls = []

        async def http_get(url, timeout=30.0, *, accept=None):
            calls.append(url)
            if url not in responses:
                return raw("not found", status=404, content_type="text/plain", url=url)
            return responses[url]

        monkeypatch.setattr(module, "http_get", http_get)
        return calls

    return install
