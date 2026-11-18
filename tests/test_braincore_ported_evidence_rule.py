"""PORTED from the private test-suite (release-a-rc2 tests/test_evidence_rule.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import json
import unittest
from degenbrain import evidence_rule as ER

def rows(n_tokens, per_token=1, ret=-50000, action="enter", noise=3000, trades_mod=30, buy_pct=10, start=0):
    out = []
    for t in range(n_tokens):
        for j in range(per_token):
            k = "p:%d:%d" % (t + start, j)
            out.append({"k": k, "policy": "p", "token": "tok%03d" % (t + start), "obs_id": (t + start) * 10 + j, "ts": float(t),
                        "action": action, "status": "resolved", "ret_ppm": ret + ((t * 7919 + j * 31) % (2 * noise + 1)) - noise,
                        "cost_micro": 0, "trades": 1 + (t % trades_mod), "buy_pct": buy_pct})
    return out


def cuts_for(rs):
    return ER.regime_cuts(rs)


class Power(unittest.TestCase):
    def test_required_clusters_matches_documented_numbers(self):
        # documented: SD 44,500 ppm, delta 10,000, one-sided alpha .05, power .80 -> 123 token clusters
        self.assertEqual(ER.required_clusters(44500, 10000, 0.05, 0.80), 123)
        self.assertEqual(ER.required_clusters(43276, 10000, 0.05, 0.80), 116)       # RCA snapshot SD
        self.assertLess(ER.detectable_effect(44500, 240, 0.0182, 0.8), 9000)

    def test_cull_floor_tokens_is_the_powered_minimum(self):
        need = ER.required_clusters(ER.DEFAULT_PARAMS["assumed_cluster_sd_ppm"], ER.DEFAULT_PARAMS["target_effect_ppm"], 0.05, 0.8)
        self.assertLessEqual(need, ER.DEFAULT_PARAMS["cull_min_tokens"] + 3)
        self.assertGreaterEqual(ER.DEFAULT_PARAMS["cull_min_tokens"], 120)

    def test_looks_spend_at_most_alpha_and_are_increasing(self):
        s = ER.look_schedule(12)
        self.assertLessEqual(sum(a for _, a in s), 0.05 + 1e-9)
        self.assertEqual([t for t, _ in s[:4]], [120, 160, 200, 240])
        self.assertTrue(all(a > 0 for _, a in s))
        self.assertEqual([t for t, _ in s[4:6]], [360, 400])

    def test_pending_look_only_at_thresholds_and_consumed(self):
        self.assertIsNone(ER.pending_look(119, 0))
        self.assertEqual(ER.pending_look(120, 0)[0], 1)
        self.assertIsNone(ER.pending_look(150, 1))                   # same look is not repeated per generation
        self.assertEqual(ER.pending_look(300, 1)[0], 4)              # several crossed -> highest, others unspent


class Regimes(unittest.TestCase):
    def test_terciles_pooled_and_deterministic(self):
        rs = rows(90)
        c = ER.regime_cuts(rs)
        self.assertEqual(c, ER.regime_cuts(list(reversed(rs))))
        got = {ER.regime_of(r, c) for r in rs}
        self.assertEqual(got, set(ER.REGIMES))
        self.assertIsNone(ER.regime_of({"trades": None}, c))
        self.assertIsNone(ER.regime_cuts(rows(2)))


class Assess(unittest.TestCase):
    def test_insufficient_evidence_is_evaluating_never_cullable(self):
        for n in (0, 5, 29, 59, 100, 119):
            rs = rows(n, ret=-90000)
            info = ER.assess(rs, cuts_for(rs) if rs else None, 1000)
            self.assertFalse(info["cull_ok"], n)
            self.assertNotEqual(info["status"], "CULLABLE", n)
        self.assertEqual(ER.assess(rows(10), cuts_for(rows(10)), 1000)["status"], "EVALUATING")

    def test_rankable_between_floors(self):
        rs = rows(80, ret=-90000)
        info = ER.assess(rs, cuts_for(rs), 1000)
        self.assertEqual(info["status"], "RANKABLE")
        self.assertTrue(info["thresholds_met"] and not info["cull_ok"])

    def test_missing_regime_coverage_blocks_even_with_many_decisions(self):
        rs = rows(300, ret=-90000, trades_mod=1)                       # every row same trades -> terciles collapse
        info = ER.assess(rs, cuts_for(rs), 1000)
        self.assertFalse(info["cull_ok"])
        self.assertTrue(any("regimes_covered" in w for w in info["reasons"]))

    def test_legitimate_underperformance_culled_only_after_floors_and_look(self):
        rs = rows(150, ret=-50000)
        info = ER.assess(rs, cuts_for(rs), 1000, looks_done=0)
        self.assertEqual(info["status"], "CULLABLE")
        self.assertTrue(all(u < 0 for u in info["ucb_vs_baseline"].values()))
        self.assertEqual(info["looks_done_after"], 1)
        again = ER.assess(rs, cuts_for(rs), 1000, looks_done=info["looks_done_after"])
        self.assertFalse(again["cull_ok"])                              # look consumed: no per-generation re-test
        self.assertIn("no_look_due", " ".join(again["reasons"]))

    def test_good_or_mixed_model_not_cullable(self):
        rs = rows(260, ret=+30000)
        self.assertFalse(ER.assess(rs, cuts_for(rs), 1000)["cull_ok"])
        rs = rows(260, ret=-1000, noise=90000)                          # noisy, slightly negative: UCB spans 0
        self.assertFalse(ER.assess(rs, cuts_for(rs), 1000)["cull_ok"])

    def test_holds_that_equal_baseline_are_not_culled(self):
        rs = rows(260, action="hold")
        self.assertFalse(ER.assess(rs, cuts_for(rs), 1000)["cull_ok"])

    def test_deterministic_and_input_order_independent(self):
        rs = rows(200, ret=-50000)
        a = ER.assess(rs, cuts_for(rs), 1000)
        b = ER.assess(list(reversed(rs)), cuts_for(rs), 1000)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(ER.assess(rs, cuts_for(rs), 1000), sort_keys=True))

    def test_cost_adjustment_applies(self):
        rs = rows(260, ret=+2000)
        for r in rs:
            r["cost_micro"] = 100                                       # 100 micro x 1000 ppm = 100,000 ppm cost per decision
        self.assertTrue(ER.assess(rs, cuts_for(rs), 1000)["cull_ok"])


if __name__ == "__main__":
    unittest.main()
