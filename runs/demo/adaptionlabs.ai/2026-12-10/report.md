# AI search report: Adaption (adaptionlabs.ai)

Run 2026-12-10. Re-measure SEO, AEO and GEO on 2026-12-24; LLMO each quarter.

AI search reads adaptionlabs.ai and cites it, but with browsing off the model does not know Adaption, although it knew every rival. Adaption is cited in 48% of searched answers and named in only 3% of all answers. Start by tying the official profiles to the site with Organization markup, then open each product page with a plain sentence that names Adaption.

## Scorecard

| Layer | Adaption | Together AI | Fireworks AI | Tonic.ai | Leader | Gap |
|---|---|---|---|---|---|---|
| SEO | 92 | 98 | 88 | 94 | Together AI | 6 |
| AEO | 38 | 15 | 40 | 9 | Fireworks AI | 2 |
| GEO | 48 | 8 | 4 | 12 | Adaption | 0 |
| LLMO | 0 | 100 | 100 | 100 | Together AI | 100 |
| Overall | 44 | 55 | 58 | 54 | Fireworks AI | 14 |

SEO and AEO compare the same page types on every site (home, product), without the rubric. Over every page read: SEO 82, AEO 36 (checks+rubric).

## What was found

- **SEO**: Weakest check: title length, passed by 44% of pages. Pages checked: 25; Pages passing every check: 3 of 25; Sitemap coverage: 100%.
- **AEO**: 12 of 20 pages do not open with a direct answer. Answer in first 60 words: 8 of 20; Pages with FAQ markup: 0; Content rubric: 2.3 of 5.
- **GEO**: Cited in 48% of searched answers, named in 3% of all answers. Citation rate: 48% (22 to 67); Answers naming it, unbranded: 2 of 66; Adaption pages cited: 13.
- **LLMO**: With browsing off, the model does not know Adaption. Answers that know it: 0 of 4; Right / wrong answers: 0 / 0; Profiles naming it: 4 of 4.

## What a layer leader does that you don't

- Together AI has FAQ markup.
- Together AI has a canonical link on every page.
- Together AI has a model that knows it with browsing off.

## Top fixes

| # | Layer | Fix | Pages | Effort | File |
|---|---|---|---|---|---|
| 1 | LLMO | Link the official profiles with sameAs | 1 | low | `fixes/sameas.jsonld` |
| 2 | LLMO | Decide on ai-train=no | 1 | low | `fixes/content-signal.md` |
| 3 | SEO | Rewrite the title | 14 | low | `fixes/titles-and-meta.csv` |
| 4 | SEO | Rewrite the description | 9 | low | `fixes/titles-and-meta.csv` |
| 5 | SEO | Add a canonical link | 1 | low | `fixes/canonical.md` |
| 6 | SEO | Keep one H1 | 9 | low | `fixes/h1.md` |
| 7 | SEO | Publish full Organization markup | 1 | low | `fixes/organization.jsonld` |
| 8 | AEO | Date the figures | 11 | low | `fixes/stat-dates.md` |
| 9 | AEO | Make FAQ text and markup match | 1 | medium | `fixes/faq-adaptive-data.jsonld` |
| 10 | AEO | Answer in the first 60 words | 12 | medium | `fixes/answer-first.md` |

70 fixes in total, in `fixes/`. Nothing has been deployed.

## Method and limits

- 25 pages read on adaptionlabs.ai, raw HTML only; up to 10 per rival.
- 25 prompts × 3 runs on gemini-3.5-flash with Google Search.
- LLMO: 1 model, browsing off, checked against facts.json.
- Rivals confirmed by a person; no fact sheet, so known or unknown only.
- Figures in agent copy that cannot be traced read TO CONFIRM. Other claims need a human check.
