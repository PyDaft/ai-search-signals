# SPEC: ai-search-signals (MVP)

Diagnose, measure and fix a site's visibility in SEO, AEO, GEO and LLMO, read against 2 or 3 rivals. Full brief: `BRIEF.md`. Status: CP1, no engine code yet.

## Inputs
| File | Holds |
|---|---|
| `config.json` | domain, max pages (25; 10 per rival), k (3), engines, Gemini model, `competitors` (optional) |
| `data/<brand>/prompts.csv` | prompt, tier (buy, solve, learn), query_type, target_engines, notes |
| `data/<brand>/facts.json` | names, definition, pillars, founders, funding, profiles, each with a source URL |
| `data/<brand>/competitors.csv` | confirmed rivals |
| `.env` | `GEMINI_API_KEY`. Without a key the panel writes a blank `panel-manual.csv` |

## Flow
1. **Fetch** each page once into `raw/`, with robots.txt and the sitemap. All layers read from there.
2. **Engine** (Python 3.12, stdlib only) runs the SEO, AEO, GEO and LLMO checks and writes `aggregates.json`, including the page text and answers the agent has to judge.
3. **Agent** (`SKILL.md`) reads only `aggregates.json`. It writes rubric scores, answer judgements, claim matches, fix copy and the 3-sentence short answer to `judgements.json`.
4. **Engine** reads `judgements.json` and computes every score, rate and gap. The agent never computes a number.
5. **Rivals:** the engine and agent suggest, a person confirms 2 or 3, then the same checks run on them.

A price, count, date or claim not in `facts.json` or a fetched page is written as `TO CONFIRM`.

## Outputs (`runs/<domain>/<date>/`)
| File | Holds |
|---|---|
| `raw/` | fetched pages and model answers |
| `aggregates.json`, `judgements.json` | engine facts and agent judgements |
| `benchmark.json` | per layer: site score, rival scores, leader, gap |
| `competitors-suggested.csv` | domain, why, confidence |
| `fixes/` | paste-ready files with before and after text |
| `report.md` | scorecard, top fixes, re-measure date (day 14; LLMO quarterly) |
| `dashboard.html`, `dashboard.pdf` | exactly 2 A4 pages, board 06 layout |

## File layout
```
SKILL.md  SPEC.md  README.md  config.example.json  .env.example
engine/     fetch seo aeo geo llmo benchmark score fixkit dashboard cli
templates/  dashboard.html
data/adaption/   samples/   tests/ (with tests/evals/)
docs/       architecture.png, render_diagram.py
runs/       gitignored, except runs/demo/
```
Run: `python -m engine.cli run --config config.json`

## Tests
`python -m unittest` on `samples/`, no network. Two evals of 12 cases each: GEO answer judging and LLMO claim matching, each printing a pass rate.

## Out of scope
AI Overviews automation, Bing Webmaster and GSC APIs, drift history beyond one baseline, Perplexity, ChatGPT and Claude in the panel, a live dashboard, deploying fixes to any site.
