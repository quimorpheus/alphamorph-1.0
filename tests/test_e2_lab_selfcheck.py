"""E2: the strategy lab's self-validation: a planted edge is found, an all-losing world yields no promotion (python -m degenbrain.lab synth-check)."""
import contextlib
import io
import json
import types
import unittest

from degenbrain.lab import __main__ as labmain


class SynthCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            labmain.cmd_synth_check(types.SimpleNamespace(seed=1, pop=24, gens=6))
        cls.out = json.loads(buf.getvalue())

    def test_positive_control_planted_edge_is_promoted_with_positive_interval(self):
        p = self.out["planted"]
        self.assertGreaterEqual(len(p["promoted"]), 1)
        self.assertGreater(p["holdout_value_per_opp_micro_eth"]["ci95"][0], 0)

    def test_negative_control_null_world_promotes_nothing(self):
        self.assertEqual(self.out["null"]["promoted"], [])

    def test_limits_are_one_seed(self):
        """Documented limit: one seed only (a 200-seed false-positive rate is future work D0, see CLAIMS.md)."""
        self.assertEqual(sorted(self.out), ["null", "planted"])


if __name__ == "__main__":
    unittest.main()
