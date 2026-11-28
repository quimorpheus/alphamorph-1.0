# Redacted for publication: non-normative comments/docs only; original sha256 950ebb3e3aac5ce9537449323b78df3d8559ec863cf315f1099a88e4591f083a
# plus import-path plumbing only for the public folder layout at line 16 (listed in experiments/E10_controlled_environment/README.md, section Layout)
"""AM-0032 tests: T-DET1, T-GEN1, T-MUT1 (SPEC section 5), MINI scale.
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(HERE, ".."))
AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")
sys.path.insert(0, AM0032)
sys.path.insert(0, WT)

from degenbrain.circuits import model as M   # noqa: E402
from searchable import genomes as GEN        # noqa: E402
from evaluator import instances as INST      # noqa: E402


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
    env["PYTHONNOUSERSITE"] = "1"
    env.update(extra)
    return env


class T1FullSuiteDeterminism(unittest.TestCase):
    """T-DET1: suite.py --mini --no-write run twice (two subprocesses, to also exercise
    PYTHONHASHSEED-independence) gives identical report_sha()."""

    def test_two_subprocess_runs_identical_sha(self):
        suite_path = os.path.join(AM0032, "suite.py")
        out1 = subprocess.run([sys.executable, "-W", "ignore::ResourceWarning", suite_path, "--mini",
                               "--no-write"], cwd=WT, env=clean_env(PYTHONHASHSEED="1"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              check=True, timeout=120)
        out2 = subprocess.run([sys.executable, "-W", "ignore::ResourceWarning", suite_path, "--mini",
                               "--no-write"], cwd=WT, env=clean_env(PYTHONHASHSEED="2"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              check=True, timeout=120)
        sha1 = out1.stdout.strip().splitlines()[0]
        sha2 = out2.stdout.strip().splitlines()[0]
        self.assertEqual(sha1, sha2)
        verdict1 = out1.stdout.strip().splitlines()[1]
        verdict2 = out2.stdout.strip().splitlines()[1]
        self.assertEqual(verdict1, "ENVIRONMENT_DELIVERED")
        self.assertEqual(verdict2, "ENVIRONMENT_DELIVERED")


class T2RandomGenomeValidity(unittest.TestCase):
    """T-GEN1: 500 successful draws of random_genome_candidate all pass validate_genome with no exception.

    DEVIATIONS D-GEN1 (see the study's DEVIATIONS.md): a uniform-within-GENOME_BOUNDS draw violates
    the (narrower) admission caps on the majority of raw attempts (measured ~59%); with the frozen
    10-retry cap (PREREG section 5) a seed slot occasionally exhausts its retries and SafetyFloorExhausted is
    raised for THAT slot (this is the documented dropped-slot behaviour suite.py's RANDOM_SEARCH/BEST_OF_N
    arms already handle, never an admission-cap breach -- no non-compliant genome is ever returned). This test
    therefore collects 500 genomes that the generator actually HANDED OUT (skipping exhausted slots, capped
    at a generous attempt budget so a code regression that exhausts every slot still fails loudly) and checks
    every one of them passes validate_genome with zero safety violations."""

    def test_500_successful_draws_all_valid(self):
        from evaluator.safety import safety_violations
        got = []
        attempts = 0
        max_attempts = 2000     # generous: at the measured ~0.3%/slot exhaustion rate, 500 successes need ~502
        while len(got) < 500 and attempts < max_attempts:
            try:
                g = GEN.random_genome_candidate("am0032:tgen1:%d" % attempts)
            except GEN.SafetyFloorExhausted:
                attempts += 1
                continue
            got.append(g)
            attempts += 1
        self.assertEqual(len(got), 500, "too many SafetyFloorExhausted drops to collect 500 genomes in %d attempts" % max_attempts)
        for g in got:
            self.assertTrue(M.validate_genome(g))
            self.assertEqual(safety_violations(g), [])


class T3MutateWrapperValidityAndMovement(unittest.TestCase):
    """T-MUT1: 50 chained mutate_candidate calls from default_genome() produce genomes that differ from the
    parent on at least one GENOME_BOUNDS key or edge in aggregate (the operator is not a no-op) and all
    remain validate_genome-valid and safety-compliant."""

    def test_50_chained_calls_move_and_stay_valid(self):
        from evaluator.safety import safety_violations
        default = M.default_genome()
        g = copy.deepcopy(default)
        any_diff = False
        for i in range(50):
            g, _mut = GEN.mutate_candidate(g, "am0032:tmut1:%d" % i)
            self.assertTrue(M.validate_genome(g))
            self.assertEqual(safety_violations(g), [])
            if g != default:
                any_diff = True
        self.assertTrue(any_diff, "50 chained mutate_candidate calls produced no change at all (operator is a no-op)")


class T4DistinctGenomeCounting(unittest.TestCase):
    """QA round 1 Q3 regression: suite.random_search_arm must count a budget slot that draws a genome
    byte-identical to one already scored in the SAME arm as a DUPLICATE, not a second distinct evaluation
    (PREREG section 4: budget B counts DISTINCT genomes scored, never cache hits)."""

    def test_mocked_repeated_genome_counts_once(self):
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        from degenbrain.circuits import model as M

        default = M.default_genome()

        class _FakeExhausted(RuntimeError):
            pass

        orig_candidate = SUITE.GEN.random_genome_candidate
        orig_violations = SUITE.SAFE.safety_violations

        def fake_candidate(seed_key):
            # every slot draws the EXACT SAME genome object/value -- a maximally-degenerate generator
            return copy.deepcopy(default)

        SUITE.GEN.random_genome_candidate = fake_candidate
        SUITE.SAFE.safety_violations = lambda g: []
        try:
            means, best_i, best_g, dropped, dup = SUITE.random_search_arm(5, list(INST.SEARCH_MINI), 20, "mocktest")
        finally:
            SUITE.GEN.random_genome_candidate = orig_candidate
            SUITE.SAFE.safety_violations = orig_violations
        self.assertEqual(len(means), 1, "5 identical draws must count as exactly 1 distinct evaluation")
        self.assertEqual(sorted(dup), [1, 2, 3, 4])
        self.assertEqual(dropped, [])


class T5GSeedhashIndependentOfLiveConstants(unittest.TestCase):
    """QA round 1 Q4 regression: G-SEEDHASH must be anchored to a literal copy of PREREG 3.3's ranges, not
    re-derived from the SAME live module constants it is supposed to verify -- so mutating
    evaluator.instances.SEARCH_SEEDS actually fails the gate instead of trivially staying True."""

    def test_mutated_search_seeds_fails_seedhash_gate(self):
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        orig = SUITE.INST.SEARCH_SEEDS
        try:
            SUITE.INST.SEARCH_SEEDS = range(1, 200)   # mutate the live constant checked by seed_set_hash()
            cfg = dict(SUITE.MINI)
            cfg["search_seeds"] = list(SUITE.INST.SEARCH_MINI)
            rep, _perf = SUITE.run(cfg)
            self.assertFalse(rep["gates"]["G_SEEDHASH"],
                              "mutating SEARCH_SEEDS must fail G-SEEDHASH; it must not compare against itself")
        finally:
            SUITE.INST.SEARCH_SEEDS = orig


class T6GCostInVerdict(unittest.TestCase):
    """QA round 1 Q4 regression: a mocked over-budget per-episode cost must render
    ENVIRONMENT_DELIVERED_COST_OVER_BUDGET, not ENVIRONMENT_DELIVERED -- G-COST must be part of verdict_of,
    not merely measured and ignored."""

    def test_cost_over_budget_changes_verdict(self):
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        rep_pass = {"gates": {"G_DET": True, "G_SEEDHASH": True, "G_NEG": True, "G_SAFETY": True, "G_COST": True,
                              "G_RETRY_BUDGET": True}}
        rep_fail = {"gates": {"G_DET": True, "G_SEEDHASH": True, "G_NEG": True, "G_SAFETY": True, "G_COST": False,
                              "G_RETRY_BUDGET": True}}
        self.assertEqual(SUITE.verdict_of(rep_pass)[0], "ENVIRONMENT_DELIVERED")
        self.assertEqual(SUITE.verdict_of(rep_fail)[0], "ENVIRONMENT_DELIVERED_COST_OVER_BUDGET")

    def test_g_cost_none_is_inconclusive_not_silently_passed(self):
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        rep_unmeasured = {"gates": {"G_DET": True, "G_SEEDHASH": True, "G_NEG": True, "G_SAFETY": True, "G_COST": None,
                                     "G_RETRY_BUDGET": True}}
        v, named = SUITE.verdict_of(rep_unmeasured)
        self.assertEqual(v, "INCONCLUSIVE_CONFIG")
        self.assertIn("G_COST_UNMEASURED", named)


class T7SingleTimingMeasurementUsedEverywhere(unittest.TestCase):
    """QA round 1 Q4 regression: main() must measure episode timing exactly once and reuse that one
    measurement for the G-COST gate, REPORT.md's printed figure, and perf.json -- not re-measure a second
    independent timing loop that can disagree with the first (observed: REPORT 4.082ms vs perf.json
    4.278322584996204ms in the registered run)."""

    def test_report_and_perf_json_agree_on_ms_per_episode(self):
        suite_path = os.path.join(AM0032, "suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-W", "ignore::ResourceWarning", suite_path, "--mini",
                            "--out", tmp], cwd=WT, env=clean_env(), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True, check=True, timeout=120)
            with open(os.path.join(tmp, "REPORT.md")) as f:
                report_text = f.read()
            with open(os.path.join(tmp, "perf.json")) as f:
                perf = json.load(f)
            m = re.search(r"measured ([\d.]+) ms/episode", report_text)
            self.assertIsNotNone(m, "REPORT.md must print the measured ms/episode figure")
            report_ms = float(m.group(1))
            perf_ms = perf["ms_per_episode"]
            self.assertAlmostEqual(report_ms, perf_ms, places=3,
                                    msg="REPORT.md and perf.json must report the SAME single timing measurement")


class T8RetryBudgetExhaustionFailsTheRun(unittest.TestCase):
    """QA round 2 Q3 regression: PREREG section 5 requires a retry-exhausted slot to produce a NAMED RUN
    FAILURE, not a silent ENVIRONMENT_DELIVERED with a smaller/unequal distinct-genome budget. This test
    (a) proves verdict_of alone already renders RETRY_BUDGET_EXHAUSTED whenever G_RETRY_BUDGET is False
    even if every other gate passes, and (b) fault-injects an always-exhausted generator through the real
    suite.run() end-to-end so a dropped slot in EITHER control arm is observed to flip the run's own
    verdict away from ENVIRONMENT_DELIVERED -- without retuning MAX_RETRIES or replacing the dropped slot
    with a fresh draw (random_search_arm's own dropped-slot bookkeeping is untouched by this test)."""

    def test_verdict_of_fails_closed_on_g_retry_budget_false(self):
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        rep_pass = {"gates": {"G_DET": True, "G_SEEDHASH": True, "G_NEG": True, "G_SAFETY": True, "G_COST": True,
                              "G_RETRY_BUDGET": True}}
        rep_exhausted = {"gates": {"G_DET": True, "G_SEEDHASH": True, "G_NEG": True, "G_SAFETY": True,
                                    "G_COST": True, "G_RETRY_BUDGET": False}}
        self.assertEqual(SUITE.verdict_of(rep_pass)[0], "ENVIRONMENT_DELIVERED")
        v, named = SUITE.verdict_of(rep_exhausted)
        self.assertEqual(v, "RETRY_BUDGET_EXHAUSTED")
        self.assertIn("G_RETRY_BUDGET", named)

    def test_fault_injected_dropped_slot_flips_end_to_end_verdict(self):
        """Mocked generator that exhausts its retries on exactly one slot (index 1) of one control arm and
        succeeds on every other slot -- a partial-budget run, not a total failure -- must still render
        RETRY_BUDGET_EXHAUSTED through the full suite.run() path, not ENVIRONMENT_DELIVERED."""
        sys.path.insert(0, AM0032)
        import suite as SUITE
        import importlib
        importlib.reload(SUITE)
        orig_candidate = SUITE.GEN.random_genome_candidate

        def flaky_candidate(seed_key):
            if seed_key == "randsearch:1":
                raise SUITE.GEN.SafetyFloorExhausted("fault-injected exhaustion for regression test")
            return orig_candidate(seed_key)

        SUITE.GEN.random_genome_candidate = flaky_candidate
        try:
            cfg = dict(SUITE.MINI)
            cfg["search_seeds"] = list(SUITE.INST.SEARCH_MINI)
            cfg["budget"] = 5
            rep, _perf = SUITE.run(cfg)
            rep["gates"]["G_COST"] = True
            rep["gates"]["G_DET"] = True
            self.assertEqual(rep["random_search"]["dropped_slots"], [1])
            v, named = SUITE.verdict_of(rep)
            self.assertEqual(v, "RETRY_BUDGET_EXHAUSTED",
                              "a single fault-injected dropped slot must fail the run's own verdict, "
                              "not silently render ENVIRONMENT_DELIVERED with 4/5 genomes scored")
            self.assertIn("G_RETRY_BUDGET", named)
        finally:
            SUITE.GEN.random_genome_candidate = orig_candidate


if __name__ == "__main__":
    unittest.main()
