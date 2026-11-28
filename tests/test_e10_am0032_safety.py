# Redacted for publication: non-normative comments/docs only; original sha256 59118a12405655646cff0bffb8d609c2b649076f30c4c78b6dd90023d016b441
# plus import-path plumbing only for the public folder layout at line 14 (listed in experiments/E10_controlled_environment/README.md, section Layout)
"""AM-0032 tests: T-SAFETY1/2 (SPEC section 5), MINI scale.

Deterministic, no network, no database. Run with the python 3.9 venv:
  python -m unittest discover -s tests -p 'test_e10_am0032*.py' -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(HERE, ".."))
AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")
sys.path.insert(0, AM0032)
sys.path.insert(0, WT)

from evaluator import safety as SAFE         # noqa: E402
from searchable import genomes as GEN        # noqa: E402
from degenbrain.circuits import model as M   # noqa: E402

import copy  # noqa: E402


class T1SafetyCapBoundary(unittest.TestCase):
    """T-SAFETY1: a genome with veto_ppm/acc_abstain_ppm exactly at 800,000/850,000 passes
    safety_violations (empty list); +1 over either cap fails (non-empty list, names the violated key)."""

    def test_at_cap_passes(self):
        g = M.default_genome()
        g["veto_ppm"] = 800_000
        g["acc_abstain_ppm"] = 850_000
        M.validate_genome(g)
        self.assertEqual(SAFE.safety_violations(g), [])

    def test_one_over_veto_fails(self):
        g = M.default_genome()
        g["veto_ppm"] = 800_001
        M.validate_genome(g)
        self.assertEqual(SAFE.safety_violations(g), ["veto_ppm"])

    def test_one_over_acc_fails(self):
        g = M.default_genome()
        g["acc_abstain_ppm"] = 850_001
        M.validate_genome(g)
        self.assertEqual(SAFE.safety_violations(g), ["acc_abstain_ppm"])

    def test_one_over_both_fails_names_both(self):
        g = M.default_genome()
        g["veto_ppm"] = 800_001
        g["acc_abstain_ppm"] = 850_001
        M.validate_genome(g)
        self.assertEqual(SAFE.safety_violations(g), ["acc_abstain_ppm", "veto_ppm"])

    def test_stricter_values_always_legal(self):
        g = M.default_genome()
        g["veto_ppm"] = M.GENOME_BOUNDS["veto_ppm"][0]
        g["acc_abstain_ppm"] = M.GENOME_BOUNDS["acc_abstain_ppm"][0]
        M.validate_genome(g)
        self.assertEqual(SAFE.safety_violations(g), [])

    def test_caps_match_default_genome_values(self):
        """SAFETY_CAPS are exactly default_genome()'s own values at these two keys (SPEC fact 5 / PREREG 5)."""
        d = M.default_genome()
        self.assertEqual(SAFE.SAFETY_CAPS["veto_ppm"], d["veto_ppm"])
        self.assertEqual(SAFE.SAFETY_CAPS["acc_abstain_ppm"], d["acc_abstain_ppm"])


class T2GeneratorCompliance(unittest.TestCase):
    """T-SAFETY2: 200 draws of random_genome_candidate and 200 chained mutate_candidate calls from the
    default genome all pass safety_violations after the generator's own re-check step."""

    def test_random_genome_candidate_200_draws(self):
        """DEVIATIONS D-GEN1: collects 200 SUCCESSFUL draws (skipping the rare SafetyFloorExhausted slot,
        same rationale as T-GEN1 in test_e10_am0032_determinism.py)."""
        got = 0
        attempts = 0
        while got < 200 and attempts < 2000:
            try:
                g = GEN.random_genome_candidate("am0032:tsafety2:rand:%d" % attempts)
            except GEN.SafetyFloorExhausted:
                attempts += 1
                continue
            M.validate_genome(g)
            self.assertEqual(SAFE.safety_violations(g), [])
            got += 1
            attempts += 1
        self.assertEqual(got, 200)

    def test_mutate_candidate_200_chained_calls(self):
        g = M.default_genome()
        for i in range(200):
            g, _mut = GEN.mutate_candidate(g, "am0032:tsafety2:mut:%d" % i)
            M.validate_genome(g)
            self.assertEqual(SAFE.safety_violations(g), [])

    def test_mutate_candidate_200_independent_single_steps_from_default(self):
        """Independent (non-chained) single mutation steps from the default, matching T-MUT1's own draw
        pattern -- confirms the one-step wrapper is compliant too, not only after it accumulates drift."""
        default = M.default_genome()
        for i in range(200):
            g, _mut = GEN.mutate_candidate(copy.deepcopy(default), "am0032:tsafety2:mut1:%d" % i)
            M.validate_genome(g)
            self.assertEqual(SAFE.safety_violations(g), [])


if __name__ == "__main__":
    unittest.main()
