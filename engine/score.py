"""Every score is computed here. The agent supplies judgements, never numbers about the site."""

SEO_WEIGHTS = {"indexable": 20, "title": 15, "description": 10, "h1": 10, "canonical": 15,
               "sitemap": 15, "real_404": 5, "json_ld": 10}
AEO_WEIGHTS = {"answer_first": 50, "dated_stats": 25, "faq_match": 25}
RUBRIC_PARTS = ("answer_readiness", "quotability", "evidence", "depth", "freshness", "structure")


def weighted(values, weights):
    """0-100 from values in 0..1. A None value does not apply and its weight is dropped."""
    used = {k: w for k, w in weights.items() if values.get(k) is not None}
    if not used:
        return 0
    return round(100 * sum(values[k] * w for k, w in used.items()) / sum(used.values()))


def share(flags):
    flags = list(flags)
    return sum(flags) / len(flags) if flags else None


def aeo_score(checks_score, rubric):
    """Half checks, half the agent's rubric once it exists. rubric: {url: {part: 0-5}}."""
    if not rubric:
        return checks_score, "checks"
    totals = []
    for url, parts in rubric.items():
        if set(parts) != set(RUBRIC_PARTS) or not all(
                isinstance(v, int) and 0 <= v <= 5 for v in parts.values()):
            raise ValueError(f"rubric for {url} needs {RUBRIC_PARTS}, each a whole number 0-5")
        totals.append(sum(parts.values()) / (5 * len(RUBRIC_PARTS)))
    return round((checks_score + 100 * sum(totals) / len(totals)) / 2), "checks+rubric"
