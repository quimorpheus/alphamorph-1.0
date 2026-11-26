"""AM-0035 test_auto_am_0035_contract.py (SPEC 5.2): paired-input digest equality + six mutant
fail-closed tests + own-file import scan.
"""
import ast
import glob
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "experiments", "E9_evaluator_contract")
if PKG not in sys.path:
    sys.path.insert(0, PKG)

import contract  # noqa: E402
import evaluators  # noqa: E402
import gen  # noqa: E402
import mutants  # noqa: E402

CLUSTER_SIZES = [8] * 10  # small dev-stage shape, 80 rows / 10 clusters
N_REPS = 200


def _factory(seed_prefix="honest"):
    def factory(rep_idx):
        seed = "%s:%d" % (seed_prefix, rep_idx)
        rng = random.Random(seed)
        return gen.make_replicate(rng, "rep_%d" % rep_idx, seed, CLUSTER_SIZES)
    return factory


class TestHonestPathContract(unittest.TestCase):
    def test_a_honest_path_digests_match_and_cells_reconcile(self):
        records = contract.run_paired(_factory(), N_REPS, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertEqual(len(records), N_REPS)
        frac = contract.digest_match_fraction(records)
        self.assertEqual(frac, 1.0)
        counts = contract.assert_cells_reconcile(records)
        self.assertEqual(sum(counts.values()), N_REPS)


class TestMutantsFailClosed(unittest.TestCase):
    """Each mutant (SPEC 2.4) must be caught by its SPECIFIC structural failure signature."""

    def test_b_mut_separate_rng_digest_mismatch(self):
        records = mutants.mut_separate_rng(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertEqual(len(records), 500)
        self.assertTrue(all(r["digests_match"] is False for r in records),
                         "MUT_SEPARATE_RNG must show digests_match False for every record")

    def test_c_mut_rowsign_substitute_digest_mismatch(self):
        records = mutants.mut_rowsign_substitute(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertEqual(len(records), 500)
        self.assertTrue(all(r["digests_match"] is False for r in records),
                         "MUT_ROWSIGN_SUBSTITUTE must show digests_match False (substituted array digest differs)")

    def test_d_mut_cluster_relabel_digest_mismatch(self):
        records = mutants.mut_cluster_relabel(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertEqual(len(records), 500)
        self.assertTrue(all(r["digests_match"] is False for r in records),
                         "MUT_CLUSTER_RELABEL must show digests_match False (cluster_ids digest differs)")

    def test_e_mut_input_modify_crashes_closed(self):
        records = mutants.mut_input_modify(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertEqual(len(records), 500)
        self.assertTrue(all(contract.cr1_status_of(r) == "crashed" for r in records),
                         "MUT_INPUT_MODIFY: mutating an immutable tuple must raise TypeError, caught as crashed")

    def test_e2_mut_input_modify_depends_on_real_contract_run_paired(self):
        """QA Q2 regression: mut_input_modify must route through the REAL contract.run_paired -- if the
        production function is disabled, the mutant must fail/crash loudly rather than fabricate a
        clean 'caught' result."""
        real_run_paired = contract.run_paired

        def broken_run_paired(*args, **kwargs):
            raise RuntimeError("production contract.run_paired disabled for this regression")

        contract.run_paired = broken_run_paired
        try:
            with self.assertRaises(RuntimeError):
                mutants.mut_input_modify(50, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        finally:
            contract.run_paired = real_run_paired

    def test_f_mut_missing_replicate_raises(self):
        result = mutants.mut_missing_replicate(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        self.assertTrue(result["raised"], "MUT_MISSING_REPLICATE must raise the missing-call invariant")
        self.assertEqual(len(result["records"]), 500, "all 500 replicates still produce a record;"
                          " the missing work is ONE evaluator call, not a dropped record")
        self.assertEqual(result["n_generated"], 500)
        self.assertEqual(result["n_evaluated_cr1"], 500)
        self.assertEqual(result["n_evaluated_iid"], 499)

    def test_f1_mut_missing_replicate_generates_n_evaluates_one_sided(self):
        """QA round-3 R3-Q2 regression: SPEC 2.4 requires the generator to be called N times while
        exactly ONE evaluator call is skipped for the dropped replicate id -- the OTHER evaluator must
        still be called N times for that same id (not a whole-pair N-1/N-1 omission). Instrument
        gen.make_replicate (via the mutants module's imported reference) and both evaluators to count
        ACTUAL calls, independent of the dict mut_missing_replicate returns."""
        import mutants as mutants_mod

        gen_calls = []
        real_make_replicate = mutants_mod.make_replicate

        def counting_make_replicate(rng, replicate_id, seed, cluster_sizes, **kwargs):
            gen_calls.append(replicate_id)
            return real_make_replicate(rng, replicate_id, seed, cluster_sizes, **kwargs)

        cr1_calls = []
        iid_calls = []

        def counting_cr1(replicate):
            cr1_calls.append(replicate["replicate_id"])
            return evaluators.eval_cluster_robust(replicate)

        def counting_iid(replicate):
            iid_calls.append(replicate["replicate_id"])
            return evaluators.eval_iid(replicate)

        mutants_mod.make_replicate = counting_make_replicate
        try:
            result = mutants_mod.mut_missing_replicate(5, [8] * 10, counting_cr1, counting_iid)
        finally:
            mutants_mod.make_replicate = real_make_replicate

        self.assertEqual(len(gen_calls), 5, "generator must be called N=5 times (SPEC 2.4)")
        self.assertEqual(len(set(gen_calls)), 5, "generator must be called once per distinct replicate id")
        self.assertEqual(len(cr1_calls), 5, "CR1 evaluator must still be called N=5 times (unaffected side)")
        self.assertEqual(len(iid_calls), 4, "IID evaluator must be called exactly N-1=4 times (the skipped side)")
        self.assertEqual(result["n_generated"], 5)
        self.assertEqual(result["n_evaluated_cr1"], 5)
        self.assertEqual(result["n_evaluated_iid"], 4)
        self.assertTrue(result["raised"])

    def test_f2_mut_missing_replicate_depends_on_real_contract_machinery(self):
        """QA Q2 regression: disabling the REAL contract._run_one_eval (the shared per-evaluator-call
        wrapper every record is built through, honest path included) must make mut_missing_replicate
        itself blow up, proving the catch is not a mutant-owned fabricated boolean independent of the
        production function."""
        real_run_one_eval = contract._run_one_eval

        def broken_run_one_eval(*args, **kwargs):
            raise RuntimeError("production contract._run_one_eval disabled for this regression")

        contract._run_one_eval = broken_run_one_eval
        mutants.contract_mod._run_one_eval = broken_run_one_eval
        try:
            with self.assertRaises(RuntimeError):
                mutants.mut_missing_replicate(50, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid)
        finally:
            contract._run_one_eval = real_run_one_eval
            mutants.contract_mod._run_one_eval = real_run_one_eval

    def test_f3_mut_missing_replicate_fails_if_invariant_bypassed(self):
        """QA Q2 regression: if the production assert_no_missing_evaluator_calls invariant itself is
        bypassed (no-op'd), the mutant acceptance signal (raised=True) must become False --
        demonstrating that the catch genuinely depends on the real invariant firing, not a
        hard-coded True."""
        real_assert = contract.assert_no_missing_evaluator_calls
        contract.assert_no_missing_evaluator_calls = lambda records: None  # bypass: pretend all calls happened
        mutants.contract_mod.assert_no_missing_evaluator_calls = contract.assert_no_missing_evaluator_calls
        try:
            result = mutants.mut_missing_replicate(50, CLUSTER_SIZES, evaluators.eval_cluster_robust,
                                                     evaluators.eval_iid)
            self.assertFalse(result["raised"],
                              "bypassing the real invariant must flip the mutant's own signal to False"
                              " -- proving test_f's PASS depends on the real"
                              " contract.assert_no_missing_evaluator_calls")
        finally:
            contract.assert_no_missing_evaluator_calls = real_assert
            mutants.contract_mod.assert_no_missing_evaluator_calls = real_assert

    def test_g_mut_evaluator_crash_routed_to_crashed_cell(self):
        records = mutants.mut_evaluator_crash(500, CLUSTER_SIZES, evaluators.eval_cluster_robust, evaluators.eval_iid,
                                               crash_every=5)
        self.assertEqual(len(records), 500)
        crashed = [r for r in records if contract.cr1_status_of(r) == "crashed"]
        # crash_every=5 -> replicate ids 0,5,10,... crash (every 5th, 0-indexed) = 100 of 500
        self.assertEqual(len(crashed), 100, "expected exactly 1/5 of replicates to land in cr1 crashed status")
        counts = contract.assert_cells_reconcile(records)
        cr1_marginal, _ = contract.marginal_counts(counts)
        self.assertEqual(cr1_marginal["crashed"], 100)
        self.assertEqual(sum(counts.values()), 500)


class TestOwnFileImportScan(unittest.TestCase):
    """H) Own-file import scan: no experiments/E9_evaluator_contract/*.py imports degenbrain.selection, uses
    importlib/__import__/exec/eval/runpy, or opens a DB connection."""

    FORBIDDEN_IMPORT_MODULES = {"degenbrain.selection", "importlib", "runpy"}
    FORBIDDEN_CALL_NAMES = {"__import__", "exec", "eval"}
    FORBIDDEN_DB_MODULES = {"sqlite3"}

    def test_h_no_forbidden_imports_or_calls(self):
        pkg_files = sorted(glob.glob(os.path.join(PKG, "*.py")))
        self.assertGreater(len(pkg_files), 0)
        for path in pkg_files:
            with open(path, "r") as fh:
                source = fh.read()
            tree = ast.parse(source, filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name, self.FORBIDDEN_IMPORT_MODULES | self.FORBIDDEN_DB_MODULES,
                                          "%s imports forbidden module %s" % (path, alias.name))
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    self.assertNotIn(mod, self.FORBIDDEN_IMPORT_MODULES | self.FORBIDDEN_DB_MODULES,
                                      "%s imports from forbidden module %s" % (path, mod))
                    for alias in node.names:
                        full = "%s.%s" % (mod, alias.name)
                        self.assertNotIn(full, self.FORBIDDEN_IMPORT_MODULES,
                                          "%s imports forbidden %s" % (path, full))
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id in self.FORBIDDEN_CALL_NAMES:
                        self.fail("%s calls forbidden builtin %s" % (path, node.func.id))


if __name__ == "__main__":
    unittest.main()
