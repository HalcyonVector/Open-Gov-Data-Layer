"""Writes analysis/weekly.md: what publishers edited or removed in the last seven days.

Run by .github/workflows/weekly-report.yml. The file is replaced each week, and git keeps the old ones.
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ogdl.config import data_dir
from ogdl.query import Layer
from ogdl.store import Store

REPORT = Path(__file__).parent / "weekly.md"
SHOWN = 25


def cell(value: Any, limit: int = 120) -> str:
    """Publisher text, made safe for a Markdown table."""
    text = " ".join(str("" if value is None else value).replace("\u200b", "").split())
    return re.sub(r"([\\|\[\]<>`*_])", r"\\\1", text[:limit])


def table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(str(c) for c in line) + " |" for line in lines] + [""]


def summary(result: dict[str, Any]) -> list[str]:
    if not result["summary"]:
        return ["None.", ""]
    rows = [[r["source"], r["change"], r["count"], r["silent"]] for r in result["summary"]]
    return table(["Source", "Change", "Records", "Silent"], rows)


def build(layer: Layer, now: datetime) -> str:
    since = now - timedelta(days=7)
    week = layer.changes("recalls", since=since, until=now, limit=SHOWN)
    total = layer.changes("recalls", until=now, limit=1)
    lines = [
        "# Weekly Change Report",
        "",
        f"Edits and removals seen from {since:%d %B %Y} to {now:%d %B %Y}. Written automatically.",
        "An edit is silent when the notice kept an update date from before the edit.",
        "",
        "## Sources",
        "",
    ]
    rows = []
    for source in layer.list_sources()["sources"]:
        last = source["health"]["last_success"]
        state = "stale" if source["health"]["stale"] else "fresh"
        rows.append([source["title"], source["health"]["records"], f"{last:%Y-%m-%d}" if last else "never", state])
    lines += table(["Source", "Records", "Last collected", "State"], rows)
    lines += ["## This Week", "", *summary(week)]
    if week["changes"]:
        rows = []
        for change in week["changes"]:
            url = str(change["url"] or "")
            title = cell(change["title"])
            # Only link plain web addresses, since both values come from the publisher.
            linked = f"[{title}]({url})" if re.fullmatch(r"https?://[^\s()<>|]+", url) else title
            what = "removed" if change["change"] == "removed" else cell(", ".join(change["fields"]), 400)
            rows.append([f"{change['seen_at']:%Y-%m-%d}", linked, what])
        lines += table(["Seen", "Notice", "Changed fields"], rows)
        if week["total"] > SHOWN:
            lines += [f"Showing {SHOWN} of {week['total']}.", ""]
    lines += ["## Since Collection Began", "", *summary(total)]
    return "\n".join(lines)


if __name__ == "__main__":
    REPORT.write_text(build(Layer(Store(data_dir())), datetime.now(UTC)), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
