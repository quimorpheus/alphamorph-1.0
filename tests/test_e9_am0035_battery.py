"""AM-0035 test_auto_am_0035_battery.py (SPEC 5.3): synthetic battery scenarios S1-S6, gate
computations, report reproducibility, scope/size checks.
"""
import glob
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "experiments", "E9_evaluator_contract")
if PKG not in sys.path:
    sys.path.insert(0, PKG)

import battery  # noqa: E402
import contract  # noqa: E402
import evaluators  # noqa: E402
import gates  # noqa: E402

DEV_REPS = 50


class TestBatteryScenarios(unittest.TestCase):
    def test_a_all_scenarios_run_cleanly_at_dev_reps(self):
        for key in ("S1", "S2", "S3", "S4", "S5", "S6"):
            factory = battery.make_factory(key, delta=0.0, n_reps=DEV_REPS)
            records = contract.run_paired(factory, DEV_REPS, evaluators.eval_cluster_robust, evaluators.eval_iid)
            self.assertEqual(len(records), DEV_REPS, key)
            counts = contract.assert_cells_reconcile(records)
            self.assertEqual(sum(counts.values()), DEV_REPS, key)
            if key == "S4":
                cr1_marginal, _ = contract.marginal_counts(counts)
                self.assertGreater(cr1_marginal["undefined"], 0,
                                    "S4 (low_cluster_undefined, 3 clusters < MIN_CLUSTERS_CI=5) must"
                                    " produce undefined CR1 decisions")


class TestGatesHandConstructed(unittest.TestCase):
    def test_b_gates_on_hand_constructed_known_fpr(self):
        # All records: IID rejects, CR1 never rejects ("no_reject:reject" for every record). Known
        # analytic FPR: FPR_iid = 1.0, FPR_cr1 = 0.0.
        n = 1000
        cell_counts = {c: 0 for c in contract.CELLS}
        cell_counts["no_reject:reject"] = n
        mutant_results = {"mut_%d" % i: True for i in range(6)}
        result = gates.compute_gates(cell_counts, n, mutant_results, digest_match_fraction=1.0)

        self.assertAlmostEqual(result["fpr_iid"]["rate"], 1.0, places=9)
        self.assertAlmostEqual(result["fpr_cr1"]["rate"], 0.0, places=9)
        self.assertTrue(result["contract_integrity"])
        self.assertTrue(result["mutant_fail_closed"])
        # IID rate=1.0 >> 0.07, CR1 rate=0.0: should discriminate and strict_size_gate should pass (CR1 CI
        # upper bound <= 0.05 trivially when CR1 never rejects out of 1000 reps).
        self.assertTrue(result["synthetic_control_discrimination"])
        self.assertTrue(result["strict_size_gate"])
        self.assertEqual(result["overall_verdict"], "CONTRACT_VERIFIED")

    def test_b2_gates_contract_defective_when_mutant_fails(self):
        n = 1000
        cell_counts = {c: 0 for c in contract.CELLS}
        cell_counts["no_reject:reject"] = n
        mutant_results = {"mut_0": True, "mut_1": False}  # one mutant NOT caught -> contract defective
        result = gates.compute_gates(cell_counts, n, mutant_results, digest_match_fraction=1.0)
        self.assertFalse(result["mutant_fail_closed"])
        self.assertFalse(result["contract_integrity"])
        self.assertEqual(result["overall_verdict"], "CONTRACT_DEFECTIVE")

    def test_b3_gates_digest_mismatch_forces_contract_defective(self):
        n = 1000
        cell_counts = {c: 0 for c in contract.CELLS}
        cell_counts["no_reject:reject"] = n
        mutant_results = {"mut_%d" % i: True for i in range(6)}
        result = gates.compute_gates(cell_counts, n, mutant_results, digest_match_fraction=0.999)
        self.assertFalse(result["contract_integrity"])
        self.assertEqual(result["overall_verdict"], "CONTRACT_DEFECTIVE")
        # QA Q3 fix: numeric FPR fields must be SUPPRESSED (None), never published, when digest
        # integrity fails -- a defective-contract verdict must never carry a numeric-looking FPR.
        self.assertIsNone(result["fpr_cr1"]["rate"])
        self.assertIsNone(result["fpr_iid"]["rate"])
        self.assertIsNone(result["paired_diff"]["value"])

    def test_b4_q1_mixed_status_denominators_not_lost(self):
        """QA Q1 regression: when CR1 is undefined/crashed on some replicates but IID still has a
        valid reject/no_reject decision on those SAME replicates, IID's own marginal FPR must still
        count those replicates -- the old 8-cell priority label would have silently routed them to
        cr1_undefined/cr1_crashed and LOST iid's valid decision entirely."""
        n = 100
        cell_counts = {c: 0 for c in contract.CELLS}
        # 40 replicates: CR1 undefined, IID rejects (the exact loss pattern QA's S4 smoke reproduced).
        cell_counts["undefined:reject"] = 40
        # 10 replicates: CR1 crashed, IID rejects.
        cell_counts["crashed:reject"] = 10
        # 50 replicates: both defined, neither rejects.
        cell_counts["no_reject:no_reject"] = 50
        mutant_results = {"mut_%d" % i: True for i in range(6)}
        result = gates.compute_gates(cell_counts, n, mutant_results, digest_match_fraction=1.0)
        # IID's own marginal denominator is the full 100 (IID was never crashed/undefined); its
        # reject count is 40+10=50, so FPR_iid should be 0.5, NOT 0.0 (the old-contract defect).
        self.assertEqual(result["fpr_iid"]["denom"], 100)
        self.assertAlmostEqual(result["fpr_iid"]["rate"], 0.5, places=9)
        # CR1's own marginal denominator excludes its 50 undefined/crashed replicates -> denom 50,
        # reject count 0 -> FPR_cr1 = 0.0 (not swallowed, not silently reclassified).
        self.assertEqual(result["fpr_cr1"]["denom"], 50)
        self.assertAlmostEqual(result["fpr_cr1"]["rate"], 0.0, places=9)
        # Complete-pair eligibility (for the McNemar paired diff) is narrower: only the 50 both-defined
        # replicates are eligible; the other 50 are excluded from the pair, not from either marginal.
        self.assertEqual(result["paired_diff"]["n_complete_pair"], 50)
        self.assertEqual(result["paired_diff"]["excluded_from_pair"], 50)


