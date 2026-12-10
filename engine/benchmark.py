"""Read every finding against 2 or 3 rivals."""
from urllib.parse import urlsplit

from engine import aeo, geo, score, seo

LAYERS = ("SEO", "AEO", "GEO", "LLMO")
EFFORT = {"low": 0, "medium": 1, "high": 2}
SEGMENTS = {"pricing": {"pricing", "plans"}, "docs": {"docs", "documentation", "api"},
            "blog": {"blog", "news"},
            "product": {"product", "products", "platform", "solutions", "features"}}
OTHER = {"about", "careers", "contact", "info", "grants", "research", "company", "team", "events"}
# cited often, but not competitors
NOT_RIVALS = ("reddit.com", "youtube.com", "wikipedia.org", "medium.com", "github.com", "linkedin.com",
              "x.com", "twitter.com", "arxiv.org", "forbes.com", "g2.com", "stackoverflow.com", "quora.com",
              "substack.com", "dev.to", "google.com", "huggingface.co", "techcrunch.com", "gartner.com")


def page_type(url):
    parts = [p for p in urlsplit(url).path.lower().split("/") if p]
    if not parts:
        return "home"
    for kind, names in SEGMENTS.items():
        if parts[0] in names:
            return kind
    if len(parts) > 1 or parts[0] in OTHER or aeo.is_utility(url):
        return "other"
    return "product"


def like_scores(sites):
    """SEO and AEO per site over the page types every site has. sites: {domain: (manifest, dir, facts)}."""
    types = {d: {page_type(p["url"]) for p in m["pages"] if p["status"] == 200}
             for d, (m, _, _) in sites.items()}
    common = sorted(set.intersection(*types.values()) - {"other"}) if types else []
    result = {"SEO": {}, "AEO": {}}
    for domain, (manifest, run_dir, facts) in sites.items():
        seo_scores, aeo_scores = [], []
        for kind in common:
            subset = {**manifest, "pages": [p for p in manifest["pages"] if page_type(p["url"]) == kind]}
            seo_scores.append(seo.run(subset, run_dir)["score"])
            found = aeo.run(subset, run_dir, facts)
            if found["pages"]:
                aeo_scores.append(found["checks_score"])
        result["SEO"][domain] = round(sum(seo_scores) / len(seo_scores)) if seo_scores else None
        result["AEO"][domain] = round(sum(aeo_scores) / len(aeo_scores)) if aeo_scores else None
    return common, result


def _row(layer, values, site):
    rivals = {d: v for d, v in values.items() if d != site}
    measured = {d: v for d, v in values.items() if v is not None}
    leader = max(measured, key=lambda d: (measured[d], d == site)) if measured else None
    gap = measured[leader] - values[site] if values.get(site) is not None else None
    return {"layer": layer, "site": values.get(site), "rivals": rivals, "leader": leader, "gap": gap}


def compare(layers, site):
    """layers: {layer: {domain: 0-100 or None}}. Overall averages the layers everyone was measured on."""
    rows = [_row(name, layers[name], site) for name in LAYERS if name in layers]
    domains = {d for name in layers for d in layers[name]}
    full = [v for v in layers.values() if all(v.get(d) is not None for d in domains)]
    overall = {d: round(sum(v[d] for v in full) / len(full)) if full else None for d in domains}
    return rows + [_row("Overall", overall, site)]


def rank_fixes(fixes, table):
    gaps = {row["layer"]: row["gap"] or 0 for row in table}
    return sorted(fixes, key=lambda f: (-gaps.get(f["layer"], 0), EFFORT[f["effort"]]))


def signals(manifest, run_dir, cited_pages=()):
    """Yes/no facts about a site that can be set side by side."""
    docs = [doc for _, doc in seo.pages_of(manifest, run_dir)]
    kinds = {page_type(p["url"]) for p in manifest["pages"] if p["status"] == 200}
    has = lambda kind: any(n.get("@type") == kind for d in docs for n in d.json_ld)
    return {
        "llms.txt": manifest.get("llms_txt", {}).get("status") == 200,
        "sitemap": bool(manifest["sitemap"]["urls"]),
        "Organization markup": has("Organization"),
        "FAQ markup": has("FAQPage"),
        "a pricing page": "pricing" in kinds,
        "docs pages": "docs" in kinds,
        "a canonical link on every page": bool(docs) and all(d.canonical for d in docs),
        "pages cited by AI search": bool(cited_pages),
    }


def differences(found, site, table):
    """What a layer leader has and the site does not. Observed only, biggest gap first."""
    leaders = [r["leader"] for r in sorted(table, key=lambda r: -(r["gap"] or 0))
               if r["layer"] != "Overall" and (r["gap"] or 0) > 0]
    result = []
    for name, present in found[site].items():
        leader = next((d for d in leaders if not present and found[d].get(name)), None)
        if leader:
            result.append({"signal": name, "leader": leader})
    return result


def suggest(records, site, peers, limit=10):
    grounded = [r for r in records if r["grounded"]]
    counts = {}
    for record in grounded:
        for domain in {s["domain"] for s in record["sources"]}:
            if geo.matches(domain, site) or any(geo.matches(domain, d) for d in NOT_RIVALS):
                continue
            if "." in domain:
                counts[domain] = counts.get(domain, 0) + 1
    rows = []
    for domain in dict.fromkeys([*sorted(counts, key=lambda d: -counts[d])[:limit], *peers]):
        why, confidence = [], 0
        if domain in counts:
            why.append(f"cited in {counts[domain]} of {len(grounded)} answers")
            confidence = round(counts[domain] / len(grounded), 2)
        if domain in peers:
            why.append("category peer")
            confidence = max(confidence, 0.3)
        rows.append({"domain": domain, "why": "; ".join(why), "confidence": confidence})
    return sorted(rows, key=lambda r: -r["confidence"])
