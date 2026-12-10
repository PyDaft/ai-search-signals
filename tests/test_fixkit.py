import csv
import json
import tempfile
import unittest
from pathlib import Path

from engine import aeo, fixkit, seo
from tests.support import BASE, FACTS, sample_crawl


class GateTest(unittest.TestCase):
    CORPUS = fixkit.tokens("Acme costs $49 a month. Founded in 2024, it has 3 pillars and two offices.")

    def test_supported_figures_pass(self):
        text = "Since 2024, Acme has had two offices and costs $49 a month."
        self.assertEqual(fixkit.gate(text, self.CORPUS), text)

    def test_unsupported_figures_become_to_confirm(self):
        out = fixkit.gate("Trusted by 5,000 teams since 2019, cutting costs 40% for $59.", self.CORPUS)
        self.assertEqual(out, "Trusted by TO CONFIRM teams since TO CONFIRM, "
                              "cutting costs TO CONFIRM for TO CONFIRM.")

    def test_the_unit_must_match(self):
        self.assertEqual(fixkit.gate("49% faster", self.CORPUS), "TO CONFIRM faster")

    def test_spelled_numbers_are_checked(self):
        self.assertEqual(fixkit.gate("seven pillars", self.CORPUS), "TO CONFIRM pillars")

    def test_scaled_numbers_keep_their_scale(self):
        self.assertEqual(fixkit.gate("raised $49 million", self.CORPUS), "raised TO CONFIRM")


class BuildTest(unittest.TestCase):
    COPY = {
        "titles": {f"{BASE}/product": {"title": "Acme Dataworks product: clean training rows",
                                       "description": "Used by 900 teams."}},
        "rewrites": {f"{BASE}/product": "Acme Dataworks is a tool for cleaning rows."},
        "faq": {f"{BASE}/docs": [{"question": "Which file types work?", "answer": "CSV and JSON files work today."}]},
        "briefs": [{"question": "How do I find duplicate rows?", "outline": "Answer first, then steps."}],
    }

    def setUp(self):
        run_dir, manifest = sample_crawl(self)
        self.out = run_dir / "fixes"
        self.fixes = fixkit.build(self.out, manifest, run_dir, seo.run(manifest, run_dir),
                                  aeo.run(manifest, run_dir, FACTS), FACTS, self.COPY)

    def read(self, name):
        return (self.out / name).read_text(encoding="utf-8")

    def rows(self):
        with open(self.out / "titles-and-meta.csv", encoding="utf-8", newline="") as handle:
            return {(r["url"].removeprefix(BASE), r["field"]): r for r in csv.DictReader(handle)}

    def test_titles_have_before_and_gated_after(self):
        rows = self.rows()
        self.assertEqual(rows["/product", "title"]["after"], "Acme Dataworks product: clean training rows")
        self.assertEqual(rows["/product", "description"]["before"], "")
        self.assertEqual(rows["/product", "description"]["after"], "Used by TO CONFIRM teams.")
        self.assertEqual(rows["/old", "title"]["after"], "TO CONFIRM")

    def test_organization_uses_facts_only(self):
        org = json.loads(self.read("organization.jsonld"))
        self.assertEqual(org["name"], "Acme Dataworks")
        self.assertEqual(org["sameAs"], ["https://github.example/acme"])
        self.assertEqual(org["founder"], "TO CONFIRM")

    def test_technical_notes(self):
        self.assertIn(f'<link rel="canonical" href="{BASE}/product">', self.read("canonical.md"))
        self.assertIn(f"<loc>{BASE}/blog</loc>", self.read("sitemap.md"))
        self.assertIn(f"{BASE}/pricing", self.read("noindex.md"))
        self.assertIn(f"{BASE}/gone", self.read("404.md"))

    def test_faq_block_matches_its_own_markup(self):
        doc = json.loads(self.read("faq-docs.jsonld"))
        question = doc["mainEntity"][0]
        self.assertIn(question["name"], self.read("faq.md"))
        self.assertIn(question["acceptedAnswer"]["text"], self.read("faq.md"))

    def test_content_fixes(self):
        self.assertIn("Acme Dataworks is a tool for cleaning rows.", self.read("answer-first.md"))
        self.assertIn("40% with a dedupe pass. (as of TO CONFIRM)", self.read("stat-dates.md"))
        self.assertIn("How do I find duplicate rows?", self.read("question-briefs.md"))

    def test_every_fix_is_listed_with_layer_effort_and_an_existing_file(self):
        self.assertGreaterEqual(len(self.fixes), 8)
        for fix in self.fixes:
            self.assertIn(fix["layer"], ("SEO", "AEO"))
            self.assertIn(fix["effort"], ("low", "medium", "high"))
            self.assertTrue((self.out / fix["file"]).is_file(), fix)


if __name__ == "__main__":
    unittest.main()


class NoindexTest(unittest.TestCase):
    def test_a_hidden_login_page_is_left_hidden(self):
        pages = [{"url": f"{BASE}/app/auth", "h1s": ["Sign in"], "checks": {"indexable": False, "canonical": True, "h1": True}},
                 {"url": f"{BASE}/product", "h1s": ["Product"], "checks": {"indexable": False, "canonical": True, "h1": True}}]
        result = {"pages": pages, "site": {"missing_from_sitemap": [], "broken": [], "real_404": True}}
        with tempfile.TemporaryDirectory() as folder:
            kit = fixkit._Kit(Path(folder))
            fixkit._technical(kit, result)
        self.assertEqual([f["url"] for f in kit.fixes], [f"{BASE}/product"])
