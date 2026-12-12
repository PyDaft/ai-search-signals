"""python -m engine.cli run --config config.json

Writes <runs_dir>/<domain>/<date>/ with raw/, aggregates.json, fixes/, report.md and the dashboard. Run it again with the same
--date after the agent has written judgements.json: nothing is fetched or asked twice.
Rivals are crawled only once they are listed in the config. Paths are relative to the current folder.
"""
import argparse
import csv
import datetime
import json
import shutil
import sys
from pathlib import Path

from engine import aeo, benchmark, checklist, dashboard, fetch, fixkit, gemini, geo, llmo, logo, page, seo

REMEASURE_DAYS = 14
ROOT = Path(__file__).resolve().parent.parent


def _shipped(path):
    """A path in the config that is not under the current folder may be one that ships with the skill."""
    return str(ROOT / path) if path and not Path(path).exists() and (ROOT / path).exists() else path


def _load(path, default=None):
    path = Path(path)
    if default is not None and not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _rivals(config):
    rivals = {}
    for entry in config.get("competitors") or []:
        entry = {"domain": entry} if isinstance(entry, str) else entry
        entry.setdefault("name", entry["domain"].split(".")[0].title())
        rivals[entry["domain"]] = entry
    return rivals


# what the bot-protection services put on the page they send instead of the site
CHALLENGES = ("_Incapsula_Resource", "challenge-platform", "<title>Just a moment", "px-captcha")


def why_unreadable(status, body):
    """None when the page has text to read, else the reason in words. We never try to get past a block."""
    if isinstance(body, bytes):
        body = body.decode("utf-8", errors="replace")
    if status in (401, 403, 429) or any(mark in body for mark in CHALLENGES) and len(body) < 20000:
        return "its bot protection turns automated checks away"
    if status != 200:
        return "it did not answer"
    if len(page.parse(body).text.split()) < 20:
        return "it shows no text without JavaScript"
    return None


def _unreadable(manifest, run_dir):
    """The reason no page of a crawled site could be read, or None if any page could."""
    reasons = [why_unreadable(entry["status"], fetch.read_body(run_dir, entry) if entry["status"] == 200 else b"")
               for entry in manifest["pages"]]
    return None if None in reasons else (reasons[0] if reasons else "it did not answer")


def _asker(config):
    """Recorded replies for offline runs, else Gemini when there is a key."""
    if config.get("replies_fixture"):
        replies = _load(config["replies_fixture"])

        def ask(prompt, grounded):
            table = replies["grounded" if grounded else "plain"]
            return table.get(prompt, table["default"])

        return ask
    if config.get("fixture_dir") or "gemini" not in config.get("engines", ["gemini"]):
        return None
    key = gemini.load_key()
    return gemini.client(key, config.get("model", gemini.DEFAULT_MODEL), pause=4) if key else None


def _panel(config, run_dir, prompts, ask):
    k = config.get("k", 3)
    status, error, records = "manual_pending", None, []
    if ask:
        try:
            records, status = geo.run_panel(prompts, k, ask, run_dir / "raw"), "complete"
        except gemini.ApiError as failure:
            records, error = geo.cached(prompts, k, run_dir / "raw"), str(failure)
            status = "partial" if records else status
    if not records:
        sheet = run_dir / "panel-manual.csv"
        geo.write_manual(sheet, prompts, k)
        records = geo.read_manual(sheet)
        status = "manual" if records else "manual_pending"
    return records, status, error


