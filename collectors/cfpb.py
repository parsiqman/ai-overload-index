"""Complaints received per month in the US consumer finance regulator's public database.

Only published complaints are counted. The bureau publishes a complaint once the company
responds or after 15 days, so the latest month can rise a little afterwards.
"""
import calendar
import time
import urllib.parse

from .common import add_months, fetch_json, last_complete_month, month_range, read_csv, write_csv

FIRST = "2017-01"
API = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/?"


def count(month):
    last_day = calendar.monthrange(*map(int, month.split("-")))[1]
    query = {
        "size": 0,
        "no_aggs": "true",
        "date_received_min": f"{month}-01",
        "date_received_max": f"{month}-{last_day}",  # the range includes this day
    }
    time.sleep(1)  # the site refuses rapid requests
    return fetch_json(API + urllib.parse.urlencode(query))["hits"]["total"]["value"]


def collect():
    last = last_complete_month()
    known = {row["month"]: int(row["complaints"]) for row in read_csv("cfpb")}
    months = month_range(FIRST, last)
    for month in months:
        if month not in known or month >= add_months(last, -2):
            known[month] = count(month)
    write_csv("cfpb", [{"month": m, "complaints": known[m]} for m in months], "complaints")
