![ai-search-signals architecture: inputs, engine, agent, outputs](docs/architecture.png)

# ai-search-signals

A Claude skill that checks how visible a site is to search engines and AI assistants, compares it with 2 or 3 rivals, and writes the files that fix the gaps.

| Layer | Question |
|---|---|
| SEO | Can crawlers read and index the site? |
| AEO | Can an AI answer box quote it? |
| GEO | Do AI search engines cite it? |
| LLMO | Does the model know the brand, and get it right? |

A Python engine (standard library only) fetches each page once and computes every number. A Claude agent judges content and answers and writes the fix copy. A figure it can't trace to a fact sheet or a fetched page is written as `TO CONFIRM`, and nothing is ever deployed to a live site.


## Where to look
| What | Where |
|---|---|
| Product requirements, and skill or agent | [docs/PRD.md](docs/PRD.md) |
| What it can and cannot do | [docs/CAPABILITIES.md](docs/CAPABILITIES.md) |
| Architecture and impact | [docs/architecture.png](docs/architecture.png) |
| Harness: the scenario runner | [tests/scenarios/run.py](tests/scenarios/run.py) |
| Scenario results | [docs/TEST_SCENARIOS.md](docs/TEST_SCENARIOS.md) |
| Agent eval sets | [tests/evals/](tests/evals/) |
| Bot log: what was asked and sent | `runs/bot-log.csv`, on your own machine only |

## Install as a Claude Code skill

Two commands inside Claude Code, then ask for a run ("check the sample site with ai-search-signals"):

```text
/plugin marketplace add PyDaft/ai-search-signals
/plugin install ai-search-signals@pydaft
```

It needs Python 3.12 on the machine.

## Run it from GitHub

In the repo's Actions tab, pick "Run workflow", choose Run workflow and enter a domain, with up to 3 competitor domains if you want a comparison. Download the dashboard from the finished run. This is the engine alone: no rubric, rewritten copy or written short answer. Add a repo secret named `GEMINI_API_KEY` for the citation panel and model checks, which cost a little on each run.

## Quickstart

Python 3.12, nothing to install. The sample site is saved in the repo, so this needs no network and no key (without Chrome or Edge you get the HTML and no PDF).

```powershell
git clone https://github.com/PyDaft/ai-search-signals
```

```powershell
cd ai-search-signals
```

```powershell
py -3.12 -m engine.cli run --config samples/config.json
```

For a real site, copy `config.example.json`, put `GEMINI_API_KEY` in `.env` and run it the same way. Google Search grounding needs billing turned on for the key's project. The first run suggests rivals and stops there; add the ones you confirm to `competitors` and run again.

## Demo run: adaptionlabs.ai, 10 December 2026

The whole run is in [runs/demo/adaptionlabs.ai/2026-12-10](runs/demo/adaptionlabs.ai/2026-12-10): start with [Adaption_AEO_GEO_SEO_report_2026-12-10.pdf](runs/demo/adaptionlabs.ai/2026-12-10/Adaption_AEO_GEO_SEO_report_2026-12-10.pdf).

| Layer | Adaption | Together AI | Fireworks AI | Tonic.ai |
|---|---|---|---|---|
| SEO | 92 | 98 | 88 | 94 |
| AEO | 38 | 15 | 40 | 9 |
| GEO | 48 | 8 | 4 | 12 |
| LLMO | 0 | 100 | 100 | 100 |
| Overall | 44 | 55 | 58 | 54 |

SEO and AEO here compare the same page types on every site (home and product pages). Across all 25 Adaption pages they are 82 and 36.

Gemini reads Adaption's pages: they were cited in 48% of the answers that searched the web, though only 2 of 66 answers named the company. With browsing off it does not know Adaption at all, and answered about Adept AI instead. The run produced 68 fixes. Pages 3 and 4 of the dashboard check 45 vitals: Adaption passes 20, a rival already passes 17 of the rest, and no site passes the other 8.

