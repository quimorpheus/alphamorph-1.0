"""PORTED from the private test-suite (release-a-rc2 tests/test_selection.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import random
import unittest
from degenbrain import selection as S

CFG = {"cost_penalty_ppm_per_micro": 0, "research_min_decisions": 30, "promote_min_tokens": 8, "promote_alpha_milli": 50,
       "shrink_k": 10, "corr_threshold_pct": 80}


def make(policy, n, edge, rng, tokens=None, enter_p=0.5, noise=40000, start=0, cost=0, tok_offset=0):
    """Cohort of n tokens; token quality q ~ N(0, noise). A model with `edge`>0 enters when q>0 (informative); edge=0 enters
    at random. All models share the same token returns for the same token index (same cohort)."""
    rows = []
    for i in range(n):
        q = random.Random("tok%d" % (i + tok_offset)).gauss(0, noise)           # shared cohort return
        r = random.Random("%s%d" % (policy, i))
        informed = q > 0
        enter = (informed if r.random() < edge else r.random() < enter_p)
        rows.append({"k": "%s:t%d:%d" % (policy, i + tok_offset, start + i), "policy": policy, "token": "t%d" % (i + tok_offset),
                     "obs_id": start + i, "action": "enter" if enter else "hold", "status": "resolved", "ret_ppm": int(q),
                     "ts": 1000 + start + i, "trades": 8, "buy_pct": 70 if i % 2 else 40, "cost_micro": cost})
    return rows


def always(policy, n, ret, action="enter", start=0):
    return [{"k": "%s:t%d:%d" % (policy, i, start + i), "policy": policy, "token": "t%d" % i, "obs_id": start + i,
             "action": action, "status": "resolved", "ret_ppm": ret(i), "ts": 1000 + i, "trades": 8, "buy_pct": 70, "cost_micro": 0}
            for i in range(n)]


class Selection(unittest.TestCase):
    def test_genuinely_better_model_is_selected(self):
        rng = random.Random(1)
        rows = {"good": make("good", 160, 0.9, rng), "noise1": make("noise1", 160, 0.0, rng),
                "noise2": make("noise2", 160, 0.0, rng, enter_p=0.3)}
        out = S.evaluate(rows, CFG)
        self.assertEqual(out["promotable"], ["good"], out["models"]["good"])
        self.assertTrue(out["models"]["good"]["halves"]["agree_positive"])
        self.assertIsNone(out["funded_empty_reason"])
        self.assertFalse(out["models"]["noise1"]["promotable"])
        self.assertGreater(out["models"]["good"]["lcb_ppm"], out["models"]["noise1"]["lcb_ppm"])

    def test_all_losing_arena_promotes_nobody_with_reason(self):
        rows = {"a": always("a", 100, lambda i: -50000 - 100 * (i % 7)), "b": always("b", 100, lambda i: -20000 - 100 * (i % 5)),
                "c": always("c", 100, lambda i: -5000 - (i % 3))}
        out = S.evaluate(rows, CFG)
        self.assertEqual(out["promotable"], [])
        self.assertIn("all_models_losing_after_costs", out["funded_empty_reason"])
        self.assertIn("least-bad", out["funded_empty_reason"])
        best = max(out["models"].values(), key=lambda i: i["mean_value_ppm"])
        self.assertFalse(best["promotable"])                      # the least-bad one is still not promoted

    def test_holder_in_losing_market_does_not_beat_always_hold(self):
        rows = {"h": always("h", 80, lambda i: -30000, action="hold")}
        out = S.evaluate(rows, CFG)
        self.assertEqual(out["promotable"], [])                  # ties the always_hold baseline, mean 0 is not > 0

    def test_tiny_samples_neither_promoted_nor_given_a_lucky_rank(self):
        lucky = always("lucky", 4, lambda i: 400000)             # 4 huge wins
        steady = always("steady", 200, lambda i: 30000 if i % 3 else -12000)
        out = S.evaluate({"lucky": lucky, "steady": steady}, CFG)
        self.assertFalse(out["models"]["lucky"]["promotable"])
        self.assertTrue(any("insufficient_evidence" in r for r in out["models"]["lucky"]["reasons"]))
        self.assertGreater(out["models"]["steady"]["lcb_ppm"], out["models"]["lucky"]["lcb_ppm"])
        self.assertLess(out["models"]["lucky"]["shrunk_mean_ppm"], out["models"]["lucky"]["mean_value_ppm"])   # shrunk to cohort

    def test_repeated_evaluation_of_same_decision_counts_once(self):
        rows = always("m", 40, lambda i: 20000 if i % 2 else -5000)
        once = S.evaluate({"m": rows}, CFG)["models"]["m"]
        dup = S.evaluate({"m": rows * 5}, CFG)["models"]["m"]
        self.assertEqual(once, dup)
        self.assertEqual(dup["n_evaluated"], 40)
        pending = rows + [dict(rows[0], k="x", status="pending", ret_ppm=None)]
        self.assertEqual(S.evaluate({"m": pending}, CFG)["models"]["m"]["n_evaluated"], 40)

    def test_same_decision_repeated_does_not_create_false_significance(self):
        r0 = always("m", 10, lambda i: 9000)
        r0 = [dict(r, token="t0", k="m:t0:%d" % i, obs_id=i) for i, r in enumerate(r0)]    # 10 DISTINCT decisions, one token
        out = S.evaluate({"m": r0 * 6}, CFG)["models"]["m"]
        self.assertEqual(out["n_tokens"], 1)
        self.assertFalse(out["promotable"])
        self.assertTrue(any("distinct tokens" in r or "evaluated decisions" in r for r in out["reasons"]))

    def test_never_cull_inputs_report_evidence(self):
        out = S.evaluate({"m": always("m", 5, lambda i: 100)}, CFG)
        self.assertEqual(out["models"]["m"]["n_evaluated"], 5)

    def test_stricter_t_as_tested_models_grow_independent(self):
        ts = []
        for m in (1, 4, 16):
            rows = {"p%d" % i: make("p%d" % i, 60, 0.0, None, noise=40000 + i, enter_p=0.5, tok_offset=i * 1000)
                    for i in range(m)}
            out = S.evaluate(rows, CFG, model_of={"p%d" % i: "model-%d" % i for i in range(m)})
            ts.append((out["m_eff"], out["models"]["p0"]["t_crit"]))
        self.assertEqual([x[0] for x in ts], [1, 4, 16])
        self.assertLess(ts[0][1], ts[1][1])
        self.assertLess(ts[1][1], ts[2][1])

    def test_correlated_models_do_not_inflate_test_count(self):
        # 6 policies: 3 prompt-children of one model id + 3 distinct models that make (nearly) identical per-token values
        base = make("x0", 60, 0.5, None)
        rows = {}
        model_of = {}
        for i in range(6):
            rows["x%d" % i] = [dict(r, policy="x%d" % i, k=r["k"].replace("x0", "x%d" % i)) for r in base]
            model_of["x%d" % i] = "same" if i < 3 else "other%d" % i
        out = S.evaluate(rows, CFG, model_of)
        self.assertEqual(out["m_tests"], 6)
        self.assertEqual(out["m_eff"], 1)                         # identical vectors => one effective test
        ind = {"y%d" % i: make("y%d" % i, 60, 0.0, None, tok_offset=i * 1000) for i in range(6)}
        out2 = S.evaluate(ind, CFG, {k: "m" + k for k in ind})
        self.assertEqual(out2["m_eff"], 6)
        self.assertLess(out["alpha_each"] * 5, out2["alpha_each"] * 6 + 1)      # sanity: correction scales with m_eff
        self.assertGreater(out["alpha_each"], out2["alpha_each"])

    def test_must_beat_the_best_frozen_baseline_not_just_hold(self):
        # always-enter on a market where the fixed rule (trades>=6, buy_pct>=60) is much better than entering blindly
        n = 120
        good = {"k": None}
        def mk(policy, enter_all):
            rows = []
            for i in range(n):
                hi = i % 2 == 1
                ret = 40000 if hi else -25000                     # buy_pct>=60 tokens win, others lose
                rows.append({"k": "%s:t%d:%d" % (policy, i, i), "policy": policy, "token": "t%d" % i, "obs_id": i, "ts": 1000 + i,
                             "action": "enter" if (enter_all or hi) else "hold", "status": "resolved", "ret_ppm": ret,
                             "trades": 9, "buy_pct": 70 if hi else 40, "cost_micro": 0})
            return rows
        out = S.evaluate({"blind": mk("blind", True), "rulecopy": mk("rulecopy", False)}, CFG)
        self.assertGreater(out["models"]["blind"]["mean_value_ppm"], 0)       # positive mean after costs...
        self.assertFalse(out["models"]["blind"]["promotable"])                # ...but loses to the fixed rule baseline
        self.assertTrue(any("does_not_beat_fixed_rule" in r for r in out["models"]["blind"]["reasons"]))
        self.assertFalse(out["models"]["rulecopy"]["promotable"])             # a copy of the baseline does not beat it either

    def test_walk_forward_halves_must_agree(self):
        rng = random.Random(3)
        rows = make("m", 160, 0.9, rng)
        for r in rows[80:]:                                       # regime flip: second half the edge reverses
            r["ret_ppm"] = -abs(r["ret_ppm"]) if r["action"] == "enter" else abs(r["ret_ppm"])
        out = S.evaluate({"m": rows, "n": make("n", 160, 0.0, rng)}, CFG)
        self.assertFalse(out["models"]["m"]["promotable"])

    def test_costs_can_flip_a_winner_to_a_loser(self):
        rows = make("m", 160, 0.9, random.Random(1), cost=200)
        free = S.evaluate({"m": rows, "n": make("n", 160, 0.0, random.Random(1))}, CFG)["models"]["m"]["mean_value_ppm"]
        costly = S.evaluate({"m": rows, "n": make("n", 160, 0.0, random.Random(1))},
                            dict(CFG, cost_penalty_ppm_per_micro=1000))["models"]["m"]["mean_value_ppm"]
        self.assertGreater(free, costly + 100000)

    def test_champion_baseline_used_when_available(self):
        rows = {"m": always("m", 60, lambda i: 30000)}
        champ = {"t%d" % i: 500 for i in range(60)}              # champion entered everything before every decision
        out = S.evaluate(rows, CFG, champion_entries=champ)
        self.assertTrue(out["baselines"]["paper_champion"]["available"])
        self.assertFalse(S.evaluate(rows, CFG)["baselines"]["paper_champion"]["available"])
        self.assertFalse(out["models"]["m"]["promotable"])        # ties the champion


if __name__ == "__main__":
    unittest.main()