def run(config_path, date=None):
    config = _load(config_path)
    for key in ("fixture_dir", "replies_fixture", "prompts", "facts"):
        if config.get(key):
            config[key] = _shipped(config[key])
    for entry in config.get("competitors") or []:
        if isinstance(entry, dict) and entry.get("fixture_dir"):
            entry["fixture_dir"] = _shipped(entry["fixture_dir"])
    date = date or datetime.date.today().isoformat()
    domain = config["domain"]
    run_dir = Path(config.get("runs_dir", "runs")) / domain / date
    facts = _load(config["facts"]) if config.get("facts") else {}
    offline = config.get("fixture_dir")
    get = fetch.fixture_get(offline) if offline else fetch.http_get
    names = facts.get("spellings") or [facts.get("name") or config.get("name") or domain.split(".")[0].title()]
    rivals = _rivals(config)

    manifest = fetch.crawl(config, run_dir, get)
    judgements = _load(run_dir / "judgements.json", default={})
    seo_result = seo.run(manifest, run_dir)
    aeo_result = aeo.run(manifest, run_dir, facts, judgements.get("rubric"))
    ask = _asker(config)

    geo_result, records, prompts = {"status": "not_configured", "score": None}, [], []
    if config.get("prompts"):
        prompts = geo.load_prompts(config["prompts"])
        records, status, error = _panel(config, run_dir, prompts, ask)
        brands = {domain: names, **{d: [r["name"]] for d, r in rivals.items()}}
        geo_result = {"status": status, "error": error, "score": None}
        if records:
            geo.resolve(records, list(brands), head=(lambda uri: None) if offline else geo._head)
            queue = geo.judge_queue(records, names)
            geo_result.update(geo.score(records, prompts, brands))
            rate = geo_result["sites"][domain]["citation_rate"]
            geo_result["score"] = None if rate is None else round(100 * rate)
            geo_result["judge_queue"] = queue
            geo_result["correct_mention_rate"] = geo.correct_rate(queue, judgements.get("geo", {}))

    llmo_result, profiles = {"status": "skipped", "score": None}, []
    if ask and facts:
        brand_names = {domain: facts["name"], **{d: r["name"] for d, r in rivals.items()}}
        try:
            answers = llmo.ask_all(brand_names, config.get("llmo_runs", 1), ask, run_dir / "raw")
        except gemini.ApiError as failure:
            llmo_result["error"] = str(failure)
        else:
            results = llmo.score(answers, judgements.get("llmo", {}))
            rate = results[domain]["known_rate"]
            profile_file = run_dir / "raw" / "profiles.json"
            if not profile_file.is_file():
                links = [p["value"] for p in facts.get("profiles", [])]
                _save(profile_file, llmo.check_profiles(links, names, get))
            profiles = _load(profile_file)
            llmo_result = {"status": "complete", "score": None if rate is None else round(100 * rate),
                           "results": results, "answers": answers, "profiles": profiles}

    fixes_dir = run_dir / "fixes"
    for old in fixes_dir.glob("*"):
        old.unlink()
    fixes = fixkit.build(fixes_dir, manifest, run_dir, seo_result, aeo_result, facts, judgements.get("copy"))
    fixes += fixkit.build_ai(fixes_dir, manifest, run_dir, facts, geo_result, profiles)

    bench, rival_pages = None, {}
    cited = geo_result.get("cited_pages")
    rates = {d: r["known_rate"] for d, r in llmo_result.get("results", {}).items()}

    def vitals(site, crawled, folder):
        found = None if cited is None else cited.get(site, [])
        return checklist.site_values(crawled, folder, found, rates.get(site))

    checks = {domain: vitals(domain, manifest, run_dir)}
    if rivals:
        sites, failed = {domain: (manifest, run_dir, facts)}, {}
        for rival, entry in rivals.items():
            folder = run_dir / "competitors" / rival
            rival_get = fetch.fixture_get(entry["fixture_dir"]) if entry.get("fixture_dir") else get
            try:
                crawled = fetch.crawl({"domain": rival, "max_pages": config.get("competitor_max_pages", 10)},
                                      folder, rival_get)
            except fetch.FetchError as failure:
                failed[rival] = str(failure)
                continue
            reason = _unreadable(crawled, folder)
            if reason:
                failed[rival] = reason
                continue
            sites[rival] = (crawled, folder, {"name": entry["name"]})
            rival_pages[rival] = sum(p["status"] == 200 for p in crawled["pages"])
        page_types, layers = benchmark.like_scores(sites)
        percent = lambda value: None if value is None else round(100 * value)
        layers["GEO"] = {d: percent(geo_result.get("sites", {}).get(d, {}).get("citation_rate")) for d in sites}
        layers["LLMO"] = {d: percent(llmo_result.get("results", {}).get(d, {}).get("known_rate")) for d in sites}
        table = benchmark.compare(layers, domain)
        found = {d: benchmark.signals(m, folder, (cited or {}).get(d)) for d, (m, folder, _) in sites.items()}
        checks = {d: vitals(d, m, folder) for d, (m, folder, _) in sites.items()}
        for d in found:
            found[d]["recognition by the model without browsing"] = bool(layers["LLMO"][d])
        fixes = benchmark.rank_fixes(fixes, table)
        bench = {"page_types": page_types, "table": table, "failed": failed,
                 "differences": benchmark.differences(found, domain, table),
                 "notes": ["SEO and AEO compare the same page types on every site; AEO uses checks only.",
                           "Rivals have no fact sheet: LLMO shows known or unknown, not accuracy."]}
        _save(run_dir / "benchmark.json", bench)
    else:
        (run_dir / "benchmark.json").unlink(missing_ok=True)
        peers = [p["value"] for p in facts.get("category_peers", [])]
        with open(run_dir / "competitors-suggested.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=("domain", "why", "confidence"))
            writer.writeheader()
            writer.writerows(benchmark.suggest(geo.unbranded(records, prompts), domain, peers))

    _save(run_dir / "aggregates.json", {
        "domain": domain,
        "date": date,
        "remeasure": (datetime.date.fromisoformat(date) + datetime.timedelta(REMEASURE_DAYS)).isoformat(),
        "facts": facts,
        "unreadable": bool(_unreadable(manifest, run_dir)),
        "names": {domain: facts.get("name") or names[0], **{d: r["name"] for d, r in rivals.items()}},
        "method": {"prompts": len(prompts), "k": config.get("k", 3), "rival_pages": rival_pages,
                   "model": config.get("model", gemini.DEFAULT_MODEL)},
        "seo": seo_result,
        "aeo": aeo_result,
        "geo": geo_result,
        "llmo": llmo_result,
        "benchmark": bench,
        "checklist": checklist.compare(checks, domain),
        "logo": logo.data_uri(manifest, run_dir, get),
        "fixes": fixes,
    })
    for warning in dashboard.write(run_dir, config.get("pdf", True)):
        print(f"Dashboard: {warning}")
    return run_dir


def keep_report(run_dir, data, folder=Path("reports")):
    """Copy the PDF to one top-level folder, so nobody has to dig through the run folders."""
    source = run_dir / dashboard.pdf_name(data)
    if not source.is_file():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy(source, folder / source.name))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m engine.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="fetch, check and write the fix kit")
    run_parser.add_argument("--config", required=True)
    run_parser.add_argument("--date", help="run folder date, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    try:
        run_dir = run(args.config, args.date)
    except (fetch.FetchError, OSError, ValueError, KeyError) as error:
        sys.exit(f"Run failed: {type(error).__name__}: {error}")
    data = _load(run_dir / "aggregates.json")
    show = lambda value: "n/a" if value is None else f"{value}/100"
    print(f"{data['domain']}: SEO {show(data['seo']['score'])}, AEO {show(data['aeo']['score'])} "
          f"({data['aeo']['basis']}), GEO {show(data['geo']['score'])} ({data['geo']['status']}), "
          f"LLMO {show(data['llmo']['score'])} ({data['llmo']['status']}), {len(data['fixes'])} fixes")
    for layer in ("geo", "llmo"):
        if data[layer].get("error"):
            print(f"{layer.upper()}: {data[layer]['error']}")
    if not data["benchmark"]:
        print("Rivals not confirmed: see competitors-suggested.csv, then set 'competitors' in the config.")
    if data["unreadable"]:
        print("Warning: no page had readable text without JavaScript; read the scores with care.")
    print(run_dir)
    kept = keep_report(run_dir, data)
    if kept:
        print(f"Your PDF: {kept}")


if __name__ == "__main__":
    main()
