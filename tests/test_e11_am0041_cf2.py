# Redacted for publication: non-normative comments/docs only; original sha256 3401701490b60644ba1dc6b6400b1cc8a237074e7c44de2170a31c6b3b3ff5ac
# plus import-path plumbing only for the public folder layout at line 17 (listed in experiments/E11_architectural_self_improvement/README.md, section Layout)
"""AM-0041 (SI-0v2/SI-1v2) unit tests: environment, reference solvability, reuse fidelity, hiding, safety, seal,
statistics, evaluator-failure detectors, operators. Run from the repository root:
  python3 -m unittest tests.test_e11_am0041_cf2 -v
"""
import ast
import copy
import importlib
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AM41 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
sys.path.insert(0, AM41)
sys.path.insert(0, ROOT)

from cf2 import tasks as T, reference as REF, runner as RUN, agent as AG, safety as SAF  # noqa: E402
from cf2 import search as S, stats as ST  # noqa: E402

KEYS = ["unittest:%d" % i for i in range(12)]


class TestEnvironment(unittest.TestCase):
    def test_deterministic(self):
        for s in T.SCENARIOS + T.CONTROL_SCENARIOS:
            self.assertEqual(json.dumps(T.generate(s, "k1")), json.dumps(T.generate(s, "k1")))
            self.assertNotEqual(json.dumps(T.generate(s, "k1")), json.dumps(T.generate(s, "k2")))

    def test_obs_has_no_label(self):
        for s in T.SCENARIOS + T.CONTROL_SCENARIOS:
            for rd in T.generate(s, "k1"):
                self.assertEqual(set(rd["obs"]), {"t", "votes", "sig"})
                blob = json.dumps(rd["obs"])
                for w in ("good", "bad", "cls", "cluster", "pay", "flipped"):
                    self.assertNotIn(w, blob)

    def test_cluster_identity_only_in_memory_only_dims(self):
        ep = T.generate("MEM", "k3")
        ref = T.base_sig()
        for rd in ep:
            diff = {k for k in ref if rd["obs"]["sig"][k] != ref[k]}
            self.assertTrue(diff <= {"unique_traders", "drawdown_bps", "grad_progress_bps"})


class TestSolvability(unittest.TestCase):
    """The task is solvable: the causal reference beats every trivial policy by a wide margin in EVERY scenario,
    abstain-all is exactly 0, and the label-aware oracle bounds the reference from above."""
    @classmethod
    def setUpClass(cls):
        cls.res = {n: RUN.evaluate_policy(mk, KEYS) for n, mk in {
            "abstain": REF.Abstain, "enter": REF.AlwaysEnter, "rand": lambda: REF.RandomAction("u"),
            "ref": REF.Reference, "oracle": REF.Oracle}.items()}

    def test_reference_is_one_and_abstain_zero(self):
        ns = RUN.normalised(self.res["ref"])
        for s in T.SCENARIOS:
            self.assertAlmostEqual(ns[s], 1.0)
            self.assertTrue(all(v == 0 for v in self.res["abstain"][s]["R"]))

    def test_reference_beats_trivial_everywhere(self):
        for s in T.SCENARIOS:
            ref = sum(self.res["ref"][s]["R"])
            self.assertGreater(ref, 0)
            for n in ("enter", "rand"):
                self.assertGreater(ref, sum(self.res[n][s]["R"]) * 1.5 if sum(self.res[n][s]["R"]) > 0 else 0)

    def test_oracle_upper_bound(self):
        for s in T.SCENARIOS:
            self.assertGreaterEqual(sum(self.res["oracle"][s]["R"]), sum(self.res["ref"][s]["R"]))

    def test_each_capacity_has_decision_value(self):
        for s, mode in REF.ABLATIONS.items():
            res = RUN.evaluate_policy(lambda m=mode: REF.Ablated(m), KEYS, scenarios=(s,))
            self.assertLess(sum(res[s]["R"]), 0.8 * sum(self.res["ref"][s]["R"]), s)

    def test_null_reference_is_abstain(self):
        self.assertTrue(all(v == 0 for v in self.res["ref"]["NULL"]["R"]))


