![ai-search-signals architecture: inputs, engine, agent, outputs](docs/architecture.png)

# ai-search-signals

## Objective
Find out how visible a site is to search engines and AI assistants, compare it with 2 or 3 rivals, and hand over the files that fix the gaps. The demo target is adaptionlabs.ai.

## What it does
It checks four layers.

| Layer | Question |
|---|---|
| SEO | Can crawlers read and index the site? |
| AEO | Can an AI answer box quote it? |
| GEO | Do AI search engines cite it? |
| LLMO | Does the model know the brand, and get it right? |

A Python engine (standard library only) fetches each page once and computes every number. A Claude agent judges content and answers and writes the fix copy. Any fact it can't source is marked `TO CONFIRM`.

## Impact
A site owner sees where each rival is ahead, by layer, and which fix to do first. Today those four checks are usually separate jobs, and watching a score doesn't change it, so this skill puts the fix next to the finding.

## Outcome
One run is built to produce:

- a scorecard by layer and a benchmark table against the confirmed rivals
- a `fixes/` folder of paste-ready files with before and after text
- a 2-page dashboard (`dashboard.pdf`) and `report.md` with the re-measure date

Nothing is deployed to any live site.

## Status
Checkpoint 3: the four layers, the rival comparison and the fix kit work. The report and dashboard are not built yet. The Gemini citation panel needs a key with Google Search grounding quota; without one, you fill `panel-manual.csv` by hand. See [SPEC.md](SPEC.md) and [BRIEF.md](BRIEF.md).

Try it on the saved sample site (Python 3.12, no installs, no network):

```powershell
py -3.12 -m engine.cli run --config samples/config.json
```

```powershell
py -3.12 -m unittest
```

For a real site, copy `config.example.json`, put `GEMINI_API_KEY` in `.env` and run it the same way. The first run suggests rivals and stops; add the ones you confirm to `competitors`.

Eval pass rates (they need the agent's answers first):

```powershell
py -3.12 -m tests.evals.run_evals
```

For the MVP, GEO runs on Gemini with Google Search grounding only. ChatGPT, Perplexity and Claude come later.
