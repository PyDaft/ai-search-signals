# PRD: ai-search-signals

Version 0.1, 12 December 2026. Companion documents: [what it can and cannot do](CAPABILITIES.md), [test scenarios and eval sets](TEST_SCENARIOS.md), [one-page spec](../SPEC.md).

## 1. Problem
Buyers now ask ChatGPT, Claude, Perplexity and Google's AI answers which tool to use. A company can rank well in classic search and still be missing from those answers, or be described wrongly. Checking this by hand means reading pages one at a time, asking models the same questions repeatedly, and comparing rivals in a spreadsheet. The result is usually a list of observations with no fix attached.

## 2. Users
| User | What they want |
|---|---|
| Founder or marketing lead | Where do we stand against rivals, and what do we fix first? |
| Content or web owner | Paste-ready fixes with before and after text |
| Anyone on the team, in Slack | Ask for a check in plain words and get a PDF back |

## 3. Goals and non-goals
**Goals**
1. Score a site on four layers: SEO, AEO, GEO and LLMO.
2. Read every score against up to 3 rivals.
3. Produce fixes as files, ready to paste.
4. Never invent a fact. Anything without a source reads `TO CONFIRM`.

**Non-goals:** deploying fixes, rank tracking over long periods, keyword research, competitor strategy or pricing analysis, and a hosted service.

## 4. Skill or agent?
**It is a Claude skill built around a fixed workflow. It is not an autonomous agent.**

| Part | What it is | Who decides the next step |
|---|---|---|
| Engine (Python) | Deterministic program | The code |
| `SKILL.md` | A skill: instructions Claude follows | The written steps |
| Claude's judging step | A model doing bounded judgements: rubric, answer judging, claim matching, copy | Claude judges content only; the steps stay fixed |
| Slack bot | Rule-based automation, no model | The code |

An agent chooses its own steps toward a goal. Here the steps are fixed on purpose: the numbers must be repeatable, two runs on the same pages must agree, and a model must never calculate a score. A person confirms rivals before anything runs on them.

It would become an agent if it chose which rivals to study, applied fixes to the site, and re-measured until a target was met. That is not built and is not safe to build without review gates.

## 5. Scope and feature spec
| ID | Feature | Acceptance rule | Status |
|---|---|---|---|
| F1 | Fetch each page once | Up to 25 pages for the site, 10 per rival, with robots.txt and sitemap | Built |
| F2 | SEO score | Weighted page checks, 0 to 100 | Built |
| F3 | AEO score | Extraction checks, plus Claude's six-part rubric on a full run | Built |
| F4 | GEO score | Citation rate on unbranded prompts, 3 runs each, on Gemini with search | Built, needs a prompt file |
| F5 | LLMO score | Share of browsing-off answers that know the company | Built, needs a fact sheet |
| F6 | Rival benchmark | Same checks, same page types; up to 3 rivals | Built |
| F7 | 45-check vitals list | Yes, partly or no for each site | Built |
| F8 | Fix kit | Paste-ready files; unsourced facts read `TO CONFIRM` | Built |
| F9 | Report | `report.md`, dashboard and a 4-page PDF | Built |
| F10 | Skill install | Claude Code plugin | Built |
| F11 | GitHub Run workflow | Domain and rivals in, PDF out; engine only | Built |
| F12 | Slack bot | Plain-word requests, website confirmation, refusals, resend or rerun a recent report, PDF in thread and channel, local log | Built |
| F13 | Watch | Rerun every 15 days, or a stated interval | Built, only while the laptop runs |
| F14 | Hosted bot and scheduler | Works with the laptop off | Not built |
| F15 | ChatGPT, Claude and Perplexity in the panel | GEO beyond Gemini | Not built |

## 6. Scope checklist
- [x] Four layers scored
- [x] Up to 3 rivals, confirmed by a person
- [x] Fix files with before and after text
- [x] `TO CONFIRM` gate for facts
- [x] PDF, Slack, GitHub and skill entry points
- [x] Scenario harness and agent eval sets
- [ ] Hosted Slack bot and schedule
- [ ] Panel on engines other than Gemini
- [ ] JavaScript rendering
- [ ] Measured change after fixes are applied to a live site

## 7. How it works
![Architecture](architecture.png)

A request arrives by skill, GitHub or Slack. The engine fetches the pages once, scores them and writes `aggregates.json`. On a full run Claude reads only that file, adds judgements and copy, and the engine recomputes. Slack and GitHub runs skip Claude and the model calls, so they cover SEO, AEO and the checklist.

## 8. Impact
What has been observed:
- One request returns a scorecard, up to 45 checks against rivals, fix files and a PDF. A live Slack check takes about one to two minutes.
- On Adaption (run of 10 December): 44 overall, 4th of 4, 20 of 45 checks passed, and a rival already passes 17 of the rest.

What has not been measured, so no claim is made:
- Hours saved against a manual audit: `TO CONFIRM`.
- Score or citation change after applying the fixes: `TO CONFIRM` (nothing has been applied to a live site).

Measures to track next: time from request to PDF, share of Slack requests understood first time, fixes applied per report, and score change at the 14-day rerun.

## 9. Quality and risks
| Risk | What limits it today |
|---|---|
| A wrong number | Only the engine computes; unit tests and scenarios |
| An invented fact | `TO CONFIRM` gate; a person reads copy before pasting |
| Wrong company picked by name | Websites are confirmed before a run |
| A misleading comparison | Unreadable rivals are left out and named; home-page-only comparisons say so |
| Instructions hidden in web pages | Page text is judged, never followed; scores come from code |
| Secrets | Kept in `.env`, never committed; the bot has no command that reads files |
| Anyone in the channel can ask | Keep the channel private to trusted people; see the known gaps |
