import asyncio
import json

from conftest import raw

from webread.sites import youtube

PLAYER = {
    "videoDetails": {
        "title": "A talk about parsers",
        "author": "Some Channel",
        "lengthSeconds": "754",
        "viewCount": "12345",
        "shortDescription": "Slides: https://example.org/slides\nChapters below.",
    },
    "microformat": {"playerMicroformatRenderer": {"publishDate": "2024-05-01T10:00:00-07:00"}},
}
HTML = f"<html><script>var ytInitialPlayerResponse = {json.dumps(PLAYER)};var x=1;</script></html>"
WATCH = "https://www.youtube.com/watch?v=abcDEF12345"


def test_video_ids():
    assert youtube.video_id("https://www.youtube.com/watch?v=abcDEF12345&t=10") == "abcDEF12345"
    assert youtube.video_id("https://youtu.be/abcDEF12345") == "abcDEF12345"
    assert youtube.video_id("https://www.youtube.com/shorts/abcDEF12345") == "abcDEF12345"
    assert youtube.video_id("https://www.youtube.com/@channel") is None
    assert youtube.video_id("https://example.com/watch?v=abcDEF12345") is None


def test_reads_player_data(fake_http):
    fake_http(youtube, {WATCH: raw(HTML, content_type="text/html")})
    page = asyncio.run(youtube.read("https://youtu.be/abcDEF12345", 5))
    assert page.title == "A talk about parsers"
    assert page.final_url == WATCH
    assert "- Channel: Some Channel" in page.text
    assert "- Length: 12:34" in page.text
    assert "- Views: 12,345" in page.text
    assert "- Published: 2024-05-01" in page.text
    assert "Slides: https://example.org/slides" in page.text
    assert "transcript is not included" in page.note


def test_page_without_player_data_falls_back(fake_http):
    fake_http(youtube, {WATCH: raw("<html>consent wall</html>", content_type="text/html")})
    assert asyncio.run(youtube.read(WATCH, 5)) is None
