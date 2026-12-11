# Claude Code brief: ai-search-signals (MVP)

## Goal
Build `ai-search-signals`, a Claude skill and standalone repo (github.com/PyDaft/ai-search-signals) that diagnoses, measures and fixes a site's visibility across four layers: SEO, AEO, GEO and LLMO. Fixing comes first; observing alone is not enough. The demo target is adaptionlabs.ai. The MVP must be demo-ready by Fri 11 Dec, 1:30 PM IST. It is also an installer demo for an interview on Mon 14 Dec (see Demo packaging).

## The four layers
| Layer | Question | Engine (Python) | Agent | Fix kit output |
|---|---|---|---|---|
| SEO | Can crawlers read and index the site? | noindex in meta and header, title/meta length, single H1, canonical, sitemap coverage, real 404, JSON-LD present; score 0–100 | none | `titles-and-meta.csv`, canonical and 404 notes, `organization.jsonld` |
| AEO | Does the AI answer box quote the site? | answer in the first 60 words, FAQ markup matches visible text word for word, dates beside numbers | 6-part content rubric (answer readiness, quotability, evidence, depth, freshness, structure), 0–5 each | answer-first rewrites, FAQ block plus FAQPage JSON-LD, question-page briefs |
| GEO | Do ChatGPT, Perplexity and Claude cite the site? | runs each prompt k times (default 3) on Gemini with Google Search grounding, parses cited sources, citation rate with spread, share of citations vs competitors, pages that get cited | judges whether each answer names the brand correctly | `llms.txt` rewrite, robots.txt policy by purpose (training, search, live fetch), primary-source page briefs |
| LLMO | Does the model know the brand, and know it right? | asks the models with browsing off, buckets each answer as unknown, wrong or right, compares names and facts across third-party profiles | matches each claim in an answer to `facts.json` | `sameAs` JSON-LD, profile fix list, a note on the `ai-train=no` content signal |

## House pattern (non-negotiable)
- **Deterministic engine:** stdlib Python 3.11, no pip installs for the core. Use `urllib`, `html.parser`, `json` and `csv`. The engine computes every number.
- **Agent layer** (SKILL.md) reads only the engine's aggregate JSON. It never re-derives numbers.
- **Fetch once:** every page goes into `runs/<domain>/<date>/raw/` a single time. Every layer reads from there.
- **Honesty gate:** never invent prices, counts, dates or claims in JSON-LD or copy. A fact missing from `facts.json` becomes `TO CONFIRM`.
- **Fixes are files**, ready to paste, and each comes with before and after text. Nothing is deployed to the target site.
- **Report:** `report.md` has a scorecard by layer, the top fixes, and the re-measure date (day 14; LLMO each quarter).

## Inputs
- `config.json`: domain, max pages (default 25), k, engines enabled, and `competitors`: an optional list of 2 or 3 domains. Leave it empty and the skill suggests them (see Competitor benchmark).
- `prompts.csv`: columns are prompt, tier (buy|solve|learn), query_type, target_engines and notes. Ship 25 prompts for Adaption.
- `facts.json`: name and spellings, one-line definition, the three pillars (Adaptive Data, Adaptive Intelligence, Adaptive Interfaces; Invent a Dataset sits inside Adaptive Data), founders, funding, official profiles. Every fact carries its source URL.
- API keys come from `.env`: GEMINI_API_KEY first (from Google AI Studio); PERPLEXITY, OPENAI and ANTHROPIC optional later. With no key, the panel writes a blank `panel-manual.csv` to fill in by hand, and the engine scores it.
- Gemini panel details: call `generateContent` over REST with `urllib` (no SDK) and the `google_search` tool. Read `groundingMetadata.groundingChunks[].web` for sources: `title` holds the domain, `uri` is a Google redirect link. Use the title as the domain; optionally follow the redirect with a HEAD request to record the final URL. Store `webSearchQueries` too. An answer with no `groundingMetadata` counts as ungrounded, not as zero citations. Model name comes from `config.json` (default `gemini-3.5-flash`).

