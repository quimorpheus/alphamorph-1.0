"""Decision trace tool: explains ACCEPTED, INHIBITED and REJECTED decisions and refuses to explain a decision it cannot
reproduce (R2 overlay test file, synthetic data only)."""
import copy
import importlib.util
import io
import json
import os
import unittest
from contextlib import redirect_stdout

from degenbrain.braincore import experiment as X
from degenbrain.braincore import trace as TR
from degenbrain.circuits import engine as CE
from degenbrain.circuits import model

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_spec = importlib.util.spec_from_file_location("decision_trace", os.path.join(ROOT, "tools", "decision_trace.py"))
decision_trace = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(decision_trace)

_RUN = {}


def small():
    if "r" not in _RUN:
        run = X.decision_stage("planted", 1, 60, record=True)
        _RUN["r"] = (run, TR.build_traces(run["layer"], run["recorder"]))
    return _RUN["r"]


class TestTraceContent(unittest.TestCase):
    def test_every_decision_is_traced_and_classified(self):
        run, traces = small()
        n_dec = sum(1 for r in run["layer"].cs.chain_rows() if r["type"] == "decision")
        self.assertEqual(len(traces), n_dec)
        self.assertEqual({t["outcome"] for t in traces}, set(TR.OUTCOMES))
        for t in traces:
            self.assertEqual(t["outcome"], TR.outcome_of(t["action"], t["reason"]))
            self.assertTrue(t["why"].startswith(t["outcome"]))

    def test_accepted_trace_explains_margin_and_absence_of_veto(self):
        _, traces = small()
        t = next(t for t in traces if t["outcome"] == "ACCEPTED")
        g = t["go_nogo"]
        self.assertGreaterEqual(g["margin_ppm"], g["required_margin_ppm"])
        self.assertGreaterEqual(g["go_ppm"], g["go_floor_ppm"])
        self.assertLess(t["inhibition"]["threat_ppm"], t["inhibition"]["veto_ppm"])
        self.assertTrue(t["signals"]["fired"])
        self.assertIn("beat No-Go", t["why"])
        text = TR.render(t)
        for w in ("signals:", "memory:", "threat (amygdala)", "conflict (ACC)", "go/no-go:", "inputs to Go"):
            self.assertIn(w, text)

    def test_inhibited_traces_name_the_inhibitory_term(self):
        _, traces = small()
        inh = [t for t in traces if t["outcome"] == "INHIBITED"]
        self.assertTrue(inh)
        for t in inh:
            r = TR.base_reason(t["reason"])
            self.assertIn(r, TR.INHIBITORY)
            if r == "threat_veto":
                self.assertGreaterEqual(t["inhibition"]["threat_ppm"], t["inhibition"]["veto_ppm"])
                self.assertIn("threat", t["why"])
            elif r == "acc_conflict":
                self.assertGreaterEqual(t["inhibition"]["acc_conflict_ppm"], t["inhibition"]["acc_abstain_ppm"])
            elif r == "nogo":
                g = t["go_nogo"]
                self.assertTrue(g["margin_ppm"] < g["required_margin_ppm"] or g["go_ppm"] < g["go_floor_ppm"])
                self.assertIn("Go/No-Go competition lost", t["why"])
            else:
                self.assertTrue(t["votes"]["risk_veto"])

    def test_rejected_traces_say_no_inhibition_was_needed_or_name_the_stage(self):
        _, traces = small()
        rej = [t for t in traces if t["outcome"] == "REJECTED"]
        self.assertTrue(rej)
        for t in rej:
            r = TR.base_reason(t["reason"])
            self.assertNotIn(r, TR.INHIBITORY)
            if r == "no_plan":
                self.assertLess(t["go_nogo"]["plan_ppm"], t["go_nogo"]["plan_threshold_ppm"])
            elif r == "no_attention":
                self.assertLess(t["signals"]["attention_ppm"], t["signals"]["attention_floor_ppm"])

    def test_memory_retrieval_is_reported_with_episodes(self):
        _, traces = small()
        t = next(t for t in traces if t["memory"]["n"] >= 2)
        self.assertEqual(len(t["memory"]["episodes"]), t["memory"]["n"])
        self.assertIn(t["memory"]["polarity"], ("+", "-"))


