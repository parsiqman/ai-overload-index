"""Public GitHub pull requests opened per month, and how many carry a coding agent's label.

Agents are recognised only by the default branch prefix or bot account they use, so the
agent count is a lower bound: agent work pushed from an ordinary branch is not counted.
Counts are what GitHub search returns today, so repositories deleted or made private
since then are missing, which affects older months more.
"""
import calendar
import json
import os
import time
import urllib.parse

from .common import ROOT, add_months, fetch_json, last_complete_month, month_range, read_csv, write_csv

FIRST = "2017-01"
FIRST_AGENT = "2025-01"
AGENTS = {
    "codex": "head:codex/",
    "copilot": "head:copilot/",
    "cursor": "head:cursor/",
    "claude": "head:claude/",
    "devin": "author:devin-ai-integration[bot]",
    "jules": "author:google-labs-jules[bot]",
}
COLUMNS = ["pull_requests", *AGENTS]
PROGRESS = ROOT / ".github-progress.jsonl"  # lets an interrupted backfill resume


def count(month, extra=""):
    year, mon = map(int, month.split("-"))
    end = calendar.monthrange(year, mon)[1]
    query = f"is:pr created:{month}-01..{month}-{end} {extra}".strip()
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = "https://api.github.com/search/issues?per_page=1&q=" + urllib.parse.quote(query)
    for _ in range(4):
        time.sleep(2.1)  # search allows 30 requests a minute
        result = fetch_json(url, headers)
        if not result["incomplete_results"]:
            return result["total_count"]
    raise RuntimeError(f"GitHub search kept timing out for: {query}")


def collect():
    last = last_complete_month()
    known = {row["month"]: row for row in read_csv("github")}
    done = {}
    if PROGRESS.exists():
        done = {row["month"]: row for row in map(json.loads, PROGRESS.read_text().splitlines())}
        known.update(done)
    for month in month_range(FIRST, last):
        if month in done or month in known and month < add_months(last, -2):
            continue
        row = {"month": month, "pull_requests": count(month)}
        for agent, qualifier in AGENTS.items():
            row[agent] = count(month, qualifier) if month >= FIRST_AGENT else ""
        known[month] = row
        with PROGRESS.open("a") as handle:
            handle.write(json.dumps(row) + "\n")
    rows = [{"month": m, **{c: known[m][c] for c in COLUMNS}} for m in month_range(FIRST, last)]
    write_csv("github", rows, "pull_requests")
    PROGRESS.unlink(missing_ok=True)
