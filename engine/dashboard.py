"""report.md, dashboard.html and dashboard.pdf, built from aggregates.json. No new numbers from the agent."""
import json
import re
import shutil
import subprocess
import tempfile
from html import escape
from pathlib import Path
from string import Template

from engine import fixkit

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "dashboard.html"
LAYERS = ("SEO", "AEO", "GEO", "LLMO")
QUESTIONS = {"SEO": "Can crawlers read and index it?", "AEO": "Does the answer box quote it?",
             "GEO": "Do AI engines cite it?", "LLMO": "Does the model know it?"}
BROWSERS = (Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))


def _percent(value):
    if value is None:
        return "n/a"
    return "<1%" if 0 < value < 0.005 else f"{round(100 * value)}%"


def _value(value):
    return "n/a" if value is None else str(value)


def _short(text, limit):
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def names(data):
    found = dict(data.get("names") or {})
    found.setdefault(data["domain"], data["facts"].get("name") or data["domain"])
    return found


def table(data):
    """Scorecard rows. Without a benchmark it holds the site alone."""
    if data.get("benchmark"):
        return data["benchmark"]["table"]
    return [{"layer": layer, "site": data[layer.lower()].get("score"), "rivals": {}, "leader": None,
             "gap": None} for layer in LAYERS]


def top_fixes(fixes, limit=5):
    """One line per kind of fix, in rank order, with the number of pages it applies to."""
    grouped = {}
    for fix in fixes:
        key = (fix["layer"], fix["title"])
        grouped.setdefault(key, {**fix, "pages": 0})["pages"] += 1
    return list(grouped.values())[:limit]


def _gap_text(gap):
    if gap is None:
        return "n/a"
    return "leads" if gap <= 0 else f"−{gap}"


def short_answer(data):
    name = names(data)[data["domain"]]
    rows = [r for r in table(data) if r["layer"] != "Overall"]
    behind = sorted((r for r in rows if (r["gap"] or 0) > 0), key=lambda r: -r["gap"])
    ahead = [r["layer"] for r in rows if r["gap"] == 0]
    fix = top_fixes(data["fixes"], 1)
    if not data.get("benchmark"):
        first = f"{name} has no confirmed rivals yet, so this run shows its own scores."
        second = "The weakest layer is the one with the lowest score below."
    else:
        first = (f"{name} leads or ties on {', '.join(ahead)}." if ahead
                 else f"{name} trails on every measured layer.")
        second = (f"The widest gap is {behind[0]['layer']}, {behind[0]['gap']} points behind "
                  f"{names(data).get(behind[0]['leader'], behind[0]['leader'])}." if behind
                  else "No layer trails a rival, so the widest gap is none.")
    third = f"Start with this fix: {fix[0]['title'].lower()}." if fix else "There is nothing to fix."
    return f"{first} {second} {third}"


