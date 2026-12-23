"""Build the static site into site/ from data/*.csv and series/*.json."""
import datetime as dt
import html
import json
import pathlib
import shutil

import baseline
from collectors.common import DATA, ROOT, add_months, read_csv

SITE = ROOT / "site"
GRADES = {
    "measured": ("AI measured", "The source identifies AI-made items directly."),
    "attributed": ("AI named as a cause", "The institution or an outside expert says AI drives part of the rise."),
    "timing": ("Timing only", "The rise coincides with AI. Nobody has tied it to AI."),
}
MONTHS = "January February March April May June July August September October November December".split()


def month_name(month):
    year, mon = month.split("-")[:2]
    return f"{MONTHS[int(mon) - 1]} {year}"


def date_name(date):
    year, mon, day = date.split("-")
    return f"{int(day)} {MONTHS[int(mon) - 1]} {year}"


def compact(n):
    for size, unit in ((1e6, " million"), (1e4, None)):
        if n >= size:
            return f"{n / size:.1f}{unit}" if unit else f"{n:,}"
    return f"{n:,}"


def load_series():
    specs = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "series").glob("*.json")]
    return sorted((prepare(s) for s in specs), key=lambda s: s["order"])


def prepare(spec):
    rows = read_csv(spec["id"])
    values = {r["month"]: int(r[spec["value"]]) for r in rows}
    latest = max(values)
    out = {**spec, "latest": latest, "facts": []}
    if spec.get("disclosed"):
        out["points"] = [{"m": m, "v": v} for m, v in values.items()]
        first = min(values)
        out["headline"] = f"{spec['latest_label'].capitalize()} of new music sent to Deezer was AI-generated in {month_name(latest)}, up from {values[first]}% in {month_name(first)}"
        out["change"] = f"{values[first]}% to {spec['latest_label']} of uploads"
        out["table"] = [["Month", "AI share of uploads", "AI tracks a day"]] + [
            [month_name(r["month"]), f"{r['ai_share_pct']}%", f"{int(r['ai_tracks_per_day']):,}"] for r in reversed(rows)
        ]
        return out

    year_ago = add_months(latest, -12)
    growth = values[latest] / values[year_ago] - 1
    on_year = f"{'up' if growth >= 0 else 'down'} {abs(growth):.0%}"
    shown = [m for m in values if m >= spec["chart_from"]]
    out["points"] = [{"m": m, "v": values[m]} for m in shown]
    count = f"{compact(values[latest])} {spec['noun']} in {month_name(latest)}"
    if spec.get("trend", True):
        expected = baseline.fit(values)
        for point in out["points"]:
            point["e"] = round(expected(point["m"]))
        multiple = baseline.multiple(values)
        low, high = baseline.multiple_range(values)
        out["placebo"] = baseline.placebo(values)
        out["headline"] = f"{count}. The past three months ran at {multiple:.1f} times the pre-pandemic trend"
        out["change"] = f"{multiple:.1f}× trend"
        out["facts"] += [
            f"Depending on which years before 2022 set the trend, the multiple ranges from {low:.1f} to {high:.1f}.",
            f"{month_name(latest)} was {on_year} on a year earlier.",
        ]
    else:
        out["headline"] = f"{count}, {on_year} on a year earlier"
        out["change"] = f"{on_year.capitalize()} in a year"
    has_trend = spec.get("trend", True)
    header, extra = ["Month", "Count"] + ["Trend"] * has_trend, {}
    if "share_of" in spec:
        totals = {r["month"]: int(r[spec["share_of"]["column"]]) for r in rows}
        share = lambda months: sum(values[m] for m in months) / sum(totals[m] for m in months)
        year = sorted(values)[-12:]
        out["facts"].insert(0, f"They made up {share(year):.0%} {spec['share_of']['text']} in the latest 12 months, against {share([m for m in values if m[:4] == '2019']):.0%} in 2019.")
        header.append("All cases")
        extra = {m: f"{v:,}" for m, v in totals.items()}
    if "labelled" in spec:
        columns = spec["labelled"]["columns"]
        labelled = {r["month"]: sum(int(r[c]) for c in columns) for r in rows if r[columns[0]]}
        for point in out["points"]:
            point["a"] = labelled.get(point["m"])
        out["facts"].insert(0, f"At least {labelled[latest] / values[latest]:.0%} carried a coding agent's label.")
        header.append("From agents")
        extra = {m: f"{v:,}" for m, v in labelled.items()}
    if "backlog" in spec:
        waiting = {r["month"]: int(r[spec["backlog"]]) for r in rows}
        year = latest[:4]
        share = sum(v for m, v in waiting.items() if m[:4] == year) / sum(v for m, v in values.items() if m[:4] == year)
        out["facts"].insert(0, f"{share:.0%} of the flaws published in {year} still have no official product analysis.")
        header.append("Not yet analysed")
        extra = {m: f"{v:,}" for m, v in waiting.items()}
    out["table"] = [header] + [
        [month_name(p["m"]), f"{p['v']:,}"] + ([f"{p['e']:,}"] if has_trend else []) + ([extra.get(p["m"], "–")] if extra else [])
        for p in reversed(out["points"])
    ]
    return out


