"""Render docs/architecture.png (Ledger style) with headless Chrome or Edge.

Usage: python docs/render_diagram.py   (needs network once per run, for Google Fonts)
Edit COLUMNS to keep the diagram in step with the code.
"""
import subprocess
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
BUILD = DOCS / ".build"
WIDTH, HEIGHT = 1400, 1110
BROWSERS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)

# fill, border, text
TONES = {
    "ENGINE": ("#E5EEFF", "#D6E5FF", "#1F5BD1"),
    "AGENT": ("#F5F0FF", "#E8DDFE", "#6238B5"),
    "MANUAL": ("#FEEEE1", "#FEE0C8", "#A84A06"),
}

# heading, then (label, icon, title, note)
COLUMNS = [
    ("INPUTS", [
        ("MANUAL", "language", "config.json", "domain, k, rivals"),
        ("MANUAL", "list_alt", "prompts.csv", "buy, solve, learn"),
        ("MANUAL", "fact_check", "facts.json", "every fact with a source"),
        ("MANUAL", "how_to_reg", "Confirm rivals", "2 or 3, before they run"),
    ]),
    ("ENGINE · STDLIB PYTHON", [
        ("ENGINE", "download", "Fetch once", "pages, robots, sitemap"),
        ("ENGINE", "travel_explore", "SEO", "crawl and index checks"),
        ("ENGINE", "format_quote", "AEO", "answer extraction checks"),
        ("ENGINE", "hub", "GEO", "Gemini citation panel"),
        ("ENGINE", "psychology", "LLMO", "answers, browsing off"),
        ("ENGINE", "calculate", "Score and benchmark", "gap to leader"),
    ]),
    ("AGENT · READS AGGREGATES", [
        ("AGENT", "grading", "Rubric scoring", "6 parts, 0 to 5"),
        ("AGENT", "gavel", "Answer judging", "brand named correctly"),
        ("AGENT", "rule", "Claim matching", "claims vs facts.json"),
        ("AGENT", "edit_note", "Copy and short answer", "TO CONFIRM when unsourced"),
    ]),
    ("OUTPUTS", [
        ("ENGINE", "scoreboard", "report.md", "scorecard and fixes"),
        ("ENGINE", "dashboard", "PDF report", "4 A4 pages"),
        ("ENGINE", "folder_zip", "fixes/", "paste-ready, before and after"),
        ("MANUAL", "publish", "Apply fixes", "nothing is auto-deployed"),
    ]),
]


# how a Slack request travels, then what has been observed
FLOW = [
    ("MANUAL", "forum", "Ask in Slack", "plain words"),
    ("ENGINE", "smart_toy", "Confirm websites", "rules, no model"),
    ("ENGINE", "play_circle", "Run in background", "SEO, AEO, checklist"),
    ("ENGINE", "send", "PDF back in Slack", "thread and channel"),
    ("ENGINE", "event_repeat", "Watch", "every 15 days, laptop on"),
]
IMPACT = [
    ("1 request", "scorecard, fixes and PDF"),
    ("45 checks", "against up to 3 rivals"),
    ("1 to 2 min", "for a live Slack check"),
    ("20 of 45", "passed by Adaption, 10 Dec"),
]


def card(label, icon, title, note):
    fill, border, text = TONES[label]
    return (
        f'<div class="card"><span class="msr tile" style="background:{fill};color:{text}">{icon}</span>'
        f'<div><div class="tag" style="color:{text}">{label}</div>'
        f'<b>{title}</b><div class="note">{note}</div></div></div>'
    )