class TestTraceRefusesWhatItCannotReproduce(unittest.TestCase):
    def test_a_tampered_record_is_not_explained(self):
        run, traces = small()
        rec = run["recorder"]
        t = next(t for t in traces if t["outcome"] == "ACCEPTED")
        rows = [r for r in run["layer"].cs.chain_rows() if r["type"] == "decision"]
        i = next(k for k, r in enumerate(rows) if r["seq"] == t["seq"])
        call = rec.calls[i]
        body = json.loads(rows[i]["body"])["body"]
        TR.explain(rec.genomes[call["ghash"]], call["weights"], call["ctx"], body)          # untouched: fine
        tampered = dict(body, go=body["go"] + 1)
        with self.assertRaises(TR.TraceMismatch):
            TR.explain(rec.genomes[call["ghash"]], call["weights"], call["ctx"], tampered)
        tampered = dict(body, action="abstain", reason="threat_veto")
        with self.assertRaises(TR.TraceMismatch):
            TR.explain(rec.genomes[call["ghash"]], call["weights"], call["ctx"], tampered)
        ctx2 = copy.deepcopy(call["ctx"])
        ctx2["sig"]["sniper_bps"] = 10_000
        ctx2["sig"]["grad_progress_bps"] = 10_000
        with self.assertRaises(TR.TraceMismatch):
            TR.explain(rec.genomes[call["ghash"]], call["weights"], ctx2, body)

    def test_pairing_count_mismatch_is_detected(self):
        run, _ = small()
        rec = copy.copy(run["recorder"])
        rec.calls = run["recorder"].calls[:-1]
        with self.assertRaises(TR.TraceMismatch):
            TR.build_traces(run["layer"], rec)

    def test_outcome_classes(self):
        self.assertEqual(TR.outcome_of("enter", "go"), "ACCEPTED")
        self.assertEqual(TR.outcome_of("enter", "sensory_only"), "ACCEPTED")
        for r in ("risk_veto", "threat_veto", "acc_conflict", "nogo", "sensory_only:nogo"):
            self.assertEqual(TR.outcome_of("abstain", r), "INHIBITED")
        for r in ("no_plan", "sensory_only:no_attention", "off_regime", "risk_gate", "below_min_size"):
            self.assertEqual(TR.outcome_of("abstain", r), "REJECTED")
        self.assertEqual(set(TR.INHIBITORY), set(model.VETO_REASONS) | {"nogo"})


class TestTraceToolAndSample(unittest.TestCase):
    def test_cli_prints_accepted_inhibited_rejected(self):
        for outcome, needle in (("ACCEPTED", "-> ACCEPTED"), ("INHIBITED", "-> INHIBITED"), ("REJECTED", "-> REJECTED")):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = decision_trace.main(["--arm", "planted", "--candidate", "c0", "--outcome", outcome, "--limit", "1"])
            self.assertEqual(rc, 0)
            self.assertIn(needle, buf.getvalue())
            self.assertIn("why: " + outcome, buf.getvalue())

    def test_stored_sample_covers_all_three_outcomes(self):
        with open(os.path.join(ROOT, "experiments", "E6_brain_core", "sample_traces.txt")) as f:
            txt = f.read()
        for w in ("-> ACCEPTED", "-> INHIBITED", "-> REJECTED", "reason threat_veto", "reason risk_veto",
                  "reason acc_conflict", "nogo", "no_plan", "Synthetic data only"):
            self.assertIn(w, txt)
        with open(os.path.join(ROOT, "experiments", "E6_brain_core", "expected_e6.json")) as f:
            exp = json.load(f)
        self.assertEqual({s["outcome"] for s in exp["sample_traces"]}, set(TR.OUTCOMES))

    def test_explain_is_pure(self):
        g, w = model.default_genome(), model.weights_of(model.default_genome())
        sig = {"age_blocks": 100, "buy_flow_short_bps": 8000, "trades_per_100b": 10, "price_chg_20_bps": 800,
               "grad_progress_bps": 2000, "creator_tier": "proven", "trades": 10, "impact_small_bps": 30}
        c = {"sig": sig, "votes": {}, "tax_bps": None, "mem": {"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": []},
             "friction_ppm": 0, "da_ppm": 0, "prev_act": {}, "vote_thr": 55, "t": 1, "refs": [1]}
        out = CE.evaluate(g, w, c)
        body = {"go": out["go_ppm"], "nogo": out["nogo_ppm"], "threat": out["threat_ppm"], "combined": out["combined_ppm"],
                "spread": out["spread_ppm"], "gate": out["gate"], "iters": out["iters"], "converged": out["converged"],
                "sens": out["sens_ppm"], "plan": out["plan_ppm"], "attn": out["attention_ppm"], "action": out["action"],
                "reason": out["reason"]}
        a = TR.explain(g, w, copy.deepcopy(c), body)
        b = TR.explain(g, w, copy.deepcopy(c), body)
        self.assertEqual(a, b)
        self.assertEqual(a["outcome"], TR.outcome_of(out["action"], out["reason"]))


if __name__ == "__main__":
    unittest.main()
