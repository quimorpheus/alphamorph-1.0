"""R3: engine-driven interventions (braincore.engine_intervene), full-engine replay (braincore.engine_replay),
the private-vs-public intervention acceptance record and the pre-registered E7 results file.

A1 identity reproduces the baseline trace and the post-observation engine state hashes; A2 no snapshot leak (any arm
order gives identical results, the source state does not move); A3 each arm changes only its declared target before
the first divergent stage; A4 every arm carries a complete step trace with a stage-level diff. Replay: success and
every failure kind (tampered / reordered / truncated log, changed seed, changed configuration, different code hash,
changed behaviour under the same code hash) is detected with the first divergent observation and the hash that
diverged."""
import copy
import hashlib
import importlib.util
import json
import os
import random
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E7 = os.path.join(ROOT, "experiments", "E7_interventions")

from degenbrain.braincore import engine_intervene as EI  # noqa: E402
from degenbrain.braincore import engine_replay as RP  # noqa: E402
from degenbrain.braincore import feed  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Small:
    """planted world, seed 1, 40 tokens: one decision per non-empty stratum, all interventions."""
    T = obs = base = cf = None

    @classmethod
    def get(cls):
        if cls.cf is None:
            cls.T = EI.Tree()
            cls.obs, cls.truth = feed.make_world("planted", 1, n_tokens=40, fee_bps=25, tax_bps=0)
            cls.base = EI.baseline(cls.T, cls.obs)
            picks, cls.sizes = EI.sample(cls.T, cls.base["traces"], 1, "test")
            cls.picks = [t for s in EI.STRATA for t in picks[s]]
            cls.cf = EI.counterfactuals(cls.T, cls.obs, cls.picks, base=cls.base, reverse_check=1, finish=True)
        return cls


