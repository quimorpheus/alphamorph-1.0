"""R3: single-observation counterfactual interventions (degenbrain/braincore/intervene.py, E7)."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E7 = os.path.join(ROOT, "experiments", "E7_interventions")

from degenbrain.braincore import intervene as IV  # noqa: E402
from degenbrain.braincore.fixture import run_fixture  # noqa: E402
from degenbrain.circuits import engine as E  # noqa: E402
from degenbrain.store import canon, sha  # noqa: E402

_spec = importlib.util.spec_from_file_location("run_e7", os.path.join(E7, "run_e7.py"))
run_e7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_e7)

E6_PLANTED_HEAD = "641e2a29167209cec1c93274e3851296f061bc3c2d6e6b982f9bfb1e87b1ed6f"   # experiments/E6 expected_e6.json


class _Shared:
    obs = truth = base = None

    @classmethod
    def get(cls):
        if cls.base is None:
            cls.obs, cls.truth = IV.world()
            cls.base = IV.baseline(cls.obs)
        return cls.obs, cls.truth, cls.base


class TestReplay(unittest.TestCase):
    def test_stepper_equals_run_fixture_and_e6(self):
        obs, _truth, base = _Shared.get()
        self.assertEqual(base["head"], E6_PLANTED_HEAD)
        layer = run_fixture([dict(o) for o in obs[:600]])
        st = IV.replay_to(obs, 600)
        self.assertEqual(st.layer.circuit_hash(), layer.circuit_hash())
        self.assertEqual(st.layer.chain.n, layer.chain.n)

    def test_replay_is_deterministic_and_snapshot_is_independent(self):
        obs, _t, _b = _Shared.get()
        a, b = IV.replay_to(obs, 500), IV.replay_to(obs, 500)
        self.assertEqual(IV.state_digest(a), IV.state_digest(b))
        snap = IV.snapshot(a)
        d0 = IV.state_digest(snap)
        for o in obs[500:700]:          # advancing the original does not move the snapshot, and vice versa
            a.step(o)
        self.assertEqual(IV.state_digest(snap), d0)
        for o in obs[500:700]:
            snap.step(o)
        self.assertEqual(IV.state_digest(snap), IV.state_digest(a))
        self.assertEqual(snap.layer.circuit_hash(), a.layer.circuit_hash())

    def test_seed_change_is_detected(self):
        obs, _t, _b = _Shared.get()
        obs2, _ = IV.world(seed=2)
        self.assertNotEqual(sha(canon(obs)), sha(canon(obs2)))
        self.assertNotEqual(IV.state_digest(IV.replay_to(obs, 300)), IV.state_digest(IV.replay_to(obs2, 300)))


class TestInterventions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs, cls.truth, cls.base = _Shared.get()
        picks = {n: t for n, _d, t in run_e7.pick(cls.base["traces"], cls.truth)}
        cls.cf = {n: IV.counterfactual(cls.obs, picks[n]["seq"], base=cls.base)
                  for n in ("borderline_nogo", "rug_threat_veto")}

    def test_identity_reproduces_the_r2_trace(self):
        for name, cf in self.cf.items():
            r2 = next(t for t in self.base["traces"] if t["seq"] == cf["seq"])
            self.assertEqual(cf["baseline_trace"], r2, name)
            k = self.base["step_of_seq"][cf["seq"]]
            snap = IV.replay_to(self.obs, k)
            arm = IV.run_arm(snap, self.obs[k], cf["candidate"], cf["ordinal_in_step"], IV.IDENTITY)
            self.assertEqual(arm["trace"], r2, name)
            self.assertEqual(arm["applied"], {})

    def test_each_intervention_changes_only_its_target(self):
        expect_genome = {"attention_route_all": {"top_k"}, "nogo_bias_zero": {"nogo_bias_ppm"}}
        for name, cf in self.cf.items():
            for a in cf["arms"]:
                n = a["intervention"]["name"]
                self.assertTrue(a["other_decisions_unchanged"], (name, n))
                ap = a["applied"]
                if n in expect_genome:
                    self.assertEqual(set(ap), {"genome"}, n)
                    self.assertEqual(set(ap["genome"]), expect_genome[n], n)
                elif n in ("attention_floor_off", "nogo_gate_off", "threat_veto_off", "acc_veto_off"):
                    self.assertEqual(set(ap), {"relax"}, n)
                elif n.startswith("amygdala_clamp"):
                    self.assertEqual(set(ap), {"threat_wrapper"}, n)
                elif n == "memory_ablate":
                    self.assertEqual(ap, {"mem_k": 0}, n)
                elif n == "acc_edges_zero":
                    self.assertEqual(set(ap), {"weights"}, n)
                    self.assertTrue(all(k.startswith("acc>") and v[1] == 0 for k, v in ap["weights"].items()))
                elif n == "go_pathway_x2":
                    self.assertEqual(set(ap), {"weights"}, n)
                    self.assertTrue(all(k.endswith(">basal_ganglia_go") and v[1] >= v[0] for k, v in ap["weights"].items()))
                elif n == "plasticity_reset":
                    self.assertTrue(set(ap) <= {"weights"}, n)
                elif n == "selection_swap":
                    self.assertTrue("swapped_from" in ap or "skipped" in ap, n)
                # a gate relaxation can only change the gate or later stages
                if n in ("nogo_gate_off", "threat_veto_off", "acc_veto_off", "attention_floor_off") and a["differs"]:
                    self.assertIn(a["first_changed_stage"], ("gate", "regime", "execution", "verdict"), n)

    def test_module_functions_are_restored(self):
        self.assertEqual(E.evaluate.__module__, "degenbrain.circuits.engine")
        self.assertEqual(E.evaluate.__name__, "evaluate")
        self.assertEqual(E.threat.__name__, "threat")
        self.assertEqual(E.evaluate.__qualname__, "evaluate")

    def test_known_outcomes(self):
        b = {a["intervention"]["name"]: a for a in self.cf["borderline_nogo"]["arms"]}
        self.assertEqual(self.cf["borderline_nogo"]["baseline"]["outcome"], "INHIBITED")
        self.assertTrue(b["nogo_gate_off"]["differs"])
        self.assertEqual(b["nogo_gate_off"]["verdict"]["outcome"], "ACCEPTED")
        self.assertEqual(b["nogo_gate_off"]["first_changed_stage"], "gate")
        self.assertFalse(b["attention_route_all"]["differs"])
        r = {a["intervention"]["name"]: a for a in self.cf["rug_threat_veto"]["arms"]}
        self.assertEqual(r["threat_veto_off"]["verdict"]["outcome"], "REJECTED")
        self.assertEqual(r["amygdala_clamp_all"]["first_changed_stage"], "threat")
        self.assertFalse(r["memory_ablate"]["differs"])

    def test_unknown_target_fails_loudly(self):
        cf = self.cf["borderline_nogo"]
        k = self.base["step_of_seq"][cf["seq"]]
        snap = IV.replay_to(self.obs, k)
        with self.assertRaises(LookupError):
            IV.run_arm(snap, self.obs[k], "c_does_not_exist", 0, IV.IDENTITY)


class TestE7Record(unittest.TestCase):
    def test_e7_reproduces_and_tamper_is_detected(self):
        res, text = run_e7.run()
        with open(run_e7.EXPECTED) as f:
            self.assertEqual(f.read(), run_e7._dump(res))
        with open(run_e7.SAMPLES) as f:
            self.assertEqual(f.read(), text)
        d = tempfile.mkdtemp()
        try:
            bad = os.path.join(d, "expected_e7.json")
            shutil.copy(run_e7.EXPECTED, bad)
            with open(bad) as f:
                rec = json.load(f)
            rec["table"]["borderline_nogo"]["nogo_gate_off"] = "="
            with open(bad, "w") as f:
                f.write(run_e7._dump(rec))
            old = run_e7.EXPECTED
            run_e7.EXPECTED = bad
            try:
                self.assertEqual(run_e7.main(["--check"]), 1)
            finally:
                run_e7.EXPECTED = old
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
