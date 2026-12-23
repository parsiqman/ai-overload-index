"""Build the static site into site/ from data/*.csv, series/*.json and web/.

Link previews are screenshots, so they need Chrome or Chromium. Without it the site
still builds, but shared links show no image. Pass --require-previews to fail instead.
"""
import datetime as dt
import html
import json
import shutil
import struct
import subprocess
import sys
import tempfile

import baseline
from collectors.common import DATA, ROOT, add_months, read_csv

SITE = ROOT / "site"
WEB = ROOT / "web"
# The public address. Link previews need it in full, so change it when the domain changes.
SITE_URL = "https://parsiqman.github.io/ai-overload-index/"
TAGLINE = "How AI is flooding courts, science and software"
BROWSERS = ["google-chrome", "chromium", "chromium-browser", "/opt/pw-browsers/chromium"]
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


def fill(template, values):
    page = (WEB / template).read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    return page


def chart_data(*series):
    keys = ("points", "events", "disclosed", "labelled", "trend")
    data = {s["id"]: {k: s.get(k) for k in keys} for s in series}
    return json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")


def figure(s, events=False):
    return (
        f'<figure><figcaption>{esc(s["what"])}</figcaption><div class="legend" data-legend="{s["id"]}"></div>'
        f'<div class="chart" data-chart="{s["id"]}"{" data-events" if events else ""} tabindex="0" role="img" '
        f'aria-label="{esc(s["headline"])}. Full figures can be downloaded as a CSV."></div></figure>'
    )


def fact_list(s):
    return f'<ul class="facts">{"".join(f"<li>{esc(f)}</li>" for f in s["facts"])}</ul>' if s["facts"] else ""


def overview_row(s):
    response = "None recorded yet"
    if s["events"]:
        event = s["events"][-1]
        response = f'{esc(event["text"])}<span>{date_name(event["date"])}</span>'
    return (
        f'<tr><th scope="row"><a href="{s["slug"]}/">{esc(s["name"])}</a><span>{esc(s["what"])}</span></th>'
        f'<td data-label="Change"><b>{esc(s["change"])}</b></td>'
        f'<td data-label="Role of AI">{esc(GRADES[s["evidence"]["grade"]][0])}</td>'
        f'<td data-label="Latest response">{response}</td></tr>'
    )


def summary_section(s):
    """The short version on the home page."""
    return f"""
<section id="{s['id']}">
  <p class="where"><a href="{s['slug']}/">{esc(s['name'])}</a></p>
  <h2>{esc(s['headline'])}</h2>
  {fact_list(s)}
  {figure(s)}
  <p class="care"><b>Read with care.</b> {esc(s['caveat'])}</p>
  <p class="more"><a href="{s['slug']}/">{esc(s['name'])}: rule changes, sources and data</a></p>
</section>"""


def full_section(s, has_preview):
    """Everything about one series, on its own page."""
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
    image = f'<a href="preview.png" download="{s["slug"]}.png">Download image</a>' if has_preview else ""
    return f"""
<section>
  <p class="where">{esc(s['name'])}</p>
  <h1>{esc(s['headline'])}</h1>
  {fact_list(s)}
  {figure(s, events=True)}
  <p class="share"><button type="button" data-copy>Copy link</button>{image}<a href="{s['id']}.csv" download>Download CSV</a></p>
  <div class="notes">
    <div><h3>How the institution responded</h3>{responses}</div>
    <div><h3>{esc(grade)}</h3><p>{esc(s['evidence']['text'])} {link(s['evidence']['url'], 'Source')}</p>
    <h3>Read with care</h3><p>{esc(s['caveat'])}</p></div>
  </div>
  <p class="data">Data: {link(s['source']['url'], s['source']['name'])}. Latest month: {month_name(s['latest'])}.</p>
  <details><summary>Show the figures as a table</summary><div class="scroll"><table class="figures">{table}</table></div></details>
</section>"""


def find_browser():
    return next((path for name in BROWSERS if (path := shutil.which(name))), None)


