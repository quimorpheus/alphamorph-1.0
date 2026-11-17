"""E4: the many-seed search-control rows are reproducible (seed 1, planted and null worlds) and the stored summary is
internally consistent with the stored rows."""
import importlib.util
import json
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("run_e4", os.path.join(ROOT, "experiments", "E4_search_controls", "run_e4.py"))
e4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e4)
with open(os.path.join(ROOT, "experiments", "E4_search_controls", "expected_e4_seeds1-50.json")) as f:
    REF = json.load(f)


class TestE4SearchControls(unittest.TestCase):
    def _ref(self, world, seed):
        return next(r for r in REF["rows"] if r["world"] == world and r["seed"] == seed)

    def test_planted_seed1_reproduces_and_matches_e2(self):
        row = e4.run_one(("planted", 1))
        self.assertEqual(json.dumps(row, sort_keys=True), json.dumps(self._ref("planted", 1), sort_keys=True))
        with open(os.path.join(ROOT, "experiments", "E2_lab_selfcheck", "expected_e2_seed1.json")) as f:
            e2 = json.load(f)["planted"]
        self.assertEqual(row["evolution"]["promoted"], len(e2["promoted"]))
        self.assertAlmostEqual(row["evolution"]["holdout"]["mean_micro_eth"], e2["holdout_value_per_opp_micro_eth"]["mean"], places=5)

    def test_null_seed1_reproduces(self):
        row = e4.run_one(("null", 1))
        self.assertEqual(json.dumps(row, sort_keys=True), json.dumps(self._ref("null", 1), sort_keys=True))

    def test_equal_budget(self):
        for r in REF["rows"]:
            self.assertEqual(r["evolution"]["distinct_evaluated"], r["random"]["distinct_evaluated"], (r["world"], r["seed"]))

    def test_summary_recomputes_from_rows(self):
        self.assertEqual(json.dumps(e4.summarise(REF["rows"]), sort_keys=True), json.dumps(REF["summary"], sort_keys=True))
        self.assertEqual(REF["summary"]["null"]["evolution"]["seeds_with_promotion"], 0)
        self.assertEqual(REF["summary"]["null"]["random"]["seeds_with_promotion"], 0)

    def test_wilson_and_sign_test(self):
        self.assertEqual(e4.wilson(0, 50), [0.0, 0.071348])
        self.assertEqual(e4.sign_test(5, 5), 1.0)
        self.assertAlmostEqual(e4.sign_test(10, 0), 2 / 1024, places=6)


if __name__ == "__main__":
    unittest.main()