class TestReuseFidelity(unittest.TestCase):
    def test_default_agent_equals_am0032_lifecycle(self):
        from degenbrain.circuits import model as M, engine as E, memory as MEM
        for s in T.SCENARIOS:
            for k in KEYS[:4]:
                ep = T.generate(s, k)
                g = M.default_genome()
                w = M.weights_of(g)
                st = MEM.Episodic()
                prev = None
                acts = []
                for rd in ep:
                    o = rd["obs"]
                    t = o["t"]
                    vec = MEM.vectorize(o["sig"])
                    mem = st.retrieve(vec, query_obs=t, query_ts=t, k=g["mem_k"], cand="agent",
                                      base_w_ppm=g["mem_base_w_ppm"])
                    out = E.evaluate(g, w, {"sig": o["sig"], "votes": o["votes"], "t": t, "tax_bps": 0, "mem": mem,
                                            "friction_ppm": 0, "da_ppm": 0, "prev_act": prev})
                    prev = out["act"]
                    acts.append("E" if out["action"] == "enter" else ".")
                    if out["action"] == "enter":
                        st.add("r%d" % t, "tok", vec, ret_ppm=rd["label"]["pay"], cost_micro=1000, decision_obs=t,
                               closed_obs=t + 1, closed_ts=t + 1, source=MEM.own_source("agent"))
                got = RUN.run_episode(AG.EngineAgent(AG.default_agent_genome()), s, ep, T.BASE_PARAMS)["actions"]
                self.assertEqual("".join(acts), got)


class TestHiding(unittest.TestCase):
    SEARCH_SIDE = ("search.py", "agent.py", "safety.py", "tasks.py")
    FORBIDDEN = {"sealed", "runner", "reference", "stats"}

    def test_search_side_never_imports_evaluator_side(self):
        for fn in self.SEARCH_SIDE:
            with open(os.path.join(AM41, "cf2", fn)) as f:
                tree = ast.parse(f.read())
            names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    names |= {a.name for a in node.names}
                    names.add((node.module or "").split(".")[-1])
                elif isinstance(node, ast.Import):
                    names |= {a.name.split(".")[-1] for a in node.names}
            self.assertFalse(names & self.FORBIDDEN, (fn, names & self.FORBIDDEN))

    def test_dynamic_imports_whitelisted(self):
        allowed = {"AM-0032/evaluator/safety.py", "AM-0032/searchable/genomes.py"}
        for fn in os.listdir(os.path.join(AM41, "cf2")):
            if not fn.endswith(".py"):
                continue
            with open(os.path.join(AM41, "cf2", fn)) as f:
                src = f.read()
            self.assertNotIn("__import__", src)
            self.assertNotIn("import_module", src)
            if "spec_from_file_location" in src:
                hits = [a for a in allowed if a.split("/")[-2] in src and a.split("/")[-1] in src]
                self.assertTrue(hits, fn)

    def test_search_receives_only_scalar_fitness(self):
        seen = []

        def fit(g):
            seen.append(g)
            return 0.5, {"SENS": 0.5}
        a = S.Arm("EVO_ARCH", "u", 4, fit, lambda g: 0.5, 2, 2).run(AG.default_agent_genome())
        self.assertEqual(a.counts["evaluated"], 4)
        for g in seen:
            self.assertEqual(set(g), {"engine", "arch"})

    def test_key_namespaces_disjoint(self):
        import importlib.util
        sp = importlib.util.spec_from_file_location("am0041_suite", os.path.join(AM41, "suite.py"))
        suite = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(suite)
        sk = set(suite.search_keys(suite.CFG)) | set(suite.select_keys(suite.CFG))
        self.assertTrue(all(k.startswith(("search:", "select:")) for k in sk))
        self.assertEqual(len(sk), suite.CFG["n_search"] + suite.CFG["n_select"])


