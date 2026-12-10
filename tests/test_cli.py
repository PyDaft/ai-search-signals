import json
import tempfile
import unittest
from pathlib import Path

from engine import cli, score
from tests.support import BASE, ROOT


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.config = {"domain": "sample.test", "fixture_dir": str(ROOT / "samples" / "site"),
                       "facts": str(ROOT / "samples" / "facts.json"), "runs_dir": str(self.tmp / "runs")}

    def run_once(self):
        file = self.tmp / "config.json"
        file.write_text(json.dumps(self.config), encoding="utf-8")
        return cli.run(file, "2026-12-10")

    def aggregates(self, run_dir):
        return json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))

    def test_run_writes_raw_aggregates_and_fixes(self):
        run_dir = self.run_once()
        self.assertEqual(run_dir, self.tmp / "runs" / "sample.test" / "2026-12-10")
        self.assertTrue((run_dir / "raw" / "manifest.json").is_file())
        self.assertTrue((run_dir / "fixes" / "organization.jsonld").is_file())
        data = self.aggregates(run_dir)
        self.assertEqual(data["remeasure"], "2026-12-24")
        self.assertEqual(data["aeo"]["basis"], "checks")
        self.assertEqual(data["facts"]["name"], "Acme Dataworks")
        self.assertGreaterEqual(len(data["fixes"]), 8)

    def test_second_run_applies_judgements(self):
        run_dir = self.run_once()
        judgements = {"rubric": {f"{BASE}/": dict.fromkeys(score.RUBRIC_PARTS, 5)},
                      "copy": {"rewrites": {f"{BASE}/product": "Acme Dataworks is a tool for cleaning rows."}}}
        (run_dir / "judgements.json").write_text(json.dumps(judgements), encoding="utf-8")
        self.run_once()
        self.assertEqual(self.aggregates(run_dir)["aeo"]["basis"], "checks+rubric")
        self.assertIn("tool for cleaning rows", (run_dir / "fixes" / "answer-first.md").read_text(encoding="utf-8"))

    def test_without_a_fact_sheet_facts_are_to_confirm(self):
        del self.config["facts"]
        org = json.loads((self.run_once() / "fixes" / "organization.jsonld").read_text(encoding="utf-8"))
        self.assertEqual((org["name"], org["sameAs"]), ("TO CONFIRM", "TO CONFIRM"))


if __name__ == "__main__":
    unittest.main()
