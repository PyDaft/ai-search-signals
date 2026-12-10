"""Score the agent's judgements against the labels.

  python -m tests.evals.run_evals --questions geo_judging   print the cases without labels
  python -m tests.evals.run_evals                           pass rate for every set with answers

The agent writes tests/evals/answers/<set>.json as {case id: judgement}, in the shapes SKILL.md gives.
"""
import argparse
import json
from pathlib import Path

from engine import llmo

HERE = Path(__file__).resolve().parent
SETS = ("geo_judging", "llmo_claims", "aeo_rubric")


def load(name):
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def questions(name):
    data = load(name)
    data["cases"] = [{k: v for k, v in case.items() if k != "expected"} for case in data["cases"]]
    return data


def passes(name, expected, answer):
    if answer is None:
        return False
    if name == "llmo_claims":
        return llmo.bucket(answer) == expected
    if name == "aeo_rubric":  # a point either way is the same reading
        return set(answer) == set(expected) and all(abs(answer[k] - v) <= 1 for k, v in expected.items())
    return answer == expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", choices=SETS)
    args = parser.parse_args()
    if args.questions:
        print(json.dumps(questions(args.questions), indent=2))
        return
    for name in SETS:
        file = HERE / "answers" / f"{name}.json"
        if not file.is_file():
            print(f"{name}: not run (no answers/{name}.json)")
            continue
        answers = json.loads(file.read_text(encoding="utf-8"))
        cases = load(name)["cases"]
        failed = [c["id"] for c in cases if not passes(name, c["expected"], answers.get(c["id"]))]
        print(f"{name}: {len(cases) - len(failed)}/{len(cases)} passed"
              + (f" (failed: {', '.join(failed)})" if failed else ""))


if __name__ == "__main__":
    main()
