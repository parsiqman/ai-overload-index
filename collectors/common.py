"""Shared helpers: HTTP with retries, month arithmetic, and guarded CSV writes."""
import csv
import datetime as dt
import json
import pathlib
import statistics
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
USER_AGENT = "ai-overload-index/0.1"


def fetch(url, headers=None, tries=5):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            # 403 and 429 are how GitHub signals a rate limit; other 4xx will not fix themselves.
            if error.code not in (403, 429) and error.code < 500 or attempt == tries - 1:
                raise
            time.sleep(int(error.headers.get("Retry-After") or 15 * (attempt + 1)))
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def fetch_json(url, headers=None):
    return json.loads(fetch(url, headers))


def add_months(month, n):
    year, mon = map(int, month.split("-"))
    index = year * 12 + mon - 1 + n
    return f"{index // 12}-{index % 12 + 1:02d}"


def month_range(first, last):
    months = []
    while first <= last:
        months.append(first)
        first = add_months(first, 1)
    return months


def last_complete_month():
    return add_months(dt.datetime.now(dt.timezone.utc).strftime("%Y-%m"), -1)


def read_csv(name):
    path = DATA / f"{name}.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class SuspectData(Exception):
    """The new data looks like a broken source rather than a real change."""


def check(old, new, value_column):
    """Refuse updates that look like a source outage.

    A source that silently loses records (as GH Archive did in October 2026) would
    otherwise appear on the site as a dramatic fall.
    """
    if len(new) < len(old):
        raise SuspectData(f"row count fell from {len(old)} to {len(new)}")
    months = [row["month"] for row in new]
    if months != month_range(months[0], months[-1]):
        raise SuspectData("months are missing, duplicated or out of order")
    values = [int(row[value_column]) for row in new]
    if len(values) > 3 and values[-1] < 0.5 * statistics.median(values[-4:-1]):
        raise SuspectData(f"{months[-1]} is less than half the median of the 3 months before it")
    before = {row["month"]: int(row[value_column]) for row in old}
    for month, value in zip(months, values):
        if month in before and abs(value - before[month]) > 0.25 * before[month]:
            raise SuspectData(f"{month} was revised from {before[month]} to {value}")


def write_csv(name, rows, value_column):
    check(read_csv(name), rows, value_column)
    path = DATA / f"{name}.csv"
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)