Read these numbers with their limits. Only 25 of 66 unbranded answers searched the web, one model was asked each brand question once, and the rubric scores and brand judgements are an agent's opinion.

## Ask from Slack

The bot does one job in a channel: health checks, asked for in everyday words.

> **You:** I want to rerun the test for Humantic AI
>
> **Bot:** Sure. Which sites should I compare humantic.ai with? Reply with up to 3 websites, or "none". Last time it was regie.ai, crystalknows.com, gong.io: reply "same" to use those.
>
> **You:** same

The PDF follows. Ask for anything else, such as a competitor analysis, and it says it can't do that. No model reads the messages, so a company it has not checked before is asked for its website. A small listener runs on your own machine, so there is no server to host, and the machine must stay on.

While a check runs the bot says it is working in the background, and pings you when the PDF is ready. Its replies show in the thread and in the channel.

**Keep an eye on a site.** Say `watch humantic.ai` and the bot reruns the check every 15 days, posts the PDF and says how SEO and AEO moved. `every 2 weeks` or `monthly` change the interval, `what are you watching` lists the sites and `stop watching humantic.ai` ends it. Scheduled runs use the automatic checks only, and happen while the listener is running; one that fell due while it was off runs when it next starts.

1. At api.slack.com/apps, create an app from [docs/slack-app-manifest.json](docs/slack-app-manifest.json) and install it.
2. Invite the app to a channel.
3. Add `SLACK_BOT_TOKEN` and `SLACK_CHANNEL_ID` to `.env`.
4. Run `python -m engine.slack`. It posts nothing when it starts, and a check that a restart cut off is run again.

Asking for a health check of your own vitals returns the finished four-layer Adaption report. Asking to rerun it, or naming rivals, makes a fresh run with the automatic SEO and AEO checks, as for any other site. Every PDF is also copied to `reports/`. A company named in words is looked up and confirmed with you first, and a rival whose pages cannot be read is left out and named.

## Three-minute walkthrough

1. **0:00** Open `Adaption_AEO_GEO_SEO_report_2026-12-10.pdf`, page 1. Read the short answer, then the verdict line above the scorecard: ahead on citations, last on model knowledge.
2. **0:45** In your own run folder, show the LLMO answers in `aggregates.json` (`llmo.answers`). The model describes a different company. The published demo leaves page text and model answers out.
3. **1:15** Page 2 has the figures behind each score. Pages 3 and 4 are the checklist: show one "Catch up" row (FAQ markup) and one "Open to all" row (dated figures).
4. **1:45** Open `fixes/`: `sameas.jsonld`, `titles-and-meta.csv`, `answer-first.md`. Each has before and after text.
5. **2:30** Run the sample command from the quickstart and show the same files appear.

## Limits

- GEO runs on Gemini with Google Search grounding only. ChatGPT, Perplexity and Claude come later.
- Pages are read as raw HTML. Anything drawn by JavaScript is not seen (on 10 December the AutoScientist page's improvement figures read 0% in raw HTML).
- The honesty gate checks figures, so a person should read every other claim before pasting.
- Eval pass rates on 10 December: GEO answer judging 12/12, LLMO claim matching 12/12, AEO rubric 10/12. A fresh agent answered without seeing the labels, but the cases are small and written by the same model that built the skill.
- `dashboard.html` loads the Outfit font from Google Fonts. The PDF has it embedded. The site icon in the header belongs to the company being checked.

## Tests

```powershell
py -3.12 -m unittest
```

```powershell
py -3.12 -m tests.evals.run_evals
```

[SPEC.md](SPEC.md) is the one-page spec, [BRIEF.md](BRIEF.md) the brief.

## Licence

Free to use under [LICENSE](LICENSE), on one condition: cite it when you share anything built with it or any result it produced. GitHub's "Cite this repository" button reads [CITATION.cff](CITATION.cff).
