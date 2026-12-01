import asyncio

from conftest import raw

from webread.sites import apple_docs

DATA = "https://developer.apple.com/tutorials/data/documentation/swiftui/view.json"
DOC = {
    "metadata": {"title": "View", "roleHeading": "Protocol"},
    "abstract": [
        {"type": "text", "text": "A type that represents part of your app's user interface."}
    ],
    "primaryContentSections": [
        {
            "kind": "declarations",
            "declarations": [{"tokens": [{"text": "protocol "}, {"text": "View"}]}],
        },
        {
            "kind": "content",
            "content": [
                {"type": "heading", "level": 2, "text": "Overview"},
                {
                    "type": "paragraph",
                    "inlineContent": [
                        {"type": "text", "text": "Implement the "},
                        {"type": "codeVoice", "code": "body"},
                        {"type": "text", "text": " property. See "},
                        {"type": "reference", "identifier": "doc://swiftui/Text"},
                        {"type": "text", "text": "."},
                    ],
                },
                {"type": "codeListing", "syntax": "swift", "code": ["struct A: View {", "}"]},
                {
                    "type": "unorderedList",
                    "items": [
                        {
                            "content": [
                                {
                                    "type": "paragraph",
                                    "inlineContent": [{"type": "text", "text": "first"}],
                                }
                            ]
                        },
                    ],
                },
            ],
        },
    ],
    "topicSections": [{"title": "Creating a view", "identifiers": ["doc://swiftui/Text"]}],
    "references": {
        "doc://swiftui/Text": {
            "title": "Text",
            "url": "/documentation/swiftui/text",
            "abstract": [{"type": "text", "text": "A view that displays text."}],
        }
    },
}


def test_renders_docc_json(fake_http):
    calls = fake_http(apple_docs, {DATA: raw(DOC)})
    page = asyncio.run(apple_docs.read("https://developer.apple.com/documentation/SwiftUI/View", 5))
    assert calls == [DATA]  # path lowercased, .json appended
    text = page.text
    assert text.startswith("# View\n*Protocol*")
    assert "represents part of your app" in text
    assert "```swift\nprotocol View\n```" in text
    assert "## Overview" in text
    assert "Implement the `body` property. See `Text`." in text
    assert "struct A: View {" in text
    assert "- first" in text
    assert "## Creating a view" in text
    assert "- [Text](https://developer.apple.com/documentation/swiftui/text): A view" in text
    assert ("Text", "https://developer.apple.com/documentation/swiftui/text") in page.links


def test_missing_page_falls_back(fake_http):
    fake_http(apple_docs, {})
    url = "https://developer.apple.com/documentation/nope"
    assert asyncio.run(apple_docs.read(url, 5)) is None


def test_other_apple_pages_ignored(fake_http):
    calls = fake_http(apple_docs, {})
    assert asyncio.run(apple_docs.read("https://developer.apple.com/news/", 5)) is None
    assert calls == []
