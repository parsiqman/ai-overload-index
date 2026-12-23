"""CVE records published per month in the US National Vulnerability Database (NVD).

Uses the fkie-cad mirror of the NVD feeds on GitHub, which republishes them daily.
`not_enriched` is a snapshot: records from that month that still have no product-matching
data ("configurations"), which is what NVD's analysts add. The status field cannot be
used for this, because NVD marks old records "Deferred" even when they were analysed.
Recent months always look worse because they have had less time.
"""
import collections
import datetime as dt
import json
import lzma
from concurrent.futures import ProcessPoolExecutor

from .common import fetch, last_complete_month, month_range, write_csv

FIRST = "2010-01"
FEED = "https://github.com/fkie-cad/nvd-json-data-feeds/releases/latest/download/CVE-{}.json.xz"


def tally(year):
    feed = json.loads(lzma.decompress(fetch(FEED.format(year))))
    published, waiting = collections.Counter(), collections.Counter()
    for cve in feed["cve_items"]:
        if cve["vulnStatus"] == "Rejected":
            continue
        month = cve["published"][:7]
        published[month] += 1
        waiting[month] += not cve.get("configurations")
    return published, waiting


def collect():
    published, waiting = collections.Counter(), collections.Counter()
    with ProcessPoolExecutor(2) as pool:  # feeds are large in memory, so keep this low
        for year_published, year_waiting in pool.map(tally, range(dt.date.today().year, 1998, -1)):
            published.update(year_published)
            waiting.update(year_waiting)
    rows = [
        {"month": m, "published": published[m], "not_enriched": waiting[m]}
        for m in month_range(FIRST, last_complete_month())
    ]
    write_csv("nvd", rows, "published")