def render_card(browser, folder, body, data, source):
    """Draw a 1200x630 link preview in `folder` by photographing a small page."""
    page = folder / "card.html"
    page.write_text(fill("card.html", {"SECTIONS": body, "DATA": data, "SOURCE": esc(source), "ROOT": f"{SITE.as_uri()}/"}), encoding="utf-8")
    image = folder / "preview.png"
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
             "--blink-settings=preferredColorScheme=1", "--force-device-scale-factor=2", "--window-size=600,315",
             "--virtual-time-budget=2000", f"--screenshot={image}", page.as_uri()],
            check=True, capture_output=True, timeout=60,
        )
    page.unlink()
    size = struct.unpack(">II", image.read_bytes()[16:24])
    if size != (1200, 630):
        raise RuntimeError(f"{image} is {size}, not 1200x630")


def preview_tags(path, version, alt):
    image = f"{SITE_URL}{path}preview.png?v={version}"  # a new address each month, so sites refetch it
    return (
        f'<meta property="og:image" content="{esc(image)}">\n<meta property="og:image:width" content="1200">\n'
        f'<meta property="og:image:height" content="630">\n<meta property="og:image:alt" content="{esc(alt)}">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
    )


def build(require_previews=False):
    series = load_series()
    browser = find_browser()
    if require_previews and not browser:
        sys.exit("Link previews need Chrome or Chromium, and none was found.")
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    for name in ("style.css", "chart.js"):
        shutil.copy(WEB / name, SITE)
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    for s in series:
        folder, path = SITE / s["slug"], f"{s['slug']}/"
        folder.mkdir()
        shutil.copy(DATA / f"{s['id']}.csv", folder)
        if browser:
            render_card(browser, folder, f"<h1>{esc(s['headline'])}</h1>{figure(s)}", chart_data(s), f"Data: {s['source']['name']}")
        others = "".join(
            f'<li><a href="../{o["slug"]}/">{esc(o["title"])}</a><b>{esc(o["change"])}</b></li>' for o in series if o is not s
        )
        (folder / "index.html").write_text(fill("chart.html", {
            "TITLE": f"{esc(s['title'])} | AI Overload Index",
            "HEADLINE": esc(s["headline"]),
            "DESCRIPTION": esc(f"{s['what']}, with rule changes, sources and data to download. {' '.join(s['facts'][:1])}".strip()),
            "URL": SITE_URL + path,
            "PREVIEW": preview_tags(path, s["latest"], s["headline"]) if browser else "",
            "TAGLINE": TAGLINE,
            "SECTIONS": full_section(s, bool(browser)),
            "OTHERS": others,
            "DATA": chart_data(s),
            "ROOT": "../",
        }), encoding="utf-8")

    if browser:
        rows = "".join(f"<tr><td>{esc(s['name'])}</td><td>{esc(s['change'])}</td></tr>" for s in series)
        render_card(browser, SITE, f'<h1>{TAGLINE}</h1><table class="index">{rows}</table>', "{}", f"Updated {date_name(today)}")
    (SITE / "index.html").write_text(fill("index.html", {
        "TITLE": f"AI Overload Index: {TAGLINE[0].lower()}{TAGLINE[1:]}",
        "HEADLINE": f"AI Overload Index: {TAGLINE[0].lower()}{TAGLINE[1:]}",
        "DESCRIPTION": "How much more work institutions receive since generative AI made submitting things nearly free, and how they respond. Open data, updated weekly.",
        "URL": SITE_URL,
        "PREVIEW": preview_tags("", today, "Latest change for each institution in the index") if browser else "",
        "TAGLINE": TAGLINE,
        "UPDATED": date_name(today),
        "OVERVIEW": "".join(map(overview_row, series)),
        "SECTIONS": "".join(map(summary_section, series)),
        "GRADES": "".join(f"<dt>{esc(name)}</dt><dd>{esc(text)}</dd>" for name, text in GRADES.values()),
        "PLACEBO": "; ".join(f"{s['name']} {s['placebo']:.1f}" for s in series if "placebo" in s),
        "DATA": chart_data(*series),
        "ROOT": "",
    }), encoding="utf-8")
    pages = [SITE_URL] + [f"{SITE_URL}{s['slug']}/" for s in series]
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in pages) + "</urlset>\n", encoding="utf-8")
    print(f"Built {len(pages)} pages in {SITE}, {'with' if browser else 'WITHOUT'} link previews")


if __name__ == "__main__":
    build("--require-previews" in sys.argv)
