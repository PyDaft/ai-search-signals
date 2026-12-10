import json
import tempfile
import unittest
from pathlib import Path

from engine import cli, dashboard
from tests.support import ROOT


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        config = json.loads((ROOT / "samples" / "config.json").read_text(encoding="utf-8"))
        for key in ("fixture_dir", "replies_fixture", "prompts", "facts"):
            config[key] = str(ROOT / config[key])
        config.update({"runs_dir": str(cls.tmp / "runs"), "pdf": False,
                       "competitors": [{"domain": "rival.test", "name": "Rival Rows",
                                        "fixture_dir": str(ROOT / "samples" / "rival")}]})
        file = cls.tmp / "config.json"
        file.write_text(json.dumps(config), encoding="utf-8")
        cls.run_dir = cli.run(file, "2026-12-10")
        cls.data = json.loads((cls.run_dir / "aggregates.json").read_text(encoding="utf-8"))

    def test_report_has_scorecard_rivals_fixes_and_remeasure_date(self):
        text = dashboard.report(self.data)
        for expected in ("## Scorecard", "Rival Rows", "| GEO |", "## Top fixes", "2026-12-24"):
            self.assertIn(expected, text)

    def test_html_is_two_page_blocks_with_nothing_left_unfilled(self):
        html = dashboard.html_page(self.data)
        self.assertEqual(html.count('class="page"'), 2)
        self.assertNotRegex(html, r"\$[a-z_{]")
        self.assertIn("Rival Rows", html)

    def test_fixes_are_grouped_across_pages(self):
        top = dashboard.top_fixes(self.data["fixes"], 50)
        keys = [(f["layer"], f["title"]) for f in top]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(sum(f["pages"] for f in top), len(self.data["fixes"]))

    def test_short_answer_figures_must_trace_to_the_run(self):
        html = dashboard.html_page(self.data, "Acme is cited in 97% of answers. It trails on GEO. Fix that first.")
        self.assertNotIn("97%", html)
        self.assertIn("TO CONFIRM", html)

    def test_without_judgements_the_short_answer_is_built_from_numbers(self):
        self.assertRegex(dashboard.short_answer(self.data), r"widest gap is \w+")

    def test_agent_text_is_escaped(self):
        self.assertNotIn("<script>x", dashboard.html_page(self.data, "<script>x</script>"))

    def test_pdf_is_exactly_two_pages_and_nothing_overflows(self):
        if not dashboard.browser():
            self.skipTest("no Chrome or Edge")
        page = self.tmp / "dashboard.html"
        page.write_text(dashboard.html_page(self.data), encoding="utf-8")
        self.assertEqual(dashboard.overflow(page), [])
        self.assertTrue(dashboard.write_pdf(page, self.tmp / "dashboard.pdf"))
        self.assertEqual(dashboard.pdf_pages(self.tmp / "dashboard.pdf"), 2)
        # a link in a printed page would carry this machine's folder path
        self.assertNotIn(b"file:", (self.tmp / "dashboard.pdf").read_bytes())


if __name__ == "__main__":
    unittest.main()


class EngineOnlyTest(unittest.TestCase):
    def test_a_run_without_the_agent_says_so(self):
        data = {"domain": "x.test", "date": "2026-12-10", "remeasure": "2026-12-24", "facts": {}, "fixes": [],
                "benchmark": None, "seo": {"score": 50, "pages": [], "components": {},
                                           "site": {"sitemap_coverage": None}},
                "aeo": {"score": 0, "basis": "checks", "pages": [], "rubric": {}},
                "geo": {"status": "not_configured", "score": None},
                "llmo": {"status": "skipped", "score": None}}
        self.assertIn("Engine only", dashboard.html_page(data))
        self.assertIn("Engine only", dashboard.report(data))
        data["aeo"]["rubric"] = {"https://x.test/": {"depth": 1}}
        self.assertNotIn("Engine only", dashboard.html_page(data))