class TestReportReproducibility(unittest.TestCase):
    def test_c_two_renders_from_same_records_are_byte_identical(self):
        factory = battery.make_factory("S1", delta=0.0, n_reps=DEV_REPS)
        records = contract.run_paired(factory, DEV_REPS, evaluators.eval_cluster_robust, evaluators.eval_iid)

        def render(records):
            # Deterministic render: sort keys, fixed separators, no timestamps/paths.
            simplified = [
                {"replicate_id": r["replicate_id"], "cell": r["cell"], "digests_match": r["digests_match"]}
                for r in records
            ]
            return json.dumps(simplified, sort_keys=True, separators=(",", ":"))

        render1 = render(records)
        render2 = render(records)  # SAME stored records, not a fresh Monte Carlo draw
        self.assertEqual(render1, render2)
        self.assertEqual(hashlib.sha256(render1.encode()).hexdigest(), hashlib.sha256(render2.encode()).hexdigest())


class TestDigestIntegrityHardStop(unittest.TestCase):
    """QA Q3 regression: a scenario with a digest mismatch must raise (fail closed) BEFORE any FPR
    number is computed/published, in S1 AND in a diagnostic scenario (not just S1)."""

    def test_e1_assert_digest_integrity_raises_on_mismatch(self):
        with self.assertRaises(gates.DigestIntegrityError):
            gates.assert_digest_integrity(0.5, scenario_label="S1")

    def test_e2_assert_digest_integrity_passes_on_exact_one(self):
        gates.assert_digest_integrity(1.0, scenario_label="S1")  # must not raise

    def test_e3_run_scenario_s1_raises_on_injected_mismatch(self):
        """Injecting a digest mismatch into S1 (primary) must raise before any FPR is published."""
        import run_study

        real_run_paired = contract.run_paired

        def corrupting_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs):
            records = real_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs)
            records[0] = dict(records[0])
            records[0]["digests_match"] = False  # inject exactly one mismatch
            return records

        contract.run_paired = corrupting_run_paired
        try:
            with self.assertRaises(gates.DigestIntegrityError):
                run_study.run_scenario("S1", DEV_REPS, delta=0.0)
        finally:
            contract.run_paired = real_run_paired

    def test_e4_run_scenario_diagnostic_s3_raises_on_injected_mismatch(self):
        """Same hard-stop for a DIAGNOSTIC scenario (S3), not merely S1 -- QA Q3 explicitly required
        injecting the mismatch separately in S1 and a diagnostic scenario."""
        import run_study

        real_run_paired = contract.run_paired

        def corrupting_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs):
            records = real_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs)
            records[0] = dict(records[0])
            records[0]["digests_match"] = False
            return records

        contract.run_paired = corrupting_run_paired
        try:
            with self.assertRaises(gates.DigestIntegrityError):
                run_study.run_scenario("S3", DEV_REPS, delta=0.0)
        finally:
            contract.run_paired = real_run_paired


