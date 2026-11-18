"""E6 brain core: determinism, positive / negative controls, failure cases (R2 overlay test file, synthetic data only)."""
import copy
import io
import functools
import importlib.util
import os
import re
import unittest
from contextlib import redirect_stdout

from degenbrain import evidence_rule as ER
from degenbrain import evolution as evo
from degenbrain import selection as SEL
from degenbrain.braincore import evidence as EV
from degenbrain.braincore import experiment as X
from degenbrain.braincore import feed as F
from degenbrain.braincore import trace as TR
from degenbrain.circuits import engine as CE
from degenbrain.circuits import evolve, model
from degenbrain.store import canon, sha

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
GOOD = {"age_blocks": 100, "buy_flow_short_bps": 8000, "trades_per_100b": 10, "price_chg_20_bps": 800,
        "grad_progress_bps": 2000, "creator_tier": "proven", "trades": 10, "impact_small_bps": 30}
NOMEM = {"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": [], "neff_ppm": 0}


def ctx(sig=GOOD, mem=NOMEM, **kw):
    v = {r: {"score": 80} for r in model.SPECIALISTS}
    v["risk"] = {"score": 80, "veto": False, "size_pct": 50}
    d = {"sig": sig, "votes": v, "tax_bps": None, "mem": mem, "friction_ppm": 0, "da_ppm": 0, "prev_act": {},
         "vote_thr": 55, "t": 1, "refs": [1]}
    d.update(kw)
    return d


@functools.lru_cache(maxsize=None)
def arm(world, seed, fee=X.WORLD_FEE_BPS, tax=X.WORLD_TAX_BPS, n=X.N_TOKENS):
    """Full pipeline for one synthetic world (cached per test process)."""
    run = X.decision_stage(world, seed, n, fee, tax, record=True)
    traces = TR.build_traces(run["layer"], run["recorder"])
    return run, traces, X.summarize(world, seed, run, traces)


class TestDeterminism(unittest.TestCase):
    def test_same_seed_gives_identical_hashes_twice(self):
        a = X.decision_stage("planted", 3, 60, record=False)
        b = X.decision_stage("planted", 3, 60, record=False)
        self.assertEqual(sha(canon(a["obs"])), sha(canon(b["obs"])))
        self.assertEqual(a["layer"].circuit_hash(), b["layer"].circuit_hash())
        self.assertEqual(a["layer"].chain.n, b["layer"].chain.n)
        self.assertEqual(EV.lineage_table(a["layer"]), EV.lineage_table(b["layer"]))
        sa = EV.select(EV.decision_rows(a["layer"], EV.obs_store(a["obs"]), a["risk"]))
        sb = EV.select(EV.decision_rows(b["layer"], EV.obs_store(b["obs"]), b["risk"]))
        self.assertEqual(canon(sa), canon(sb))

    def test_recording_traces_does_not_change_any_decision(self):
        a = X.decision_stage("planted", 3, 60, record=False)
        b = X.decision_stage("planted", 3, 60, record=True)
        self.assertEqual(a["layer"].circuit_hash(), b["layer"].circuit_hash())
        self.assertGreater(len(b["recorder"].calls), 0)
        self.assertEqual(CE.evaluate.__qualname__, "evaluate")                  # recorder restored the original

    def test_different_seed_or_world_gives_a_different_chain(self):
        a = X.decision_stage("planted", 3, 60, record=False)["layer"].circuit_hash()
        self.assertNotEqual(a, X.decision_stage("planted", 4, 60, record=False)["layer"].circuit_hash())
        self.assertNotEqual(a, X.decision_stage("null", 3, 60, record=False)["layer"].circuit_hash())

    def test_world_is_synthetic_only(self):
        obs, truth = F.make_world("planted", 1, 40)
        self.assertEqual([o["id"] for o in obs], list(range(1, len(obs) + 1)))
        self.assertTrue(all(o["label"] == "SYNTHETIC_TEST" and o["recorded"] is False and o["source"] == "synthetic"
                            and o["tx"] is None and o["block_hash"] is None for o in obs))
        addrs = {o["token"] for o in obs} | {o["payload"].get("trader") for o in obs if o["payload"].get("trader")} | \
            {o["payload"].get("creator") for o in obs if o["payload"].get("creator")}
        self.assertTrue(all(re.fullmatch(r"0xa11ce0*[0-9a-f]+", a) and len(a) == 42 for a in addrs))   # synthetic
        self.assertTrue(all("type" not in o["payload"] and "hot" not in str(o["payload"]) for o in obs))
        self.assertEqual(set(truth.values()) <= set(F.TYPES), True)
        with self.assertRaises(ValueError):
            F.make_world("recorded", 1, 1)


class TestPositiveControl(unittest.TestCase):
    def test_planted_signal_changes_decisions(self):
        _, _, s = arm("planted", 1)
        r = s["decision_path"]["c0_rates_by_hidden_type"]
        self.assertGreater(r["hot"]["accepted_ppm"], 5 * max(1, r["cold"]["accepted_ppm"]))
        self.assertEqual(r["rug"]["accepted_ppm"], 0)                       # every planted rug entry was blocked
        self.assertGreater(r["rug"]["inhibited_ppm"], 3 * r["cold"]["inhibited_ppm"])

    def test_oracle_control_is_selected_in_the_planted_world(self):
        for seed in (1, 2):
            _, _, s = arm("planted", seed)
            o = s["selection"]["oracle_control"]
            self.assertTrue(o["promotable"], (seed, o["reasons"]))
            self.assertGreater(o["lcb_ppm"], 0)


