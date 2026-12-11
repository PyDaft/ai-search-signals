import json
import tempfile
import unittest
from pathlib import Path

from engine import checklist, fetch, logo, page
from tests.support import ROOT, sample_crawl

HTML = """<html lang="en"><head><meta name="viewport" content="width=device-width">
<meta property="og:title" content="T"><meta property="og:image" content="/a.png">
<link rel="apple-touch-icon" href="/icon.png"></head><body><h1>Rows</h1><h2>Why clean them?</h2>
<img src="a.png" alt="a chart"><img src="b.png" alt=""><img src="c.png"></body></html>"""


class VitalsParseTest(unittest.TestCase):
    def test_fields_for_the_checklist(self):
        doc = page.parse(HTML)
        self.assertEqual((doc.lang, doc.viewport, doc.images, doc.images_with_alt), ("en", True, 3, 2))
        self.assertEqual((doc.og, doc.headings, doc.icons), ({"og:title", "og:image"}, ["Why clean them?"], ["/icon.png"]))


class ChecklistTest(unittest.TestCase):
    def test_status_words(self):
        self.assertEqual([checklist.status(v) for v in (1.0, 0.9, 0.4, 0.0, None)], ["yes", "yes", "part", "no", "na"])

    def test_every_layer_has_items_and_verdicts_say_where_the_chance_is(self):
        run_dir, manifest = sample_crawl(self)
        values = {"a": checklist.site_values(manifest, run_dir)}
        self.assertEqual(values["a"]["llms_txt"], 0.0)
        self.assertIsNone(values["a"]["cited"])
        values["b"] = dict(values["a"], llms_txt=1.0)
        rows = {r["key"]: r for r in checklist.compare(values, "a")}
        self.assertEqual({r["layer"] for r in rows.values()}, {"SEO", "AEO", "GEO", "LLMO"})
        self.assertEqual(rows["llms_txt"]["verdict"], "Catch up")
        self.assertEqual(rows["comparison"]["verdict"], "Open to all")
        self.assertEqual(rows["sitemap"]["verdict"], "")


class LogoTest(unittest.TestCase):
    def run_logo(self, content_type):
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder) / "raw"
            raw.mkdir()
            (raw / "001.html").write_text(HTML, encoding="utf-8")
            manifest = {"base": "https://x.test/", "pages": [{"url": "https://x.test/", "status": 200, "file": "001.html"}]}
            get = lambda url: fetch.Response(200, url, {"content-type": content_type}, b"PNGDATA")
            return logo.data_uri(manifest, folder, get)

    def test_the_site_icon_is_embedded(self):
        self.assertEqual(self.run_logo("image/png"), "data:image/png;base64,UE5HREFUQQ==")

    def test_something_that_is_not_an_image_is_ignored(self):
        self.assertEqual(self.run_logo("text/html"), "")