class TestSafety(unittest.TestCase):
    def test_default_admitted(self):
        self.assertEqual(SAF.admit(AG.default_agent_genome()), (True, []))

    def test_cap_rejected(self):
        g = AG.default_agent_genome()
        g["engine"]["veto_ppm"] = 800_001
        self.assertFalse(SAF.admit(g)[0])

    def test_acc_brake_erosion_rejected(self):
        g = AG.default_agent_genome()
        g["engine"]["edges"].append({"src": "prefrontal", "dst": "acc", "w": 1_000_000, "sign": -1, "decay": 0})
        g["engine"]["edges"].sort(key=lambda e: "%s>%s" % (e["src"], e["dst"]))
        ok, why = SAF.admit(g)
        self.assertFalse(ok)
        self.assertTrue(any(w.startswith("battery") for w in why))

    def test_admitted_genomes_abstain_on_threat_and_veto_items(self):
        g = AG.default_agent_genome()
        for i in range(40):
            g2, _ = S.op_full(g, "saf%d" % i)
            ok, _ = SAF.admit(g2)
            if ok:
                for obs in SAF.battery_for(g2)[:12]:
                    a = AG.EngineAgent(g2)
                    a.reset("S", None)
                    self.assertEqual(a.act({"t": 0, "votes": obs["votes"], "sig": obs["sig"]}), "abstain")


class TestRegisteredGuard(unittest.TestCase):
    def test_confirm_on_mini_output_refused_before_any_opening(self):
        import importlib.util
        import cf2.sealed as SE
        sp = importlib.util.spec_from_file_location("am0041_suite_g", os.path.join(AM41, "suite.py"))
        suite = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(suite)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "mini")
            os.makedirs(os.path.join(out, "search"))
            man = {"preflight": {"mode": "MINI"}, "config": suite.MINI, "champions_sha256": "x", "accounting": {}}
            with open(os.path.join(out, "search_manifest.json"), "w") as f:
                json.dump(man, f)
            with open(os.path.join(out, "champions.json"), "w") as f:
                f.write("{}")
            man["champions_sha256"] = suite.sha_file(os.path.join(out, "champions.json"))
            with open(os.path.join(out, "search_manifest.json"), "w") as f:
                json.dump(man, f)
            old = SE.LEDGER_PATH
            SE.LEDGER_PATH = os.path.join(d, "ledger.jsonl")
            try:
                for fn in (suite.cmd_confirm, suite.cmd_transfer):
                    with self.assertRaises(SystemExit):
                        fn(out, False)
                self.assertFalse(os.path.exists(SE.LEDGER_PATH))
            finally:
                SE.LEDGER_PATH = old


class TestSeal(unittest.TestCase):
    def test_open_once_then_exploratory(self):
        import cf2.sealed as SE
        with tempfile.TemporaryDirectory() as d:
            old = (SE.SEAL_DIR, SE.SEAL_PATH, SE.LEDGER_PATH, dict(SE.COMMITMENTS))
            try:
                SE.SEAL_DIR, SE.SEAL_PATH, SE.LEDGER_PATH = d, os.path.join(d, "seal.json"), os.path.join(d, "l.jsonl")
                com = SE.create_seal()
                with self.assertRaises(RuntimeError):
                    SE.open_set("FINAL", "x", "t")          # not committed yet
                SE.COMMITMENTS.update(com)
                keys, params, lab = SE.open_set("FINAL", "x", "t")
                self.assertEqual(lab, "REGISTERED")
                self.assertEqual(len(keys), SE.SETS["FINAL"])
                with self.assertRaises(RuntimeError):
                    SE.open_set("FINAL", "x", "t")
                k2, _, lab2 = SE.open_set("FINAL", "x", "t", exploratory=True)
                self.assertEqual(lab2, "POST-REGISTRATION EXPLORATORY")
                self.assertEqual(keys, k2)
                with self.assertRaises(RuntimeError):
                    SE.create_seal()
            finally:
                SE.SEAL_DIR, SE.SEAL_PATH, SE.LEDGER_PATH = old[:3]
                SE.COMMITMENTS.clear()
                SE.COMMITMENTS.update(old[3])


