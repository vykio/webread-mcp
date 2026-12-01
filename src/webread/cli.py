"""`webread` entry point.

webread            start the MCP server on stdio (what MCP clients run)
webread <url>      print a page as markdown in the terminal
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from .fetch import FetchError, read
from .format import format_page


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="webread",
        description=(
            "Read a web page as clean markdown. Without a URL, run the MCP server on stdio."
        ),
    )
    parser.add_argument("url", nargs="?", help="page to print; omit to start the MCP server")
    parser.add_argument("--render", choices=["auto", "never", "always"], default="auto")
    parser.add_argument("--raw", action="store_true", help="print the raw body")
    parser.add_argument("--section", help="print only the section under this heading")
    parser.add_argument("--links", action="store_true", help="list the page's links")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--max-chars", type=int, default=10**9)
    args = parser.parse_args()

    if args.url is None:
        from .server import main as serve

        if sys.stdin.isatty():
            print(
                "webread: MCP server listening on stdio (Ctrl+C to quit). "
                "To read a page here: webread <url>",
                file=sys.stderr,
            )
        serve()
        return

    try:
        page = asyncio.run(read(args.url, render=args.render, raw=args.raw))
    except FetchError as exc:
        print(f"webread: {exc}", file=sys.stderr)
        sys.exit(1)
    print(
        format_page(
            page,
            start=args.start,
            max_chars=args.max_chars,
            section=args.section,
            links=args.links,
        )
    )


if __name__ == "__main__":
    main()
