"""The config behind the GitHub "Run workflow" button."""
import unittest

from engine import actions

BASE = {"domain": "a.test", "prompts": "p.csv", "facts": "f.json", "competitors": [{"domain": "old.test"}]}


class ConfigTest(unittest.TestCase):
    def test_the_demo_site_keeps_its_rivals_when_the_box_is_empty(self):
        self.assertEqual(actions.config_for(" A.test ", "", BASE), BASE)

    def test_typed_rivals_replace_the_saved_ones(self):
        config = actions.config_for("a.test", "https://www.one.test/pricing, two.test", BASE)
        self.assertEqual(config["competitors"], ["one.test", "two.test"])
        self.assertEqual(config["prompts"], "p.csv")

    def test_another_site_gets_no_prompts_or_facts(self):
        self.assertEqual(actions.config_for("b.test", "one.test", BASE),
                         {"domain": "b.test", "max_pages": 25, "competitors": ["one.test"]})

    def test_bad_input_is_refused(self):
        for domain, rivals in (("not a domain", ""), ("b.test", "x; rm -rf /"), ("b.test", "b.test"),
                               ("b.test", "a.test,c.test,d.test,e.test")):
            with self.assertRaises(ValueError, msg=(domain, rivals)):
                actions.config_for(domain, rivals, BASE)


if __name__ == "__main__":
    unittest.main()
