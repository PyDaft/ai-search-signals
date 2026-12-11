"""The fix kit must not tell a site to add what it already has."""
import json
import tempfile
import unittest
from pathlib import Path

from engine import fixkit

FACTS = {"name": "Acme", "definition": {"value": "A tool."},
         "founders": [{"value": "A Person"}],
         "profiles": [{"value": "https://x.com/acme"}, {"value": "https://youtube.com/@acme"}]}


def site(folder, organization, llms=200):
    raw = Path(folder) / "raw"
    raw.mkdir()
    html = f'<script type="application/ld+json">{json.dumps(organization)}</script><h1>Acme</h1>'
    (raw / "001.html").write_text(html, encoding="utf-8")
    return {"base": "https://a.test/", "pages": [{"url": "https://a.test/", "status": 200, "headers": {},
                                                  "file": "001.html"}],
            "robots": {"status": 200, "text": ""}, "llms_txt": {"status": llms, "text": "# Acme"}}


def organization(*profiles):
    return {"@type": "Organization", "name": "Acme", "url": "https://a.test/", "description": "A tool.",
            "founder": [{"name": "A Person"}], "sameAs": list(profiles)}


class ExistingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.out = self.folder / "fixes"

    def titles(self, manifest):
        return [f["title"] for f in fixkit.build_ai(self.out, manifest, self.folder, FACTS)]

    def test_an_existing_llms_txt_is_left_alone(self):
        self.assertNotIn("Publish llms.txt", self.titles(site(self.folder, organization())))
        self.assertFalse((self.out / "llms.txt").exists())

    def test_only_missing_profiles_are_proposed_and_the_old_ones_are_kept(self):
        manifest = site(self.folder, organization("https://x.com/acme/"))
        self.assertIn("Add missing profiles to sameAs", self.titles(manifest))
        block = json.loads((self.out / "sameas.jsonld").read_text(encoding="utf-8"))
        self.assertEqual(block["sameAs"], ["https://x.com/acme/", "https://youtube.com/@acme"])

    def test_nothing_to_add_when_every_profile_is_linked(self):
        manifest = site(self.folder, organization("https://x.com/acme", "https://youtube.com/@acme"))
        self.assertFalse([t for t in self.titles(manifest) if "sameAs" in t])

    def test_complete_organization_markup_is_not_replaced(self):
        manifest = site(self.folder, organization("https://x.com/acme"))
        kit = fixkit._Kit(self.out)
        fixkit._organization(kit, manifest, self.folder, FACTS)
        self.assertEqual(kit.fixes, [])


if __name__ == "__main__":
    unittest.main()
