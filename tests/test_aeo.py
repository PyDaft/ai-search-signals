import unittest

from engine import aeo, page, score
from tests.support import BASE, FACTS, sample_crawl


class ChecksTest(unittest.TestCase):
    def test_answer_in_first_60_words(self):
        yes = page.parse("<h1>Data cleaning</h1><p>Acme is a tool that cleans rows.</p>")
        no = page.parse("<h1>Data cleaning</h1><p>%s</p><p>Acme is a tool.</p>" % ("Welcome to our story. " * 16))
        self.assertTrue(aeo.answers_first(yes, ["Acme"]))
        self.assertFalse(aeo.answers_first(no, ["Acme"]))

    def test_a_slogan_is_not_an_answer(self):
        self.assertFalse(aeo.answers_first(page.parse("<h1>Data cleaning</h1><p>Better. Faster.</p>"), ["Acme"]))

    def test_faq_markup_must_match_visible_text(self):
        html = ('<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[{"@type":"Question",'
                '"name":"Is it free?","acceptedAnswer":{"@type":"Answer","text":"<p>Yes, it is.</p>"}}]}</script>')
        same = page.parse(html + "<h2>Is it free?</h2><p>Yes,   it is.</p>")
        other = page.parse(html + "<h2>Is it free?</h2><p>Yes it is.</p>")
        self.assertEqual(aeo.faq_status(same)["status"], "match")
        self.assertEqual(aeo.faq_status(other), {"status": "mismatch", "questions": 1, "mismatched": ["Is it free?"]})
        self.assertEqual(aeo.faq_status(page.parse("<p>x</p>"))["status"], "none")

    def test_stats_need_a_date_in_the_same_block(self):
        doc = page.parse("<p>In March 2026 we saw 12% fewer errors.</p><p>It costs $49 a month.</p>"
                         "<p>Founded in 2024.</p><p>Step 3 of 5.</p>")
        self.assertEqual(aeo.stats(doc), {"total": 2, "undated": ["It costs $49 a month."]})


class SiteTest(unittest.TestCase):
    def setUp(self):
        run_dir, manifest = sample_crawl(self)
        self.result = aeo.run(manifest, run_dir, FACTS)
        self.pages = {p["url"].removeprefix(BASE): p for p in self.result["pages"]}

    def test_only_indexable_pages_are_checked(self):
        self.assertEqual(sorted(self.pages), ["/", "/blog", "/docs", "/product"])

    def test_page_results(self):
        self.assertFalse(self.pages["/product"]["answer_first"])
        self.assertTrue(self.pages["/"]["answer_first"])
        self.assertEqual(self.pages["/docs"]["faq"]["status"], "mismatch")
        self.assertEqual(self.pages["/blog"]["stats"]["total"], 2)
        self.assertEqual(len(self.pages["/blog"]["stats"]["undated"]), 1)

    def test_rubric_queue_carries_text_for_the_agent(self):
        entry = next(e for e in self.result["rubric_queue"] if e["url"] == f"{BASE}/")
        self.assertIn("bad training rows", entry["text"])

    def test_score_without_rubric_is_the_checks_score(self):
        # answer first 3/4 pages (50), dated stats 1/2 (25), FAQ match 1/2 pages with markup (25)
        self.assertEqual(self.result["checks_score"], round(50 * .75 + 25 * .5 + 25 * .5))
        self.assertEqual(self.result["score"], self.result["checks_score"])
        self.assertEqual(self.result["basis"], "checks")


class RubricTest(unittest.TestCase):
    def test_rubric_is_half_the_score(self):
        rubric = {"u": dict.fromkeys(score.RUBRIC_PARTS, 3)}
        self.assertEqual(score.aeo_score(80, rubric), (70, "checks+rubric"))

    def test_bad_rubric_is_rejected(self):
        for bad in ({"u": {"depth": 3}}, {"u": dict.fromkeys(score.RUBRIC_PARTS, 6)}):
            with self.assertRaises(ValueError):
                score.aeo_score(80, bad)

    def test_absent_components_are_left_out(self):
        self.assertEqual(score.weighted({"a": 1.0, "b": None}, {"a": 50, "b": 50}), 100)


if __name__ == "__main__":
    unittest.main()