def _metrics(data):
    """Three figures and one finding per layer."""
    domain, name = data["domain"], names(data)[data["domain"]]
    seo, aeo, geo, llmo = data["seo"], data["aeo"], data["geo"], data["llmo"]

    pages = seo["pages"]
    labels = {"indexable": "indexable", "title": "title length", "description": "description length",
              "h1": "one H1", "canonical": "canonical link", "json_ld": "JSON-LD"}
    weakest = min(labels, key=lambda k: seo["components"].get(k) or 0)
    seo_panel = ([("Pages checked", len(pages)),
                  ("Pages passing every check", f"{sum(all(p['checks'].values()) for p in pages)} of {len(pages)}"),
                  ("Sitemap coverage", _percent(seo["site"]["sitemap_coverage"]))],
                 f"Weakest check: {labels[weakest]}, passed by {_percent(seo['components'].get(weakest))} of pages.")

    answered = sum(p["answer_first"] for p in aeo["pages"])
    marked = sum(p["faq"]["status"] != "none" for p in aeo["pages"])
    if aeo["rubric"]:
        parts = [v for page in aeo["rubric"].values() for v in page.values()]
        third = ("Content rubric", f"{sum(parts) / len(parts):.1f} of 5")
    else:
        third = ("Content rubric", "not scored")
    aeo_panel = ([("Answer in first 60 words", f"{answered} of {len(aeo['pages'])}"),
                  ("Pages with FAQ markup", marked), third],
                 f"{len(aeo['pages']) - answered} of {len(aeo['pages'])} pages do not open with a direct answer.")

    if geo.get("sites"):
        own = geo["sites"][domain]
        low, high = own["spread"] or (None, None)
        named = round((own["mention_rate"] or 0) * geo["answers"])
        spread = "" if low is None else f" ({round(100 * low)} to {round(100 * high)})"
        geo_panel = ([("Citation rate", _percent(own["citation_rate"]) + spread),
                      ("Answers naming it, unbranded", f"{named} of {geo['answers']}"),
                      (f"{name} pages cited", len(geo["cited_pages"].get(domain, [])))],
                     f"Cited in {_percent(own['citation_rate'])} of searched answers, named in "
                     f"{_percent(own['mention_rate'])} of all answers.")
    else:
        geo_panel = ([("Citation rate", "n/a"), ("Answers naming it", "n/a"), ("Pages cited", "n/a")],
                     f"The citation panel has not run ({geo['status'].replace('_', ' ')}).")

    own = llmo.get("results", {}).get(domain)
    if own and own["judged"]:
        known = own["answers"] - own["unknown"]
        profiles = llmo.get("profiles", [])
        llmo_panel = ([("Answers that know it", f"{known} of {own['judged']}"),
                       ("Right / wrong answers", f"{own['right']} / {own['wrong']}"),
                       ("Profiles naming it", f"{sum(bool(p['names_brand']) for p in profiles)} of {len(profiles)}")],
                      f"With browsing off, the model does not know {name}." if not known
                      else f"The model knows {name} in {known} of {own['judged']} answers.")
    else:
        llmo_panel = ([("Answers that know it", "n/a"), ("Right / wrong answers", "n/a"),
                       ("Profiles naming it", "n/a")], "LLMO answers have not been judged.")
    return {"SEO": seo_panel, "AEO": aeo_panel, "GEO": geo_panel, "LLMO": llmo_panel}


ENGINE_ONLY = "Engine only: no rubric, rewritten copy or written short answer."


def _mode(data, summary):
    return "" if summary or data["aeo"]["rubric"] else ENGINE_ONLY


def _method(data):
    method = data.get("method", {})
    rivals = method.get("rival_pages", {})
    lines = [f"{len(data['seo']['pages'])} pages read on {data['domain']}, raw HTML only"
             + (f"; up to {max(rivals.values())} per rival" if rivals else "")]
    if data["geo"].get("sites"):
        lines.append(f"{method.get('prompts', '?')} prompts × {method.get('k', '?')} runs on "
                     f"{method.get('model', 'Gemini')} with Google Search")
    else:
        lines.append("Citation panel not run yet")
    lines.append("LLMO: 1 model, browsing off, checked against facts.json")
    lines.append("Rivals confirmed by a person; no fact sheet, so known or unknown only" if rivals
                 else "Rivals not confirmed")
    return lines


def _footnote(data):
    bench = data.get("benchmark")
    if not bench:
        return "Scores cover every page read."
    return (f"SEO and AEO compare the same page types on every site ({', '.join(bench['page_types'])}), "
            f"without the rubric. Over every page read: SEO {_value(data['seo']['score'])}, "
            f"AEO {_value(data['aeo']['score'])} ({data['aeo']['basis']}).")


def _citation_bars(data):
    sites = data["geo"].get("sites")
    if not sites:
        return '<div class="muted">The citation panel has not run, so there is no chart.</div>', ""
    shares = {d: v["share_of_citations"] or 0 for d, v in sites.items()}
    top = max(shares.values()) or 1
    rows = []
    for domain, share in sorted(shares.items(), key=lambda item: -item[1]):
        own = " own" if domain == data["domain"] else ""
        rows.append(f'<div class="bar{own}"><span>{escape(_short(names(data).get(domain, domain), 14))}</span>'
                    f'<div class="track"><div style="width:{round(95 * share / top)}%"></div></div>'
                    f"<b>{_percent(share)}</b></div>")
    rest = max(0, 1 - sum(shares.values()))
    rows.append(f'<div class="muted">All other domains: {_percent(rest)}</div>')
    method = data.get("method", {})
    caption = (f"{method.get('prompts', '?')} prompts × {method.get('k', '?')} runs on Gemini. "
               f"{data['geo']['grounded']} of {data['geo']['answers']} unbranded answers searched the web.")
    return "".join(rows), caption


