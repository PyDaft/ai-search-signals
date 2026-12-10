import unittest

from engine import page

HTML = """<html><head><title> My  Title </title>
<meta name="Description" content="About it."><meta name="robots" content="NOINDEX">
<link rel="canonical" href="/x">
<script type="application/ld+json">{"@graph":[{"@type":"Organization"}]}</script>
<script type="application/ld+json">{bad</script>
<style>.a{}</style></head><body>
<nav><p>Menu</p></nav><h1>Head <em>line</em></h1><p>First<br>second.</p>
<script>var x = "hidden";</script><ul><li>One</li><li>Two</li></ul><footer>Foot</footer></body></html>"""


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.doc = page.parse(HTML)

    def test_head_fields(self):
        self.assertEqual(self.doc.title, "My Title")
        self.assertEqual(self.doc.description, "About it.")
        self.assertEqual(self.doc.robots, "noindex")
        self.assertEqual(self.doc.canonical, "/x")
        self.assertEqual(self.doc.h1s, ["Head line"])

    def test_json_ld_is_flattened_and_bad_blocks_counted(self):
        self.assertEqual([n["@type"] for n in self.doc.json_ld], ["Organization"])
        self.assertEqual(self.doc.bad_json_ld, 1)

    def test_main_blocks_leave_out_nav_footer_and_scripts(self):
        self.assertEqual(self.doc.blocks, ["Head line", "First second.", "One", "Two"])

    def test_text_after_h1(self):
        self.assertEqual(self.doc.after_h1, ["First second.", "One", "Two"])


if __name__ == "__main__":
    unittest.main()