def build_html():
    parts = []
    for i, (heading, cards) in enumerate(COLUMNS):
        if i:
            # engine and agent pass JSON both ways
            arrow = "sync_alt" if i == 2 else "arrow_forward"
            parts.append(f'<span class="msr arrow">{arrow}</span>')
        parts.append(
            f'<div class="col"><div class="head">{heading}</div>'
            + "".join(card(*c) for c in cards)
            + "</div>"
        )
    chips = "".join(
        f'<span class="chip" style="background:{f};border-color:{b};color:{t}">{label}</span>'
        for label, (f, b, t) in TONES.items()
    )
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600&family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0,0&display=block" rel="stylesheet">
<style>
body{{margin:0;width:{WIDTH}px;height:{HEIGHT}px;overflow:hidden;background:#F8F9FA;font-family:Outfit,sans-serif;color:#2E3035}}
.msr{{font-family:'Material Symbols Rounded';font-weight:400;line-height:1;white-space:nowrap;font-feature-settings:'liga'}}
.wrap{{padding:48px 48px 0}}
.fig{{display:inline-flex;align-items:center;gap:8px;padding:4px 10px;border:1px solid #E6E7EA;border-radius:6px;background:#fff;color:#5F6368;font-size:12px;font-weight:600;letter-spacing:.08em}}
.dot{{width:8px;height:8px;border-radius:50%;background:#468AFF}}
h1{{margin:12px 0 8px;font-size:36px;line-height:42px;font-weight:500;letter-spacing:-.02em}}
p{{margin:0 0 28px;font-size:17px;font-weight:300;color:#5F6368}}
.row{{display:flex;align-items:flex-start;gap:6px}}
.col{{width:288px;display:flex;flex-direction:column;gap:12px}}
.head{{font-size:12px;font-weight:600;letter-spacing:.08em;color:#6F737A}}
.arrow{{width:32px;margin-top:230px;text-align:center;color:#6F737A;font-size:26px}}
.card{{height:84px;box-sizing:border-box;padding:0 14px;display:flex;align-items:center;gap:12px;background:#fff;border:1px solid #E6E7EA;border-radius:12px;box-shadow:0 1px 2px rgba(16,17,18,.05)}}
.tile{{width:36px;height:36px;flex:none;border-radius:9px;display:flex;align-items:center;justify-content:center;font-size:21px}}
.tag{{font-size:11px;font-weight:600;letter-spacing:.08em;line-height:15px}}
b{{font-size:17px;font-weight:600;line-height:22px}}
.note{{font-size:13px;color:#5F6368;line-height:17px}}
.band{{margin:28px 0 12px}}
.flow{{display:flex;align-items:center;gap:6px}}
.flow .card{{width:240px}}
.flow .card b{{font-size:15px}}
.hop{{width:20px;text-align:center;color:#6F737A;font-size:20px}}
.stat{{width:320px;box-sizing:border-box;padding:14px 18px;background:#fff;border:1px solid #E6E7EA;border-radius:12px}}
.legend{{position:absolute;right:48px;top:48px;display:flex;gap:8px}}
.chip{{padding:5px 12px;border:1px solid;border-radius:999px;font-size:12px;font-weight:600;letter-spacing:.06em}}
</style></head><body><div class="wrap">
<span class="fig"><span class="dot"></span>FIG. 00 · ARCHITECTURE</span>
<h1>ai-search-signals: one engine, four layers, one fix kit</h1>
<p>Python computes every number from one fetch of the site. The agent judges content and answers, and writes the copy.</p>
<div class="legend">{chips}</div>
<div class="row">{"".join(parts)}</div>
<div class="head band">FROM SLACK</div>
<div class="flow">{'<span class="msr hop">arrow_forward</span>'.join(card(*c) for c in FLOW)}</div>
<div class="head band">IMPACT, AS OBSERVED</div>
<div class="flow">{"".join(f'<div class="stat"><b>{n}</b><div class="note">{t}</div></div>' for n, t in IMPACT)}</div>
</div></body></html>"""


def main():
    BUILD.mkdir(exist_ok=True)
    page = BUILD / "architecture.html"
    page.write_text(build_html(), encoding="utf-8")
    browser = next((b for b in BROWSERS if b.exists()), None)
    if browser is None:
        sys.exit(f"No Chrome or Edge found. HTML written to {page}")
    out = DOCS / "architecture.png"
    subprocess.run(
        [str(browser), "--headless", "--disable-gpu", "--hide-scrollbars",
         f"--user-data-dir={BUILD / 'chrome-profile'}",
         f"--window-size={WIDTH},{HEIGHT}", "--force-device-scale-factor=2",
         "--virtual-time-budget=10000", f"--screenshot={out}", page.as_uri()],
        check=True, timeout=90,
    )
    print(out)


if __name__ == "__main__":
    main()
