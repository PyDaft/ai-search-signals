import tempfile
import unittest
from pathlib import Path

from engine import geo

PROMPTS = [{"id": "p01", "prompt": "best tools", "tier": "buy", "query_type": "category"},
           {"id": "p02", "prompt": "what is Acme", "tier": "learn", "query_type": "branded"}]
BRANDS = {"sample.test": ["Acme Dataworks", "Acme"], "rival.test": ["Rival"]}


def record(pid, run, domains, text="", grounded=True):
    return {"id": f"{pid}-r{run}", "prompt_id": pid, "run": run, "text": text, "grounded": grounded,
            "sources": [{"domain": d, "uri": f"https://redirect/{d}"} for d in domains], "queries": []}


RECORDS = [
    record("p01", 1, ["rival.test", "docs.sample.test", "x.test"], "Rival and Acme lead."),
    record("p01", 2, ["rival.test", "rival.test"], "Rival leads."),
    record("p01", 3, [], "From memory: Acme.", grounded=False),
    record("p02", 1, ["sample.test"], "Acme Dataworks cleans data."),
]


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.result = geo.score(RECORDS, PROMPTS, BRANDS)
        self.site = self.result["sites"]["sample.test"]

    def test_ungrounded_answers_are_counted_apart(self):
        self.assertEqual((self.result["answers"], self.result["grounded"], self.result["ungrounded"]), (3, 2, 1))

    def test_citation_rate_with_spread_over_unbranded_prompts(self):
        self.assertEqual(self.site["citation_rate"], 0.5)
        self.assertEqual(self.site["spread"], [0.0, 1.0])
        self.assertEqual(self.result["sites"]["rival.test"]["citation_rate"], 1.0)

    def test_share_of_citations_counts_a_domain_once_per_answer(self):
        self.assertEqual(self.site["share_of_citations"], 0.25)
        self.assertEqual(self.result["sites"]["rival.test"]["share_of_citations"], 0.5)

    def test_mention_rate_matches_whole_words(self):
        self.assertAlmostEqual(self.site["mention_rate"], 2 / 3)
        self.assertFalse(geo.names_brand("Acmetric is new", ["Acme"]))

    def test_branded_prompts_are_reported_apart(self):
        self.assertEqual(self.result["branded"]["sites"]["sample.test"]["citation_rate"], 1.0)

    def test_no_grounded_answers_means_no_rate(self):
        empty = geo.score([record("p01", 1, [], grounded=False)], PROMPTS, BRANDS)
        self.assertIsNone(empty["sites"]["sample.test"]["citation_rate"])

    def test_judge_queue_and_verdicts(self):
        queue = geo.judge_queue(RECORDS, BRANDS["sample.test"])
        self.assertEqual([q["id"] for q in queue], ["p01-r1", "p01-r3", "p02-r1"])
        verdicts = {"p01-r1": "correct", "p01-r3": "wrong_entity", "p02-r1": "correct"}
        self.assertAlmostEqual(geo.correct_rate(queue, verdicts), 2 / 3)
        self.assertIsNone(geo.correct_rate(queue, {}))
        with self.assertRaises(ValueError):
            geo.correct_rate(queue, {"p01-r1": "yes"})


class PanelTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_each_prompt_runs_k_times_and_is_cached(self):
        calls = []

        def ask(prompt, grounded):
            calls.append((prompt, grounded))
            return {"candidates": [{"content": {"parts": [{"text": prompt}]}}]}

        first = geo.run_panel(PROMPTS, 3, ask, self.dir)
        self.assertEqual(len(first), 6)
        self.assertEqual(set(g for _, g in calls), {True})
        self.assertEqual(geo.run_panel(PROMPTS, 3, ask, self.dir), first)
        self.assertEqual(len(calls), 6)

    def test_manual_csv_round_trip(self):
        file = self.dir / "panel-manual.csv"
        geo.write_manual(file, PROMPTS, 2)
        self.assertEqual(geo.read_manual(file), [])
        lines = file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 5)
        lines[1] = "p01,1,best tools,chatgpt,Acme is one,https://sample.test/a; rival.test"
        lines[2] = "p01,2,best tools,chatgpt,From memory,"
        file.write_text("\n".join(lines), encoding="utf-8")
        records = geo.read_manual(file)
        self.assertEqual([s["domain"] for s in records[0]["sources"]], ["sample.test", "rival.test"])
        self.assertEqual([r["grounded"] for r in records], [True, False])
        geo.write_manual(file, PROMPTS, 2)
        self.assertEqual(len(geo.read_manual(file)), 2, "a filled sheet is never overwritten")


if __name__ == "__main__":
    unittest.main()


class UnbrandedTest(unittest.TestCase):
    def test_answers_to_branded_prompts_are_set_aside(self):
        self.assertEqual([r["id"] for r in geo.unbranded(RECORDS, PROMPTS)], ["p01-r1", "p01-r2", "p01-r3"])