class TestNegativeControl(unittest.TestCase):
    def test_null_world_promotes_nothing(self):
        for seed in (1, 2):
            run, _, s = arm("null", seed)
            self.assertEqual(s["selection"]["promotable"], [])
            self.assertFalse(s["selection"]["oracle_control"]["promotable"])
            self.assertIsNone(run["layer"].leading)
            self.assertEqual(s["evolution"]["promotion_records"], [])

    def test_costs_remove_the_planted_edge(self):
        _, _, s = arm("planted", 1, 100, 100)
        self.assertFalse(s["selection"]["oracle_control"]["promotable"])
        self.assertIn("mean_value_after_costs_not_positive", s["selection"]["oracle_control"]["reasons"])


class TestFailureCases(unittest.TestCase):
    def test_an_inhibition_blocks_a_decision_that_would_otherwise_be_accepted(self):
        g, w = model.default_genome(), model.weights_of(model.default_genome())
        base = CE.evaluate(g, w, ctx())
        self.assertEqual((base["action"], TR.outcome_of(base["action"], base["reason"])), ("enter", "ACCEPTED"))
        threat = dict(GOOD, sniper_bps=10000, whale_bps=10000, grad_progress_bps=10000, creator_self_buy_bps=10000,
                      age_blocks=0)
        t = CE.evaluate(g, w, ctx(sig=threat))
        self.assertEqual((t["action"], t["reason"], TR.outcome_of(t["action"], t["reason"])),
                         ("abstain", "threat_veto", "INHIBITED"))
        strong = dict(w)
        strong["basal_ganglia_nogo>basal_ganglia_go"] = model.WMAX
        g2 = copy.deepcopy(g)
        g2["nogo_bias_ppm"] = 500_000
        n = CE.evaluate(g2, strong, ctx())
        self.assertEqual((n["action"], n["reason"], TR.outcome_of(n["action"], n["reason"])),
                         ("abstain", "nogo", "INHIBITED"))
        self.assertLess(n["go_ppm"] - n["nogo_ppm"], g2["go_margin_ppm"])
        bad_mem = {"n": 5, "mean_ret_ppm": -200_000, "k": 5, "refs": [1, 2, 3, 4, 5], "neff_ppm": 5_000_000}
        m = CE.evaluate(g, w, ctx(mem=bad_mem))
        self.assertLess(m["go_ppm"], base["go_ppm"])                          # a bad memory inhibits Go

    def test_rug_tokens_are_never_entered(self):
        run, traces, _ = arm("planted", 1)
        rug = [t for t in traces if run["truth"][t["token"]] == "rug"]
        self.assertTrue(rug)
        self.assertFalse([t for t in rug if t["outcome"] == "ACCEPTED"])         # no candidate enters a rug token
        self.assertTrue([t for t in rug if t["candidate"] == "c0" and t["reason"] in ("threat_veto", "risk_veto")])

    def test_selection_refuses_to_promote_thin_evidence(self):
        rows = [{"k": "p:t%d:%d" % (i, i), "policy": "p", "token": "t%d" % i, "obs_id": i, "action": "enter",
                 "status": "resolved", "ret_ppm": 50_000, "ts": i, "trades": 8, "buy_pct": 70, "cost_micro": 0}
                for i in range(10)]                                         # 10 perfect decisions: too few
        out = SEL.evaluate({"p": rows}, EV.SELECTION_CFG)
        self.assertEqual(out["promotable"], [])
        self.assertTrue(any(r.startswith("insufficient_evidence") for r in out["models"]["p"]["reasons"]))
        info = ER.assess(rows, ER.regime_cuts(rows), 0)
        self.assertEqual(info["status"], "EVALUATING")
        self.assertTrue(any("below_rank_floor" in r for r in info["reasons"]))

    def test_circuit_promotion_check_refuses_in_every_e6_arm(self):
        for world in ("planted", "null"):
            run, _, s = arm(world, 1)
            self.assertIsNone(run["layer"].leading)
            for c in s["evolution"]["candidates"]:
                if c["id"] != "c0":
                    self.assertIn("min_closed", c["fails"])                  # < 20 closed shadow trades
        c = evolve.Candidate("cX", model.default_genome(), arm("planted", 1)[0]["risk"])
        for r in (90_000, 80_000, 70_000):
            c.stat.add(r, 1_000_000)
        ok, fails, _ = evolve.promotion_check(c, evo.Stat(), evolve.criteria(), 2.7)
        self.assertFalse(ok)
        self.assertIn("min_closed", fails)
        self.assertIn("welch_t", fails)                                     # undefined statistics never promote

    def test_lineage_integrity_and_tamper_detection(self):
        run, _, s = arm("planted", 1)
        layer = run["layer"]
        self.assertEqual(EV.check_lineage(layer), [])
        kinds = {c["kind"] for c in s["evolution"]["candidates"]}
        self.assertTrue({"root", "research"} <= kinds)
        child = next(layer.cands[i] for i in layer.order if layer.cands[i].kind == "research")
        saved = copy.deepcopy(child.mutation)
        try:
            child.mutation["attempt"] = saved.get("attempt", 0) + 1         # a lineage record that lies about its seed
            self.assertTrue(any("not reproducible" in p for p in EV.check_lineage(layer)))
        finally:
            child.mutation = saved
        old = child.parent_id
        try:
            child.parent_id = "c999"
            self.assertTrue(any("parent c999 missing" in p for p in EV.check_lineage(layer)))
        finally:
            child.parent_id = old
        self.assertEqual(EV.check_lineage(layer), [])


class TestE6ExpectedOutput(unittest.TestCase):
    def test_e6_reproduces_the_stored_expected_output(self):
        spec = importlib.util.spec_from_file_location("run_e6", os.path.join(ROOT, "experiments", "E6_brain_core",
                                                                              "run_e6.py"))
        run_e6 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_e6)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_e6.main(["--check"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("E6 MATCH", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
