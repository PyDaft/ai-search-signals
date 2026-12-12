import unittest

from tests.scenarios import run


class ScenarioTest(unittest.TestCase):
    def test_every_documented_scenario_passes(self):
        failed = [f"{ident} {what}: {problems}" for ident, _, what, _, problems in run.results() if problems]
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()
