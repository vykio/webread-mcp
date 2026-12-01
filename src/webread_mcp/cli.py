"""`webread <url>`: the same reader from the shell."""

from __future__ import annotations

import argparse
import asyncio
import sys

from .fetch import FetchError, read
from .format import format_page


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="webread", description="Print a web page as clean markdown."
    )
    parser.add_argument("url")
    parser.add_argument("--render", choices=["auto", "never", "always"], default="auto")
    parser.add_argument("--raw", action="store_true", help="print the raw body")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--max-chars", type=int, default=10**9)
    args = parser.parse_args()

    try:
        page = asyncio.run(read(args.url, render=args.render, raw=args.raw))
    except FetchError as exc:
        print(f"webread: {exc}", file=sys.stderr)
        sys.exit(1)
    print(format_page(page, start=args.start, max_chars=args.max_chars))


if __name__ == "__main__":
    main()
