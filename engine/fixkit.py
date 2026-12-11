"""Paste-ready fixes with before and after text. Nothing here is deployed anywhere.

Honesty gate: JSON-LD is built from facts.json only. Agent copy passes through gate(), which
replaces any figure not found in facts.json or the fetched pages with TO CONFIRM.
"""
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from engine import aeo, seo

TBC = "TO CONFIRM"
NUMBER = re.compile(
    r"(?<![\w.])(?:[$€£₹]\s?)?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:%|(?:million|billion|thousand|percent)\b|[xKMB]\b))?(?!\w)"
    r"|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|fifty|hundred|"
    r"thousand|million|billion|dozen)s?\b", re.I)


def _norm(token):
    return re.sub(r"[\s,]", "", token.lower())


def tokens(corpus):
    return {_norm(m.group()) for m in NUMBER.finditer(corpus)}


def gate(text, known):
    return NUMBER.sub(lambda m: m.group() if _norm(m.group()) in known else TBC, text)


def fact_text(facts):
    """Every string in facts.json except the source links."""
    if isinstance(facts, dict):
        return " ".join(fact_text(v) for k, v in facts.items() if k != "source")
    if isinstance(facts, list):
        return " ".join(fact_text(v) for v in facts)
    return str(facts)


def _value(entry):
    return entry.get("value") if isinstance(entry, dict) else entry


def _slug(url):
    return re.sub(r"[^a-z0-9]+", "-", urlsplit(url).path.lower()).strip("-") or "home"


def _cell(text):
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def organization(facts, base):
    founders = [{"@type": "Person", "name": _value(f)} for f in facts.get("founders", [])]
    profiles = [_value(p) for p in facts.get("profiles", [])]
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": facts.get("name") or TBC,
        "url": _value(facts.get("url")) or base,
        "description": _value(facts.get("definition")) or TBC,
        "founder": founders or TBC,
        "sameAs": profiles or TBC,
    }


class _Kit:
    def __init__(self, out):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.fixes = []

    def write(self, name, text):
        (self.out / name).write_text(text, encoding="utf-8")

    def add(self, layer, title, file, effort, url=None):
        self.fixes.append({"layer": layer, "title": title, "file": file, "effort": effort, "url": url})

    def note(self, name, heading, blocks):
        """blocks: (url, before, after)"""
        body = "".join(f"\n## {url}\n\n**Before**\n\n```\n{before}\n```\n\n**After**\n\n```\n{after}\n```\n"
                       for url, before, after in blocks)
        self.write(name, f"# {heading}\n{body}")


