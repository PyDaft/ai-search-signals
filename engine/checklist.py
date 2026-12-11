"""The vitals checklist: what each site has done, so a gap every rival shares still shows up."""
import re
import urllib.robotparser
from urllib.parse import urljoin, urlsplit

from engine import aeo, seo

AI_SEARCH_BOTS = ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot")
AI_MODEL_BOTS = ("GPTBot", "ChatGPT-User", "ClaudeBot", "Google-Extended")
# site-wide pages a buyer or an assistant looks for: key -> pattern over the site's own links
PAGES = {
    "docs": r"//docs\.|/(docs|documentation)(/|$)",
    "pricing": r"/(pricing|plans)(/|$)",
    "comparison": r"(compare|comparison|alternative|-vs-|/vs/)",
    "use_cases": r"/(use-cases?|solutions|industries|teams)(/|$)",
    "integrations": r"/integrations?(/|$)",
    "stories": r"/(customers|customer-stories|case-stud(y|ies))(/|$)",
    "blog": r"//blog\.|/(blog|news|articles)(/|$)",
    "glossary": r"/glossary(/|$)",
}
AGENT_PAGE = r"/(ai-agent-instructions|agent-instructions|ai-instructions|for-ai-agents|for-ai|llm-info)(\.html|\.md)?/?([?#]|$)"
CONTENT_SCHEMA = {"Article", "BlogPosting", "NewsArticle", "Product", "SoftwareApplication", "FAQPage", "HowTo"}

# (layer, key, label)
ITEMS = (
    ("SEO", "indexable", "Pages open to search engines"),
    ("SEO", "title", "Title of 30 to 60 characters"),
    ("SEO", "description", "Meta description of 70 to 160 characters"),
    ("SEO", "h1", "Exactly one H1 heading"),
    ("SEO", "canonical", "Canonical link"),
    ("SEO", "sitemap", "XML sitemap"),
    ("SEO", "robots_txt", "robots.txt page"),
    ("SEO", "sitemap_in_robots", "robots.txt names the sitemap"),
    ("SEO", "real_404", "Missing pages return a 404"),
    ("SEO", "open_graph", "Social preview tags (title and image)"),
    ("SEO", "viewport", "Mobile viewport tag"),
    ("SEO", "language", "Page language declared"),
    ("SEO", "alt_text", "Images with alt text"),
    ("SEO", "breadcrumbs", "Breadcrumb markup"),
    ("AEO", "answer_first", "Answer in the first 60 words"),
    ("AEO", "questions", "Headings written as questions"),
    ("AEO", "faq", "FAQ markup"),
    ("AEO", "content_schema", "Content schema (article, product, FAQ)"),
    ("AEO", "dated_figures", "Figures carry a date"),
    ("AEO", "subheadings", "Content split by subheadings"),
    ("AEO", "lists", "Lists or tables in the content"),
    ("AEO", "updated", "Pages show when they were updated"),
    ("GEO", "llms_txt", "llms.txt file"),
    ("GEO", "ai_bots", "AI search bots allowed in robots.txt"),
    ("GEO", "training_bots", "AI model crawlers allowed in robots.txt"),
    ("GEO", "agent_page", "Agent instructions page linked from home"),
    ("GEO", "docs", "Documentation pages"),
    ("GEO", "pricing", "Pricing page"),
    ("GEO", "comparison", "Comparison or alternatives page"),
    ("GEO", "use_cases", "Use case or industry pages"),
    ("GEO", "integrations", "Integrations page"),
    ("GEO", "stories", "Customer stories"),
    ("GEO", "blog", "Blog or news"),
    ("GEO", "glossary", "Glossary"),
    ("GEO", "cited", "Cited by AI search in this run"),
    ("LLMO", "organization", "Organization markup"),
    ("LLMO", "same_as", "Official profiles linked (sameAs)"),
    ("LLMO", "known", "Model knows the brand without browsing"),
)


def status(value):
    if value is None:
        return "na"
    return "yes" if value >= 0.9 else "part" if value > 0 else "no"


def _share(flags):
    flags = list(flags)
    return sum(flags) / len(flags) if flags else None


