"""Run every scenario and print the pass rate.   python -m tests.scenarios.run [--write]

--write puts the results table into docs/TEST_SCENARIOS.md. No network, no model calls.
"""
import datetime
import json
import sys
import tempfile
from pathlib import Path

from engine import cli, slack

HERE = Path(__file__).parent
DEMO = "adaptionlabs.ai"


def load(name):
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def conversation(case, world):
    said, ran = [], []

    class Chat:
        def say(self, text, thread=None):
            said.append(text)
            return f"9.{len(said)}"

        def upload(self, path, comment, thread=None):
            pass

    def check(site, rivals, fresh=False):
        ran.append([site, rivals, fresh])
        if site.startswith("down."):
            raise RuntimeError("could not reach the site")
        return "report.pdf", "scores"

    memory = slack.Memory(known=world["known"], last=world["last"])
    memory.lookup = lambda name: world["lookup"].get(name, [])
    memory.ran = dict(case.get("ran", {}))
    problems = []
    for number, turn in enumerate(case["turns"], 1):
        before = len(said)
        extra = {k: turn[k] for k in ("bot_id", "subtype") if k in turn}
        slack.handle(Chat(), {"ts": f"{number}.0", "user": turn.get("user", "U1"), "text": turn["say"], **extra},
                     check, DEMO, memory, today=datetime.date(2026, 12, 12))
        reply = "\n".join(said[before:])
        problems += [f"'{turn['say']}' did not say '{want}'" for want in turn.get("expect", []) if want not in reply]
    if ran != case["runs"]:
        problems.append(f"ran {ran}, expected {case['runs']}")
    return problems


def website(case):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)

        def build(name, files):
            (root / name).mkdir()
            for file, text in files.items():
                (root / name / file).write_text(text, encoding="utf-8")
            return str(root / name)

        config = {"domain": "acme.test", "fixture_dir": build("acme.test", case["site"]), "pdf": False,
                  "runs_dir": str(root / "runs"), "engines": [],
                  "competitors": [{"domain": d, "fixture_dir": build(d, f)} for d, f in case["rivals"].items()]}
        (root / "config.json").write_text(json.dumps(config), encoding="utf-8")
        want = case["expect"]
        try:
            run_dir = cli.run(root / "config.json", "2026-12-12")
        except Exception as error:
            return [] if want.get("run_fails") else [f"the run stopped: {type(error).__name__}"]
        data = json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8"))
        problems = ["the run finished instead of stopping"] if want.get("run_fails") else []
        if want.get("seo_scored") and data["seo"]["score"] is None:
            problems.append("no SEO score")
        if "left_out" in want:
            failed = list((data["benchmark"] or {}).get("failed", {}))
            if failed != want["left_out"]:
                problems.append(f"left out {failed}, expected {want['left_out']}")
        if want.get("unreadable_flag") and not data.get("unreadable"):
            problems.append("nothing says the site cannot be read")
        if "check_fails" in want and all(p["checks"].get(want["check_fails"], True) for p in data["seo"]["pages"]):
            problems.append(f"the {want['check_fails']} check passed")
        if "seo_below" in want and not data["seo"]["score"] < want["seo_below"]:
            problems.append(f"SEO scored {data['seo']['score']}")
        if want.get("to_confirm"):
            org = (run_dir / "fixes" / "organization.jsonld").read_text(encoding="utf-8")
            if "TO CONFIRM" not in org:
                problems.append("a fact was filled in without a source")
        return problems


def results():
    """[(id, group, what, typed, problems)]"""
    world = load("conversations")
    rows = [(c["id"], c["group"], c["what"], " / ".join(t["say"] for t in c["turns"]), conversation(c, world))
            for c in world["cases"]]
    return rows + [(c["id"], "Websites", c["what"], "", website(c)) for c in load("sites")["cases"]]


def table(rows):
    lines = [f"{sum(not r[4] for r in rows)} of {len(rows)} scenarios pass.", "",
             "| ID | Group | Scenario | What is typed | Result |", "|---|---|---|---|---|"]
    for ident, group, what, typed, problems in rows:
        typed = typed.replace("|", "\\|").replace("<", "&lt;")
        lines.append(f"| {ident} | {group} | {what} | {typed} | {'Pass' if not problems else 'FAIL'} |")
    return "\n".join(lines)


def main():
    rows = results()
    for ident, _, what, typed, problems in rows:
        if problems:
            print(f"FAIL {ident} {what} [{typed}]: {'; '.join(problems)}")
    print(f"{sum(not r[4] for r in rows)} of {len(rows)} scenarios pass")
    if "--write" in sys.argv:
        doc = Path("docs/TEST_SCENARIOS.md")
        head = doc.read_text(encoding="utf-8").split("<!-- results -->")[0]
        doc.write_text(f"{head}<!-- results -->\n\n{table(rows)}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
