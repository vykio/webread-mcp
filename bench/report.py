"""Merge bench/out/*.json into bench/RESULTS.md."""

from __future__ import annotations

import json
from pathlib import Path

here = Path(__file__).parent
urls = {u["id"]: u for u in json.loads((here / "urls.json").read_text())}
COLUMNS = {
    "webread": "webread",
    "webread-browser": "webread + browser extra",
    "baseline": "mcp-server-fetch",
}
runs = {
    name: {r["id"]: r for r in json.loads(path.read_text())["results"]}
    for name in COLUMNS
    if (path := here / "out" / f"{name}.json").exists()
}


def cell(r: dict | None) -> str:
    if r is None:
        return "–"
    return f"✅ {r['chars']:,}" if r["ok"] else "❌"


lines = [
    "# Benchmark: webread vs mcp-server-fetch",
    "",
    "A page counts as read when a phrase from its body appears in the title or text the",
    "tool returns. `mcp-server-fetch` runs with its defaults as a model sees them",
    "(autonomous user agent, robots.txt honoured). Cells show characters returned.",
    "The browser-extra column ran in the official Playwright container.",
    "Regenerate with the commands in `bench/run.py`.",
    "",
]
for name, label in COLUMNS.items():
    if name in runs:
        ok = sum(r["ok"] for r in runs[name].values())
        lines.append(f"- **{label}**: {ok}/{len(urls)} pages read")
head = [COLUMNS[n] for n in runs]
lines += [
    "",
    "| Page | Kind | " + " | ".join(head) + " | webread notes |",
    "| --- | --- | " + " | ".join("---:" for _ in head) + " | --- |",
]
for uid, u in urls.items():
    cells = " | ".join(cell(runs[n].get(uid)) for n in runs)
    note = runs["webread"][uid]["info"].replace("|", "/")[:90]
    lines.append(f"| [{uid}]({u['url']}) | {u['kind']} | {cells} | {note} |")
(here / "RESULTS.md").write_text("\n".join(lines) + "\n")
print("\n".join(line for line in lines if line.startswith("- **")))