## Competitor benchmark
Every finding is read against 2 or 3 competitors, so the report says where the site stands as well as what is wrong.

**Picking competitors (human confirms, nothing runs on a guess):**
1. If `config.json` lists competitors, use them.
2. Otherwise, run the GEO panel once and count which brands and domains the engines name or cite for the same prompts. The agent adds category peers from `facts.json`. Write `competitors-suggested.csv` with domain, why (cited in N of M answers, or category peer), and a confidence score. Stop and ask the user to confirm 2 or 3 before going on.
3. For Adaption, the starting suggestion is Together AI, OpenPipe and Fireworks. The panel decides the final set.

**Running the same checks on each competitor:**
- SEO and AEO: the same engine with a smaller crawl (default 10 pages each). Compare like pages by type (home, product, docs, pricing, blog), never a homepage against a docs page.
- GEO: no extra API calls. The same panel answers already show every brand, so share of citations and citation rate come out for all sites from one run.
- LLMO: ask the same browsing-off questions about each competitor. Without a fact sheet for them, score known or unknown and how consistent their name and profiles are, not accuracy. Say so in the report.

**Output:**
- `benchmark.json` and a benchmark table in `report.md`: for each layer, the site's score, the competitors' scores, the leader, and the gap to the leader.
- A "what the leader does that you don't" list, built only from observed differences (for example: the leader has llms.txt, FAQ markup on docs, a pricing page that gets cited).
- The fix kit is ranked by gap to the leader first, then by effort.

## Dashboard (the main deliverable)
One self-contained HTML file, `dashboard.html`, filled by the engine and printed to exactly 4 A4 pages (`<Brand>_AEO_GEO_SEO_report_<date>.pdf`). Pages 3 and 4, the vitals checklist, were added on 11 December: each SEO, AEO, GEO and LLMO check for the site and its rivals. Build it to the layout of board 06 on the "Skill architecture diagrams" canvas, in the Ledger style (Outfit, greys, pastel layer chips).
- **Page 1, the answer:** the 3-sentence short answer (the only text the agent writes), GEO share of citations as one bar chart, the scorecard (4 layers × Adaption plus rivals, leader highlighted, gap to leader, overall row), and the top 5 fixes ranked by gap, each with layer and effort.
- **Page 2, the proof:** one panel per layer with 3 metrics and a one-line finding, "what the leader does that you don't" (up to 6 items, observed only), method in 4 lines, and the next measurement date.
- Everything else (CSVs, every fix, raw answers) stays in the run folder; the dashboard links to it and never repeats it.
- Template filled with `string.Template`, no pip installs. Print CSS: `@page { size: A4; margin: 0 }`, each page a fixed 794×1123 px block.
- PDF: headless Chrome or Edge (`--headless --print-to-pdf=dashboard.pdf`). The dev machine is Windows: look for `C:\Program Files\Google\Chrome\Application\chrome.exe`, then `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`; on macOS or Linux use `google-chrome` or `chromium`. If none is found, write the HTML and say so.
- Paths: use `pathlib` everywhere and open files with `encoding="utf-8"`, since Windows defaults differ.
- A test fails if the rendered content needs a third page (count the page blocks and check no block overflows its height in the template).

## Repo layout
```
ai-search-signals/
  SKILL.md  SPEC.md  README.md  config.example.json  .env.example
  engine/  fetch.py  seo.py  aeo.py  geo.py  llmo.py  benchmark.py  score.py  fixkit.py  dashboard.py  cli.py
  templates/  dashboard.html
  data/adaption/  prompts.csv  facts.json  competitors.csv
  samples/  (a small saved HTML fixture site for tests and offline demo)
  tests/
  docs/architecture.png
  runs/  (gitignored except one committed demo run)
```
CLI: `python -m engine.cli run --config config.json` produces a run folder with `raw/`, `aggregates.json`, `benchmark.json`, `fixes/`, `report.md`, `dashboard.html` and the PDF report.

