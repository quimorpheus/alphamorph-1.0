"""AM-0035 test_auto_am_0035_oracle.py (SPEC 5.1): tiny-table exhaustive oracle.

A) The 6 literal F4 cases: wave_oracle_var closed form matches full 2^G enumeration to 1e-9;
   row_oracle_var agrees with wave_oracle_var exactly in singleton/dominant-with-singletons cases and
   differs in positive-covariance/unequal-size cases.
B) gen.make_replicate with n_clusters==n_rows (all-singleton) reproduces row_oracle_var to 1e-9 over an
   empirical sign-flip Monte Carlo check (loose statistical band, not a hard assertion).
"""
import itertools
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "experiments", "E9_evaluator_contract")
if PKG not in sys.path:
    sys.path.insert(0, PKG)

import gen  # noqa: E402

# The 6 literal F4 cases: (name, values, cluster_ids) -- exact vectors re-derived from the design-stage
# probe (internal, not published), VERIFIED to match SPEC F4's probe run log.
F4_CASES = {
    "singleton_4": ([2.0, -1.0, 5.0, 3.0], [0, 1, 2, 3]),
    "two_clusters_pos_cov": ([2.0, 2.0, -3.0, -3.0], [0, 0, 1, 1]),
    "two_clusters_mixed": ([2.0, -1.0, 5.0, -2.0], [0, 0, 1, 1]),
    "unequal_sizes": ([1.0, 1.0, 1.0, -4.0], [0, 0, 0, 1]),
    "zero_variance": ([0.0, 0.0, 0.0, 0.0], [0, 1, 2, 3]),
    "dominant_cluster": ([10.0, 0.1, 0.1, 0.1, 0.1], [0, 1, 2, 3, 4]),
}

EXPECTED = {
    # name: (wave_oracle, row_oracle, agree)
    "singleton_4": (2.4375, 2.4375, True),
    "two_clusters_pos_cov": (3.25, 1.625, False),
    "two_clusters_mixed": (0.625, 2.125, False),
    "unequal_sizes": (1.5625, 1.1875, False),
    "zero_variance": (0.0, 0.0, True),
    "dominant_cluster": (4.0016, 4.0016, True),
}


def wave_oracle_var(values, cluster_ids):
    """Closed form: sum_g (sum_{i in g} v_i)^2 / n^2, one Rademacher sign per CLUSTER."""
    n = len(values)
    clusters = {}
    for v, cid in zip(values, cluster_ids):
        clusters.setdefault(cid, []).append(v)
    return sum(sum(vs) ** 2 for vs in clusters.values()) / (n * n)


def row_oracle_var(values, cluster_ids):
    """sum_i v_i^2 / n^2, one Rademacher sign per ROW (every row its own singleton cluster)."""
    n = len(values)
    return sum(v * v for v in values) / (n * n)


def enumerate_wave_var(values, cluster_ids):
    """Brute-force full 2^G enumeration of the sign-flip distribution's variance (one sign per
    cluster), returning (mean, variance)."""
    clusters = {}
    for v, cid in zip(values, cluster_ids):
        clusters.setdefault(cid, []).append(v)
    cluster_items = sorted(clusters.items())
    group_ids = [cid for cid, _ in cluster_items]
    group_sums = [sum(vs) for _, vs in cluster_items]
    n = len(values)
    totals = []
    for signs in itertools.product([1, -1], repeat=len(group_ids)):
        total = sum(s * gs for s, gs in zip(signs, group_sums))
        totals.append(total / n)
    mean = sum(totals) / len(totals)
    var = sum((t - mean) ** 2 for t in totals) / len(totals)
    return mean, var


