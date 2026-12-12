import json
import subprocess
import sys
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
                       "facts": str(ROOT / "samples" / "facts.json"), "runs_dir": str(self.tmp / "runs"), "pdf": False}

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


class PanelRunTest(RunTest):
    def setUp(self):
        super().setUp()
        self.config.update({"prompts": str(ROOT / "samples" / "prompts.csv"), "k": 2,
                            "replies_fixture": str(ROOT / "samples" / "replies.json")})

    def with_rival(self):
        self.config["competitors"] = [{"domain": "rival.test", "name": "Rival Rows",
                                       "fixture_dir": str(ROOT / "samples" / "rival")}]

    def test_without_confirmed_rivals_it_suggests_and_stops_there(self):
        run_dir = self.run_once()
        self.assertIn("rival.test", (run_dir / "competitors-suggested.csv").read_text(encoding="utf-8"))
        self.assertFalse((run_dir / "benchmark.json").exists())
        self.assertFalse((run_dir / "competitors").exists())

    def test_with_rivals_it_writes_the_benchmark(self):
        self.with_rival()
        run_dir = self.run_once()
        bench = json.loads((run_dir / "benchmark.json").read_text(encoding="utf-8"))
        rows = {r["layer"]: r for r in bench["table"]}
        self.assertEqual((rows["GEO"]["leader"], rows["GEO"]["gap"]), ("rival.test", 100))
        self.assertEqual(bench["page_types"], ["home", "pricing"])
        self.assertIn({"signal": "llms.txt", "leader": "rival.test"}, bench["differences"])
        self.assertTrue((run_dir / "report.md").is_file())
        self.assertTrue((run_dir / "dashboard.html").is_file())
        data = self.aggregates(run_dir)
        self.assertEqual(data["fixes"][0]["layer"], "GEO")
        self.assertEqual(data["geo"]["status"], "complete")

    def test_without_a_key_the_panel_is_a_manual_sheet(self):
        del self.config["replies_fixture"]
        self.config["engines"] = []
        run_dir = self.run_once()
        self.assertTrue((run_dir / "panel-manual.csv").is_file())
        data = self.aggregates(run_dir)
        self.assertEqual(data["geo"]["status"], "manual_pending")
        self.assertEqual(data["llmo"]["status"], "skipped")


class UnreadableRivalTest(RunTest):
    def test_a_rival_with_no_readable_text_is_left_out_not_scored_zero(self):
        shell = self.tmp / "shell"
        shell.mkdir()
        (shell / "index.html").write_text("<html><head></head><body><script>go()</script></body></html>",
                                          encoding="utf-8")
        self.config["competitors"] = [{"domain": "shell.test", "fixture_dir": str(shell)},
                                      {"domain": "rival.test", "fixture_dir": str(ROOT / "samples" / "rival")}]
        bench = json.loads((self.run_once() / "benchmark.json").read_text(encoding="utf-8"))
        self.assertIn("shell.test", bench["failed"])
        self.assertEqual(list(bench["table"][0]["rivals"]), ["rival.test"])

    def test_the_site_can_be_given_a_name_without_a_fact_sheet(self):
        del self.config["facts"]
        self.config["name"] = "Acme"
        self.assertEqual(self.aggregates(self.run_once())["names"]["sample.test"], "Acme")


class InstalledSkillTest(unittest.TestCase):
    def test_the_sample_runs_from_any_folder(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as elsewhere:
            config = json.loads((ROOT / "samples" / "config.json").read_text(encoding="utf-8"))
            config["pdf"] = False
            Path(elsewhere, "config.json").write_text(json.dumps(config), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "run.py"), "run", "--config", "config.json"],
                                  cwd=elsewhere, capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(list(Path(elsewhere, "runs", "sample.test").glob("*/report.md")))
