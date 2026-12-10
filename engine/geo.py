"""GEO: does an AI search engine cite the site?"""
import csv
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

from engine import fetch, gemini, score as scoring

MANUAL_FIELDS = ("prompt_id", "run", "prompt", "engine", "answer", "cited_domains")
VERDICTS = ("correct", "wrong_entity", "not_named")
EXCERPT = 700


def load_prompts(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [{"id": f"p{n:02d}", **row} for n, row in enumerate(rows, 1)]


def _record(prompt_id, run, reply):
    return {"id": f"{prompt_id}-r{run}", "prompt_id": prompt_id, "run": run, **reply}


def _stored(file, prompt):
    if file.is_file():
        data = json.loads(file.read_text(encoding="utf-8"))
        if data["prompt"] == prompt:
            return data["reply"]
    return None


def run_panel(prompts, k, ask, raw_dir):
    """Ask every prompt k times, one raw file each. A stored answer is not asked again."""
    folder = Path(raw_dir) / "panel"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    # run 1 for every prompt first, so a quota stop still covers the whole panel once
    for run in range(1, k + 1):
        for prompt in prompts:
            file = folder / f"{prompt['id']}-r{run}.json"
            reply = _stored(file, prompt["prompt"])
            if reply is None:
                reply = ask(prompt["prompt"], True)
                file.write_text(json.dumps({"prompt": prompt["prompt"], "reply": reply}), encoding="utf-8")
            records.append(_record(prompt["id"], run, gemini.parse_reply(reply)))
    return records


def cached(prompts, k, raw_dir):
    records = []
    for run in range(1, k + 1):
        for prompt in prompts:
            reply = _stored(Path(raw_dir) / "panel" / f"{prompt['id']}-r{run}.json", prompt["prompt"])
            if reply is not None:
                records.append(_record(prompt["id"], run, gemini.parse_reply(reply)))
    return records


def write_manual(path, prompts, k):
    """A blank sheet to fill by hand. An existing sheet is left alone."""
    path = Path(path)
    if path.exists():
        return
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(MANUAL_FIELDS)
        for prompt in prompts:
            for run in range(1, k + 1):
                writer.writerow((prompt["id"], run, prompt["prompt"], "", "", ""))


def read_manual(path):
    """Filled rows only. No cited domains means the answer was not grounded."""
    records = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            answer, cited = (row.get("answer") or "").strip(), (row.get("cited_domains") or "").strip()
            if not (answer or cited):
                continue
            sources = [{"domain": gemini.bare_domain(c), "uri": c.strip(),
                        **({"url": c.strip()} if "://" in c else {})}
                       for c in cited.split(";") if c.strip()]
            records.append(_record(row["prompt_id"], int(row["run"]),
                                   {"text": answer, "grounded": bool(sources), "sources": sources,
                                    "queries": []}))
    return records


def matches(domain, site):
    return domain == site or domain.endswith(f".{site}")


def _head(uri):
    request = urllib.request.Request(uri, method="HEAD", headers={"User-Agent": fetch.USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            return reply.geturl()
    except Exception as error:  # an HTTP error still carries the final address
        return getattr(error, "url", None)


def resolve(records, domains, head=_head):
    """Record the final URL behind each redirect that points at a tracked site."""
    seen = {}
    for record in records:
        for source in record["sources"]:
            if "url" in source or not any(matches(source["domain"], d) for d in domains):
                continue
            if source["uri"] not in seen:
                seen[source["uri"]] = head(source["uri"])
            if seen[source["uri"]]:
                source["url"] = seen[source["uri"]]


def names_brand(text, names):
    return any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.I) for n in names)


def _tally(records, brands):
    grounded = [r for r in records if r["grounded"]]
    cited = [{s["domain"] for s in r["sources"]} for r in grounded]
    total = sum(len(domains) for domains in cited)
    sites = {}
    for site, names in brands.items():
        hits = [any(matches(d, site) for d in domains) for domains in cited]
        by_run = {}
        for record, hit in zip(grounded, hits):
            by_run.setdefault(record["run"], []).append(hit)
        rates = [scoring.share(v) for v in by_run.values()]
        sites[site] = {
            "citation_rate": scoring.share(hits),
            "spread": [min(rates), max(rates)] if rates else None,
            "share_of_citations": sum(matches(d, site) for ds in cited for d in ds) / total if total else None,
            "mention_rate": scoring.share(names_brand(r["text"], names) for r in records),
        }
    return {"answers": len(records), "grounded": len(grounded),
            "ungrounded": len(records) - len(grounded), "sites": sites}


def unbranded(records, prompts):
    """Answers to prompts that don't name the brand."""
    named = {p["id"] for p in prompts if p.get("query_type") == "branded"}
    return [r for r in records if r["prompt_id"] not in named]


def score(records, prompts, brands):
    """brands: {domain: [spellings]}. Headline figures leave out prompts that name the brand."""
    plain = unbranded(records, prompts)
    result = _tally(plain, brands)
    result["branded"] = _tally([r for r in records if r not in plain], brands)
    counts = Counter(d for r in plain if r["grounded"] for d in {s["domain"] for s in r["sources"]})
    result["top_domains"] = counts.most_common(20)
    result["cited_pages"] = {
        site: sorted({s["url"] for r in records for s in r["sources"]
                      if "url" in s and matches(s["domain"], site)}) for site in brands}
    text = {p["id"]: p["prompt"] for p in prompts}
    gaps = {}
    for record in plain:
        if record["grounded"]:
            gaps.setdefault(record["prompt_id"], Counter()).update({s["domain"] for s in record["sources"]})
    site = next(iter(brands))
    result["uncited_prompts"] = [
        {"prompt": text.get(pid, pid), "cited_instead": [d for d, _ in found.most_common(5)]}
        for pid, found in sorted(gaps.items()) if not any(matches(d, site) for d in found)]
    return result


def judge_queue(records, names):
    """Answers that name the brand, for the agent to check it is the right one."""
    queue = []
    for record in records:
        if not names_brand(record["text"], names):
            continue
        first = min(m.start() for n in names
                    for m in re.finditer(re.escape(n), record["text"], re.I))
        start = max(0, first - EXCERPT // 2)
        queue.append({"id": record["id"], "excerpt": record["text"][start:start + EXCERPT]})
    return queue


def correct_rate(queue, verdicts):
    judged = [verdicts[q["id"]] for q in queue if q["id"] in verdicts]
    if any(v not in VERDICTS for v in judged):
        raise ValueError(f"geo verdicts must be one of {VERDICTS}")
    return scoring.share(v == "correct" for v in judged)