def _scorecard(data):
    rows = table(data)
    domain = data["domain"]
    columns = [domain, *(rows[0]["rivals"] if rows else [])]
    style = f"grid-template-columns:190px repeat({len(columns)},minmax(0,1fr)) 74px"
    head = "".join(f'<span class="{"own" if d == domain else ""}">'
                   f"{escape(_short(names(data).get(d, d), 14).upper())}</span>" for d in columns)
    out = [f'<div class="score head" style="{style}"><span>LAYER</span>{head}<span>GAP</span></div>']
    for row in rows:
        values = {domain: row["site"], **row["rivals"]}
        cells = "".join(
            f'<span class="cell{" lead" if d == row["leader"] and len(columns) > 1 else ""}">'
            f"{_value(values.get(d))}</span>" for d in columns)
        label = ('<b>Overall, equal weights</b>' if row["layer"] == "Overall" else
                 f'<span><i class="chip {row["layer"]}">{row["layer"]}</i>{QUESTIONS[row["layer"]]}</span>')
        total = " total" if row["layer"] == "Overall" else ""
        behind = " behind" if (row["gap"] or 0) > 0 else ""
        out.append(f'<div class="score{total}" style="{style}">{label}{cells}'
                   f'<span class="gap{behind}">{_gap_text(row["gap"])}</span></div>')
    return "".join(out)


def _fix_rows(data):
    gaps = {r["layer"]: r["gap"] for r in table(data)}
    out = []
    for number, fix in enumerate(top_fixes(data["fixes"]), 1):
        pages = f" ({fix['pages']} pages)" if fix["pages"] > 1 else ""
        gap = gaps.get(fix["layer"])
        out.append(f'<div class="fix"><b>{number:02d}</b><i class="chip {fix["layer"]}">{fix["layer"]}</i>'
                   f'<span>{escape(_short(fix["title"] + pages, 80))}</span>'
                   f'<em>{fix["effort"].title()} effort</em>'
                   f'<span class="gap{" behind" if (gap or 0) > 0 else ""}">{_gap_text(gap)}</span></div>')
    return "".join(out) or '<div class="muted">Nothing to fix.</div>'


def _panels(data):
    out = []
    for layer, (figures, finding) in _metrics(data).items():
        rows = "".join(f'<div class="metric"><span>{escape(str(label))}</span><b>{escape(str(value))}</b></div>'
                       for label, value in figures)
        out.append(f'<div class="card"><div><i class="chip {layer}">{layer}</i></div><div>{rows}</div>'
                   f'<p>{escape(finding)}</p></div>')
    return "".join(out)


def _differences(data):
    bench = data.get("benchmark")
    if not bench:
        return '<div class="muted">Rivals are not confirmed yet.</div>'
    found = bench["differences"][:6]
    if not found:
        return '<div class="muted">Nothing observed that a layer leader has and this site lacks.</div>'
    return "".join(f'<div class="diff"><i>&#10003;</i><span><b>{escape(names(data).get(d["leader"], d["leader"]))}'
                   f'</b> has {escape(d["signal"])}; {escape(names(data)[data["domain"]])} does not.</span></div>'
                   for d in found)


def _figures(data):
    """Every figure the dashboard itself shows: what agent copy is allowed to quote."""
    parts = [json.dumps(table(data)), json.dumps(_metrics(data), default=str), _citation_bars(data)[0],
             _citation_bars(data)[1], " ".join(_method(data)), _footnote(data), data["date"], data["remeasure"]]
    return " ".join(parts)


def html_page(data, summary=None):
    answer = fixkit.gate(summary, fixkit.tokens(_figures(data))) if summary else short_answer(data)
    name = names(data)[data["domain"]]
    rivals = len(table(data)[0]["rivals"])
    bars, caption = _citation_bars(data)
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        title=escape(f"How AI search sees {name}" + (f", against {rivals} rivals" if rivals else "")),
        answer=escape(_short(answer, 520)),
        mode=escape(_mode(data, summary)),
        bars=bars,
        bars_note=escape(caption),
        scorecard=_scorecard(data),
        footnote=escape(_footnote(data)),
        fixes=_fix_rows(data),
        fix_count=len(data["fixes"]),
        panels=_panels(data),
        differences=_differences(data),
        method="<br>".join(escape(line) for line in _method(data)),
        remeasure=data["remeasure"],
        domain=escape(data["domain"]),
        date=data["date"],
    )


