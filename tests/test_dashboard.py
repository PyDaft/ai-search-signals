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

    def test_html_is_four_page_blocks_with_nothing_left_unfilled(self):
        html = dashboard.html_page(self.data)
        self.assertEqual(html.count('class="page"'), 4)
        for expected in ("Scorecard Summary - Acme", "Detailed Scorecard - Acme", "Vitals Checklist - Acme"):
            self.assertIn(expected, html)
        self.assertNotRegex(html, r"\$[a-z_{]")
        self.assertIn("Rival Rows", html)

    def test_a_nearly_clean_site_is_not_told_off(self):
        data = json.loads(json.dumps(self.data))
        data["seo"]["components"] = {k: 0.96 for k in data["seo"]["components"]}
        self.assertEqual(dashboard._metrics(data)["SEO"][1], "Each basic check passes on at least 90% of pages.")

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

    def test_a_rival_left_out_is_named_with_the_reason(self):
        data = json.loads(json.dumps(self.data))
        data["benchmark"]["failed"] = {"turing.com": "its bot protection turns automated checks away"}
        for text in (dashboard.html_page(data), dashboard.report(data)):
            self.assertIn("Not compared: turing.com, because its bot protection turns automated checks away.", text)

    def test_agent_text_is_escaped(self):
        self.assertNotIn("<script>x", dashboard.html_page(self.data, "<script>x</script>"))

    def test_pdf_is_exactly_four_pages_and_nothing_overflows(self):
        if not dashboard.browser():
            self.skipTest("no Chrome or Edge")
        page = self.tmp / "dashboard.html"
        page.write_text(dashboard.html_page(self.data), encoding="utf-8")
        self.assertEqual(dashboard.overflow(page), [])
        self.assertTrue(dashboard.write_pdf(page, self.tmp / "dashboard.pdf"))
        self.assertEqual(dashboard.pdf_pages(self.tmp / "dashboard.pdf"), 4)
        # a link in a printed page would carry this machine's folder path
        self.assertNotIn(b"file:", (self.tmp / "dashboard.pdf").read_bytes())


if __name__ == "__main__":
    unittest.main()


class NamingTest(unittest.TestCase):
    def test_the_pdf_is_named_after_the_brand_and_the_run_date(self):
        data = {"domain": "humantic.ai", "date": "2026-12-11"}
        self.assertEqual(dashboard.pdf_name(data), "Humantic_AEO_GEO_SEO_report_2026-12-11.pdf")
        # spaces and punctuation do not belong in a file name
        data["names"] = {"humantic.ai": "Together AI, Inc."}
        self.assertEqual(dashboard.pdf_name(data), "Together-AI-Inc_AEO_GEO_SEO_report_2026-12-11.pdf")


class ReadingTest(unittest.TestCase):
    def test_score_bands(self):
        self.assertEqual([dashboard.band(v) for v in (80, 79, 60, 40, 39, None)],
                         ["Strong", "Fair", "Fair", "Weak", "Poor", "n/a"])

    def test_the_overall_line_says_rank_and_where_to_improve(self):
        data = {"domain": "a", "facts": {"name": "Acme"}, "benchmark": {"table": [
            {"layer": "SEO", "site": 92, "rivals": {"b": 98}, "leader": "b", "gap": 6},
            {"layer": "LLMO", "site": 0, "rivals": {"b": 100}, "leader": "b", "gap": 100},
            {"layer": "Overall", "site": 46, "rivals": {"b": 99}, "leader": "b", "gap": 53}]}}
        self.assertEqual(dashboard.verdict_line(data),
                         "Acme scores 46 overall, which is weak, and ranks 2nd of 2. "
                         "The biggest opportunity is LLMO.")

    def test_a_logo_appears_only_when_there_is_one(self):
        self.assertEqual(dashboard.logo_tag({"logo": ""}), "")
        self.assertIn('src="data:image/png;base64,AA"', dashboard.logo_tag({"logo": "data:image/png;base64,AA"}))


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
        # no model was asked, so the method must not say one was
        self.assertNotIn("We asked", dashboard.report(data))
        self.assertIn("We did not ask a model", dashboard.report(data))
        data["aeo"]["rubric"] = {"https://x.test/": {"depth": 1}}
        self.assertNotIn("Engine only", dashboard.html_page(data))
