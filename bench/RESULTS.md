# Benchmark: webread vs mcp-server-fetch

A page counts as read when a phrase from its body appears in the title or text the
tool returns. `mcp-server-fetch` runs with its defaults as a model sees them
(autonomous user agent, robots.txt honoured). Cells show characters returned.
The browser-extra column ran in the official Playwright container.
Regenerate with the commands in `bench/run.py`.

- **webread**: 28/33 pages read
- **webread + browser extra**: 29/33 pages read
- **mcp-server-fetch**: 24/33 pages read

| Page | Kind | webread | webread + browser extra | mcp-server-fetch | webread notes |
| --- | --- | ---: | ---: | ---: | --- |
| [python-docs](https://docs.python.org/3/library/asyncio-task.html) | docs | ✅ 60,161 | ✅ 60,161 | ✅ 61,800 | 200 via http |
| [mdn](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/418) | docs | ✅ 1,314 | ✅ 1,314 | ✅ 1,435 | 200 via http |
| [react](https://react.dev/learn) | docs | ✅ 15,871 | ✅ 15,871 | ✅ 15,888 | 200 via http |
| [fastapi](https://fastapi.tiangolo.com/tutorial/first-steps/) | docs | ✅ 13,628 | ✅ 13,628 | ✅ 14,743 | 200 via http |
| [kubernetes](https://kubernetes.io/docs/concepts/workloads/pods/) | docs | ✅ 25,813 | ✅ 25,813 | ✅ 29,003 | 200 via http |
| [stripe](https://docs.stripe.com/api/charges) | docs | ✅ 1,723 | ✅ 1,723 | ✅ 1,716 | 200 via http |
| [claude-docs](https://docs.claude.com/en/docs/build-with-claude/prompt-caching) | docs | ✅ 154,028 | ✅ 154,028 | ✅ 155,365 | 200 via http |
| [rust-book](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html) | docs | ✅ 23,658 | ✅ 23,658 | ✅ 27,767 | 200 via http |
| [aws-s3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) | docs | ✅ 40,998 | ✅ 40,998 | ✅ 40,982 | 200 via http |
| [docs-rs](https://docs.rs/serde/latest/serde/) | docs | ✅ 5,987 | ✅ 5,987 | ✅ 5,715 | 200 via http |
| [apple-docs](https://developer.apple.com/documentation/swiftui/view) | js-app | ✅ 11,668 | ✅ 11,668 | ❌ | 200 via Apple documentation data |
| [crates-io](https://crates.io/crates/serde) | js-app | ✅ 2,307 | ✅ 2,307 | ❌ | 200 via crates.io API |
| [wikipedia](https://en.wikipedia.org/wiki/Robots.txt) | article | ✅ 53,984 | ✅ 53,984 | ✅ 45,821 | 200 via http |
| [wikipedia-fr](https://fr.wikipedia.org/wiki/Python_(langage)) | article | ✅ 171,429 | ✅ 171,429 | ✅ 167,637 | 200 via http |
| [paul-graham](https://paulgraham.com/greatwork.html) | article | ✅ 68,336 | ✅ 68,336 | ✅ 67,276 | 200 via http |
| [cloudflare-blog](https://blog.cloudflare.com/the-road-to-quic/) | article | ✅ 24,416 | ✅ 24,416 | ✅ 25,188 | 200 via http |
| [medium](https://medium.com/@karpathy/software-2-0-a64152b37c35) | article | ✅ 14,216 | ✅ 14,319 | ✅ 14,557 | 200 via http |
| [hacker-news](https://news.ycombinator.com/item?id=8863) | forum | ✅ 27,070 | ✅ 27,070 | ✅ 25,662 | 200 via http |
| [stack-overflow](https://stackoverflow.com/questions/231767/what-does-the-yield-keyword-do-in-python) | forum | ❌ | ❌ | ❌ | 403 via http / The site served an anti-bot challenge instead of the page. webread does not |
| [reddit](https://www.reddit.com/r/Python/) | forum | ❌ | ✅ 23,118 | ❌ | 200 via http / JavaScript rendering unavailable: install the 'browser' extra (webread[brow |
| [github-blob](https://github.com/psf/requests/blob/main/README.md) | code | ✅ 2,902 | ✅ 2,902 | ✅ 3,678 | 200 via http, github raw file |
| [github-repo](https://github.com/astral-sh/uv) | code | ✅ 8,648 | ✅ 8,648 | ✅ 9,782 | 200 via http |
| [npm](https://www.npmjs.com/package/react) | code | ✅ 1,049 | ✅ 1,049 | ✅ 1,354 | 200 via http |
| [pypi](https://pypi.org/project/httpx/) | code | ✅ 8,473 | ✅ 8,473 | ✅ 12,581 | 200 via http |
| [arxiv-abs](https://arxiv.org/abs/1706.03762) | paper | ✅ 39,860 | ✅ 39,860 | ❌ | 200 via http, arxiv full-text PDF |
| [bitcoin-pdf](https://bitcoin.org/bitcoin.pdf) | pdf | ✅ 21,896 | ✅ 21,896 | ❌ | 200 via http |
| [github-api](https://api.github.com/repos/python/cpython) | json | ✅ 5,997 | ✅ 5,997 | ✅ 5,996 | 200 via http |
| [youtube](https://www.youtube.com/watch?v=dQw4w9WgXcQ) | media | ✅ 2,618 | ✅ 2,618 | ✅ 928 | 200 via YouTube page data / Title, channel and description only; the transcript is not inc |
| [g2](https://www.g2.com/products/slack/reviews) | protected | ❌ | ❌ | ❌ | 403 via http / The site served an anti-bot challenge instead of the page. webread does not |
| [reuters](https://www.reuters.com/technology/) | protected | ❌ | ❌ | ❌ | 401 via http / The server answered HTTP 401; the text below is its error page. |
| [nytimes](https://www.nytimes.com/section/technology) | protected | ❌ | ❌ | ❌ | 403 via http / The server answered HTTP 403; the text below is its error page. |
| [vercel-docs](https://vercel.com/docs/functions) | docs | ✅ 11,397 | ✅ 11,397 | ✅ 11,927 | 200 via http |
| [nextjs-docs](https://nextjs.org/docs/app/getting-started/installation) | docs | ✅ 13,800 | ✅ 13,800 | ✅ 14,144 | 200 via http |
