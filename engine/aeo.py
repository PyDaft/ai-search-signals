"""AEO: can an AI answer box quote the site?"""
import re
from urllib.parse import urlsplit

from engine import page, score, seo

ANSWER_WINDOW = 60
RUBRIC_PAGES = 10
RUBRIC_CHARS = 4000
VERBS = {"is", "are", "means", "helps", "lets", "gives", "provides", "builds", "turns", "makes",
         "does", "finds", "runs", "offers"}
STOPWORDS = {"the", "and", "for", "with", "your", "our", "from", "that", "this", "how", "what", "why"}
STAT = re.compile(r"[$€£₹]\s?\d|\d\s?%|\b\d+(\.\d+)?x\b|\b\d[\d,.]*\s?(million|billion|thousand)\b"
                  r"|\b\d{1,3}(,\d{3})+\b|\b\d+(\.\d+)?[KMB]\b", re.I)
YEAR = re.compile(r"\b(19|20)\d{2}\b")
# matched against a whole path segment, so a blog post about privacy still counts
UTILITY = re.compile(r"(terms(-of-(service|use))?|privacy(-policy)?|cookies?(-policy)?|legal|log-?in|"
                     r"sign-?(in|up)|auth|book-a-(call|demo))")


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def is_utility(url):
    """Legal, login, booking and search-result pages are not expected to answer a question."""
    path = urlsplit(url).path.lower()
    return path.strip("/") == "search" or any(UTILITY.fullmatch(part) for part in path.split("/"))


def answers_first(doc, names):
    """A full sentence in the first 60 words that names the brand or the H1 topic and says what it is."""
    window = " ".join(" ".join(doc.after_h1).split()[:ANSWER_WINDOW])
    topics = {w for h in doc.h1s for w in _words(h) if len(w) > 2 and w not in STOPWORDS}
    for sentence in re.findall(r"[^.!?]+[.!?]", window):
        words = set(_words(sentence))
        named = words & topics or any(name.lower() in sentence.lower() for name in names)
        if named and words & VERBS:
            return True
    return False


def faq_pairs(doc):
    pairs = []
    for node in doc.json_ld:
        if node.get("@type") != "FAQPage":
            continue
        entities = node.get("mainEntity", [])
        for q in entities if isinstance(entities, list) else [entities]:
            answer = q.get("acceptedAnswer") or {}
            if isinstance(answer, list):
                answer = answer[0] if answer else {}
            pairs.append((q.get("name", ""), answer.get("text", "")))
    return pairs


def faq_status(doc):
    """Does the FAQ markup match the visible text word for word?"""
    pairs = faq_pairs(doc)
    if not pairs:
        return {"status": "none", "questions": 0, "mismatched": []}
    shown = doc.text
    mismatched = [q for q, a in pairs
                  if not (q and a and page.squash(q) in shown and page.parse(a).text in shown)]
    return {"status": "mismatch" if mismatched else "match", "questions": len(pairs),
            "mismatched": mismatched}


def stats(doc):
    """Sentences with a figure, and those with no year in the same block."""
    total, undated = 0, []
    for block in doc.blocks:
        dated = bool(YEAR.search(block))
        for sentence in re.split(r"(?<=[.!?])\s+", block):
            if STAT.search(sentence):
                total += 1
                if not dated:
                    undated.append(sentence)
    return {"total": total, "undated": undated}


def run(manifest, run_dir, facts, rubric=None):
    names = [n for n in facts.get("spellings") or [facts.get("name")] if n]
    pages, queue = [], []
    for entry, doc in seo.pages_of(manifest, run_dir):
        if is_utility(entry["url"]) or not seo.is_indexable(doc, entry["headers"]):
            continue
        pages.append({"url": entry["url"], "h1": doc.h1s[0] if doc.h1s else "",
                      "answer_first": answers_first(doc, names),
                      "faq": faq_status(doc), "stats": stats(doc)})
        if len(queue) < RUBRIC_PAGES:
            queue.append({"url": entry["url"], "title": doc.title,
                          "text": "\n".join(doc.blocks)[:RUBRIC_CHARS]})

    total = sum(p["stats"]["total"] for p in pages)
    undated = sum(len(p["stats"]["undated"]) for p in pages)
    components = {
        "answer_first": score.share(p["answer_first"] for p in pages),
        "dated_stats": (total - undated) / total if total else None,
        "faq_match": score.share(p["faq"]["status"] == "match" for p in pages
                                 if p["faq"]["status"] != "none"),
    }
    checks = score.weighted(components, score.AEO_WEIGHTS)
    final, basis = score.aeo_score(checks, rubric)
    return {"pages": pages, "components": components, "checks_score": checks,
            "score": final, "basis": basis, "rubric": rubric or {}, "rubric_queue": queue}
