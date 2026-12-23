"""US federal civil cases filed per month by people without a lawyer.

Streams the Federal Judicial Center's cumulative civil file (about 330 MB, updated
quarterly). Counts original filings and cases removed from state court, and leaves out
prisoner cases, which follow prison and immigration policy more than anything else.
`self_represented` means the person bringing the case had no lawyer.
"""
import collections
import re
import struct
import urllib.request
import zlib

from .common import USER_AGENT, add_months, fetch, last_complete_month, month_range, read_csv, write_csv

PAGE = "https://www.fjc.gov/research/idb/civil-cases-filed-terminated-and-pending-sy-1988-present"
FIRST = "2010-01"
PRISONER = {b"463", b"510", b"530", b"535", b"540", b"550", b"555", b"560"}
NEW_CASE = {b"1", b"2"}  # original proceeding, removal from state court
PLAINTIFF_ALONE = {b"1", b"3"}  # plaintiff, or both sides, without a lawyer


def lines(url):
    """Yield lines of a single-file zip without storing it."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        header = response.read(30)
        name_length, extra_length = struct.unpack("<HH", header[26:30])
        response.read(name_length + extra_length)
        inflate, rest = zlib.decompressobj(-15), b""
        while chunk := response.read(1 << 20):
            *complete, rest = (rest + inflate.decompress(chunk)).split(b"\n")
            yield from complete
        if not inflate.eof:
            raise RuntimeError("the court file download was cut short")


def collect():
    old = read_csv("courts")
    if old and add_months(old[-1]["month"], 4) > last_complete_month():
        return  # the next quarter cannot have been published yet
    url = re.search(r'https://[^"]+/cv88on[^"]*\.zip', fetch(PAGE).decode()).group()
    rows = lines(url)
    names = next(rows).rstrip(b"\r").split(b"\t")
    filed, alone, origin, nature = (names.index(n) for n in (b"FILEDATE", b"PROSE", b"ORIGIN", b"NOS"))
    everyone, unrepresented = collections.Counter(), collections.Counter()
    for row in rows:
        cell = row.split(b"\t")
        if len(cell) <= alone or cell[origin] not in NEW_CASE or cell[nature] in PRISONER:
            continue
        month, _, year = cell[filed].decode().split("/")
        key = f"{year}-{month}"
        everyone[key] += 1
        unrepresented[key] += cell[alone] in PLAINTIFF_ALONE
    last = max(m for m, n in everyone.items() if n > 1000)
    write_csv("courts", [
        {"month": m, "self_represented": unrepresented[m], "all_cases": everyone[m]}
        for m in month_range(FIRST, last)
    ], "self_represented")
