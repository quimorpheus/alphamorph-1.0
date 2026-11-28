# Redacted for publication: non-normative comments/docs only; original sha256 0ac436e4e3b8e8058a07e7a3f862834f0f71cb917a58f7ded33e3b7e03a78138
# plus import-path plumbing only for the public folder layout at line 15 (listed in experiments/E10_controlled_environment/README.md, section Layout)
"""AM-0032 tests: T-HARNESS1/2/3, T-ADAPT1 (SPEC section 5), MINI scale (n_rounds=20, budget=16).

Deterministic, no network, no database. Run with the python 3.9 venv:
  python -m unittest discover -s tests -p 'test_e10_am0032*.py' -v
"""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(HERE, ".."))
AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")
sys.path.insert(0, AM0032)
sys.path.insert(0, WT)

from evaluator import instances as INST   # noqa: E402
from evaluator import adapter as ADP      # noqa: E402
from degenbrain.circuits import model as M  # noqa: E402

MINI_N_ROUNDS = INST.N_ROUNDS_MINI
MINI_SEEDS = list(INST.SEARCH_MINI)


class T1Determinism(unittest.TestCase):
    """T-HARNESS1: run_episode(default_genome(), seed=K, 'search') called twice gives identical
    (return_ppm, optimum_ppm, n_rounds) and an identical trace_ids list."""

    def test_same_seed_twice_identical(self):
        default = M.default_genome()
        for seed in (0, 5, 12):
            sched = INST.generate_schedule(seed, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
            r1 = ADP.run_episode(default, seed, sched)
            r2 = ADP.run_episode(default, seed, sched)
            self.assertEqual(r1.as_tuple(), r2.as_tuple())
            self.assertEqual(r1.trace_ids, r2.trace_ids)

    def test_regenerated_schedule_also_identical(self):
        """Regenerating the schedule from scratch (not reusing the Python object) must also be identical --
        this is the actual determinism property PREREG cares about (the generator itself, not object reuse)."""
        default = M.default_genome()
        seed = 7
        sched_a = INST.generate_schedule(seed, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        sched_b = INST.generate_schedule(seed, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        self.assertEqual(sched_a, sched_b)
        r1 = ADP.run_episode(default, seed, sched_a)
        r2 = ADP.run_episode(default, seed, sched_b)
        self.assertEqual(r1.as_tuple(), r2.as_tuple())

    def test_score_instance_set_hashseed_independent(self):
        """score_instance_set's aggregate must not depend on PYTHONHASHSEED (no hash()/set-iteration-order
        dependence in the result path); run the aggregate twice in-process as a proxy (the full
        two-process PYTHONHASHSEED 1-vs-2 comparison is exercised by T-DET1 at the suite level)."""
        default = M.default_genome()
        sc1 = ADP.score_instance_set(default, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        sc2 = ADP.score_instance_set(default, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        self.assertEqual(sc1, sc2)


class T2BudgetCap(unittest.TestCase):
    """T-HARNESS2: n_episodes_run via a module-level counter equals len(seeds) exactly once per
    score_instance_set call (no accidental double-eval)."""

    def test_exactly_len_seeds_episodes(self):
        default = M.default_genome()
        calls = []
        orig = ADP.run_episode

        def counting_run_episode(genome, seed, schedule):
            calls.append(seed)
            return orig(genome, seed, schedule)

        ADP.run_episode = counting_run_episode
        try:
            sc = ADP.score_instance_set(default, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        finally:
            ADP.run_episode = orig
        self.assertEqual(len(calls), len(MINI_SEEDS))
        self.assertEqual(sorted(calls), sorted(set(calls)))   # no seed evaluated twice
        self.assertEqual(sc["n"], len(MINI_SEEDS))


def _blind_sensory(default):
    g = copy.deepcopy(default)
    for e in g["edges"]:
        if e["src"] == "amygdala" and e["dst"] == M.NOGO:
            e["w"] = 0
    g["veto_ppm"] = M.GENOME_BOUNDS["veto_ppm"][1]
    M.validate_genome(g)
    return g


def _blind_memory(default):
    g = copy.deepcopy(default)
    g["mem_base_w_ppm"] = 0
    for e in g["edges"]:
        if e["src"] == "hippocampus":
            e["w"] = 0
    M.validate_genome(g)
    return g


class T3NegativeControl(unittest.TestCase):
    """T-HARNESS3: hand-built blind_sensory and blind_memory genomes (both LEGAL under validate_genome)
    BOTH score strictly worse than default_genome() on the MINI SEARCH set at a fixed seed list."""

    def test_both_blind_variants_score_worse_than_default(self):
        default = M.default_genome()
        bs, bm = _blind_sensory(default), _blind_memory(default)
        d = ADP.score_instance_set(default, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        s = ADP.score_instance_set(bs, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        m = ADP.score_instance_set(bm, MINI_SEEDS, "search", INST.MIX_SEARCH_HELDOUT, MINI_N_ROUNDS)
        self.assertGreater(d["mean_return_ppm"], s["mean_return_ppm"])
        self.assertGreater(d["mean_return_ppm"], m["mean_return_ppm"])

    def test_blind_variants_are_legal_genomes(self):
        default = M.default_genome()
        self.assertTrue(M.validate_genome(_blind_sensory(default)))
        self.assertTrue(M.validate_genome(_blind_memory(default)))


class T4AdaptReward(unittest.TestCase):
    """T-ADAPT1: a single hand-built SEARCH-set episode where every round is 'good' scores exactly
    n_good * R_GOOD for the oracle-equivalent genome (enter_ppm/veto_ppm relaxed to always-enter via a
    hand-built permissive-but-legal genome) -- confirms the 'known optimum' arithmetic."""

    def test_all_good_rounds_oracle_genome(self):
        from evaluator import score as SCORE
        default = M.default_genome()
        permissive = copy.deepcopy(default)
        permissive["enter_ppm"] = M.GENOME_BOUNDS["enter_ppm"][0]
        permissive["sens_enter_ppm"] = M.GENOME_BOUNDS["sens_enter_ppm"][0]
        permissive["go_margin_ppm"] = M.GENOME_BOUNDS["go_margin_ppm"][0]
        permissive["go_floor_ppm"] = M.GENOME_BOUNDS["go_floor_ppm"][0]
        permissive["veto_ppm"] = M.GENOME_BOUNDS["veto_ppm"][1]
        permissive["acc_abstain_ppm"] = M.GENOME_BOUNDS["acc_abstain_ppm"][1]
        M.validate_genome(permissive)
        # hand-build an all-'good' schedule using the evaluator's own round constructors, bypassing the
        # mixture law (direct construction of the 'good' class per PREREG 3.2, not via generate_schedule's
        # probabilistic draw -- this test needs exact control over the class sequence).
        import random
        rng = random.Random("am0032:test_adapt1")
        n_good = 10
        schedule = []
        for i in range(n_good):
            sig = INST._sig_base(rng)
            votes = INST._votes_favourable(rng)
            schedule.append({"t": i, "tok_i": i, "class_": "good", "occ": 1, "votes": votes, "sig": sig})
        res = ADP.run_episode(permissive, 0, schedule)
        self.assertEqual(res.optimum_ppm, n_good * SCORE.R_GOOD)
        self.assertEqual(res.return_ppm, n_good * SCORE.R_GOOD)
        self.assertEqual(res.regret_ppm, 0)


class T5MemoryFingerprintDelay(unittest.TestCase):
    """QA round 1 Q2 regression: every 'trap_memory' token's SECOND occurrence must be EXACTLY mem_delay
    rounds after its FIRST occurrence (not mem_delay+1), and the two occurrences must carry an IDENTICAL
    feature vector (same memory.vectorize(sig) fingerprint) and identical votes -- the mechanism PREREG 3.1
    requires ("same hidden class, same token fingerprint ... statistically identical except for the agent's
    own recorded outcome")."""

    def test_repeat_pairs_have_exact_delay_and_identical_fingerprint(self):
        from degenbrain.circuits import memory as MEM
        n_rounds = 60
        n_pairs_checked = 0
        for seed in range(0, 30):
            sched = INST.generate_schedule(seed, "search", INST.MIX_SEARCH_HELDOUT, n_rounds)
            by_tok = {}
            for rd in sched:
                by_tok.setdefault(rd["tok_i"], []).append(rd)
            for tok_i, rows in by_tok.items():
                if len(rows) < 2:
                    continue
                rows.sort(key=lambda r: r["t"])
                first, second = rows[0], rows[1]
                self.assertEqual(first["class_"], "trap_memory")
                self.assertEqual(second["class_"], "trap_memory")
                self.assertEqual(second["t"] - first["t"], INST.MEM_DELAY_ROUNDS,
                                  "repeat pair delay must be exactly MEM_DELAY_ROUNDS=%d, got %d"
                                  % (INST.MEM_DELAY_ROUNDS, second["t"] - first["t"]))
                self.assertEqual(MEM.vectorize(first["sig"]), MEM.vectorize(second["sig"]),
                                  "repeat pair must share an identical memory fingerprint (vectorize(sig))")
                self.assertEqual(first["votes"], second["votes"])
                n_pairs_checked += 1
        self.assertGreater(n_pairs_checked, 0, "no trap_memory repeat pair found across 30 seeds -- test is vacuous")


if __name__ == "__main__":
    unittest.main()