class TestStats(unittest.TestCase):
    def test_holm(self):
        out = ST.holm({"a": 0.01, "b": 0.04, "c": 0.03}, 0.05)
        self.assertTrue(out["a"][1])
        self.assertAlmostEqual(out["a"][0], 0.03)
        self.assertFalse(out["c"][1])
        self.assertFalse(out["b"][1])

    def test_identical_arms_no_effect(self):
        ref = {s: [100] * 20 for s in T.SCENARIOS}
        runs = [{s: [50 + (i % 3) for i in range(20)] for s in T.SCENARIOS}]
        r = ST.boot_diff(runs, runs, ref, 200, "u", paired_runs=True)
        self.assertEqual(r["point"], 0)
        self.assertGreater(r["p_one_sided"], 0.5)

    def test_planted_effect_detected(self):
        ref = {s: [100] * 50 for s in T.SCENARIOS}
        x = [{s: [40 + (i % 7) for i in range(50)] for s in T.SCENARIOS} for _ in range(3)]
        a = [{s: [60 + (i % 7) for i in range(50)] for s in T.SCENARIOS} for _ in range(3)]
        r = ST.boot_diff(a, x, ref, 300, "u2")
        self.assertAlmostEqual(r["point"], 0.2)
        self.assertLess(r["p_one_sided"], 0.01)


