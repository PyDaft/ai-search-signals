import tempfile
import unittest
from pathlib import Path

from engine import fetch

SITE = Path(__file__).resolve().parent.parent / "samples" / "site"


def crawl(run_dir, get=None, **config):
    cfg = {"domain": "sample.test", "max_pages": 25, **config}
    return fetch.crawl(cfg, Path(run_dir), get or fetch.fixture_get(SITE))


class CrawlTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)

    def paths(self, manifest):
        return sorted(p["url"].removeprefix("https://sample.test") for p in manifest["pages"])

    def test_crawls_linked_pages_and_skips_disallowed_assets_and_offsite(self):
        manifest = crawl(self.run_dir)
        self.assertEqual(self.paths(manifest), ["/", "/blog", "/docs", "/gone", "/old", "/pricing", "/product"])

    def test_records_robots_sitemap_and_404_probe(self):
        manifest = crawl(self.run_dir)
        self.assertIn("Disallow: /private", manifest["robots"]["text"])
        self.assertIn("https://sample.test/pricing", manifest["sitemap"]["urls"])
        self.assertEqual(manifest["probe_404"]["status"], 404)

    def test_stores_headers_and_body(self):
        manifest = crawl(self.run_dir)
        old = next(p for p in manifest["pages"] if p["url"].endswith("/old"))
        self.assertEqual(old["headers"]["x-robots-tag"], "noindex")
        self.assertIn("Old page", fetch.read_body(self.run_dir, old))

    def test_max_pages_is_respected(self):
        self.assertEqual(len(crawl(self.run_dir, max_pages=2)["pages"]), 2)

    def test_second_run_reads_raw_and_fetches_nothing(self):
        first = crawl(self.run_dir)

        def no_network(url):
            raise AssertionError(f"fetched again: {url}")

        self.assertEqual(crawl(self.run_dir, get=no_network), first)

    def test_each_url_is_fetched_once(self):
        seen, real = [], fetch.fixture_get(SITE)

        def counting(url):
            seen.append(url)
            return real(url)

        crawl(self.run_dir, get=counting)
        self.assertEqual(len(seen), len(set(seen)))

    def test_unreachable_home_page_is_an_error(self):
        def down(url):
            return fetch.Response(0, url, {}, b"")

        with self.assertRaises(fetch.FetchError):
            crawl(self.run_dir, get=down)


if __name__ == "__main__":
    unittest.main()
