import unittest

from engine import benchmark


class PageTypeTest(unittest.TestCase):
    def test_types(self):
        cases = {"/": "home", "/pricing": "pricing", "/docs/start": "docs", "/blog/x": "blog",
                 "/adaptive-data": "product",
                 "/solutions/use-case/model-training": "product", "/product/inference": "product", "/careers": "other", "/info/what-is-x": "other"}
        for path, kind in cases.items():
            self.assertEqual(benchmark.page_type(f"https://x.test{path}"), kind, path)


class GapTest(unittest.TestCase):
    SCORES = {"SEO": {"a": 60, "b": 80, "c": 70}, "AEO": {"a": 90, "b": 40, "c": 90},
              "GEO": {"a": None, "b": 50, "c": 10}}

    def setUp(self):
        self.table = {r["layer"]: r for r in benchmark.compare(self.SCORES, "a")}

    def test_leader_and_gap(self):
        self.assertEqual((self.table["SEO"]["leader"], self.table["SEO"]["gap"]), ("b", 20))
        self.assertEqual(self.table["SEO"]["rivals"], {"b": 80, "c": 70})

    def test_a_tie_goes_to_the_site(self):
        self.assertEqual((self.table["AEO"]["leader"], self.table["AEO"]["gap"]), ("a", 0))

    def test_an_unmeasured_layer_has_no_gap_and_stays_out_of_overall(self):
        self.assertIsNone(self.table["GEO"]["gap"])
        self.assertEqual(self.table["Overall"]["site"], 75)
        self.assertEqual(self.table["Overall"]["rivals"], {"b": 60, "c": 80})
        self.assertEqual((self.table["Overall"]["leader"], self.table["Overall"]["gap"]), ("c", 5))

    def test_fixes_rank_by_gap_then_effort(self):
        fixes = [{"layer": "AEO", "effort": "low", "title": "1"}, {"layer": "SEO", "effort": "high", "title": "2"},
                 {"layer": "SEO", "effort": "low", "title": "3"}, {"layer": "GEO", "effort": "low", "title": "4"}]
        ranked = benchmark.rank_fixes(fixes, list(self.table.values()))
        self.assertEqual([f["title"] for f in ranked], ["3", "2", "1", "4"])


class DifferenceTest(unittest.TestCase):
    def test_only_what_a_leader_has_and_the_site_lacks(self):
        signals = {"a": {"llms.txt": False, "FAQ markup": True, "pricing page": False},
                   "b": {"llms.txt": True, "FAQ markup": True, "pricing page": False},
                   "c": {"llms.txt": False, "FAQ markup": False, "pricing page": True}}
        table = [{"layer": "SEO", "leader": "b", "gap": 20}, {"layer": "AEO", "leader": "a", "gap": 0}]
        self.assertEqual(benchmark.differences(signals, "a", table), [{"signal": "llms.txt", "leader": "b"}])


class SuggestTest(unittest.TestCase):
    def test_cited_domains_and_peers_with_confidence(self):
        record = lambda domains: {"grounded": True, "sources": [{"domain": d} for d in domains]}
        records = [record(["rival.test", "reddit.com", "a.test"]), record(["rival.test"]),
                   record(["en.wikipedia.org", "docs.a.test"]), {"grounded": False, "sources": []}]
        rows = benchmark.suggest(records, "a.test", ["peer.test", "rival.test"])
        self.assertEqual(rows, [
            {"domain": "rival.test", "why": "cited in 2 of 3 answers; category peer", "confidence": 0.67},
            {"domain": "peer.test", "why": "category peer", "confidence": 0.3}])


if __name__ == "__main__":
    unittest.main()
