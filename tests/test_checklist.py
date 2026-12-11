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


def one_site(folder, home, robots=""):
    raw = Path(folder) / "raw"
    raw.mkdir()
    (raw / "001.html").write_text(home, encoding="utf-8")
    return {"base": "https://x.test/", "pages": [{"url": "https://x.test/", "status": 200, "headers": {}, "file": "001.html"}],
            "robots": {"status": 200, "text": robots}, "llms_txt": {"status": 404, "text": ""},
            "sitemap": {"files": [], "urls": []}, "probe_404": {"status": 404}}


class SiteStructureTest(unittest.TestCase):
    def values(self, home, robots=""):
        with tempfile.TemporaryDirectory() as folder:
            return checklist.site_values(one_site(folder, home, robots), folder)

    def test_pages_a_buyer_looks_for_are_read_from_the_site_links(self):
        found = self.values('<a href="/ai-agent-instructions">AI</a><a href="/solutions/refunds">S</a>'
                            '<a href="/integrations/">I</a><a href="/customers/acme">C</a>'
                            '<a href="https://blog.x.test/">B</a><a href="/glossary/term">G</a>')
        for key in ("agent_page", "use_cases", "integrations", "stories", "blog", "glossary"):
            self.assertEqual(found[key], 1.0, key)

    def test_another_sites_pages_do_not_count(self):
        found = self.values('<a href="https://other.test/pricing">P</a><a href="https://other.test/integrations">I</a>')
        self.assertEqual((found["pricing"], found["integrations"]), (0.0, 0.0))

    def test_robots_txt_and_content_structure(self):
        found = self.values(
            '<script type="application/ld+json">{"@type":"BreadcrumbList","dateModified":"2026-01-01"}</script>'
            '<nav><ul><li>menu</li></ul></nav><h1>A</h1><h2>B</h2><h3>C</h3><table><tr><td>1</td></tr></table>',
            "User-agent: GPTBot\nDisallow: /\n\nSitemap: https://x.test/sitemap.xml\n")
        self.assertEqual((found["training_bots"], found["ai_bots"], found["sitemap_in_robots"]), (0.0, 1.0, 1.0))
        self.assertEqual((found["breadcrumbs"], found["subheadings"], found["lists"], found["updated"]),
                         (1.0, 1.0, 1.0, 1.0))

    def test_a_menu_is_not_a_list_in_the_content(self):
        self.assertEqual(self.values("<nav><ul><li>menu</li></ul></nav><p>text</p>")["lists"], 0.0)


class GuideChecksTest(unittest.TestCase):
    """From the Lumar GEO guide: access, readable text, sourcing, authorship and listings."""

    def values(self, home, robots="", url="https://x.test/", extra_pages=()):
        with tempfile.TemporaryDirectory() as folder:
            manifest = one_site(folder, home, robots)
            manifest["pages"][0]["url"] = url
            manifest["pages"] += extra_pages
            return checklist.site_values(manifest, folder)

    def test_snippets_errors_and_text_without_javascript(self):
        broken = {"url": "https://x.test/gone", "status": 500, "headers": {}, "file": "001.html"}
        found = self.values('<meta name="robots" content="nosnippet"><p>short</p>', extra_pages=(broken,))
        self.assertEqual((found["snippets"], found["raw_text"], found["no_errors"]), (0.0, 0.0, 0.5))
        found = self.values("<p>" + "word " * 120 + "</p>")
        self.assertEqual((found["snippets"], found["raw_text"], found["no_errors"]), (1.0, 1.0, 1.0))

    def test_sources_authors_product_markup_and_listings(self):
        found = self.values(
            '<meta name="author" content="A. Writer"><p><a href="https://arxiv.org/abs/1">study</a></p>'
            '<script type="application/ld+json">[{"@type":"SoftwareApplication"},{"@type":"Organization",'
            '"sameAs":["https://www.crunchbase.com/organization/x"]}]</script>',
            url="https://x.test/blog/post")
        self.assertEqual((found["sources"], found["authors"], found["product_schema"], found["listing"]),
                         (1.0, 1.0, 1.0, 1.0))

    def test_menu_and_social_links_are_not_sources(self):
        found = self.values('<footer><a href="https://other.test/">f</a></footer><p><a href="https://x.com/a">x</a></p>')
        self.assertEqual(found["sources"], 0.0)
        self.assertIsNone(found["authors"])  # no articles, so nothing to judge

    def test_bing_and_common_crawl_count_as_ai_crawlers(self):
        found = self.values("<p>a</p>", "User-agent: CCBot\nDisallow: /\n\nUser-agent: Bingbot\nDisallow: /\n")
        self.assertEqual((found["training_bots"], found["ai_bots"]), (0.0, 0.0))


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