class TestEngineInterventions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.S = _Small.get()
        cls.T = cls.S.T

    def test_sample_covers_the_engine_strata(self):
        self.assertEqual(self.S.sizes["INHIBITED/risk_veto"], 0)      # null model port: no specialist votes
        got = {EI.stratum_of(t, self.T) for t in self.S.picks}
        self.assertEqual(got, {"ACCEPTED", "INHIBITED/threat_veto", "INHIBITED/nogo", "REJECTED"})

    def test_a1_identity_reproduces_trace_and_post_state(self):
        for d in self.S.cf["decisions"]:
            self.assertTrue(d["a1_reference_trace_equals_baseline"], d["pick"]["seq"])
            self.assertTrue(d["a1_reference_post_state_equals_forward"], d["pick"]["seq"])
            self.assertEqual(d["reference"]["step"]["circuit"], d["pick"])
            self.assertEqual(d["reference"]["step"]["state"], d["forward_post_state"])
            rep = next(a for a in d["arms"] if a["intervention"]["name"] == "identity_repeat")
            self.assertEqual(rep["changed_fields"], [])
            self.assertEqual(rep["step"], d["reference"]["step"])
        self.assertEqual(self.S.cf["final"], self.S.cf["baseline_final"])

    def test_a1_negative_control_a_wrong_baseline_trace_is_refused(self):
        d = self.S.cf["decisions"][0]
        st = EI.EngineStepper(self.T, self.S.obs)
        st.run_to(d["obs_index"])
        bad = copy.deepcopy(d["pick"])
        bad["go_nogo"]["margin_ppm"] += 1
        with self.assertRaises(EI.Mismatch):
            EI.arms_at(self.T, st.eng, self.S.obs, d["obs_index"], tuple(d["target"]), EI.INTERVENTIONS[:1], bad)

    def test_a2_any_order_gives_identical_results_and_the_source_does_not_move(self):
        for d in self.S.cf["decisions"]:
            self.assertTrue(d["a2_source_unchanged_after_arms"])
        rev = [d["reverse_order_identical"] for d in self.S.cf["decisions"]]
        self.assertEqual([r for r in rev if r is not None], [True])   # first decision in observation order
        d = self.S.cf["decisions"][-1]
        st = EI.EngineStepper(self.T, self.S.obs)
        st.run_to(d["obs_index"])
        before = EI.engine_state(self.T, st.eng)
        order = list(range(len(EI.INTERVENTIONS)))
        random.Random(7).shuffle(order)
        _ref, res = EI.arms_at(self.T, st.eng, self.S.obs, d["obs_index"], tuple(d["target"]), EI.INTERVENTIONS,
                               d["pick"], order=order)
        self.assertEqual(EI.sha_json(res), EI.sha_json(d["arms"]))
        self.assertEqual(EI.engine_state(self.T, st.eng), before)

    def test_a3_each_arm_changes_only_its_declared_target(self):
        order = {s: i for i, s in enumerate(self.T.stages)}
        for d in self.S.cf["decisions"]:
            for a in d["arms"]:
                iv = EI.BY_NAME[a["intervention"]["name"]]
                self.assertTrue(all(a["checks"].values()), (d["pick"]["seq"], iv.name, a["checks"]))
                if a["first_divergent_stage"] is not None:
                    self.assertIsNotNone(iv.entry, iv.name)
                    self.assertGreaterEqual(order[a["first_divergent_stage"]], order[iv.entry], iv.name)
                if iv.scope == "target":
                    for s in EI.UPSTREAM + ("circuit:signals", "circuit_others"):
                        self.assertNotIn(s, a["changed_stages"], (iv.name, s))
                if iv.relax:
                    self.assertEqual(set(a["applied"]), {"relax"}, iv.name)
                if iv.name in ("attention_route_all", "nogo_bias_zero", "placebo_unread_genome_key"):
                    self.assertEqual(set(a["applied"]), {"genome"}, iv.name)
                    self.assertEqual(len(a["applied"]["genome"]), 1, iv.name)
                if iv.name in ("acc_edges_zero", "go_pathway_x2"):
                    self.assertTrue(set(a["applied"]) <= {"weights"}, iv.name)
                if iv.scope == "observation":
                    self.assertEqual(set(a["applied"]) - {"quality"}, set() if iv.quality else {"obs_patch"}, iv.name)
        for d in self.S.cf["decisions"]:
            for a in d["arms"]:
                if a["intervention"]["name"] in ("identity_repeat", "placebo_unread_genome_key"):
                    self.assertEqual(a["changed_fields"], [], a["intervention"]["name"])

    def test_a4_complete_trace_and_stage_diff(self):
        r2_sections = {"signals", "votes", "memory", "inhibition", "go_nogo", "execution", "why", "outcome"}
        for d in self.S.cf["decisions"]:
            for a in d["arms"]:
                st = a["step"]
                self.assertEqual(set(st), {"quality", "intake", "exits", "halts", "entries", "circuit",
                                           "circuit_others", "generation", "ledger", "state"})
                if st["circuit"] is not None:
                    self.assertTrue(r2_sections <= set(st["circuit"]))
                else:
                    self.assertEqual(a["verdict"]["outcome"], "ABSENT")
                self.assertTrue(set(a["changed_stages"]) <= set(self.T.stages))
                self.assertEqual(a["first_divergent_stage"], a["changed_stages"][0] if a["changed_stages"] else None)
            text = EI.render(self.T, d)
            for tag in ("[quality]", "[intake]", "[exits]", "[entries]", "[circuit]", "[generation]", "[ledger]",
                        "DECISION seq=", "why:"):
                self.assertIn(tag, text)

    def test_known_mechanics(self):
        by = {EI.stratum_of(d["pick"], self.T): {a["intervention"]["name"]: a for a in d["arms"]}
              for d in self.S.cf["decisions"]}
        tv = by["INHIBITED/threat_veto"]
        self.assertEqual(tv["threat_veto_off"]["first_divergent_stage"], "circuit:gate")
        self.assertTrue(tv["threat_veto_off"]["outcome_changed"])
        self.assertEqual(tv["amygdala_clamp_all"]["first_divergent_stage"], "circuit:threat")
        q = by["ACCEPTED"]["quality_force_quarantine"]
        if q["seam"]["effective"]:
            self.assertEqual(q["verdict"]["outcome"], "ABSENT")
            self.assertEqual(q["first_divergent_stage"], "quality")

    def test_module_functions_are_restored(self):
        T = self.T
        self.assertIs(T.brain.risk_gate, T.paper.risk_gate)
        self.assertIs(T.runtime.risk_gate, T.paper.risk_gate)
        self.assertIs(T.brain.region_ok, T.signals.region_ok)
        self.assertEqual(T.epoch.selection_epoch.__qualname__, "selection_epoch")
        self.assertEqual(T.evolution.judge_elimination.__qualname__, "judge_elimination")
        self.assertEqual(T.E.evaluate.__qualname__, "evaluate")
        self.assertEqual(T.E.threat.__qualname__, "threat")


class TestReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.T = RP.EI.Tree()
        cls.obs, _ = feed.make_world("planted", 1, n_tokens=40, fee_bps=25, tax_bps=0)
        cls.rec = RP.record(cls.T, cls.obs, every=200, source={"world": "planted", "seed": 1, "n_tokens": 40})

    def _what(self, rep):
        return sorted(h["what"] for h in rep["header"])

    def test_success_identical_state_at_every_checkpoint(self):
        rep = RP.replay(self.T, self.rec, self.obs)
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["checkpoints_compared"], len(self.rec["checkpoints"]))
        self.assertEqual(rep["final"], self.rec["final"])
        self.assertEqual(set(self.rec["final"]), set(RP.CP_KEYS))
        again = RP.record(self.T, self.obs, every=200, source={"world": "planted", "seed": 1, "n_tokens": 40})
        self.assertEqual(again["recording_sha256"], self.rec["recording_sha256"])

    def test_tampered_observation(self):
        obs = copy.deepcopy(self.obs)
        i = next(j for j in range(300, len(obs)) if obs[j]["kind"] == "trade")
        obs[i]["payload"]["isBuy"] = not obs[i]["payload"]["isBuy"]
        rep = RP.replay(self.T, self.rec, obs)
        self.assertFalse(rep["ok"])
        self.assertEqual(self._what(rep), ["log_sha256"])
        self.assertEqual(rep["first_input_divergence"]["index"], i)
        self.assertGreaterEqual(rep["first_state_divergence"]["index"], i)
        self.assertTrue(rep["first_checkpoint_divergence"]["diverged"])

    def test_changed_seed(self):
        rep = RP.replay(self.T, self.rec, self.obs, overrides={"seed": 1338})
        self.assertEqual(self._what(rep), ["config_sha256", "seed"])
        self.assertIsNone(rep["first_input_divergence"])
        self.assertIsNotNone(rep["first_state_divergence"])
        self.assertIn("hashes.lineage_hash", rep["first_checkpoint_divergence"]["diverged"])

    def test_changed_config(self):
        rep = RP.replay(self.T, self.rec, self.obs, overrides={"gen_trades": 6})
        self.assertEqual(self._what(rep), ["config_sha256"])
        self.assertIsNotNone(rep["first_state_divergence"])
        self.assertIn("hashes.tournament_hash", rep["first_checkpoint_divergence"]["diverged"])

    def test_truncated_log(self):
        rep = RP.replay(self.T, self.rec, self.obs[:-100])
        self.assertEqual(self._what(rep), ["log_length", "log_sha256"])
        self.assertEqual(rep["first_input_divergence"], {"index": len(self.obs) - 100, "what": "log_ends_early"})
        self.assertIsNone(rep["first_state_divergence"])          # the recorded prefix replays identically
        self.assertEqual(rep["checkpoints_missing"], [1400, len(self.obs)])
        self.assertFalse(rep["ok"])

    def test_reordered_log(self):
        obs = list(self.obs)
        obs[500], obs[501] = obs[501], obs[500]
        rep = RP.replay(self.T, self.rec, obs)
        self.assertEqual(rep["first_input_divergence"]["index"], 500)
        self.assertEqual(rep["first_state_divergence"]["index"], 500)
        self.assertFalse(rep["ok"])

    def test_different_code_hash(self):
        rec = copy.deepcopy(self.rec)
        rec["code"]["files"]["degenbrain/brain.py"] = "0" * 64
        rec["code"]["sha256"] = EI.sha_json(rec["code"]["files"])
        rep = RP.replay(self.T, rec, self.obs)
        self.assertFalse(rep["ok"])
        self.assertEqual(self._what(rep), ["code_sha256"])
        self.assertEqual(rep["header"][0]["files"]["differ"], ["degenbrain/brain.py"])
        self.assertTrue(rep["behaviour_identical"])           # only the recorded code hash differs

    def test_changed_behaviour_under_the_same_code_hash(self):
        T = self.T
        orig = T.brain.risk_gate
        T.brain.risk_gate = lambda *a, **k: ["simulated_code_change"]
        try:
            rep = RP.replay(T, self.rec, self.obs)
        finally:
            T.brain.risk_gate = orig
        self.assertEqual(rep["header"], [])
        self.assertIsNone(rep["first_input_divergence"])
        self.assertIn("ledger_head", rep["first_state_divergence"]["diverged"])
        self.assertFalse(rep["ok"])

    def test_code_record_lists_the_engine_closure(self):
        files = RP.code_record(self.T)["files"]
        for p in ("degenbrain/brain.py", "degenbrain/modelport.py", "degenbrain/circuits/engine.py",
                  "degenbrain/quality.py", "<overlay>/braincore/engine_run.py"):
            self.assertIn(p, files)
        self.assertNotIn("degenbrain/braincore/engine_intervene.py", files)