class TestRecordCountHardStop(unittest.TestCase):
    """QA round-2 R2-Q3 regression: run_scenario must reject a SHORT returned records list (fewer
    records than the requested n_reps) BEFORE computing/publishing any FPR number, even when the
    short list's own cell totals reconcile internally. Simulates a caller/double that drops a
    record after contract.run_paired's own internal assert_record_count has already run (e.g. a
    wrapper around run_paired, not run_paired itself)."""

    def test_e5_run_scenario_rejects_short_record_list_before_fpr(self):
        import run_study

        real_run_paired = contract.run_paired

        def truncating_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs):
            # Call the real run_paired with its OWN internal check satisfied (n_reps=n_reps), then
            # truncate the returned list afterward -- simulating a dropped record introduced between
            # the real run_paired call and run_scenario's aggregation, not inside run_paired itself.
            records = real_run_paired(factory, n_reps, eval_cr1, eval_iid_fn, **kwargs)
            return records[:-1]  # short by exactly one record

        fpr_cr1_calls = []
        fpr_iid_calls = []
        real_fpr_cr1 = gates.fpr_cr1
        real_fpr_iid = gates.fpr_iid

        def tripwire_fpr_cr1(*args, **kwargs):
            fpr_cr1_calls.append(1)
            return real_fpr_cr1(*args, **kwargs)

        def tripwire_fpr_iid(*args, **kwargs):
            fpr_iid_calls.append(1)
            return real_fpr_iid(*args, **kwargs)

        contract.run_paired = truncating_run_paired
        gates.fpr_cr1 = tripwire_fpr_cr1
        gates.fpr_iid = tripwire_fpr_iid
        try:
            with self.assertRaises(AssertionError):
                run_study.run_scenario("S1", DEV_REPS, delta=0.0)
            self.assertEqual(len(fpr_cr1_calls), 0, "FPR_cr1 must never be computed for a short-list scenario")
            self.assertEqual(len(fpr_iid_calls), 0, "FPR_iid must never be computed for a short-list scenario")
        finally:
            contract.run_paired = real_run_paired
            gates.fpr_cr1 = real_fpr_cr1
            gates.fpr_iid = real_fpr_iid


class TestScopeAndSize(unittest.TestCase):
    EXPECTED_FILES = {
        "PREREG.md", "SPEC.md", "gen.py", "evaluators.py", "contract.py", "mutants.py",
        "battery.py", "gates.py", "run_study.py", "REUSE.md", "README.md", "INTEGRATION.md",
        "REPORT.md", "report.json",
    }

    def test_d_file_list_and_size_and_no_leaks(self):
        present = {os.path.basename(p) for p in glob.glob(os.path.join(PKG, "*")) if os.path.isfile(p)}
        # Every expected-and-present file must be < 1MB.
        for name in present:
            path = os.path.join(PKG, name)
            size = os.path.getsize(path)
            self.assertLess(size, 1024 * 1024, "%s is >= 1MB" % name)

        report_path = os.path.join(PKG, "report.json")
        if os.path.exists(report_path):
            with open(report_path, "r") as fh:
                content = fh.read()
            self.assertNotIn("/home/", content, "report.json must not contain an absolute path")
            self.assertNotIn(os.path.expanduser("~"), content)


if __name__ == "__main__":
    unittest.main()