def report(data, summary=None):
    shown = names(data)
    domain = data["domain"]
    rows = table(data)
    columns = [domain, *rows[0]["rivals"]]
    lines = [f"# AI search report: {shown[domain]} ({domain})", "",
             f"Run {data['date']}. Re-measure SEO, AEO and GEO on {data['remeasure']}; LLMO each quarter.", "",
             summary or short_answer(data), "", *([_mode(data, summary), ""] if _mode(data, summary) else []),
             "## Scorecard", "",
             "| Layer | " + " | ".join(shown.get(d, d) for d in columns) + " | Leader | Gap |",
             "|---" * (len(columns) + 3) + "|"]
    for row in rows:
        values = {domain: row["site"], **row["rivals"]}
        lines.append(f"| {row['layer']} | " + " | ".join(_value(values.get(d)) for d in columns)
                     + f" | {shown.get(row['leader'], row['leader'] or 'n/a')} | {_value(row['gap'])} |")
    lines += ["", _footnote(data), "", "## What was found", ""]
    for layer, (figures, finding) in _metrics(data).items():
        lines.append(f"- **{layer}**: {finding} " + "; ".join(f"{k}: {v}" for k, v in figures) + ".")
    bench = data.get("benchmark")
    if bench:
        lines += ["", "## What a layer leader does that you don't", ""]
        lines += [f"- {shown.get(d['leader'], d['leader'])} has {d['signal']}."
                  for d in bench["differences"]] or ["- Nothing observed."]
    lines += ["", "## Top fixes", "", "| # | Layer | Fix | Pages | Effort | File |", "|---|---|---|---|---|---|"]
    for number, fix in enumerate(top_fixes(data["fixes"], 10), 1):
        lines.append(f"| {number} | {fix['layer']} | {fix['title']} | {fix['pages']} | {fix['effort']} "
                     f"| `fixes/{fix['file']}` |")
    lines += ["", f"{len(data['fixes'])} fixes in total, in `fixes/`. Nothing has been deployed.", "",
              "## Method and limits", ""]
    lines += [f"- {line}." for line in _method(data)]
    lines += ["- Figures in agent copy that cannot be traced read TO CONFIRM. Other claims need a human check.", ""]
    return "\n".join(lines)


def browser():
    found = next((str(path) for path in BROWSERS if path.exists()), None)
    return found or shutil.which("google-chrome") or shutil.which("chromium")


def _chrome(page, *flags):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        return subprocess.run(
            [browser(), "--headless", "--disable-gpu", f"--user-data-dir={profile}",
             "--virtual-time-budget=10000", *flags, Path(page).resolve().as_uri()],
            check=True, timeout=120, capture_output=True)


def overflow(page):
    """Page numbers whose content is taller than the page. None without a browser."""
    if not browser():
        return None
    dom = _chrome(page, "--dump-dom").stdout.decode("utf-8", errors="replace")
    found = re.search(r'<body[^>]*data-overflow="([\d,]*)"', dom)
    if not found:
        raise RuntimeError("the overflow check did not run in the browser")
    return [int(n) for n in found.group(1).split(",") if n]


def write_pdf(page, target):
    if not browser():
        return False
    # Chrome turns relative links into this machine's file paths, so the printed copy has none
    page = Path(page)
    printable = page.with_name("print.tmp.html")
    printable.write_text(re.sub(r' href="(?!https:)[^"]*"', "", page.read_text(encoding="utf-8")),
                         encoding="utf-8")
    try:
        _chrome(printable, "--no-pdf-header-footer", f"--print-to-pdf={Path(target).resolve()}")
    finally:
        printable.unlink(missing_ok=True)
    return Path(target).is_file()


def pdf_pages(path):
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(path).read_bytes()))


def write(run_dir, pdf=True):
    """Write report.md, dashboard.html and, with a browser, dashboard.pdf. Returns warnings."""
    run_dir = Path(run_dir)
    data = json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))
    judged = run_dir / "judgements.json"
    summary = json.loads(judged.read_text(encoding="utf-8")).get("summary") if judged.is_file() else None
    if summary:
        summary = fixkit.gate(summary, fixkit.tokens(_figures(data)))
    page = run_dir / "dashboard.html"
    (run_dir / "report.md").write_text(report(data, summary), encoding="utf-8")
    page.write_text(html_page(data, summary), encoding="utf-8")
    if not pdf:
        return []
    try:
        if not write_pdf(page, run_dir / "dashboard.pdf"):
            return ["No Chrome or Edge found: dashboard.html written, no PDF."]
        spilled = overflow(page)
    except (subprocess.SubprocessError, OSError, RuntimeError) as error:
        return [f"PDF step failed: {type(error).__name__}"]
    return [f"dashboard page {n} overflows" for n in spilled or []]
