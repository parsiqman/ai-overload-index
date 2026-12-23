# AI Overload Index

Tracks how much more institutions receive now that AI makes submitting things nearly free, and what rules they change to cope. It is a static site with no dependencies beyond Python 3.11+.

| Series | From | Updated by |
|---|---|---|
| arXiv papers per month | arXiv's public bulk-data bucket | `collectors/arxiv.py` |
| Security flaws published per month, and how many lack analysis | NVD feeds (Fraunhofer FKIE mirror) | `collectors/nvd.py` |
| US federal civil cases filed without a lawyer | Federal Judicial Center (quarterly) | `collectors/courts.py` |
| US consumer finance complaints | CFPB complaint database | `collectors/cfpb.py` |
| Public GitHub pull requests, and those labelled as from coding agents | GitHub search API | `collectors/github.py` |
| AI share of Deezer uploads | Deezer announcements | By hand, in `data/deezer.csv` |

## Run it

```bash
python3 collect.py          # refresh data/, or name sources: collect.py arxiv nvd
python3 -m unittest discover -s tests -t .
python3 build.py            # writes site/: a home page plus one page per chart
```

`collect.py github` works without a token but runs faster and more reliably with `GITHUB_TOKEN` set. A first backfill of GitHub or CFPB takes 5–15 minutes because both limit request rates. Later runs only refresh the last three months.

Each chart page gets a 1200×630 link preview image, drawn with Chrome or Chromium. Without a browser the site still builds, but shared links show no image.

## Publish it

`.github/workflows/update.yml` refreshes the data, runs the tests and saves the result every Tuesday. To also publish the site, set **Settings → Pages → Source** to **GitHub Actions**. On GitHub's free plan the repository must be public for this. Until Pages is on, the publish step is skipped.

When the address changes, for example to your own domain, update `SITE_URL` at the top of `build.py`. Link previews need the full address.

## When an update is refused

A collector keeps the old file and fails if the new data looks like a source outage: missing months, fewer rows, a latest month under half the recent median, or an old month revised by more than 25%. Check the source. If the change is real, delete that CSV and collect again.

## Add a series

1. Write `collectors/<id>.py` with a `collect()` that calls `write_csv`, and add it to `SOURCES` in `collect.py`.
2. Describe it in `series/<id>.json`. Its `slug` becomes the page address, so do not change it once shared. Name the institution in `noun`, because the headline is shared on its own. Every claim and event needs a source link.
3. Set `evidence.grade`:
   - `measured`: the source identifies AI-made items directly.
   - `attributed`: the institution or an outside expert names AI as part of the cause.
   - `timing`: the rise only coincides with AI.
4. Set `"trend": false` if 2017–2019 growth is not a fair guide to later years, and say why in `caveat`. A test enforces this: the trend must come within about 30% of the real figures for the year before ChatGPT.

## Method limits

- The trend is constant 2017–2019 growth plus a calendar-month pattern. It is a reference line, not a causal estimate. The site shows how far the result moves with other windows before 2022, and what the method gives for the year before ChatGPT, when it should be near 1.
- Rule changes distort the series they appear in. arXiv's cap from October 2026 means later counts understate demand.
- GH Archive is deliberately not used: it has been losing most events since October 2026.
- Agent labels on GitHub are a lower bound, and anyone can name a branch `codex/`.
- Court cases leave out prisoner filings, and the share differs a little from published studies that define cases differently.
- UK employment tribunal figures were considered and left out: a case-system migration makes them non-comparable from July 2021.