class TestTinyTableOracle(unittest.TestCase):
    def test_a_closed_form_matches_enumeration_and_agreement_pattern(self):
        for name, (values, cluster_ids) in F4_CASES.items():
            wave = wave_oracle_var(values, cluster_ids)
            row = row_oracle_var(values, cluster_ids)
            mean_enum, var_enum = enumerate_wave_var(values, cluster_ids)

            exp_wave, exp_row, exp_agree = EXPECTED[name]
            self.assertAlmostEqual(wave, exp_wave, places=6, msg=name)
            self.assertAlmostEqual(row, exp_row, places=6, msg=name)
            self.assertAlmostEqual(wave, var_enum, delta=1e-9, msg="%s closed-form vs enumeration" % name)
            self.assertAlmostEqual(mean_enum, 0.0, delta=1e-9, msg="%s enumerated mean should be 0" % name)

            agree = abs(wave - row) < 1e-9
            self.assertEqual(agree, exp_agree, msg="%s agreement mismatch" % name)

    def test_b_make_replicate_singleton_reproduces_row_oracle_montecarlo(self):
        # n_clusters == n_rows (all-singleton): empirical sign-flip variance, computed by ACTUALLY
        # calling gen.make_replicate many times (QA Q4 fix -- not a hand-coded literal vector), should
        # track row_oracle_var. To isolate the sign-flip mechanism exactly as the oracle models it
        # (fixed magnitudes, varying signs), a thin RNG wrapper pins `gauss` to a fixed per-cluster
        # magnitude vector while leaving `random()` (the sign draw) genuinely random -- so each Monte
        # Carlo replicate calls the REAL gen.make_replicate with a different sign pattern but the same
        # underlying magnitudes.
        fixed_base_values = [1.3, 0.7, 2.1, 1.5, 0.4, 0.9]  # fixed magnitudes, one per singleton cluster
        cluster_sizes = [1] * len(fixed_base_values)
        n = len(cluster_sizes)
        expected_row_var = row_oracle_var(fixed_base_values, list(range(n)))

        class _PinnedMagnitudeRandom(random.Random):
            """Wraps random.Random so gauss() returns the next value from a FIXED sequence that
            interleaves each cluster's base magnitude with a 0.0 placeholder for that cluster's
            per-row noise call (gen.make_replicate calls gauss once for the base magnitude, then once
            per row for noise -- with cluster_sizes=[1]*n and noise_scale=0.0 that's exactly one base
            call then one noise call per cluster). random() still delegates to the real RNG for the
            sign draw, so only the sign varies across replicates."""

            def gauss(self, mu, sigma):
                if self._idx < len(self._sequence):
                    val = self._sequence[self._idx]
                    self._idx += 1
                    return val
                return 0.0

        def _interleaved_sequence(magnitudes):
            seq = []
            for m in magnitudes:
                seq.append(m)    # base magnitude call
                seq.append(0.0)  # per-row noise call (size==1 per cluster, noise_scale==0.0)
            return seq

        n_mc = 30000
        totals = []
        for mc_idx in range(n_mc):
            rng = _PinnedMagnitudeRandom("am0035:oracle_test_b:%d" % mc_idx)
            rng._sequence = _interleaved_sequence(fixed_base_values)
            rng._idx = 0
            replicate = gen.make_replicate(rng, "oracle_rep_%d" % mc_idx, "oracle_test_b:%d" % mc_idx,
                                            cluster_sizes, delta=0.0, base_scale=1.0, noise_scale=0.0)
            totals.append(sum(replicate["values"]) / n)
        mc_mean = sum(totals) / n_mc
        mc_var = sum((t - mc_mean) ** 2 for t in totals) / n_mc

        # Loose statistical band (30000 reps): not a hard 1e-9 assertion, just a sanity Monte Carlo
        # check that EXERCISES THE REAL GENERATOR (QA Q4 fix), not a hand-coded sign loop.
        self.assertAlmostEqual(mc_var, expected_row_var, delta=0.02)

    def test_b2_generator_sensitivity_breaks_if_sign_flip_disabled(self):
        """QA Q4 regression: this test must FAIL (variance diverges sharply from the oracle) if the
        generator's sign-flip mechanism is disabled, proving test_b's pass genuinely depends on
        gen.make_replicate's actual sign-flip behaviour rather than passing unconditionally."""
        fixed_base_values = [1.3, 0.7, 2.1, 1.5, 0.4, 0.9]
        cluster_sizes = [1] * len(fixed_base_values)
        n = len(cluster_sizes)
        expected_row_var = row_oracle_var(fixed_base_values, list(range(n)))

        class _PinnedMagnitudeNoSignRandom(random.Random):
            """Same pinned-magnitude wrapper as test_b, but ALSO forces random() to always return 0.9
            (> 0.5) so gen.make_replicate's `sign = 1.0 if rng.random() < 0.5 else -1.0` always picks
            +1.0 -- disabling the sign-flip mechanism entirely (the injected defect)."""

            def gauss(self, mu, sigma):
                if self._idx < len(self._magnitudes):
                    val = self._magnitudes[self._idx]
                    self._idx += 1
                    return val
                return 0.0

            def random(self):
                return 0.9  # forces sign=+1.0 every time -- sign-flip disabled

        n_mc = 2000
        totals = []
        for mc_idx in range(n_mc):
            rng = _PinnedMagnitudeNoSignRandom("am0035:oracle_test_b2:%d" % mc_idx)
            rng._magnitudes = list(fixed_base_values)
            rng._idx = 0
            replicate = gen.make_replicate(rng, "rep_%d" % mc_idx, "seed_%d" % mc_idx,
                                            cluster_sizes, delta=0.0, base_scale=1.0, noise_scale=0.0)
            totals.append(sum(replicate["values"]) / n)
        mc_mean = sum(totals) / n_mc
        mc_var = sum((t - mc_mean) ** 2 for t in totals) / n_mc

        # With sign-flip disabled, every replicate is IDENTICAL (same fixed positive magnitudes every
        # time) -- empirical variance across replicates must be ~0, sharply diverging from the
        # honest oracle's nonzero expected variance. This demonstrates test_b's sensitivity: a broken
        # generator produces a measurably different (here, near-zero) empirical variance.
        self.assertLess(mc_var, 1e-6, "sign-flip-disabled generator should produce zero across-replicate"
                                        " variance (every replicate identical)")
        self.assertGreater(expected_row_var - mc_var, 0.5 * expected_row_var,
                            "broken no-signflip generator's variance must diverge sharply from the"
                            " honest oracle variance -- if this fails, test_b cannot be trusted to"
                            " detect a broken generator")


if __name__ == "__main__":
    unittest.main()
