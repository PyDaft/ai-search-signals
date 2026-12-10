import tempfile
import unittest
from pathlib import Path

from engine import fetch, llmo

BRANDS = {"sample.test": "Acme Dataworks", "rival.test": "Rival"}


def judged(known, *verdicts):
    return {"known": known, "claims": [{"claim": "c", "verdict": v} for v in verdicts]}


class BucketTest(unittest.TestCase):
    def test_buckets_come_from_the_claim_verdicts(self):
        self.assertEqual(llmo.bucket(judged(False)), "unknown")
        self.assertEqual(llmo.bucket(judged(True, "supported", "contradicted")), "wrong")
        self.assertEqual(llmo.bucket(judged(True, "supported", "not_in_facts")), "right")
        self.assertEqual(llmo.bucket(judged(True, "not_in_facts")), "unverifiable")
        with self.assertRaises(ValueError):
            llmo.bucket(judged(True, "maybe"))

    def test_score_per_brand(self):
        records = [{"id": f"{d}-q{n}", "domain": d} for d in BRANDS for n in (1, 2)]
        verdicts = {"sample.test-q1": judged(True, "contradicted"), "sample.test-q2": judged(False),
                    "rival.test-q1": judged(True), "rival.test-q2": judged(True)}
        result = llmo.score(records, verdicts)
        self.assertEqual(result["sample.test"], {"answers": 2, "judged": 2, "known_rate": 0.5,
                                                 "right": 0, "wrong": 1, "unknown": 1, "unverifiable": 0})
        self.assertEqual(result["rival.test"]["known_rate"], 1.0)
        self.assertIsNone(llmo.score(records, {})["sample.test"]["known_rate"])


class AskTest(unittest.TestCase):
    def test_browsing_is_off_and_answers_are_cached(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        calls = []

        def ask(prompt, grounded):
            calls.append(grounded)
            return {"candidates": [{"content": {"parts": [{"text": "I don't know."}]}}]}

        records = llmo.ask_all(BRANDS, 1, ask, Path(tmp.name))
        self.assertEqual(len(records), 2 * len(llmo.QUESTIONS))
        self.assertEqual(set(calls), {False})
        llmo.ask_all(BRANDS, 1, ask, Path(tmp.name))
        self.assertEqual(len(calls), len(records))

    def test_profiles_are_checked_for_the_brand_name(self):
        def get(url):
            if "blocked" in url:
                return fetch.Response(999, url, {}, b"")
            return fetch.Response(200, url, {}, b"<title>Acme Dataworks on Hub</title>")

        found, blocked = llmo.check_profiles(["https://a.test", "https://blocked.test"], ["Acme Dataworks"], get)
        self.assertEqual((found["readable"], found["names_brand"]), (True, True))
        self.assertEqual((blocked["readable"], blocked["names_brand"]), (False, None))


if __name__ == "__main__":
    unittest.main()
