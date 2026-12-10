"""python -m engine.cli run --config config.json

Writes <runs_dir>/<domain>/<date>/ with raw/, aggregates.json and fixes/. Run it again after the
agent has written judgements.json: the pages are not refetched, and the judgements are applied.
Paths in the config are relative to the current folder.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

from engine import aeo, fetch, fixkit, seo

REMEASURE_DAYS = 14


def _load(path, default=None):
    path = Path(path)
    if default is not None and not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def run(config_path, date=None):
    config = _load(config_path)
    date = date or datetime.date.today().isoformat()
    run_dir = Path(config.get("runs_dir", "runs")) / config["domain"] / date
    facts = _load(config["facts"]) if config.get("facts") else {}
    get = fetch.fixture_get(config["fixture_dir"]) if config.get("fixture_dir") else fetch.http_get

    manifest = fetch.crawl(config, run_dir, get)
    judgements = _load(run_dir / "judgements.json", default={})
    seo_result = seo.run(manifest, run_dir)
    aeo_result = aeo.run(manifest, run_dir, facts, judgements.get("rubric"))

    fixes_dir = run_dir / "fixes"
    for old in fixes_dir.glob("*"):
        old.unlink()
    fixes = fixkit.build(fixes_dir, manifest, run_dir, seo_result, aeo_result, facts, judgements.get("copy"))

    aggregates = {
        "domain": config["domain"],
        "date": date,
        "remeasure": (datetime.date.fromisoformat(date) + datetime.timedelta(REMEASURE_DAYS)).isoformat(),
        "facts": facts,
        "seo": seo_result,
        "aeo": aeo_result,
        "fixes": fixes,
    }
    (run_dir / "aggregates.json").write_text(
        json.dumps(aggregates, indent=2, ensure_ascii=False), encoding="utf-8")
    return run_dir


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
    print(f"{data['domain']}: SEO {data['seo']['score']}/100, AEO {data['aeo']['score']}/100 "
          f"({data['aeo']['basis']}), {len(data['fixes'])} fixes")
    print(run_dir)


if __name__ == "__main__":
    main()
