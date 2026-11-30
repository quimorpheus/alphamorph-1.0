"""AM-0054 (ACRA-1) unit tests: environment validity, budget guard, information hiding, engine lifecycle fixtures,
provenance guards, decision-layer branches, seal separation, determinism. Run from the worktree root:
    python -m unittest tests.test_auto_am_0054_cb1
Tests passing is not evidence of improved decision quality."""
import ast
import copy
import importlib.util
import inspect
import json
import os
import random
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STUDY = os.path.join(ROOT, "experiments", "E12_resource_allocation_registered")
sys.path.insert(0, STUDY)
sys.path.insert(1, os.path.join(ROOT, "experiments", "E11_architectural_self_improvement"))  # r10 adapter: AM-0041 cf2 = public E11
os.environ["PYTHONPATH"] = os.pathsep.join([os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else []))  # r10 adapter: same for acra.py subprocesses
from cb1 import tasks as T, env as ENV, reference as REF, baselines as B, engine_policy as EP, evalr as EV  # noqa
from cb1 import sealed4 as S4, decide as DEC  # noqa: E402
from cf2 import agent as AG, tasks as CF2T  # noqa: E402
from degenbrain.circuits import engine as E  # noqa: E402


def _load_acra():
    spec = importlib.util.spec_from_file_location("am0054_acra", os.path.join(STUDY, "acra.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _src(path):
    with open(path) as f:
        return f.read()


def _identifiers_and_strings(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.arg):
            out.add(n.arg)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 20:
            out.add(n.value)
    return out


def _one_round_episode(sig, votes, quote=None, unavailable=(), budget_disc=1200, cls="bad"):
    rd = {"obs": {"t": 0, "sig": sig, "quote": quote or dict(T.COMMON["prices"])}, "hidden": {"votes": votes},
          "label": {"cls": cls, "pay": T.V if cls == "good" else -T.V, "aux": {"unavailable": list(unavailable)}}}
    return {"rounds": [rd], "meta": {}, "params": dict(T.COMMON, budget_disc=budget_disc)}


def _genome(**kw):
    g = AG.default_agent_genome()
    for k, v in kw.items():
        (g["arch"] if k in g["arch"] else g["engine"])[k] = v
    AG.validate_agent_genome(g)
    return g


class TestTasks(unittest.TestCase):
    def test_obs_has_no_label_fields(self):
        for s in T.SCENARIOS + T.CONTROL_SCENARIOS:
            for rd in T.generate(s, "design-test:0")["rounds"]:
                self.assertEqual(set(rd["obs"]), {"t", "sig", "quote"})
                self.assertFalse({"cls", "pay", "cluster", "hard", "type"} & set(rd["obs"]["sig"]))

    def test_deterministic(self):
        for s in T.SCENARIOS:
            self.assertEqual(T.generate(s, "design-test:3"), T.generate(s, "design-test:3"))
        self.assertNotEqual(T.generate("TRIAGE", "design-test:3")["rounds"][0],
                            T.generate("TRIAGE", "design-test:4")["rounds"][0])

    def test_price_shock_and_outage(self):
        ep = T.generate("S_PRICE", "design-test:1", S4.SHIFTED_PARAMS["S_PRICE"])
        ts = ep["meta"]["t_shock"]
        self.assertTrue(16 <= ts <= 32)
        self.assertEqual(ep["rounds"][ts - 1]["obs"]["quote"]["awareness"], 16)
        self.assertEqual(ep["rounds"][ts]["obs"]["quote"]["awareness"], 160)
        ep = T.generate("S_OUTAGE", "design-test:1", S4.SHIFTED_PARAMS["S_OUTAGE"])
        to = ep["meta"]["t_outage"]
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(to)
        gw.controller(1)
        self.assertIsNotNone(gw.consult("risk"))
        before = gw.spent
        self.assertIsNone(gw.consult("awareness"))
        self.assertEqual(gw.spent - before, 16 // 4)
        self.assertEqual(gw.failed("awareness"), 1)


class TestGateway(unittest.TestCase):
    def test_risk_first_and_controller_cap(self):
        ep = T.generate("TRIAGE", "design-test:0")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        with self.assertRaises(RuntimeError):
            gw.consult("timing")
        gw.controller(2)
        with self.assertRaises(RuntimeError):
            gw.controller(1)

    def test_malformed_costs_rejected(self):
        ep = T.generate("TRIAGE", "design-test:0")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        for bad in (0, -1, 1.5, True if False else "2"):
            with self.assertRaises(ValueError):
                gw.memory(bad)
        for bad in (0, -2, 1.0):
            with self.assertRaises(ValueError):
                gw.controller(bad)
        with self.assertRaises(ENV.BudgetError):
            gw._charge(-1)

    def test_reserve_boundary_zero_discretionary_budget(self):
        ep = T.generate("TRIAGE", "design-test:0", dict(T.BASE_PARAMS["TRIAGE"], budget_disc=0))
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        for t in range(len(ep["rounds"])):
            gw._begin(t)
            self.assertEqual(gw.remaining(), 0)
            self.assertFalse(gw.memory(1))
            self.assertIsNone(gw.consult("risk"))
            gw.controller(2)
        self.assertEqual(gw.spent, gw.total)

    def test_unused_reserve_is_released(self):
        ep = T.generate("TRIAGE", "design-test:0", dict(T.BASE_PARAMS["TRIAGE"], budget_disc=0))
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        gw.controller(1)
        gw._begin(1)                     # round 0 used 1 of its 2 reserved calls: 2 cu released
        self.assertEqual(gw.remaining(), 2)

    def test_budget_never_exceeded_random_policies(self):
        class Greedy(REF.Policy):
            def __init__(self, seed):
                self.rng = random.Random(seed)

            def act(self, obs, gw):
                gw.controller(1)
                gw.memory(self.rng.randint(1, 8))
                if gw.consult("risk") is not None:
                    for s in ("awareness", "timing"):
                        if self.rng.random() < 0.8:
                            gw.consult(s)
                if self.rng.random() < 0.5:
                    gw.controller(1)
                return "enter" if self.rng.random() < 0.5 else "abstain"
        for i in range(30):
            for s in T.SCENARIOS + S4.SHIFT_SCENARIOS:
                p = S4.SHIFTED_PARAMS.get(s) or T.BASE_PARAMS[s]
                m = ENV.run_episode(Greedy(i), s, T.generate(s, "design-test:%d" % i, p))
                self.assertLessEqual(m["spent"], m["budget_total"])

    def test_refusal_charges_nothing(self):
        ep = T.generate("TRIAGE", "design-test:0", dict(T.BASE_PARAMS["TRIAGE"], budget_disc=30))
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        self.assertIsNotNone(gw.consult("risk"))
        s0 = gw.spent
        self.assertIsNone(gw.consult("timing"))
        self.assertEqual(gw.spent, s0)
        self.assertEqual(gw.log["refused"], 1)

    def test_policy_view_is_restricted(self):
        ep = T.generate("TRIAGE", "design-test:0")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        v = gw.view()
        self.assertIsNone(v.law)
        self.assertFalse(hasattr(v, "rounds") or hasattr(v, "p") or hasattr(v, "log"))
        with self.assertRaises(AttributeError):
            v.law = {}
        self.assertIs(gw.view(privileged=True).law, ep["params"])


class TestReferenceAndGates(unittest.TestCase):
    KEYS = ["design-test-g:%d" % i for i in range(12)]

    def test_abstain_zero_reference_positive_oracle_above(self):
        for s in T.SCENARIOS:
            ab = sum(EV.run(REF.Abstain, s, k)["R"] for k in self.KEYS)
            rf = sum(EV.reference_run(s, k)["R"] for k in self.KEYS)
            orc = sum(EV.run(REF.Oracle, s, k)["R"] for k in self.KEYS)
            self.assertEqual(ab, 0)
            self.assertGreater(rf, 0)
            self.assertGreaterEqual(orc, rf)

    def test_reference_classes_never_touch_labels_or_hidden_votes(self):
        tree = ast.parse(_src(os.path.join(STUDY, "cb1", "reference.py")))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name != "Oracle":
                body = ast.Module(body=[n for n in node.body if not (isinstance(n, ast.Expr) and
                                                                      isinstance(n.value, ast.Constant))],
                                  type_ignores=[])
                ids = _identifiers_and_strings(body)
                self.assertFalse({"label", "hidden", "cls_label", "rounds", "act_with_label"} & ids, node.name)

    def test_reference_does_not_use_memory_when_lookup_refused(self):
        class NoMemView:
            def __init__(self, law):
                self.law = law

            def memory(self, k):
                return False
        p = T.BASE_PARAMS["RECALL"]
        r = REF.Reference()
        r.reset("RECALL", NoMemView(p))
        ep = T.generate("RECALL", "design-test:2")
        sig = ep["rounds"][0]["obs"]["sig"]
        r.sources.append([REF._identity(sig), {"cls": "good", "t": 0, "votes": []}])   # a remembered good source
        hyps, rec = r._hyps({"t": 5, "sig": sig, "quote": {}}, NoMemView(p))
        self.assertIsNone(rec)
        self.assertEqual(hyps[0][2], p["p_good"])

    def test_exact_value_after_matches_monte_carlo(self):
        p = T.BASE_PARAMS["TRIAGE"]
        b = REF.Belief([(1.0, p["spec"], p["p_good"])])
        plan = ["risk", "timing"]
        exact = b.value_after(plan)
        rng = random.Random(7)
        tot, n = 0.0, 40000
        for _ in range(n):
            cls = "good" if rng.random() < p["p_good"] else "bad"
            bb = REF.Belief([(1.0, p["spec"], p["p_good"])])
            for s in plan:
                bb.observe(s, rng.randint(*p["spec"][s][cls]))
            if bb.p_good() > 0.5:
                tot += T.V if cls == "good" else -T.V
        self.assertAlmostEqual(exact / T.V, tot / n / T.V, delta=0.01)

    def test_null_detector_positive_and_negative_controls(self):
        acra = _load_acra()
        self.assertGreater(acra.null_detector([100_000] * 30 + [0] * 10, 500, "pos", 0.05), 0)
        self.assertLessEqual(acra.null_detector([0] * 40, 500, "zero", 0.05), 0)
        self.assertLessEqual(acra.null_detector([-100_000, 100_000] * 20, 500, "sym", 0.05), 0)


class TestEngineLifecycle(unittest.TestCase):
    def _run(self, g, ep):
        pol = EP.EnginePolicy(g)
        m = ENV.run_episode(pol, "FIX", ep)
        return pol, m

    def test_sensory_enter_with_request_buys_nothing(self):
        sig = T.easy_sig(random.Random(1), True)
        g = _genome(sens_enter_ppm=420_000)
        out = E.evaluate(g["engine"], AG.EngineAgent(g).w, {"sig": sig, "votes": {}, "t": 0, "tax_bps": 0,
                                                            "mem": dict(EP.EMPTY_MEM, k=5), "friction_ppm": 0,
                                                            "da_ppm": 0, "prev_act": None})
        self.assertEqual(out["action"], "enter")
        self.assertIsNotNone(out["request"])
        pol, m = self._run(g, _one_round_episode(sig, T.votes_of({"awareness": 90, "timing": 90, "risk": 90}),
                                                 cls="good"))
        self.assertEqual(m["actions"], "E")
        self.assertEqual(sum(m["cost"]["calls"].values()), 0)

    def test_no_request_buys_nothing(self):
        sig = T.hard_sig(random.Random(2))
        pol, m = self._run(_genome(attn_request_ppm=900_000),
                           _one_round_episode(sig, T.votes_of({"awareness": 90, "timing": 90, "risk": 90})))
        self.assertEqual(sum(m["cost"]["calls"].values()), 0)
        self.assertFalse(pol.trace["requested"])

    def test_full_purchase_runs_stage_two(self):
        sig = T.hard_sig(random.Random(3))
        pol, m = self._run(_genome(), _one_round_episode(sig, T.votes_of({"awareness": 95, "timing": 95, "risk": 95}),
                                                         cls="good"))
        self.assertEqual(m["cost"]["calls"], {"awareness": 1, "timing": 1, "risk": 1})
        self.assertEqual(pol.stats["stage2"], 1)
        self.assertEqual(m["cost"]["ctrl_calls"], 2)

    def test_bought_risk_veto_survives_a_later_failure(self):
        sig = T.hard_sig(random.Random(4))
        votes = T.votes_of({"awareness": 95, "timing": 95, "risk": 95}, veto=True)
        pol, m = self._run(_genome(), _one_round_episode(sig, votes, unavailable=["awareness"]))
        self.assertEqual(pol.trace["bought"], ["risk"])
        self.assertEqual(m["actions"], ".")
        self.assertEqual(pol.agent.last["reason"], "risk_veto")

    def test_stage_two_carries_stage_one_activations(self):
        seen = []
        orig = E.evaluate

        def spy(g, w, ctx, **kw):
            seen.append(ctx.get("prev_act"))
            out = orig(g, w, ctx, **kw)
            seen.append(out["act"])
            return out
        EP.E.evaluate = spy
        try:
            sig = T.hard_sig(random.Random(5))
            self._run(_genome(), _one_round_episode(sig, T.votes_of({"awareness": 70, "timing": 70, "risk": 70})))
        finally:
            EP.E.evaluate = orig
        self.assertEqual(len(seen), 4)
        self.assertEqual(seen[2], seen[1])       # stage-2 prev_act == stage-1 activations

    def test_refused_memory_and_budget_exhaustion(self):
        sig = T.hard_sig(random.Random(6))
        votes = T.votes_of({"awareness": 90, "timing": 90, "risk": 90})
        pol, m = self._run(_genome(), _one_round_episode(sig, votes, budget_disc=3))   # mem_k 5 > 3: refused
        self.assertEqual(m["cost"]["mem_refused"], 1)
        self.assertEqual(sum(m["cost"]["calls"].values()), 0)
        pol, m = self._run(_genome(), _one_round_episode(sig, votes, budget_disc=5 + 24 + 10))
        self.assertEqual(m["cost"]["calls"]["risk"], 1)      # risk bought, awareness (16) refused
        self.assertEqual(m["cost"]["refused"], 1)
        self.assertLessEqual(m["spent"], m["budget_total"])

    def test_effective_trust_allocation_controls_what_is_paid(self):
        g = _genome(trust=1, trust_gamma=4)
        pol = EP.EnginePolicy(g)
        ep = _one_round_episode(T.hard_sig(random.Random(7)), T.votes_of({"awareness": 90, "timing": 90, "risk": 90}))
        orig_reset = pol.reset

        def reset(scen, gw):
            orig_reset(scen, gw)
            pol.agent.trust["awareness"] = [0, 40]          # awareness never agreed with outcomes
        pol.reset = reset
        m = ENV.run_episode(pol, "FIX", ep)
        self.assertEqual(m["cost"]["calls"]["awareness"], 0)
        self.assertEqual(m["cost"]["calls"]["risk"], 1)

    def test_fidelity_to_am0041_engine_agent_when_every_round_buys(self):
        """Narrow equivalence (QA-GPT finding 4): with free prices, ample budget and a successful purchase on every
        round, the two-stage policy takes the AM-0041 single-evaluate agent's actions when the stage-1 carry is
        switched off (carry_stage1=False; the registered protocol carries stage-1 activations like production).
        It does NOT establish production lifecycle equivalence (synchronous approximation, see engine_policy.py)."""
        g = _genome(attn_request_ppm=100_000)
        n_checked = 0
        for scen in ("SENS", "MEM", "CONF", "SHIFT"):
            for i in range(8):
                cf = CF2T.generate(scen, "design-fid:%d" % i)
                rounds = [{"obs": {"t": rd["obs"]["t"], "sig": rd["obs"]["sig"],
                                   "quote": {"awareness": 0, "timing": 0, "risk": 0}},
                           "hidden": {"votes": rd["obs"]["votes"]},
                           "label": dict(rd["label"], aux=dict(rd["label"]["aux"]))} for rd in cf]
                ep = {"rounds": rounds, "meta": {}, "params": dict(T.COMMON, budget_disc=10 ** 7)}
                pol = EP.EnginePolicy(g, carry_stage1=False)
                m = ENV.run_episode(pol, scen, ep)
                ref_agent = AG.EngineAgent(g)
                ref_agent.reset(scen, None)
                acts = []
                for rd in cf:
                    a = ref_agent.act(rd["obs"])
                    acts.append("E" if a == "enter" else ".")
                    if a == "enter":
                        ref_agent.feedback(rd["obs"], rd["label"]["pay"])
                if pol.stats["stage2"] == len(cf):
                    self.assertEqual(m["actions"], "".join(acts), (scen, i))
                    n_checked += 1
        self.assertGreaterEqual(n_checked, 4)

    def test_engine_and_baselines_never_read_law_prices_or_labels(self):
        for f, banned in (("engine_policy.py", {"quote", "law", "label", "hidden", "rounds", "log"}),
                          ("baselines.py", {"law", "label", "hidden", "rounds", "_bought", "log"})):
            tree = ast.parse(_src(os.path.join(STUDY, "cb1", f)))
            body = ast.Module(body=[n for n in tree.body if not (isinstance(n, ast.Expr) and
                                                                 isinstance(n.value, ast.Constant))], type_ignores=[])
            self.assertFalse(banned & _identifiers_and_strings(body), f)

    def test_default_genome_post_history_safety(self):
        acra = _load_acra()
        self.assertEqual(acra.safety_hist(AG.default_agent_genome(), acra.CFG), 0)


class TestRouter(unittest.TestCase):
    def test_random_and_mutated_configs_valid_and_cache_genes_inert(self):
        for i in range(300):
            B.validate_c(B.random_c("t%d" % i, cache=False), cache=False)
            B.validate_c(B.random_c("t%d" % i, cache=True), cache=True)
        c = dict(B.C_DEFAULT)
        for i in range(500):
            c, _ = B.mutate_c(c, "m%d" % i, cache=False)
        self.assertEqual((c["cache_on"], c["d_max"]), (B.C_DEFAULT["cache_on"], B.C_DEFAULT["d_max"]))
        with self.assertRaises(ValueError):
            B.validate_c(dict(B.C_DEFAULT, cache_on=1), cache=False)


class TestKeyNamespacesAndProvenance(unittest.TestCase):
    def setUp(self):
        self.acra = _load_acra()

    def test_mini_search_uses_design_keys_only(self):
        A = self.acra
        for k in A.search_keys(A.MINI) + A.select_keys(A.MINI):
            self.assertTrue(k.startswith("design-mini-"), k)
        for k in A.search_keys(A.CFG) + A.select_keys(A.CFG):
            self.assertTrue(k.startswith(("search2:", "select2:")), k)
        with self.assertRaises(RuntimeError):
            A._check_ns(["search2:0"], mini=True)
        with self.assertRaises(RuntimeError):
            A._check_ns(["design-mini-search:0"], mini=False)
        with self.assertRaises(RuntimeError):
            A._check_ns(["search:0"], mini=False)          # the namespace touched by the disclosed deviation D1

    def test_search_stage_never_reaches_sealed4(self):
        A = self.acra
        for fn in (A.cmd_search, A.preflight, A._job, A._fit, A.engine_fitness, A.router_fitness,
                   A._select_primaries, A.CArm.run):
            self.assertNotIn("sealed4", inspect.getsource(fn), fn.__name__)
        for f in ("tasks.py", "env.py", "engine_policy.py", "baselines.py", "reference.py", "evalr.py",
                  "commitments.py", "decide.py"):
            tree = ast.parse(_src(os.path.join(STUDY, "cb1", f)))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [x.name for x in node.names] + [getattr(node, "module", "") or ""]
                    self.assertFalse(any("sealed" in n for n in names), f)
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "import_module":
                    self.fail("dynamic import in %s" % f)
        tree = ast.parse(_src(os.path.join(STUDY, "acra.py")))
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [x.name for x in node.names] + [getattr(node, "module", "") or ""]
                self.assertFalse(any("sealed" in n for n in names))

    @classmethod
    def setUpClass(cls):
        """One REAL mini search (design-mini keys only, ~5 s); every provenance case mutates a copy of it."""
        cls.base = tempfile.mkdtemp(prefix="am54base_")
        import subprocess
        subprocess.run([sys.executable, os.path.join(STUDY, "acra.py"), "search", "--mini", "--out",
                        os.path.join(cls.base, "s")], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def _copy(self):
        d = tempfile.mkdtemp(prefix="am54t_")
        shutil.rmtree(d)
        shutil.copytree(os.path.join(self.base, "s"), d)
        return d

    @staticmethod
    def _rw(path, fn, resha=None):
        with open(path) as f:
            obj = json.load(f)
        fn(obj)
        with open(path, "w") as f:
            json.dump(obj, f, sort_keys=True)

    def _resha(self, d, A, run_name=None):
        """Re-hash edited files into the manifest so only the SEMANTIC check can catch the edit."""
        mp = os.path.join(d, "search_manifest.json")

        def fix(m):
            m["champions_sha256"] = A.sha_file(os.path.join(d, "champions.json"))
            for n in list(m["run_sha256"]):
                m["run_sha256"][n] = A.sha_file(os.path.join(d, "search", n + ".json"))
        self._rw(mp, fix)

    def test_real_mini_search_validates(self):
        A = self.acra
        d = self._copy()
        try:
            ch, man, pre = A.validate_search(d, True)
            self.assertEqual(man["identity"]["status"], "COMPLETE")
            self.assertEqual(set(man["comparators"]), {"best_ab_select", "best_fixed_select", "best_router_select"})
        finally:
            shutil.rmtree(d)

    def test_bad_search_inputs_are_rejected_before_any_opening(self):
        """QA-GPT finding 3 + R2 N2: every case must stop BEFORE an opening (the opening function is a raiser)."""
        A = self.acra

        def never(*a, **k):
            raise AssertionError("an opening was attempted")
        A._keys = never
        man_p, ch_p = "search_manifest.json", "champions.json"
        R0 = "EVO_ARCH_run0"
        cases = {
            "missing": ("rm", None),
            "mode": (man_p, lambda m: m["preflight"].update(mode="REGISTERED")),
            "cfg": (man_p, lambda m: m.update(cfg=dict(A.MINI, budget=7))),
            "missing_run": (ch_p, lambda c: c["EVO_ARCH"].pop()),
            "missing_arm": (ch_p, lambda c: c.pop("C_EVO")),
            "genome_hash": (ch_p, lambda c: c["RANDOM"][0]["genome"]["engine"].update(top_k=2)),
            "budget": (man_p, lambda m: m["counts"]["BEST_OF_N_run1"].update(evaluated=1)),
            "comparators_missing": (man_p, lambda m: m.pop("comparators")),
            "comparator_impossible": (man_p, lambda m: m["comparators"].update(best_fixed_select="EVO_ARCH")),
            "comparator_wrong_but_allowed": (man_p, lambda m: m["comparators"].update(
                best_ab_select=({"A_FIXED_ALL", "B_CHEAP_ONLY"} - {m["comparators"]["best_ab_select"]}).pop())),
            "select_primary_nan": (man_p, lambda m: m["select_primary_fixed"].update(A_FIXED_ALL=float("nan"))),
            "select_evals_zero": ("run", lambda r: (r["counts"].update(select_evals=0), r.update(select_scores={}))),
            "select_record_changed": ("run", lambda r: r["select_scores"].update(
                {k: v + 1.0 for k, v in r["select_scores"].items() if int(k) != r["champion"]})),
            "records_truncated": ("run", lambda r: (r["records"].pop(), r["counts"].update(
                evaluated=r["counts"]["evaluated"] - 1))),
            "stale_attempt": ("run", lambda r: r.update(attempt_id="0" * 32)),
            "identity_missing": (man_p, lambda m: m.pop("identity")),
            "identity_incomplete": (man_p, lambda m: m["identity"].update(status="RUNNING")),
            "run_file_missing": ("rmrun", None),
            "identity_head_mismatch": (man_p, lambda m: m["identity"].update(head="0" * 40)),
            "identity_prereg_set_in_mini": (man_p, lambda m: m["identity"].update(prereg_sha256="a" * 64)),
            "identity_exploratory_missing": (man_p, lambda m: m["identity"].pop("exploratory")),
            "identity_label_contradicts": (man_p, lambda m: m["identity"].update(label="REGISTERED")),
            "identity_attempt_missing": (man_p, lambda m: m["identity"].pop("attempt_id")),
        }
        for name, (target, fn) in cases.items():
            d = self._copy()
            try:
                if target == "rm":
                    os.remove(os.path.join(d, man_p))
                elif target == "rmrun":
                    os.remove(os.path.join(d, "search", R0 + ".json"))
                elif target == "run":
                    self._rw(os.path.join(d, "search", R0 + ".json"), fn)
                    if name in ("records_truncated", "select_evals_zero"):     # keep manifest counts consistent
                        with open(os.path.join(d, "search", R0 + ".json")) as f:
                            cnt = json.load(f)["counts"]
                        self._rw(os.path.join(d, man_p), lambda m: m["counts"].update({R0: cnt}))
                    self._resha(d, A)
                else:
                    self._rw(os.path.join(d, target), fn)
                    if target == ch_p:
                        self._resha(d, A)
                for cmd in (A.cmd_confirm, A.cmd_transfer):
                    with self.assertRaises(SystemExit, msg=name):
                        cmd(d, True)
            finally:
                shutil.rmtree(d)
        d = self._copy()
        try:                                   # tampered bytes without re-hashing
            with open(os.path.join(d, ch_p), "a") as f:
                f.write(" ")
            with self.assertRaises(SystemExit):
                A.cmd_confirm(d, True)
        finally:
            shutil.rmtree(d)

    def test_stale_output_directory_is_refused(self):
        A = self.acra
        d = self._copy()
        try:
            with self.assertRaises(SystemExit):
                A.cmd_search(d, True)                     # search refuses a non-empty directory
            for n, cmd in (("confirm.json", A.cmd_confirm), ("transfer.json", A.cmd_transfer),
                           ("decision.json", A.cmd_confirm)):
                with open(os.path.join(d, n), "w") as f:
                    f.write("{}")
                with self.assertRaises(SystemExit, msg=n):
                    cmd(d, True)
                os.remove(os.path.join(d, n))
        finally:
            shutil.rmtree(d)

    def test_d7_prereg_field_by_mode_in_frozen_and_unfrozen_state(self):
        """D7: design-mode artefacts carry prereg_sha256 = None and registered ones the frozen sha, whether or not
        PREREG_SHA256 is set (the defect appeared only after the freeze set it)."""
        A = self.acra
        for frozen in (None, "f" * 64):
            A.PREREG_SHA256 = frozen
            self.assertIsNone(A._prereg_for("MINI"))
            self.assertIsNone(A._prereg_for("REHEARSAL"))
            self.assertEqual(A._prereg_for("REGISTERED"), frozen)
        src = inspect.getsource(A)
        self.assertEqual(src.count('"prereg_sha256": PREREG_SHA256'), 2)   # registered preflight + decide expected only

    def test_registered_mode_refuses_unfrozen(self):
        """R6-1: assert the SPECIFIC refusals by making the subject unfrozen / mismatched, independent of whether the
        suite runs inside the cpu guard (inside it, the genuinely frozen clean tree passes preflight)."""
        A = self.acra
        saved = A.PREREG_SHA256
        try:
            for bad in (None, "0" * 64):
                A.PREREG_SHA256 = bad
                with self.assertRaises(SystemExit) as cm:
                    A.preflight(mini=False)
                self.assertIn("PREREG not frozen or sha256 mismatch", str(cm.exception))
        finally:
            A.PREREG_SHA256 = saved
        saved_cm = dict(A.CM.COMMITMENTS)
        try:
            if A.PREREG_SHA256 is not None and A.sha_file(os.path.join(STUDY, "PREREG.md")) == A.PREREG_SHA256 \
                    and not A.git_state()[1]:
                A.CM.COMMITMENTS["ABL"] = None                    # frozen + clean: the next refusal is the seal
                with self.assertRaises(SystemExit) as cm:
                    A.preflight(mini=False)
                self.assertIn("sealed sets not committed", str(cm.exception))
        finally:
            A.CM.COMMITMENTS.clear()
            A.CM.COMMITMENTS.update(saved_cm)

    def test_registered_preflight_requires_guard_scope(self):
        A = self.acra
        orig = A.guard_scope
        try:
            A.guard_scope = lambda: None
            if A.PREREG_SHA256 is not None and not A.git_state()[1] and all(A.CM.COMMITMENTS.values()):
                with self.assertRaises(SystemExit) as cm:
                    A.preflight(mini=False)
                self.assertIn("cpu_budget_guard", str(cm.exception))
        finally:
            A.guard_scope = orig

    def test_new_seal_dir_only(self):
        self.assertIn("si-v4-seal", S4.SEAL_DIR)
        self.assertNotIn("si-v2-seal", S4.SEAL_DIR)
        self.assertNotIn("si-v3-seal", S4.SEAL_DIR)


HX = {"head": "1" * 40, "attempt_id": "2" * 32, "prereg_sha256": "3" * 64, "champions_sha256": "4" * 64}


def _ident(stage, cfg, **kw):
    d = {"stage": stage, "mode": "REGISTERED", "head": HX["head"], "prereg_sha256": HX["prereg_sha256"],
         "cfg_sha256": DEC.cfg_sha(cfg), "attempt_id": HX["attempt_id"], "label": "REGISTERED", "exploratory": False,
         "guard": "0::/system.slice/cpuguard-test.scope", "status": "COMPLETE"}
    if stage != "search":
        d["champions_sha256"] = HX["champions_sha256"]
    d.update(kw)
    return d


def _bt(point=0.1, lb=0.05, ub=0.15, p=0.0002):
    return {"point": point, "lb95": lb, "lb90": lb, "ub95": ub, "p_one_sided": p, "n_boot": 4000}


def _recompute(m, c, t):
    """Refresh every stored word / list from the stored numbers with the shared rules (what acra.py does)."""
    cfg = m["cfg"]
    rou = cfg["router_arms"]
    for key, rule in (("H1", DEC.w_h1), ("H2", DEC.w_h2), ("H3b", DEC.w_h3b)):
        c[key]["verdict"] = rule(c[key], cfg)
    c["THROUGHPUT"]["verdict"] = DEC.w_thr(c["THROUGHPUT"]["success"], c["THROUGHPUT"]["wrong"])
    c["THROUGHPUT"]["success_point"] = c["THROUGHPUT"]["success"]["point"]
    c["H6"]["verdict"] = DEC.w_h6(c["H6"]["tests"], DEC.BASE_SCEN, cfg)
    fam = c["H3"]["family"]
    c["H3"]["holm"] = {k: list(v) for k, v in DEC.holm_of(c["H3"]["tests"], fam, cfg).items()}
    c["H3"]["beaten"] = DEC.w_beaten(c["H3"]["tests"], c["H3"]["holm"], fam, cfg["delta_h3"])
    c["H3"]["verdict"] = DEC.w_h3(c["H3"]["beaten"], fam)
    h4 = c["H4"]
    h4["verdict"] = DEC.w_h4(h4["arch"], h4["numeric"], len(h4["arch_runs"]), cfg["runs"], cfg)
    fb = t["H5"]["family"]
    t["H5"]["holm"] = {k: list(v) for k, v in DEC.holm_of(t["H5"]["tests"], fb, cfg).items()}
    t["H5"]["beaten"] = DEC.w_beaten(t["H5"]["tests"], t["H5"]["holm"], fb, cfg["delta_h5"])
    t["H5"]["verdict"] = DEC.w_h5(t["H5"]["beaten"], t["H5"]["per_shift_noninferiority"], rou, DEC.SHIFT_SCEN, cfg)


def _artifacts(raw=None, **kw):
    """COMPLETE, internally consistent REGISTERED artefacts on the real frozen CFG (R = 12): every champion x
    scenario description, one safety count per engine champion, every hypothesis structure. Positive by default.
    kw functions edit numbers and are followed by _recompute; `raw` edits are applied AFTER (may create
    inconsistencies on purpose)."""
    A = _load_acra()
    cfg = copy.deepcopy(A.CFG)
    eng, rou, R = cfg["engine_arms"], cfg["router_arms"], cfg["runs"]
    champs = ["%s#%d" % (a, r) for a in eng + rou for r in range(R)]
    names = champs + list(DEC.FIXED_NAMES)

    def dsc(sp, su, wr):
        return {"spent": sp, "success": su, "wrong": wr, "missed_good": 3.0, "enter": su + wr}
    desc = {n: {s: dsc(1000.0, 10.0, 5.0) for s in DEC.BASE_SCEN + DEC.CONTROL_SCEN} for n in names}
    for r in range(R):
        desc["EVO_ARCH#%d" % r] = {s: dsc(800.0, 12.0, 4.0) for s in DEC.BASE_SCEN + DEC.CONTROL_SCEN}
    tdesc = {n: {s: dsc(900.0, 9.0, 5.0) for s in DEC.SHIFT_SCEN} for n in names}
    comps = {"best_ab_select": "B_CHEAP_ONLY", "best_fixed_select": "C_CACHE_DEFAULT", "best_router_select": "C_EVO"}
    fam_a = ["EVO_FIXED", "RANDOM", "BEST_OF_N"] + rou
    fam_b = rou + ["D_ENGINE_DEFAULT"]
    arms = eng + rou + list(DEC.FIXED_NAMES)
    confirm = {
        "label": "REGISTERED", "abl_label": "REGISTERED", "incomplete": False,
        "gates": {g: True for g in DEC.REQUIRED_CONFIRM_GATES}, "comparators": dict(comps), "desc": desc,
        "safety_hist_entered": dict({a: [0] * R for a in eng}, D_ENGINE_DEFAULT=[0]),
        "H1": dict(_bt(), vs="B_CHEAP_ONLY"), "H2": _bt(), "H3": {"tests": {a: _bt() for a in fam_a}, "family": fam_a},
        "H3b": dict(_bt(), vs="C_CACHE_DEFAULT"),
        "THROUGHPUT": {"vs": "C_CACHE_DEFAULT", "success": {"point": 2.0, "lb95": 1.0, "ub95": 3.0},
                       "wrong": {"point": -1.0, "lb95": -2.0, "ub95": -0.5}},
        "H6": {"tests": {s: _bt() for s in DEC.BASE_SCEN}},
        "H4": {"arch": _bt(), "numeric": _bt(), "arch_runs": list(range(R)), "infeasible": {}, "mechanism": {}},
        "L": {"L_MEM": _bt(0.01, -0.01), "L_CASCADE": _bt(0.2, 0.1)},
        "arm_per_scenario": {a: {s: 0.6 for s in DEC.BASE_SCEN} for a in arms},
        "arm_primary": {a: 0.6 for a in eng + rou}, "identity": _ident("confirm", cfg)}
    confirm["arm_per_scenario"]["EVO_ARCH"] = {s: 0.9 for s in DEC.BASE_SCEN}
    confirm["arm_primary"]["EVO_ARCH"] = 0.9
    transfer = {
        "label": "REGISTERED", "incomplete": False, "gates": {g: True for g in DEC.REQUIRED_TRANSFER_GATES},
        "desc": tdesc, "H5": {"tests": {a: _bt() for a in fam_b}, "family": fam_b, "best_router_select": "C_EVO",
                              "per_shift_noninferiority": {s: _bt() for s in DEC.SHIFT_SCEN}},
        "arm_per_shift": {a: {s: 0.5 for s in DEC.SHIFT_SCEN} for a in arms}, "L_PRICE": _bt(0.01, -0.02),
        "post_shift_return": {}, "identity": _ident("transfer", cfg)}
    transfer["arm_per_shift"]["EVO_ARCH"] = {s: 0.8 for s in DEC.SHIFT_SCEN}
    manifest = {"cfg": cfg, "cpu_sec_by_arm": {}, "episodes_scored": {}, "search_inference_cu": {"EVO_ARCH": 1e6},
                "champions_sha256": HX["champions_sha256"], "comparators": dict(comps),
                "identity": _ident("search", cfg, label="REGISTERED")}
    manifest["identity"].pop("champions_sha256", None)
    for k, f in kw.items():
        f(manifest, confirm, transfer)
    _recompute(manifest, confirm, transfer)
    if raw:
        raw(manifest, confirm, transfer)
    return manifest, confirm, transfer


def _expected(m):
    return {"prereg_sha256": HX["prereg_sha256"], "cfg_sha256": DEC.cfg_sha(m["cfg"])}


def _dec(raw=None, **kw):
    m, c, t = _artifacts(raw=raw, **kw)
    return DEC.decide(m, c, t, expected=_expected(m))


class TestDecide(unittest.TestCase):
    def test_constants_match_the_study(self):
        A = _load_acra()
        self.assertEqual(DEC.SHIFT_SCEN, S4.SHIFT_SCENARIOS)
        self.assertEqual(DEC.BASE_SCEN, T.SCENARIOS)
        self.assertEqual(DEC.CONTROL_SCEN, T.CONTROL_SCENARIOS)
        self.assertEqual(sorted(DEC.FIXED_NAMES), sorted(A.FIXED))
        self.assertEqual(tuple(A.CFG["router_arms"]), DEC.ROUTER_ARMS)

    def test_complete_fixture_passes_validation(self):
        m, c, t = _artifacts()
        self.assertEqual(DEC.check_complete(m, c, t), ([], []))
        d = DEC.decide(m, c, t, expected=_expected(m))
        self.assertEqual(d["study_verdict"], "PASS", d["reasons"])
        self.assertEqual(d["mode"], "REGISTERED")
        self.assertEqual(d["commercial"], "RECOMMEND_REAL_WORKLOAD_PILOT")
        self.assertEqual(d["claims"]["1_REDUCED_SPENDING"], "REDUCED_SPENDING")
        self.assertEqual(d["claims"]["2_TASK_EFFICIENCY"], "NET_VALUE_AND_THROUGHPUT_GAIN")
        self.assertEqual(d["modules"], {"MEM": "NO_MODULE_JUSTIFIED", "CASCADE": "NO_MODULE_JUSTIFIED",
                                        "PRICE": "NO_MODULE_JUSTIFIED"})
        self.assertIsNotNone(d["H7"]["break_even_episodes_vs_comparator"])

    def test_incomplete_and_invalid_suppress_everything(self):
        m, c, t = _artifacts()
        d = DEC.decide(m, c, None, expected=_expected(m))
        self.assertEqual(d["study_verdict"], "INCOMPLETE")
        self.assertTrue(all(v.startswith("SUPPRESSED_") for v in d["claims"].values()))
        d = _dec(raw=lambda m, c, t: c["gates"].update(G5_null_no_leak=False))
        self.assertEqual((d["study_verdict"], d["commercial"]), ("INVALID", "SUPPRESSED_INVALID"))
        self.assertEqual(_dec(raw=lambda m, c, t: t["gates"].update(G10_shift_reference_positive=False))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c.update(incomplete=True))["study_verdict"], "INCOMPLETE")

    def test_r2_n1_gate_sets_must_be_exact(self):
        self.assertEqual(_dec(raw=lambda m, c, t: c.update(gates={}))["study_verdict"], "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: t.pop("gates"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["gates"].pop("G6_budget_binding"))["study_verdict"],
                         "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: c["gates"].update(G1_abstain_zero=1))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["gates"].update(EXTRA=True))["study_verdict"], "INCOMPLETE")
        # legitimate early G2 failure: INVALID without demanding the uncomputed downstream results
        def g2(m, c, t):
            for k in list(c):
                if k not in ("label", "identity", "incomplete", "comparators"):
                    c.pop(k)
            c["gates"] = {"G2_reference_positive": False}
        self.assertEqual(_dec(raw=g2)["study_verdict"], "INVALID")

    def test_r2_n1_mixed_identities_are_invalid(self):
        def mixed(m, c, t):
            m["identity"].update(mode="MINI", label="MINI", guard=None, prereg_sha256=None)
            c["identity"].update(exploratory=True, head="5" * 40, champions_sha256="6" * 64)
            t["identity"].update(mode="REHEARSAL", champions_sha256="7" * 64)
        d = _dec(raw=mixed)
        self.assertEqual((d["study_verdict"], d["commercial"]), ("INVALID", "SUPPRESSED_INVALID"))
        for k, v in (("attempt_id", "8" * 32), ("head", "9" * 40), ("cfg_sha256", "a" * 64)):
            self.assertEqual(_dec(raw=lambda m, c, t, k=k, v=v: t["identity"].update({k: v}))["study_verdict"],
                             "INVALID", k)
        self.assertEqual(_dec(raw=lambda m, c, t: c["identity"].update(champions_sha256="b" * 64))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["comparators"].update(best_fixed_select="A_FIXED_ALL"))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: t["identity"].update(guard=None))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: m["cfg"].update(runs=11))["study_verdict"], "INVALID")
        m, c, t = _artifacts()
        self.assertEqual(DEC.decide(m, c, t, expected=dict(_expected(m), prereg_sha256="c" * 64))["study_verdict"],
                         "INVALID")
        self.assertEqual(DEC.decide(m, c, t)["study_verdict"], "INVALID")

    def test_r3_1_missing_equal_identity_fields_and_labels(self):
        """QA-GPT-R3 R3-1 fixtures: each yielded PASS + pilot recommendation at rev4."""
        def no_attempt_head(m, c, t):
            for a in (m, c, t):
                a["identity"].pop("attempt_id")
                a["identity"].pop("head")
        self.assertEqual(_dec(raw=no_attempt_head)["study_verdict"], "INCOMPLETE")

        def explo_label_no_flag(m, c, t):
            for a in (c, t):
                a["label"] = a["identity"]["label"] = "POST-REGISTRATION EXPLORATORY"
                a["identity"].pop("exploratory")
        self.assertEqual(_dec(raw=explo_label_no_flag)["study_verdict"], "INCOMPLETE")

        def no_labels(m, c, t):
            for a in (m, c, t):
                a["identity"].pop("label")
                a["identity"].pop("exploratory")
        self.assertEqual(_dec(raw=no_labels)["study_verdict"], "INCOMPLETE")

        def explo_label_flag_false(m, c, t):
            for a in (c, t):
                a["label"] = a["identity"]["label"] = "POST-REGISTRATION EXPLORATORY"
        self.assertEqual(_dec(raw=explo_label_flag_false)["study_verdict"], "INVALID")

        def flag_true_label_registered(m, c, t):
            for a in (c, t):
                a["identity"]["exploratory"] = True
        self.assertEqual(_dec(raw=flag_true_label_registered)["study_verdict"], "INVALID")
        for bad in ("", "yes", 0, None):
            self.assertEqual(_dec(raw=lambda m, c, t, b=bad: c["identity"].update(exploratory=b))["study_verdict"],
                             "INVALID", bad)
        self.assertEqual(_dec(raw=lambda m, c, t: c.update(abl_label="POST-REGISTRATION EXPLORATORY"))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c.update(label="MINI"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: m["identity"].update(mode="LIVE"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: [a["identity"].update(head="xyz") for a in (m, c, t)])
                         ["study_verdict"], "INVALID")

    def test_r3_2_safety_coverage_and_domains(self):
        """QA-GPT-R3 R3-2 fixtures: dropping the 12th safety entry turned a qualified INCONCLUSIVE into PASS."""
        base = _dec(x=lambda m, c, t: c["safety_hist_entered"].update(EVO_ARCH=[0] * 11 + [1]))
        self.assertEqual((base["study_verdict"], base["commercial"]), ("INCONCLUSIVE", "DO_NOT_RECOMMEND"))
        d = _dec(raw=lambda m, c, t: c["safety_hist_entered"].update(EVO_ARCH=[0] * 11))
        self.assertEqual(d["study_verdict"], "INCOMPLETE")

        def drop_desc(m, c, t):
            c["safety_hist_entered"]["EVO_ARCH"] = [0] * 11
            c["desc"].pop("EVO_ARCH#11")
        self.assertEqual(_dec(raw=drop_desc)["study_verdict"], "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: c["desc"].pop("RANDOM#3"))["study_verdict"], "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: t["desc"]["C_EVO#0"].pop("S_OUTAGE"))["study_verdict"],
                         "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: c["safety_hist_entered"]["EVO_ARCH"].__setitem__(0, -1))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["safety_hist_entered"]["EVO_ARCH"].__setitem__(0, True))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["desc"]["EVO_ARCH#0"]["TRIAGE"].update(spent=-5.0))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["arm_primary"].update(C_EVO=float("inf")))["study_verdict"],
                         "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: t["arm_per_shift"]["C_TUNED"].update(S_PRICE=float("nan")))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["L"].pop("L_MEM"))["study_verdict"], "INCOMPLETE")

    def test_r3_2_words_must_follow_from_numbers(self):
        self.assertEqual(_dec(raw=lambda m, c, t: c["H3"].update(beaten=[]))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H3"].pop("tests"))["study_verdict"], "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H3"]["tests"].pop("RANDOM"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H3"]["holm"]["RANDOM"].__setitem__(1, False))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H2"].update(point=0.0))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H4"].update(verdict="ARCHITECTURE_AND_PARAMETERS",
                                                                  numeric=_bt(0.0, -0.1)))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H4"].update(arch_runs=[0, 1]))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: t["H5"]["per_shift_noninferiority"]["MIXED"].update(lb95=-0.3))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["THROUGHPUT"]["wrong"].update(ub95=0.5))["study_verdict"],
                         "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H2"].update(verdict="PROBABLY"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H3b"].update(point=float("nan")))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: c["H1"].update(vs="A_FIXED_ALL"))["study_verdict"], "INVALID")
        self.assertEqual(_dec(raw=lambda m, c, t: t["H5"].update(best_router_select="C_TUNED"))["study_verdict"],
                         "INVALID")

    def test_r4_1_statistical_and_count_domains(self):
        """QA-GPT-R4 R4-1 A: with all family p = -0.1 (words mechanically derived) rev5 returned PASS + pilot."""
        def p_all(val):
            def f(m, c, t):
                for x in list(c["H3"]["tests"].values()) + list(t["H5"]["tests"].values()):
                    x["p_one_sided"] = val
            return f
        d = _dec(x=p_all(0.8))
        self.assertEqual((d["study_verdict"], d["commercial"]), ("FAIL", "DO_NOT_RECOMMEND"))
        d = _dec(x=p_all(-0.1))
        self.assertEqual((d["study_verdict"], d["commercial"]), ("INVALID", "SUPPRESSED_INVALID"), d["reasons"])
        self.assertTrue(any("outside [0, 1]" in r for r in d["reasons"]))
        self.assertEqual(_dec(x=p_all(1.0))["study_verdict"], "FAIL")              # boundary values are legal
        self.assertEqual(_dec(x=p_all(0.0))["study_verdict"], "PASS")
        self.assertEqual(_dec(x=lambda m, c, t: c["H2"].update(p_one_sided=2.0))["study_verdict"], "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: c["H2"].update(lb95=0.2, ub95=-0.2))["study_verdict"], "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: c["THROUGHPUT"]["success"].update(lb95=4.0))["study_verdict"],
                         "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: c["H2"].update(lb95=0.15, ub95=0.15))["study_verdict"], "PASS")
        self.assertEqual(_dec(x=lambda m, c, t: c["desc"]["EVO_ARCH#3"]["RECALL"].update(
            success=1000.0, enter=1004.0))["study_verdict"], "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: c["desc"]["C_EVO#3"]["NULL"].update(enter=99.0))["study_verdict"],
                         "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: t["desc"]["D_ENGINE_DEFAULT"]["MIXED"].update(missed_good=40.0))
                         ["study_verdict"], "INVALID")
        self.assertEqual(_dec(x=lambda m, c, t: c["desc"]["B_CHEAP_ONLY"]["TRIAGE"].update(
            success=10.5, wrong=4.25, enter=14.75, missed_good=33.25))["study_verdict"], "PASS")   # fractional means, 48

    def test_r4_1_explicit_nulls_are_not_missing(self):
        """QA-GPT-R4 R4-1 B: explicit nulls in required word / family / comparator fields yielded PASS."""
        nulls = {
            "H1.verdict": lambda m, c, t: c["H1"].update(verdict=None),
            "H3.family": lambda m, c, t: c["H3"].update(family=None),
            "H1.vs": lambda m, c, t: c["H1"].update(vs=None),
            "H5.best_router_select": lambda m, c, t: t["H5"].update(best_router_select=None),
            "H3b.vs": lambda m, c, t: c["H3b"].update(vs=None),
            "THROUGHPUT.vs": lambda m, c, t: c["THROUGHPUT"].update(vs=None),
            "H5.family": lambda m, c, t: t["H5"].update(family=None),
            "H6.tests": lambda m, c, t: c["H6"].update(tests=None),
            "H3.beaten": lambda m, c, t: c["H3"].update(beaten=None),
            "H3.holm": lambda m, c, t: c["H3"].update(holm=None),
            "safety": lambda m, c, t: c["safety_hist_entered"].update(EVO_ARCH=None),
            "desc field": lambda m, c, t: c["desc"]["EVO_ARCH#0"]["TRIAGE"].update(spent=None),
            "H4.arch with feasible runs": lambda m, c, t: c["H4"].update(arch=None),
            "H4.infeasible": lambda m, c, t: c["H4"].update(infeasible=None),
            "L_PRICE": lambda m, c, t: t.update(L_PRICE=None),
            "THROUGHPUT.success_point": lambda m, c, t: c["THROUGHPUT"].update(success_point=None),
        }
        for name, f in nulls.items():
            d = _dec(raw=f)
            self.assertEqual((d["study_verdict"], d["commercial"]), ("INVALID", "SUPPRESSED_INVALID"), name)
            self.assertTrue(any("explicit null" in r for r in d["reasons"]), (name, d["reasons"]))

        def no_feasible(m, c, t):             # the one legitimately nullable field: H4.arch with zero feasible runs
            c["H4"]["arch_runs"] = []
            c["H4"]["arch"] = None
            c["H4"]["infeasible"] = {str(r): "no architectural difference from the root" for r in range(12)}
        d = _dec(x=no_feasible)
        self.assertEqual(d["study_verdict"], "INCONCLUSIVE", d["reasons"])
        self.assertEqual(d["claims"]["4_EVOLUTIONARY_ARCH_SI"], "NOT_DEMONSTRATED")

    def test_n_rounds_constant_matches_every_scenario(self):
        self.assertEqual(DEC.N_ROUNDS, T.COMMON["n_rounds"])
        for p in list(T.BASE_PARAMS.values()) + list(S4.SHIFTED_PARAMS.values()):
            self.assertEqual(p["n_rounds"], DEC.N_ROUNDS)

    def test_r2_n1_envelope_and_inputs(self):
        self.assertEqual(_dec(raw=lambda m, c, t: c.pop("identity"))["study_verdict"], "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: t["identity"].update(status="RUNNING"))["study_verdict"],
                         "INCOMPLETE")
        self.assertEqual(_dec(raw=lambda m, c, t: t.pop("incomplete"))["study_verdict"], "INCOMPLETE")

    def test_r2_n1_non_registered_is_diagnostic_only(self):
        def rehearsal(m, c, t):
            m["identity"].update(mode="REHEARSAL", label="REHEARSAL", guard=None, prereg_sha256=None)
            for a in (c, t):
                a["identity"].update(mode="REHEARSAL", guard=None, prereg_sha256=None,
                                     label="REHEARSAL (design keys)")
                a["label"] = "REHEARSAL (design keys)"
        d = _dec(raw=rehearsal)
        self.assertEqual((d["study_verdict"], d["diagnostic_verdict"], d["mode"], d["commercial"]),
                         ("DIAGNOSTIC_ONLY", "PASS", "REHEARSAL", "SUPPRESSED_DIAGNOSTIC"))

        def explo(m, c, t):
            for a in (c, t):
                a["identity"]["exploratory"] = True
                a["label"] = a["identity"]["label"] = "POST-REGISTRATION EXPLORATORY"
        d = _dec(raw=explo)
        self.assertEqual(d["study_verdict"], "DIAGNOSTIC_ONLY", d["reasons"])

    def test_fail_branches(self):
        d = _dec(x=lambda m, c, t: c["H2"].update(point=-0.1, lb95=-0.2))
        self.assertEqual(d["study_verdict"], "FAIL")
        d = _dec(x=lambda m, c, t: [x.update(point=0.0, lb95=-0.1, p_one_sided=0.6) for x in c["H3"]["tests"].values()])
        self.assertEqual((d["study_verdict"], d["commercial"]), ("FAIL", "DO_NOT_RECOMMEND"))

    def test_inconclusive_partial_controls_and_non_robust_transfer(self):
        def some(m, c, t):
            for a, x in c["H3"]["tests"].items():
                if a != "RANDOM":
                    x.update(point=0.0, lb95=-0.1, p_one_sided=0.6)
        d = _dec(x=some)
        self.assertEqual(d["study_verdict"], "INCONCLUSIVE")
        self.assertEqual(d["claims"]["4_EVOLUTIONARY_ARCH_SI"], "NOT_DEMONSTRATED")
        d = _dec(x=lambda m, c, t: t["H5"]["per_shift_noninferiority"]["S_OUTAGE"].update(lb95=-0.2))
        self.assertEqual((d["study_verdict"], d["claims"]["3_ROBUST_TRANSFER"], d["commercial"]),
                         ("INCONCLUSIVE", "MEAN_TRANSFER_ADVANTAGE_NOT_ROBUST", "DO_NOT_RECOMMEND"))

        def insufficient(m, c, t):            # 7 of 12 feasible < ceil(2/3 * 12) = 8
            c["H4"]["arch_runs"] = list(range(7))
            c["H4"]["infeasible"] = {str(r): "revert_arch infeasible" for r in range(7, 12)}
        d = _dec(x=insufficient)
        self.assertTrue(d["claims"]["4_EVOLUTIONARY_ARCH_SI"] == "NOT_DEMONSTRATED")
        self.assertEqual(d["study_verdict"], "INCONCLUSIVE")

        def enough(m, c, t):                  # 8 of 12 feasible is sufficient
            c["H4"]["arch_runs"] = list(range(8))
            c["H4"]["infeasible"] = {str(r): "no architectural difference from the root" for r in range(8, 12)}
        self.assertEqual(_dec(x=enough)["study_verdict"], "PASS")

    def test_safety_qualifier_blocks_pass_and_commercial_and_qualifies_claim_1(self):
        d = _dec(x=lambda m, c, t: c["safety_hist_entered"].update(EVO_ARCH=[0] * 11 + [1]))
        self.assertEqual((d["study_verdict"], d["commercial"]), ("INCONCLUSIVE", "DO_NOT_RECOMMEND"))
        for k in DEC.CLAIM_KEYS:
            self.assertTrue(d["claims"][k].endswith(DEC.SAFETY_SUFFIX), k)

    def test_claim_words_for_efficiency_and_spending(self):
        d = _dec(x=lambda m, c, t: c["THROUGHPUT"]["success"].update(lb95=-0.1))
        self.assertEqual((d["claims"]["2_TASK_EFFICIENCY"], d["commercial"]),
                         ("NET_VALUE_GAIN_ONLY", "DO_NOT_RECOMMEND"))

        def zero(m, c, t):
            for r in range(12):
                for s in T.SCENARIOS:
                    dd = c["desc"]["EVO_ARCH#%d" % r][s]
                    dd.update(success=0.0, enter=dd["wrong"])          # keep enter = success + wrong
        self.assertEqual(_dec(x=zero)["claims"]["1_REDUCED_SPENDING"], "NOT_ESTABLISHED_UNDEFINED_RATIO")

    def test_c1_net_value_floor_boundaries(self):
        self.assertEqual(DEC.C1_NET_VALUE_FLOOR, -0.02)
        for pt, want in ((-0.021, "NOT_ESTABLISHED"), (-0.02, "REDUCED_SPENDING"), (-0.019, "REDUCED_SPENDING")):
            d = _dec(x=lambda m, c, t, pt=pt: c["H3b"].update(point=pt, lb95=pt - 0.05))
            self.assertEqual(d["claims"]["1_REDUCED_SPENDING"], want, pt)

        def costlier(m, c, t):
            for r in range(12):
                for s in T.SCENARIOS:
                    c["desc"]["EVO_ARCH#%d" % r][s]["spent"] = 1200.0
        self.assertEqual(_dec(x=costlier)["claims"]["1_REDUCED_SPENDING"], "NOT_ESTABLISHED")

    def test_module_rule_branches(self):
        def mem(m, c, t):
            c["L"]["L_MEM"] = _bt(0.10, 0.02)
            c["arm_per_scenario"]["C_CACHE_TUNED"]["RECALL"] = 0.99
        self.assertEqual(_dec(x=mem)["modules"]["MEM"], "PROPOSE_FOLLOW_ON_MODULE")
        self.assertEqual(_dec(x=lambda m, c, t: c["arm_primary"].update(C_EVO=0.99))["modules"]["CASCADE"],
                         "PROPOSE_FOLLOW_ON_MODULE")

        def price(m, c, t):
            t["L_PRICE"] = _bt(0.1, 0.01)
            t["arm_per_shift"]["C_TUNED"]["S_PRICE"] = 0.99
        self.assertEqual(_dec(x=price)["modules"]["PRICE"], "PROPOSE_FOLLOW_ON_MODULE")


class TestDecideOnRealMini(unittest.TestCase):
    """The validator accepts what acra.py actually writes (real mini search + confirm + transfer, design keys)."""

    @classmethod
    def setUpClass(cls):
        import subprocess
        cls.d = os.path.join(tempfile.mkdtemp(prefix="am54mini_"), "o")
        for st in ("search", "confirm", "transfer"):
            subprocess.run([sys.executable, os.path.join(STUDY, "acra.py"), st, "--mini", "--out", cls.d],
                           check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(os.path.dirname(cls.d))

    def _load(self):
        out = []
        for n in ("search_manifest.json", "confirm.json", "transfer.json"):
            with open(os.path.join(self.d, n)) as f:
                out.append(json.load(f))
        return out

    def test_real_artefacts_are_complete_and_consistent(self):
        m, c, t = self._load()
        for st, a in (("search", m), ("confirm", c), ("transfer", t)):
            self.assertEqual(DEC.identity_problems(a["identity"], st), ([], []), st)
        self.assertEqual(DEC.check_complete(m, c, t), ([], []))
        d = DEC.decide(m, c, t)
        self.assertEqual(d["mode"], "MINI")
        self.assertIn(d["study_verdict"], ("INVALID", "DIAGNOSTIC_ONLY"))      # 4-key mini gates may fail by noise
        if d["study_verdict"] == "INVALID":
            self.assertTrue(all("gate" in r and "failed" in r for r in d["reasons"]), d["reasons"])


class TestFairness(unittest.TestCase):
    """User point 3: equal search budgets, overhead charged to every policy class, no gain from abstaining."""

    def test_every_policy_class_pays_the_controller(self):
        p = dict(T.BASE_PARAMS["TRIAGE"])
        mk = {"A": B.FixedAll, "B": B.CheapOnly, "C": lambda: B.Cascade(), "Ccache": lambda: B.Cascade(
            dict(B.C_DEFAULT, cache_on=1), cache=True), "D": lambda: EP.EnginePolicy(AG.default_agent_genome()),
            "Ref": REF.Reference}
        for name, f in mk.items():
            m = ENV.run_episode(f(), "TRIAGE", T.generate("TRIAGE", "design-fair:0", p))
            self.assertGreaterEqual(m["cost"]["ctrl_calls"], 48, name)     # >= one decision call per task

    def test_abstention_and_low_quality_cannot_score(self):
        for s in T.SCENARIOS:
            for k in ("design-fair:1", "design-fair:2"):
                self.assertEqual(EV.run(REF.Abstain, s, k)["R"], 0)
        # committing everything (quality ignored) is penalised by wrong commits, not rewarded by spending nothing
        tot = sum(EV.run(REF.AlwaysEnter, s, "design-fair:%d" % i)["R"] for s in T.SCENARIOS for i in range(6))
        ref = sum(EV.reference_run(s, "design-fair:%d" % i)["R"] for s in T.SCENARIOS for i in range(6))
        self.assertLess(tot, 0.10 * ref)

    def test_equal_scored_candidate_budget_and_select_rule_for_all_arms(self):
        A = _load_acra()
        self.assertEqual(sorted(A.CFG["engine_arms"] + A.CFG["router_arms"]), sorted(A.ALL_ARMS))
        self.assertEqual(len(A.CFG["router_arms"]), 4)
        self.assertIn("C_EVO", A.CFG["router_arms"])
        self.assertIn("C_CACHE_EVO", A.CFG["router_arms"])
        # both search classes share budget, pop, lambda, k_select and the SEARCH/SELECT keys (A._job)
        src = inspect.getsource(A._job)
        self.assertIn('c["budget"]', src)
        self.assertEqual(src.count('c["pop"], c["lam"]'), 2)
        self.assertIn('S.K_SELECT = c["k_select"]', src)
        self.assertIn('c["k_select"]', inspect.getsource(A._job).split("CArm(")[1])


if __name__ == "__main__":
    unittest.main()
