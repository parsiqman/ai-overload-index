"""New arXiv submissions per month.

arXiv numbers papers in sequence within each month (2609.00001, 2609.00002, ...), so
the highest number in a month is that month's submission count. The numbers are read
from arXiv's public bulk-data bucket on Google Cloud Storage, which is updated weekly.
"""
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .common import add_months, fetch_json, last_complete_month, month_range, read_csv, write_csv

FIRST = "2010-01"
BUCKET = "https://storage.googleapis.com/storage/v1/b/arxiv-dataset/o?"


def has_paper_from(yymm, number, digits):
    prefix = f"arxiv/arxiv/pdf/{yymm}/"
    query = {
        "prefix": prefix,
        "startOffset": f"{prefix}{yymm}.{number:0{digits}d}",
        "maxResults": 1,
        "fields": "items(name)",
    }
    return bool(fetch_json(BUCKET + urllib.parse.urlencode(query)).get("items"))


def count(month):
    yymm = month[2:4] + month[5:]
    digits = 5 if month >= "2015-01" else 4  # arXiv widened its identifiers in 2015
    low, high = 0, 10**digits - 1
    while low < high:
        middle = (low + high + 1) // 2
        if has_paper_from(yymm, middle, digits):
            low = middle
        else:
            high = middle - 1
    return low


def collect():
    last = last_complete_month()
    following = add_months(last, 1)
    if not has_paper_from(following[2:4] + following[5:], 1, 5):
        last = add_months(last, -1)  # the bucket has not caught up with month end yet
    known = {row["month"]: int(row["submissions"]) for row in read_csv("arxiv")}
    months = month_range(FIRST, last)
    stale = [m for m in months if m not in known or m >= add_months(last, -2)]
    with ThreadPoolExecutor(16) as pool:
        known.update(zip(stale, pool.map(count, stale)))
    write_csv("arxiv", [{"month": m, "submissions": known[m]} for m in months], "submissions")