def _titles(kit, pages, copy, known):
    rows = []
    for p in pages:
        proposed = copy.get("titles", {}).get(p["url"], {})
        for name in ("title", "description"):
            if p["checks"][name]:
                continue
            after = gate(proposed[name], known) if proposed.get(name) else TBC
            rows.append({"url": p["url"], "field": name, "before": _cell(p[name]), "after": _cell(after)})
            kit.add("SEO", f"Rewrite the {name}", "titles-and-meta.csv", "low", p["url"])
    if rows:
        with open(kit.out / "titles-and-meta.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=("url", "field", "before", "after"))
            writer.writeheader()
            writer.writerows(rows)


def _technical(kit, seo_result):
    site, pages = seo_result["site"], seo_result["pages"]

    def failing(check):
        return [p for p in pages if not p["checks"][check]]

    notes = (
        ("indexable", "noindex.md", "Pages hidden from search (confirm this is meant)", "Remove noindex", "low",
         lambda p: ("noindex (meta robots or X-Robots-Tag header)", "no noindex directive")),
        ("canonical", "canonical.md", "Missing canonical links", "Add a canonical link", "low",
         lambda p: ("(no canonical link)", f'<link rel="canonical" href="{p["url"]}">')),
        ("h1", "h1.md", "Pages need exactly one H1", "Keep one H1", "low",
         lambda p: ("\n".join(f"<h1>{h}</h1>" for h in p["h1s"]) or "(no H1)",
                    f"<h1>{p['h1s'][0] if p['h1s'] else TBC}</h1>" +
                    ("\n(make the others <h2>)" if len(p["h1s"]) > 1 else ""))),
    )
    for check, file, heading, action, effort, text in notes:
        # a login or legal page may be hidden on purpose
        broken = [p for p in failing(check) if check != "indexable" or not aeo.is_utility(p["url"])]
        if broken:
            kit.note(file, heading, [(p["url"], *text(p)) for p in broken])
            for p in broken:
                kit.add("SEO", action, file, effort, p["url"])

    if site["missing_from_sitemap"]:
        kit.note("sitemap.md", "Add these pages to the sitemap",
                 [(u, "(not listed)", f"<url><loc>{u}</loc></url>") for u in site["missing_from_sitemap"]])
        kit.add("SEO", "Add missing pages to the sitemap", "sitemap.md", "low")

    blocks = [(u, "linked from the site, returns an error", "redirect it to a live page or remove the link")
              for u in site["broken"]]
    if not site["real_404"]:
        blocks.append(("A URL that does not exist", f"HTTP {site['probe_404_status']}", "HTTP 404"))
    if blocks:
        kit.note("404.md", "Error pages and broken links", blocks)
        kit.add("SEO", "Fix broken links and the 404 response", "404.md", "medium")


def _home_organization(manifest, run_dir):
    """The Organization markup the home page already has, or {}."""
    for _, doc in seo.pages_of(manifest, run_dir):  # the home page is first
        return next((n for n in doc.json_ld if n.get("@type") == "Organization"), {})
    return {}


def _organization(kit, manifest, run_dir, facts):
    found = _home_organization(manifest, run_dir)
    if all(found.get(key) for key in ("name", "url", "description", "founder", "sameAs")):
        return  # replacing it could drop details the site already publishes
    current = json.dumps(found, indent=2, ensure_ascii=False) if found else "(no Organization markup found)"
    block = json.dumps(organization(facts, manifest["base"]), indent=2, ensure_ascii=False)
    kit.write("organization.jsonld", block + "\n")
    kit.note("organization.md", "Organization markup for the home page", [(manifest["base"], current, block)])
    kit.add("SEO", "Publish full Organization markup", "organization.jsonld", "low", manifest["base"])


def _content(kit, manifest, run_dir, aeo_result, facts, copy, known):
    docs = {entry["url"]: doc for entry, doc in seo.pages_of(manifest, run_dir)}
    answers, dated, faqs = [], [], []
    for p in aeo_result["pages"]:
        url, doc = p["url"], docs[p["url"]]
        if not p["answer_first"]:
            proposed = copy.get("rewrites", {}).get(url)
            after = gate(proposed, known) if proposed else TBC
            before = " ".join(" ".join(doc.after_h1).split()[:aeo.ANSWER_WINDOW])
            answers.append((url, before, after))
            kit.add("AEO", "Answer in the first 60 words", "answer-first.md", "medium", url)
        if p["stats"]["undated"]:
            dated += [(url, s, f"{s} (as of {TBC})") for s in p["stats"]["undated"]]
            kit.add("AEO", "Date the figures", "stat-dates.md", "low", url)

        proposed = copy.get("faq", {}).get(url, [])
        if p["faq"]["status"] == "mismatch" or proposed:
            before = "\n".join(f"Q: {q}\nA: {a}" for q, a in aeo.faq_pairs(doc)) or "(no FAQ markup)"
            pairs = [(gate(f["question"], known), gate(f["answer"], known)) for f in proposed]
            after = "\n".join(f"Q: {q}\nA: {a}" for q, a in pairs) or TBC
            faqs.append((url, before, after))
            file = "faq.md"
            if pairs:
                file = f"faq-{_slug(url)}.jsonld"
                kit.write(file, json.dumps({
                    "@context": "https://schema.org", "@type": "FAQPage",
                    "mainEntity": [{"@type": "Question", "name": q,
                                    "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in pairs],
                }, indent=2, ensure_ascii=False) + "\n")
            kit.add("AEO", "Make FAQ text and markup match", file, "medium", url)

    if answers:
        kit.note("answer-first.md", "Answer-first openings (place directly under the H1)", answers)
    if dated:
        kit.note("stat-dates.md", "Figures that need a date", dated)
    if faqs:
        kit.note("faq.md", "FAQ blocks. Show this text on the page exactly as the markup has it", faqs)

    briefs = [(gate(b["question"], known), "(no page answers this)", gate(b["outline"], known))
              for b in copy.get("briefs", [])]
    if briefs:
        kit.note("question-briefs.md", "Question pages to write", briefs)
        for _ in briefs:
            kit.add("AEO", "Write a question page", "question-briefs.md", "high")


def build(out, manifest, run_dir, seo_result, aeo_result, facts, copy=None):
    """Write the fix folder and return one entry per fix."""
    copy = copy or {}
    corpus = " ".join(doc.text for _, doc in seo.pages_of(manifest, run_dir))
    known = tokens(f"{corpus} {fact_text(facts)}")
    kit = _Kit(out)
    _titles(kit, seo_result["pages"], copy, known)
    _technical(kit, seo_result)
    _organization(kit, manifest, run_dir, facts)
    _content(kit, manifest, run_dir, aeo_result, facts, copy, known)
    kit.write("README.md", "# Fix kit\n\nPaste-ready files. Nothing has been deployed. Figures that "
                           f"could not be traced to facts.json or a fetched page read `{TBC}`.\n"
                           "The check covers numbers only, so read every claim before publishing.\n")
    return kit.fixes


SEARCH_BOTS = ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot")
FETCH_BOTS = ("ChatGPT-User", "Claude-User", "Perplexity-User")
TRAINING_BOTS = ("GPTBot", "ClaudeBot", "Google-Extended", "CCBot")


def _default_disallows(robots):
    """A bot with its own group ignores the * group, so those rules must be repeated."""
    rules, agents, in_rules = [], [], False
    for line in robots.splitlines():
        name, _, value = line.split("#")[0].partition(":")
        name, value = name.strip().lower(), value.strip()
        if name == "user-agent":
            agents = [value] if in_rules else agents + [value]
            in_rules = False
        elif name in ("allow", "disallow"):
            in_rules = True
            if "*" in agents and name == "disallow" and value:
                rules.append(f"Disallow: {value}")
    return rules


def _robots_after(robots):
    rules = _default_disallows(robots)
    lines = [robots.rstrip(), "", "# AI search: lets answer engines cite the site"]
    lines += [f"User-agent: {bot}" for bot in SEARCH_BOTS] + (rules or ["Allow: /"])
    lines += ["", "# Live fetch: a person asked an assistant to open a page"]
    lines += [f"User-agent: {bot}" for bot in FETCH_BOTS] + (rules or ["Allow: /"])
    lines += ["", f"# Training: allow or block is the owner's choice ({TBC})"]
    lines += [f"# User-agent: {bot}" for bot in TRAINING_BOTS]
    return "\n".join(lines).strip()


def build_ai(out, manifest, run_dir, facts, geo=None, profiles=()):
    """GEO and LLMO fixes."""
    kit = _Kit(out)
    base = manifest["base"]
    name = facts.get("name") or TBC

    pages = [f"- [{doc.title or entry['url']}]({entry['url']}): {doc.description or TBC}"
             for entry, doc in seo.pages_of(manifest, run_dir)
             if seo.is_indexable(doc, entry["headers"]) and not aeo.is_utility(entry["url"])]
    llms = "\n".join([f"# {name}", "", f"> {_value(facts.get('definition')) or TBC}", "", "## Pages", *pages])
    if manifest.get("llms_txt", {}).get("status") != 200:
        kit.write("llms.txt", llms + "\n")
        kit.note("llms.md", "llms.txt for the site root", [(f"{base}llms.txt", "(no llms.txt)", llms)])
        kit.add("GEO", "Publish llms.txt", "llms.txt", "low")

    robots = manifest["robots"]["text"]
    kit.note("robots-policy.md", "robots.txt by purpose: search, live fetch, training",
             [(f"{base}robots.txt", robots or "(no robots.txt)", _robots_after(robots))])
    kit.add("GEO", "State a robots policy for AI bots", "robots-policy.md", "low")

    gaps = (geo or {}).get("uncited_prompts", [])
    if gaps:
        kit.note("source-pages.md", "Primary-source pages to write: prompts where the site was not cited",
                 [(g["prompt"], f"cited instead: {', '.join(g['cited_instead']) or 'nobody'}",
                   f"A page on your site answering: {g['prompt']}\nOpen with the answer in two sentences, "
                   f"then evidence with dates and sources. Figures: {TBC}.") for g in gaps])
        for _ in gaps:
            kit.add("GEO", "Write a source page", "source-pages.md", "high")

    links = [_value(p) for p in facts.get("profiles", [])]
    existing = _home_organization(manifest, run_dir).get("sameAs") or []
    existing = [existing] if isinstance(existing, str) else existing
    same = lambda url: url.lower().rstrip("/").replace("//www.", "//")
    missing = [url for url in links if same(url) not in {same(u) for u in existing}]
    if missing:
        kit.write("sameas.jsonld", json.dumps(
            {"@context": "https://schema.org", "@type": "Organization", "name": name,
             "url": _value(facts.get("url")) or base, "sameAs": [*existing, *missing]}, indent=2) + "\n")
        title = "Add missing profiles to sameAs" if existing else "Link the official profiles with sameAs"
        kit.add("LLMO", title, "sameas.jsonld", "low")

    weak = [(p["url"], f"could not be read (HTTP {p['status']})" if not p["readable"]
             else "does not name the brand",
             f"Check by hand: name '{name}', one-line definition and link to {base}")
            for p in profiles if not p["readable"] or not p["names_brand"]]
    if weak:
        kit.note("profiles.md", "Profiles to check", weak)
        kit.add("LLMO", "Make profile names and facts match", "profiles.md", "medium")

    if re.search(r"ai-train\s*=\s*no", robots, re.I):
        kit.note("content-signal.md", "The ai-train=no content signal",
                 [(f"{base}robots.txt", "ai-train=no",
                   "This asks that pages are not used to train models, so models are less likely to "
                   f"learn the brand. Keep it or set ai-train=yes: owner's choice ({TBC}).")])
        kit.add("LLMO", "Decide on ai-train=no", "content-signal.md", "low")
    return kit.fixes
