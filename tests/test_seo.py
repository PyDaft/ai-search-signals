import unittest

from engine import score, seo
from tests.support import BASE, sample_crawl


class SeoTest(unittest.TestCase):
    def setUp(self):
        run_dir, manifest = sample_crawl(self)
        self.result = seo.run(manifest, run_dir)
        self.pages = {p["url"].removeprefix(BASE): p["checks"] for p in self.result["pages"]}

    def failing(self, check):
        return sorted(path for path, checks in self.pages.items() if not checks[check])

    def test_noindex_in_meta_or_header(self):
        self.assertEqual(self.failing("indexable"), ["/old", "/pricing"])

    def test_title_and_description_length(self):
        self.assertEqual(self.failing("title"), ["/old", "/product"])
        self.assertEqual(self.failing("description"), ["/old", "/product"])

    def test_single_h1_and_canonical(self):
        self.assertEqual(self.failing("h1"), ["/product"])
        self.assertEqual(self.failing("canonical"), ["/old", "/product"])

    def test_json_ld_must_be_present_and_parse(self):
        self.assertEqual(self.failing("json_ld"), ["/blog", "/old", "/pricing", "/product"])

    def test_error_pages_are_listed_not_checked(self):
        self.assertEqual(self.result["site"]["broken"], [f"{BASE}/gone"])
        self.assertNotIn("/gone", self.pages)

    def test_sitemap_coverage_counts_indexable_pages(self):
        # indexable: /, /blog, /docs, /product. /blog is not listed.
        self.assertEqual(self.result["site"]["sitemap_coverage"], 0.75)
        self.assertEqual(self.result["site"]["missing_from_sitemap"], [f"{BASE}/blog"])

    def test_real_404(self):
        self.assertTrue(self.result["site"]["real_404"])

    def test_score(self):
        # 6 pages: indexable 4/6, title 4/6, description 4/6, h1 5/6, canonical 4/6, json_ld 2/6
        expected = 20 * 4 / 6 + 15 * 4 / 6 + 10 * 4 / 6 + 10 * 5 / 6 + 15 * 4 / 6 + 10 * 2 / 6 + 15 * .75 + 5
        self.assertEqual(self.result["score"], round(expected))

    def test_weights_add_to_100(self):
        self.assertEqual(sum(score.SEO_WEIGHTS.values()), 100)


if __name__ == "__main__":
    unittest.main()
