import asyncio

from conftest import raw

from webread.sites import crates_io

API = "https://crates.io/api/v1/crates/serde"
CRATE = {
    "crate": {
        "name": "serde",
        "description": "A generic serialization/deserialization framework",
        "max_stable_version": "1.0.228",
        "repository": "https://github.com/serde-rs/serde",
        "documentation": "https://docs.rs/serde",
        "downloads": 123456789,
        "keywords": ["serde", "serialization"],
    }
}
README = "<article><h1>Serde</h1><p>Serde is a framework for serializing Rust data.</p></article>"


def test_builds_page_from_api(fake_http):
    calls = fake_http(
        crates_io,
        {
            API: raw(CRATE),
            f"{API}/1.0.228/readme": raw(README, content_type="text/html"),
        },
    )
    page = asyncio.run(crates_io.read("https://crates.io/crates/serde", 5))
    assert page.title == "serde - crates.io"
    assert "# serde 1.0.228" in page.text
    assert "generic serialization/deserialization framework" in page.text
    assert "- Downloads: 123,456,789" in page.text
    assert "framework for serializing Rust data" in page.text
    assert page.via == crates_io.NAME
    assert calls == [API, f"{API}/1.0.228/readme"]


def test_explicit_version_in_url(fake_http):
    calls = fake_http(crates_io, {API: raw(CRATE)})
    page = asyncio.run(crates_io.read("https://crates.io/crates/serde/1.0.100", 5))
    assert "# serde 1.0.100" in page.text
    assert calls[-1] == f"{API}/1.0.100/readme"


def test_unknown_crate_falls_back(fake_http):
    fake_http(crates_io, {})
    assert asyncio.run(crates_io.read("https://crates.io/crates/nope", 5)) is None


def test_other_urls_ignored(fake_http):
    calls = fake_http(crates_io, {})
    assert asyncio.run(crates_io.read("https://crates.io/search?q=serde", 5)) is None
    assert asyncio.run(crates_io.read("https://docs.rs/serde", 5)) is None
    assert calls == []