def esc(text):
    return html.escape(str(text), quote=True)


def link(url, text):
    return f'<a href="{esc(url)}">{esc(text)}</a>'


def overview_row(s):
    response = "None recorded yet"
    if s["events"]:
        event = s["events"][-1]
        response = f'{esc(event["text"])}<span>{date_name(event["date"])}</span>'
    return (
        f'<tr><th scope="row"><a href="#{s["id"]}">{esc(s["name"])}</a><span>{esc(s["what"])}</span></th>'
        f'<td data-label="Change"><b>{esc(s["change"])}</b></td>'
        f'<td data-label="Role of AI">{esc(GRADES[s["evidence"]["grade"]][0])}</td>'
        f'<td data-label="Latest response">{response}</td></tr>'
    )


def section(s):
    events = "".join(
        f'<li><span class="n">{i}</span><div>{link(e["url"], e["text"])}<time datetime="{e["date"]}">{date_name(e["date"])}</time></div></li>'
        for i, e in enumerate(s["events"], 1)
    )
    responses = f'<ol class="events">{events}</ol>' if events else f"<p>{esc(s['no_events'])}</p>"
    head, *body = s["table"]
    table = "<tr>" + "".join(f"<th>{esc(c)}</th>" for c in head) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>" for row in body
    )
    grade, _ = GRADES[s["evidence"]["grade"]]
    facts = "".join(f"<li>{esc(f)}</li>" for f in s["facts"])
    return f"""
<section id="{s['id']}">
  <p class="where"><a href="#{s['id']}">{esc(s['name'])}</a></p>
  <h2>{esc(s['headline'])}</h2>
  {f'<ul class="facts">{facts}</ul>' if facts else ''}
  <figure>
    <figcaption>{esc(s['what'])}</figcaption>
    <div class="legend" data-legend="{s['id']}"></div>
    <div class="chart" data-chart="{s['id']}" tabindex="0" role="img" aria-label="{esc(s['headline'])}. Full figures are in the table below."></div>
  </figure>
  <div class="notes">
    <div><h3>How the institution responded</h3>{responses}</div>
    <div><h3>{esc(grade)}</h3><p>{esc(s['evidence']['text'])} {link(s['evidence']['url'], 'Source')}</p>
    <h3>Read with care</h3><p>{esc(s['caveat'])}</p></div>
  </div>
  <p class="data">Data: {link(s['source']['url'], s['source']['name'])}. <a href="data/{s['id']}.csv" download>Download CSV</a></p>
  <details><summary>Show the figures as a table</summary><div class="scroll"><table class="figures">{table}</table></div></details>
</section>"""


def build():
    series = load_series()
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "data").mkdir(parents=True)
    for s in series:
        shutil.copy(DATA / f"{s['id']}.csv", SITE / "data")
    payload = {s["id"]: {k: s.get(k) for k in ("points", "events", "disclosed", "labelled", "trend")} for s in series}
    grades = "".join(f"<dt>{esc(name)}</dt><dd>{esc(text)}</dd>" for name, text in GRADES.values())
    page = (ROOT / "template.html").read_text(encoding="utf-8")
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    for key, value in {
        "{{UPDATED}}": date_name(today),
        "{{OVERVIEW}}": "".join(map(overview_row, series)),
        "{{SECTIONS}}": "".join(map(section, series)),
        "{{GRADES}}": grades,
        "{{PLACEBO}}": "; ".join(f"{s['name']} {s['placebo']:.1f}" for s in series if "placebo" in s),
        "{{DATA}}": json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c"),
    }.items():
        page = page.replace(key, value)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    print(f"Built {SITE / 'index.html'} with {len(series)} series")


if __name__ == "__main__":
    build()