## Quality bar (keep it lean)
- **Unit tests** for every engine check, parser and score, run on `samples/`. Use `python -m unittest`, with no network in tests.
- **Small eval sets only where the agent judges:** 12 labelled answers for GEO answer judging and 12 for LLMO claim matching, and 12 for the AEO rubric (labelled pages with expected part scores), in `tests/evals/`, each with a pass rate printed. Nothing more.
- **SPEC.md** is one page: inputs, outputs, file layout, out of scope. Write it first and keep it current.
- No eval sets for the crawler, templates or the README.

## Demo packaging
The interview demo shows the skill being installed and run. In this order:
1. **Claude Code plugin install** from the public repo: a plugin and marketplace manifest, so two commands install the skill and a request runs it. Check it from a clean install.
2. **GitHub Actions "Run workflow":** enter a domain, download the dashboard and run folder. Abhi adds `GEMINI_API_KEY` as a repo secret. Without an Anthropic API key there, it runs the engine only (no rubric, rewritten copy or short answer), and the output says so.
3. **Slack slash command (stretch):** only if time is left. It needs a Slack app and a hosted endpoint that triggers the workflow.

## Project board
A GitHub project board, `ai-search-signals`, lists the features going live and their status. Draft items only, no issues. Update it at each checkpoint.

## Diagram mandate (all sub-agents)
Before writing code, add `docs/architecture.png` in the Ledger style (ledger-diagrams skill). Show one overview, inputs → engine → agent → outputs, with each box labelled ENGINE, AGENT or MANUAL. Link the image at the top of the README and keep it in step with the code before every commit. Reference: the "Skill architecture diagrams" canvas, boards 00 to 04.

## Checkpoints (stop and push at each)
- **CP1:** SPEC.md, docs/architecture.png, and a short README.md (objective, what it does, impact, outcome). No engine code.
- **CP2:** fetch, SEO, AEO and the fix kit with the TO CONFIRM gate, unit-tested on samples/, plus a run on the sample site.
- **CP3:** GEO panel (Gemini, k=3, manual CSV fallback), LLMO, the competitor step and the three eval sets. Suggest rivals, then stop for confirmation before running them.
- **CP4:** report.md, the 2-page dashboard, the live adaptionlabs.ai run committed as the demo, and the full README.
- **CP5:** demo packaging: plugin install, then the Actions workflow, then Slack if time is left.

## Build order
1. SPEC.md, then the diagram.
2. `fetch.py` with the raw corpus, robots and sitemap.
3. SEO checks and score, with tests.
4. AEO checks plus the rubric hook for the agent, with tests.
5. Fix kit generator with the honesty gate.
6. GEO panel on Gemini with Google Search grounding (k runs, source parsing, share of citations), with the manual CSV fallback.
7. LLMO with browsing off on one model, plus the facts match.
8. Competitor step: suggest from the panel, confirm, run SEO, AEO and LLMO on 2 or 3 competitors, write `benchmark.json`, rank fixes by gap to the leader. Unit-test the gap maths on `samples/`.
9. `report.md` and the 2-page dashboard (HTML, then PDF), then a real run on adaptionlabs.ai (from your own computer; the cloud sandbox blocks the domain). Commit that run as the demo.
10. README: what it is, the diagram, a 3-command quickstart, a demo run summary, limits.

## Out of scope for the MVP
AI Overviews automation (manual O/X log only), Bing Webmaster and GSC APIs, drift history beyond one baseline, Perplexity, ChatGPT and Claude in the panel (next, after Gemini works), a live or interactive dashboard (the 2-page static one is in scope).

## Definition of done
The tests pass and all three eval pass rates are printed. One committed Adaption run shows a scorecard by layer, a benchmark table against 2 or 3 confirmed competitors, at least 8 fixes in `fixes/`, a re-measure date, and a 2-page `dashboard.pdf` that matches board 06. The README diagram matches the code. A 3-minute demo walkthrough is noted in the README. The plugin installs from a clean setup.