class TestInterventionAcceptanceRecord(unittest.TestCase):
    def test_record_is_identical_and_has_no_local_paths(self):
        with open(os.path.join(E7, "acceptance_interventions_private_vs_public.json")) as f:
            txt = f.read()
        rec = json.loads(txt)
        self.assertTrue(rec["identical"])
        self.assertEqual(len(set(rec["output_sha256"].values())), 1)
        self.assertEqual(rec["network_attempts"], 0)
        self.assertEqual(sorted(rec["results"]), ["e6_null_s1", "e6_planted_s1"])
        for name, r in rec["results"].items():
            self.assertTrue(r["forward_final_equals_baseline"], name)
            for d in r["decisions"]:
                self.assertTrue(d["a1_trace"] and d["a1_post_state"] and d["a2_source_unchanged"], name)
                self.assertTrue(all(all(a["checks"].values()) for a in d["arms"].values()), name)
        rp = rec["replay"]
        self.assertTrue(rp["public"]["ok"])
        self.assertTrue(rp["private"]["behaviour_identical"])
        self.assertEqual([h["what"] for h in rp["private"]["header"]], ["code_sha256"])
        self.assertEqual(rp["private"]["final"], rp["public"]["final"])
        self.assertEqual(rp["public"]["final"], rp["recording"]["final"])
        for bad in ("/" + "Users/", "/home/", "\\\\"):
            self.assertNotIn(bad, txt)

    def test_public_side_reproduces_recorded_results(self):
        mod = _load("_e7_iv_accept", os.path.join(E7, "intervention_acceptance.py"))
        with open(mod.RECORD) as f:
            want = json.load(f)["results"]
        T = mod.harness()[0].Tree(True)
        obs = mod.generate_inputs()["e6_null_s1"]
        got = mod.run_interventions(mod.harness()[0], T, "e6_null_s1", obs)
        self.assertEqual(EI.canon_json(got), EI.canon_json(want["e6_null_s1"]))


class TestE7EngineRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = _load("_run_e7_engine", os.path.join(E7, "run_e7_engine.py"))
        with open(cls.R.EXPECTED) as f:
            cls.res = json.load(f)

    def test_preregistration_is_cited_and_unchanged(self):
        pr = self.res["preregistration"]
        self.assertEqual(pr["registered_blob_sha1"], self.R.PREREG_BLOB)
        self.assertTrue(pr["registered_text_unchanged"])
        self.assertEqual(self.R.prereg_record()["registered_text_unchanged"], True)
        self.assertEqual(len(pr["commit"]), 40)

    def test_units_and_aggregates_are_consistent(self):
        units = self.res["units"]
        self.assertEqual(len(units), 20)
        for u in units:
            body = {k: v for k, v in u.items() if k != "unit_sha256"}
            self.assertEqual(EI.sha_json(body), u["unit_sha256"])
        self.assertEqual(EI.canon_json(self.R.aggregate(units)), EI.canon_json(self.res["results"]))

    def test_controls_and_validity(self):
        r = self.res["results"]
        for name in self.R.CONTROLS:
            self.assertEqual(r["controls"][name]["flips"], 0, name)
            self.assertEqual(r["controls"][name]["arms_with_any_changed_field"], 0, name)
        v = r["validity_failures"]
        for k in ("a1_trace", "a1_post_state", "a2_source_unchanged", "a2_reverse_order_identical",
                  "a3_arm_failures", "forward_final_differs_from_baseline"):
            self.assertEqual(v[k], 0, k)
        self.assertEqual(v["a2_reverse_order_checked"], 20)

    def test_harness_hash_matches_the_files(self):
        self.assertEqual(self.res["harness_sha256"], self.R.harness_sha256())

    def test_statistics_helpers(self):
        R = self.R
        self.assertEqual(R.wilson(0, 10), [0.0, 0.277533])            # z^2 / (n + z^2)
        self.assertAlmostEqual(R.mcnemar_one_sided(5, 0), 1 / 32)
        self.assertEqual(R.mcnemar_one_sided(0, 0), 1.0)
        for got, want in zip(R.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06]):
            self.assertAlmostEqual(got, want)

    def test_registered_text_prefix(self):
        with open(self.R.PREREG, "rb") as f:
            data = f.read()
        blob = hashlib.sha1(b"blob %d\0" % self.R.PREREG_BYTES + data[:self.R.PREREG_BYTES]).hexdigest()
        self.assertEqual(blob, self.R.PREREG_BLOB)


if __name__ == "__main__":
    unittest.main()
