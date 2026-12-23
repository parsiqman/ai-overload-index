import json
import math
import re
import unittest

import baseline
import build
from collectors import common


def steady(first="2015-01", last="2024-12", growth=0.01):
    return {m: 1000 * math.exp(growth * i) * (1.2 if m.endswith("-09") else 1)
            for i, m in enumerate(common.month_range(first, last))}


class Baseline(unittest.TestCase):
    def test_unchanged_growth_gives_a_multiple_of_one(self):
        self.assertAlmostEqual(baseline.multiple(steady()), 1, places=2)

    def test_doubling_after_the_window_gives_two(self):
        values = {m: v * 2 if m >= "2022-01" else v for m, v in steady().items()}
        self.assertAlmostEqual(baseline.multiple(values), 2, places=2)

    def test_years_after_2021_do_not_move_the_trend(self):
        values = steady()
        spiked = {m: v * 9 if m >= "2022-01" else v for m, v in values.items()}
        self.assertEqual(baseline.fit(values)("2024-06"), baseline.fit(spiked)("2024-06"))


class Guards(unittest.TestCase):
    def rows(self, *values):
        return [{"month": f"2026-{i:02d}", "n": v} for i, v in enumerate(values, 1)]

    def test_accepts_normal_growth(self):
        common.check(self.rows(10, 11, 12, 13), self.rows(10, 11, 12, 13, 15), "n")

    def test_rejects_a_collapse_in_the_latest_month(self):
        with self.assertRaises(common.SuspectData):
            common.check([], self.rows(100, 100, 100, 3), "n")

    def test_rejects_lost_rows_gaps_and_large_revisions(self):
        old = self.rows(100, 100, 100)
        for new in (self.rows(100, 100), self.rows(100, 100, 160),
                    [{"month": "2026-01", "n": 1}, {"month": "2026-03", "n": 1}, {"month": "2026-04", "n": 1}]):
            with self.subTest(new=new), self.assertRaises(common.SuspectData):
                common.check(old, new, "n")


class PublishedData(unittest.TestCase):
    def setUp(self):
        self.specs = [json.loads(p.read_text()) for p in (common.ROOT / "series").glob("*.json")]

    def test_every_claim_has_a_source(self):
        for spec in self.specs:
            for item in [spec["evidence"], spec["source"], *spec["events"]]:
                self.assertTrue(item["url"].startswith("https://"), spec["id"])
            if spec.get("disclosed"):
                self.assertTrue(all(r["source_url"].startswith("https://") for r in common.read_csv(spec["id"])))

    def test_events_are_in_date_order(self):
        for spec in self.specs:
            dates = [e["date"] for e in spec["events"]]
            self.assertEqual(dates, sorted(dates))

    def test_monthly_series_are_complete_and_positive(self):
        for spec in self.specs:
            if spec.get("disclosed"):
                continue
            rows = common.read_csv(spec["id"])
            months = [r["month"] for r in rows]
            self.assertEqual(months, common.month_range(months[0], months[-1]), spec["id"])
            self.assertTrue(all(int(r[spec["value"]]) > 0 for r in rows), spec["id"])

    def test_trend_lines_held_before_chatgpt(self):
        """A trend that already failed before ChatGPT cannot be used to judge what came after."""
        for spec in self.specs:
            if spec.get("disclosed") or not spec.get("trend", True):
                continue
            values = {r["month"]: int(r[spec["value"]]) for r in common.read_csv(spec["id"])}
            self.assertTrue(0.75 < baseline.placebo(values) < 1.33, (spec["id"], baseline.placebo(values)))

    def test_arxiv_matches_independently_reported_totals(self):
        counts = {r["month"]: int(r["submissions"]) for r in common.read_csv("arxiv")}
        self.assertEqual((counts["2024-09"], counts["2026-09"], counts["2026-10"]), (20569, 40363, 42152))


class Pages(unittest.TestCase):
    """The site as built, with link previews when a browser is available."""

    @classmethod
    def setUpClass(cls):
        build.build()
        cls.pages = sorted(build.SITE.rglob("index.html"))

    def test_every_series_has_a_page_with_its_own_headline(self):
        headlines = [re.search(r'og:title" content="([^"]+)', p.read_text()).group(1) for p in self.pages]
        self.assertEqual(len(headlines), len(set(headlines)))
        self.assertEqual(len(self.pages), len(list((common.ROOT / "series").glob("*.json"))) + 1)

    def test_no_placeholders_or_broken_internal_links(self):
        for page in self.pages:
            text = page.read_text()
            self.assertNotIn("{{", text, page)
            for target in re.findall(r'(?:href|src)="([^"#:]+)[^":]*"', text):
                path = page.parent / target
                self.assertTrue((path / "index.html" if path.is_dir() else path).exists(), (page, target))

    def test_shared_images_are_full_addresses_that_exist(self):
        if not build.find_browser():
            self.skipTest("no browser to draw previews with")
        for page in self.pages:
            image = re.search(r'og:image" content="([^"?]+)', page.read_text()).group(1)
            self.assertTrue(image.startswith(build.SITE_URL), page)
            self.assertTrue((build.SITE / image.removeprefix(build.SITE_URL)).exists(), image)


if __name__ == "__main__":
    unittest.main()