def _types(doc):
    found = []
    for node in doc.json_ld:
        kind = node.get("@type")
        found += kind if isinstance(kind, list) else [kind]
    return {kind for kind in found if isinstance(kind, str)}


def _own_links(base, pages):
    """Absolute URLs of the pages we read and every link to the same site or one of its subdomains."""
    host = urlsplit(base).netloc.lower().removeprefix("www.")
    found = []
    for entry, doc in pages:
        for link in [entry["url"], *doc.links]:
            url = urljoin(entry["url"], link).lower()
            there = urlsplit(url).netloc.removeprefix("www.")
            if there == host or there.endswith("." + host):
                found.append(url)
    return found


def site_values(manifest, run_dir, cited_pages=None, known_rate=None):
    """{item key: share of pages (or 1/0 for a site-wide item)}, None when it was not measured."""
    pages = list(seo.pages_of(manifest, run_dir))
    docs = [doc for _, doc in pages]
    content = [doc for entry, doc in pages
               if not aeo.is_utility(entry["url"]) and seo.is_indexable(doc, entry["headers"])]
    found = seo.run(manifest, run_dir)
    answers = aeo.run(manifest, run_dir, {})

    robots = urllib.robotparser.RobotFileParser()
    robots.parse(manifest["robots"]["text"].splitlines())
    linked = _own_links(manifest["base"], pages)
    home = _own_links(manifest["base"], pages[:1])  # the home page is first
    organizations = [n for doc in docs for n in doc.json_ld if n.get("@type") == "Organization"]
    images = sum(doc.images for doc in docs)

    values = {key: found["components"].get(key)
              for key in ("indexable", "title", "description", "h1", "canonical", "real_404")}
    values.update({
        "sitemap": float(bool(manifest["sitemap"]["urls"])),
        "robots_txt": float(manifest["robots"]["status"] == 200),
        "open_graph": _share({"og:title", "og:image"} <= doc.og for doc in docs),
        "viewport": _share(doc.viewport for doc in docs),
        "language": _share(bool(doc.lang) for doc in docs),
        "alt_text": sum(doc.images_with_alt for doc in docs) / images if images else None,
        "answer_first": answers["components"]["answer_first"],
        "questions": _share(any(h.endswith("?") for h in [*doc.h1s, *doc.headings]) for doc in content),
        "faq": float(any("FAQPage" in _types(doc) for doc in docs)),
        "content_schema": _share(bool(_types(doc) & CONTENT_SCHEMA) for doc in content),
        "dated_figures": answers["components"]["dated_stats"],
        "llms_txt": float(manifest.get("llms_txt", {}).get("status") == 200),
        "ai_bots": float(all(robots.can_fetch(bot, manifest["base"]) for bot in AI_SEARCH_BOTS)),
        **{key: float(any(re.search(pattern, url) for url in linked)) for key, pattern in PAGES.items()},
        "agent_page": float(any(re.search(AGENT_PAGE, url) for url in home)),
        "training_bots": float(all(robots.can_fetch(bot, manifest["base"]) for bot in AI_MODEL_BOTS)),
        "sitemap_in_robots": float(bool(re.search(r"(?im)^\s*sitemap\s*:", manifest["robots"]["text"]))),
        "breadcrumbs": float(any("BreadcrumbList" in _types(doc) for doc in docs)),
        "subheadings": _share(len(doc.headings) >= 2 for doc in content),
        "lists": _share(doc.lists > 0 for doc in content),
        "updated": _share(doc.dated for doc in content),
        "cited": None if cited_pages is None else float(bool(cited_pages)),
        "organization": float(bool(organizations)),
        "same_as": float(any(n.get("sameAs") for n in organizations)),
        "known": known_rate,
    })
    return values


def compare(values, site):
    """values: {domain: site_values}. 'Catch up' where a rival has it, 'Open to all' where nobody does."""
    rows = []
    for layer, key, label in ITEMS:
        own = status(values[site][key])
        rivals = {d: v[key] for d, v in values.items() if d != site}
        verdict = ""
        if own in ("no", "part"):
            verdict = "Catch up" if any(status(v) == "yes" for v in rivals.values()) else "Open to all"
        rows.append({"layer": layer, "key": key, "label": label, "site": values[site][key],
                     "rivals": rivals, "verdict": verdict})
    return rows