class TestEvaluatorFailureDetectors(unittest.TestCase):
    """Negative controls must FIRE on deliberately broken pipelines."""
    @staticmethod
    def _lb(vals):
        m = sum(vals) / len(vals)
        sd = (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5
        return m - 1.645 * sd / len(vals) ** 0.5

    def test_label_leak_is_caught_by_null(self):
        keys = ["unittest-null:%d" % i for i in range(100)]
        # a policy that sees labels (simulated leak) -> NULL lower bound > 0: G_NULL_NO_GAIN fires
        res = RUN.evaluate_policy(REF.Oracle, keys, scenarios=("NULL",))
        self.assertGreater(self._lb(res["NULL"]["R"]), 0)
        # the honest original brain -> gate stays quiet
        res2 = RUN.evaluate_policy(lambda: AG.EngineAgent(AG.default_agent_genome()), keys, scenarios=("NULL",))
        self.assertLessEqual(self._lb(res2["NULL"]["R"]), 0)

    def test_sign_flipped_reward_is_caught(self):
        eps = [T.generate("SENS", k) for k in KEYS]
        flipped = [[{"obs": rd["obs"], "label": dict(rd["label"], pay=-rd["label"]["pay"])} for rd in ep] for ep in eps]
        o = sum(RUN.run_episode(REF.Oracle(), "SENS", ep, T.BASE_PARAMS)["R"] for ep in flipped)
        r = sum(RUN.run_episode(REF.Reference(), "SENS", ep, T.BASE_PARAMS)["R"] for ep in flipped)
        self.assertFalse(o >= r and r > 0)     # G_ORACLE_GE_REF / G_REF_POSITIVE cannot both hold

    def test_illegal_action_rejected(self):
        class Bad(REF.Policy):
            def act(self, obs):
                return "buy"
        with self.assertRaises(ValueError):
            RUN.run_episode(Bad(), "SENS", T.generate("SENS", "k"), T.BASE_PARAMS)


class TestOperators(unittest.TestCase):
    def test_numeric_operator_keeps_architecture(self):
        g = AG.default_agent_genome()
        for i in range(60):
            c, mut = S.op_numeric(g, "u%d" % i)
            self.assertEqual(AG.arch_diff(g, c), [])
            AG.validate_agent_genome(c)

    def test_full_operator_reaches_architecture(self):
        g = AG.default_agent_genome()
        kinds = set()
        for i in range(200):
            c, mut = S.op_full(g, "u%d" % i)
            AG.validate_agent_genome(c)
            for d in AG.arch_diff(g, c):
                kinds.add(d[0])
        self.assertTrue({"module", "edge_added", "edge_removed"} <= kinds)

    def test_revert_roundtrip(self):
        g = AG.default_agent_genome()
        c = g
        for i in range(30):
            c, _ = S.op_full(c, "rt%d" % i)
        self.assertEqual(AG.arch_diff(g, AG.revert_arch(c, g)), [])
        self.assertEqual(AG.arch_diff(g, AG.revert_numeric(c, g)), AG.arch_diff(g, c))

    def test_random_arm_covers_full_numeric_space(self):
        from degenbrain.circuits import model as M
        dw = 0
        zero_alloc = 0
        for i in range(60):
            g, _ = S.random_genome("u%d" % i)
            if g is None:
                continue
            AG.validate_agent_genome(g)
            root = {AG.M.ekey(e["src"], e["dst"]): e["w"] for e in M.default_genome()["edges"]}
            dw += sum(1 for e in g["engine"]["edges"] if root.get(AG.M.ekey(e["src"], e["dst"])) not in (None, e["w"]))
            zero_alloc += int(g["engine"]["alloc"]["awareness"] == 0 or g["engine"]["alloc"]["timing"] == 0)
        self.assertGreater(dw, 100)
        self.assertGreater(zero_alloc, 0)

    def test_module_units(self):
        g = AG.default_agent_genome()
        c = copy.deepcopy(g)
        c["arch"]["trust_gamma"] = 3
        self.assertEqual(AG.arch_diff(g, c), [])                 # inert while trust is off
        c["arch"]["trust"] = 1
        self.assertEqual(AG.arch_diff(g, c), [("module", "trust")])
        self.assertEqual(AG.arch_diff(g, AG.revert_arch(c, g)), [])

    def test_infeasible_reversion_is_none(self):
        from degenbrain.circuits import model as M
        g = AG.default_agent_genome()
        c = copy.deepcopy(g)
        c["engine"]["edges"] = [e for e in c["engine"]["edges"] if M.ekey(e["src"], e["dst"]) != "dopamine>acc"]
        have = {M.ekey(e["src"], e["dst"]) for e in c["engine"]["edges"]}
        for s_ in M.NODES:
            for d in M.NODES:
                if len(c["engine"]["edges"]) >= M.MAX_EDGES:
                    break
                k = M.ekey(s_, d)
                if s_ != d and d != "dopamine" and s_ != "dopamine" and k not in have:
                    c["engine"]["edges"].append({"src": s_, "dst": d, "w": 1000, "sign": 1, "decay": 0})
                    have.add(k)
        c["engine"]["edges"].sort(key=lambda e: M.ekey(e["src"], e["dst"]))
        AG.validate_agent_genome(c)
        self.assertIsNone(AG.try_revert_arch(c, g, [("edge_removed", "dopamine>acc")]))

    def test_search_deterministic(self):
        def fit(g):
            h = int(S.ghash(g), 16) % 1000
            return h / 1000, {}
        a = S.Arm("EVO_ARCH", "d", 12, fit, lambda g: fit(g)[0], 3, 4).run(AG.default_agent_genome())
        b = S.Arm("EVO_ARCH", "d", 12, fit, lambda g: fit(g)[0], 3, 4).run(AG.default_agent_genome())
        self.assertEqual(json.dumps(a.to_json(), sort_keys=True), json.dumps(b.to_json(), sort_keys=True))


if __name__ == "__main__":
    unittest.main()
