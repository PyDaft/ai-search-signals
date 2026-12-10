"""SEO: can crawlers read and index the site?"""
import re
from urllib.parse import urlsplit

from engine import fetch, page, score

TITLE_LENGTH = (30, 60)
DESCRIPTION_LENGTH = (70, 160)


def is_indexable(doc, headers):
    directives = f"{doc.robots},{headers.get('x-robots-tag', '').lower()}"
    return not {"noindex", "none"} & set(re.split(r"[\s,:]+", directives))


def pages_of(manifest, run_dir):
    """The pages that loaded, parsed."""
    for entry in manifest["pages"]:
        if entry["status"] == 200:
            yield entry, page.parse(fetch.read_body(run_dir, entry))


def run(manifest, run_dir):
    pages = []
    for entry, doc in pages_of(manifest, run_dir):
        pages.append({
            "url": entry["url"],
            "title": doc.title,
            "description": doc.description,
            "canonical": doc.canonical,
            "h1s": doc.h1s,
            "checks": {
                "indexable": is_indexable(doc, entry["headers"]),
                "title": TITLE_LENGTH[0] <= len(doc.title) <= TITLE_LENGTH[1],
                "description": DESCRIPTION_LENGTH[0] <= len(doc.description) <= DESCRIPTION_LENGTH[1],
                "h1": len(doc.h1s) == 1,
                "canonical": bool(doc.canonical),
                "json_ld": bool(doc.json_ld) and not doc.bad_json_ld,
            },
        })

    indexable = [p["url"] for p in pages if p["checks"]["indexable"]]
    listed = set(manifest["sitemap"]["urls"])
    missing = [u for u in indexable if u not in listed]
    coverage = (len(indexable) - len(missing)) / len(indexable) if indexable else None
    site = {
        "broken": [e["url"] for e in manifest["pages"] if e["status"] != 200],
        "sitemap_coverage": coverage,
        "missing_from_sitemap": missing,
        "real_404": manifest["probe_404"]["status"] in (404, 410),
        "probe_404_status": manifest["probe_404"]["status"],
        "host": urlsplit(manifest["base"]).netloc,
    }
    components = {name: score.share(p["checks"][name] for p in pages)
                  for name in ("indexable", "title", "description", "h1", "canonical", "json_ld")}
    components["sitemap"] = coverage
    components["real_404"] = float(site["real_404"])
    return {"pages": pages, "site": site, "components": components,
            "score": score.weighted(components, score.SEO_WEIGHTS)}
