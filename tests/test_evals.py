import unittest

from engine import score
from tests.evals import run_evals


class EvalScoringTest(unittest.TestCase):
    def test_each_set_has_12_labelled_cases(self):
        for name in run_evals.SETS:
            cases = run_evals.load(name)["cases"]
            self.assertEqual(len(cases), 12, name)
            self.assertEqual(len({c["id"] for c in cases}), 12, name)
            self.assertTrue(all("expected" in c for c in cases), name)

    def test_pass_rules(self):
        self.assertTrue(run_evals.passes("geo_judging", "correct", "correct"))
        self.assertFalse(run_evals.passes("geo_judging", "correct", None))
        right = {"known": True, "claims": [{"claim": "c", "verdict": "supported"}]}
        self.assertTrue(run_evals.passes("llmo_claims", "right", right))
        self.assertFalse(run_evals.passes("llmo_claims", "wrong", right))
        expected = dict.fromkeys(score.RUBRIC_PARTS, 3)
        self.assertTrue(run_evals.passes("aeo_rubric", expected, dict.fromkeys(score.RUBRIC_PARTS, 4)))
        self.assertFalse(run_evals.passes("aeo_rubric", expected, {**expected, "depth": 5}))

    def test_cases_shown_to_the_agent_carry_no_labels(self):
        for name in run_evals.SETS:
            self.assertNotIn("expected", str(run_evals.questions(name)))


if __name__ == "__main__":
    unittest.main()
