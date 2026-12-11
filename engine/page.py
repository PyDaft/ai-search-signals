"""Parse one HTML page into the fields the checks need."""
import json
from dataclasses import dataclass, field
from html.parser import HTMLParser

BLOCK_TAGS = {
    "p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section", "article", "td", "th", "tr",
    "summary", "details", "dt", "dd", "ul", "ol", "table", "blockquote", "pre", "figure", "main",
    "body", "nav", "header", "footer", "aside", "form", "button",
}
SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}
CHROME_TAGS = {"nav", "footer", "aside", "header"}


def squash(text):
    return " ".join(text.split())


@dataclass
class Page:
    title: str = ""
    description: str = ""
    robots: str = ""
    canonical: str = ""
    h1s: list = field(default_factory=list)
    json_ld: list = field(default_factory=list)
    bad_json_ld: int = 0
    links: list = field(default_factory=list)
    blocks: list = field(default_factory=list)     # main content
    after_h1: list = field(default_factory=list)   # main content below the first H1
    text: str = ""                                 # all visible text
    lang: str = ""
    viewport: bool = False
    og: set = field(default_factory=set)           # og:* properties with content
    images: int = 0
    images_with_alt: int = 0                       # alt="" counts: the image is marked decorative
    headings: list = field(default_factory=list)   # h2 and h3
    icons: list = field(default_factory=list)      # site icons, best first
    lists: int = 0                                 # list items and tables outside menus and footers
    dated: bool = False                            # says when it was published or updated
    body_links: list = field(default_factory=list)  # links outside menus and footers
    author: bool = False                           # names who wrote it


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self.skip = 0
        self.open = {}          # tag -> depth, for main and chrome
        self.buffer = []
        self.records = []       # (text, in_main, in_chrome, after_h1)
        self.capture = None     # "title", "ld" or None
        self.captured = []
        self.h1 = None
        self.seen_h1 = False
        self.heading = None

    def _flush(self):
        text = squash("".join(self.buffer))
        self.buffer = []
        if not text:
            return
        in_main = self.open.get("main", 0) > 0
        in_article = in_main or self.open.get("article", 0) > 0
        # a <header> inside the article is part of the content
        chrome = any(self.open.get(t, 0) > 0 for t in CHROME_TAGS if not (t == "header" and in_article))
        self.records.append((text, in_main, chrome, self.seen_h1 and self.h1 is None))

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self.capture, self.captured = "ld", []
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "html":
            self.page.lang = a.get("lang", "").strip()
        elif tag == "img":
            self.page.images += 1
            self.page.images_with_alt += any(name == "alt" for name, _ in attrs)
        if tag == "meta" and a.get("property", "").lower().startswith("og:") and a.get("content"):
            self.page.og.add(a["property"].lower())
        if tag == "link" and a.get("href"):
            rel = a.get("rel", "").lower()
            if "apple-touch-icon" in rel:
                self.page.icons.insert(0, a["href"].strip())
            elif "icon" in rel.split():
                self.page.icons.append(a["href"].strip())
        if tag in ("li", "table") and not any(self.open.get(t, 0) for t in ("nav", "header", "footer", "aside")):
            self.page.lists += 1
        elif tag == "time" and a.get("datetime"):
            self.page.dated = True
        elif tag == "meta" and a.get("property", "").lower() in ("article:modified_time", "article:published_time"):
            self.page.dated = True
        if tag == "title" and not self.page.title:
            self.capture, self.captured = "title", []
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description":
                self.page.description = squash(a.get("content", ""))
            elif name == "author" and a.get("content"):
                self.page.author = True
            elif name == "viewport":
                self.page.viewport = True
            elif name in ("robots", "googlebot"):
                self.page.robots = squash(f"{self.page.robots} {a.get('content', '').lower()}")
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.page.canonical = a.get("href", "").strip()
        elif tag == "a" and a.get("href"):
            self.page.links.append(a["href"].strip())
            if not any(self.open.get(t, 0) for t in ("nav", "header", "footer", "aside")):
                self.page.body_links.append(a["href"].strip())
        elif tag == "br":
            self.buffer.append(" ")
        if tag in BLOCK_TAGS:
            self._flush()
            if tag == "main" or tag == "article" or tag in CHROME_TAGS:
                self.open[tag] = self.open.get(tag, 0) + 1
        if tag == "h1":
            self.h1 = []
        elif tag in ("h2", "h3"):
            self.heading = []

    def handle_endtag(self, tag):
        if tag == "script" and self.capture == "ld":
            self._add_json_ld("".join(self.captured))
            self.capture = None
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "title" and self.capture == "title":
            self.page.title = squash("".join(self.captured))
            self.capture = None
        if tag == "h1" and self.h1 is not None:
            self.page.h1s.append(squash("".join(self.h1)))
            self._flush()          # while self.h1 is set, so the heading is not "after" itself
            self.h1, self.seen_h1 = None, True
        if tag in ("h2", "h3") and self.heading is not None:
            self.page.headings.append(squash("".join(self.heading)))
            self.heading = None
        if tag in BLOCK_TAGS:
            self._flush()
            if self.open.get(tag):
                self.open[tag] -= 1

    def handle_data(self, data):
        if self.capture:
            self.captured.append(data)
            return
        if self.skip:
            return
        self.buffer.append(data)
        if self.h1 is not None:
            self.h1.append(data)
        if self.heading is not None:
            self.heading.append(data)

    def _add_json_ld(self, raw):
        try:
            data = json.loads(raw)
        except ValueError:
            self.page.bad_json_ld += 1
            return
        queue = [data]
        while queue:
            node = queue.pop(0)
            if isinstance(node, list):
                queue[:0] = node
            elif isinstance(node, dict):
                if "@graph" in node:
                    queue.append(node["@graph"])
                else:
                    self.page.json_ld.append(node)


def parse(html):
    parser = _Parser()
    parser.feed(html)
    parser.close()
    parser._flush()
    page, records = parser.page, parser.records
    if any(r[1] for r in records):
        content = [r for r in records if r[1]]
    else:
        content = [r for r in records if not r[2]]
    page.blocks = [r[0] for r in content]
    after = [r[0] for r in content if r[3]]
    page.after_h1 = after if parser.seen_h1 else page.blocks
    page.text = " ".join(r[0] for r in records)
    page.dated = page.dated or any(n.get("dateModified") or n.get("datePublished") for n in page.json_ld)
    page.dated = bool(page.dated)
    page.author = page.author or any(n.get("author") for n in page.json_ld)
    page.author = bool(page.author)
    return page
