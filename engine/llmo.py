"""LLMO: does the model know the brand with browsing off, and know it right?"""
import json
from pathlib import Path

from engine import gemini, geo, page

QUESTIONS = (
    "What is {name}, the AI company?",
    "What products does {name}, the AI company, offer?",
    "Who founded {name}, the AI company?",
    "How is {name}, the AI company, funded?",
)
VERDICTS = ("supported", "contradicted", "not_in_facts")
BUCKETS = ("right", "wrong", "unknown", "unverifiable")


def ask_all(brands, runs, ask, raw_dir):
    """brands: {domain: name}. One raw file per answer; a stored answer is not asked again."""
    folder = Path(raw_dir) / "llmo"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for run in range(1, runs + 1):
        for domain, name in brands.items():
            for number, template in enumerate(QUESTIONS, 1):
                record_id = f"{domain}-q{number}" + (f"-r{run}" if runs > 1 else "")
                question = template.format(name=name)
                file = folder / f"{record_id}.json"
                stored = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
                if stored.get("prompt") != question:
                    stored = {"prompt": question, "reply": ask(question, False)}
                    file.write_text(json.dumps(stored), encoding="utf-8")
                records.append({"id": record_id, "domain": domain, "question": question,
                                "text": gemini.parse_reply(stored["reply"])["text"]})
    return records


def bucket(judgement):
    verdicts = [c["verdict"] for c in judgement.get("claims", [])]
    if any(v not in VERDICTS for v in verdicts):
        raise ValueError(f"llmo claim verdicts must be one of {VERDICTS}")
    if not judgement["known"]:
        return "unknown"
    if "contradicted" in verdicts:
        return "wrong"
    return "right" if "supported" in verdicts else "unverifiable"


def score(records, judgements):
    result = {}
    for domain in dict.fromkeys(r["domain"] for r in records):
        own = [r for r in records if r["domain"] == domain]
        found = [bucket(judgements[r["id"]]) for r in own if r["id"] in judgements]
        result[domain] = {
            "answers": len(own), "judged": len(found),
            "known_rate": sum(b != "unknown" for b in found) / len(found) if found else None,
            **{name: found.count(name) for name in BUCKETS},
        }
    return result


def check_profiles(urls, names, get):
    """Does each official profile use the brand name? Sites that block bots are reported as unread."""
    results = []
    for url in urls:
        response = get(url)
        readable = response.status == 200
        title, found = "", None
        if readable:
            doc = page.parse(response.body.decode("utf-8", errors="replace"))
            title = doc.title
            found = geo.names_brand(f"{title} {doc.description} {doc.text}", names)
        results.append({"url": url, "status": response.status, "readable": readable,
                        "title": title, "names_brand": found})
    return results
