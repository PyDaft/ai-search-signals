# What it can and cannot do

## Can
- [x] Check a public website's SEO and AEO from its raw HTML, robots.txt and sitemap
- [x] Compare it with up to 3 rivals on the same page types
- [x] Score 45 vitals checks, yes, partly or no
- [x] Measure citations on Gemini with Google Search (GEO), given a prompt file and a key
- [x] Measure whether the model knows the company (LLMO), given a fact sheet and a key
- [x] Write fix files with before and after text
- [x] Make a 4-page PDF named `Brand_AEO_GEO_SEO_report_<date>.pdf`
- [x] Take a request in Slack in everyday words and ask what it needs
- [x] Look up a company's website by name and ask you to confirm it
- [x] Rerun a watched site every 15 days while the listener runs
- [x] Say when a site was last run, and offer to send that report or run it again
- [x] Log each Slack request and delivery on your machine
- [x] Run from GitHub's Run workflow button, engine only

## Cannot, or will not
- [ ] **Change any live website.** Fixes are files a person applies.
- [ ] **Invent a fact, price, count or date.** It writes `TO CONFIRM`.
- [ ] **Do a competitor, market, pricing or revenue analysis.** The bot says it can't.
- [ ] **Answer general questions, write posts or send messages elsewhere.** The bot says it can't.
- [ ] **Show secrets or files.** No command reads them.
- [ ] **Check IP addresses or local machine addresses.** Refused.
- [ ] **Pick rivals on its own.** A person names or confirms them.
- [ ] Render JavaScript. A page empty without it is flagged, not read.
- [ ] **Get past bot protection.** A protected site is named, with the reason, before the run and in the PDF.
- [ ] Run GEO or LLMO from Slack or GitHub
- [ ] Measure ChatGPT, Claude or Perplexity answers
- [ ] Track Google AI Overviews, Search Console or Bing Webmaster data
- [ ] Run when the laptop is off (Slack and watch)

## Known gaps
- The bot matches words, not meaning. Unusual phrasing gets the "sorry" reply.
- Name lookup tries `.com`, `.ai` and `.io` only, so check the proposal before saying yes.
- A public domain that points to a private network address is not blocked. Keep the channel to trusted people.
- A rival crawl reads 10 pages, so a comparison can rest on few pages.
