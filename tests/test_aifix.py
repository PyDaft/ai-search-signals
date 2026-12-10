import json
import unittest

from engine import fixkit
from tests.support import BASE, FACTS, sample_crawl


class AiFixTest(unittest.TestCase):
    def setUp(self):
        run_dir, manifest = sample_crawl(self)
        manifest["robots"]["text"] += "Content-Signal: ai-train=no\n"
        self.out = run_dir / "fixes"
        geo = {"uncited_prompts": [{"prompt": "best tools", "cited_instead": ["rival.test"]}]}
        profiles = [{"url": "https://hub.test/acme", "readable": True, "names_brand": False, "status": 200}]
        self.fixes = fixkit.build_ai(self.out, manifest, run_dir, FACTS, geo, profiles)

    def read(self, name):
        return (self.out / name).read_text(encoding="utf-8")

    def test_llms_txt_is_built_from_facts_and_fetched_pages(self):
        text = self.read("llms.txt")
        self.assertIn("# Acme Dataworks", text)
        self.assertIn(f"{BASE}/docs", text)
        self.assertNotIn("/pricing", text, "noindex pages are left out")

    def test_robots_policy_sorts_bots_by_purpose(self):
        text = self.read("robots-policy.md")
        for bot in ("OAI-SearchBot", "PerplexityBot", "ChatGPT-User", "GPTBot"):
            self.assertIn(bot, text)
        self.assertIn("TO CONFIRM", text, "allowing training is the owner's choice")

    def test_other_files(self):
        self.assertIn("best tools", self.read("source-pages.md"))
        self.assertIn("https://hub.test/acme", self.read("profiles.md"))
        self.assertIn("ai-train=no", self.read("content-signal.md"))
        self.assertEqual(json.loads(self.read("sameas.jsonld"))["sameAs"], ["https://github.example/acme"])
        self.assertEqual({f["layer"] for f in self.fixes}, {"GEO", "LLMO"})
        for fix in self.fixes:
            self.assertTrue((self.out / fix["file"]).is_file(), fix)


if __name__ == "__main__":
    unittest.main()
