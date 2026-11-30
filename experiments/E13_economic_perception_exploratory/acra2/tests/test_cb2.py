"""ACRA-2 engineering validation (Founder item 3). Run from the worktree root:
    PYTHONPATH=research/acra2:. python -m unittest research/acra2/tests/test_cb2.py
These tests may READ the frozen AM-0054 / AM-0041 sources for provenance and fidelity checks; the cb2 package
itself never imports them (tested)."""
import ast
import copy
import glob
import hashlib
import importlib.util
import inspect
import json
import math
import os
import pickle
import random
import statistics
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
PKG = os.path.join(ROOT, "experiments", "E13_economic_perception_exploratory", "acra2", "cb2")
AM54 = os.path.join(ROOT, "experiments", "E12_resource_allocation_registered")
AM41 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
for p in (os.path.join(ROOT, "experiments", "E13_economic_perception_exploratory", "acra2"), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from degenbrain.circuits import engine as E     # noqa: E402
from degenbrain.circuits import model as M      # noqa: E402

from cb2 import brain as BR      # noqa: E402
from cb2 import env as ENV       # noqa: E402
from cb2 import evalr as EV      # noqa: E402
from cb2 import legacy as LG     # noqa: E402
from cb2 import legacy_agent as LA  # noqa: E402
from cb2 import reference as REF  # noqa: E402
from cb2 import routers as RT    # noqa: E402
from cb2 import search as S      # noqa: E402
from cb2 import step as ST       # noqa: E402
from cb2 import supervisor as SV  # noqa: E402
from cb2 import tasks as T       # noqa: E402

SHA_TASKS = "1172dd0614e51233a1b732f5fbc7b1335c85d81dd58d50d3ae7d848d97d3c05d"
SHA_REF = "1ba5eff6e9f3c4a21226823c75822331ae0f344ad5ae63c1d4bf37c6020f9656"
SHA_AGENT = "8ffe666d8f498096ee720630fc072dc6f4d628d9602c7f7b5f203c2c409d2029"
# r10 adapter: the public file at AM41/cf2/agent.py is the r9 path-adapted copy of SHA_AGENT (only _ROOT depth;
# see evidence/adapter-ledger.json); the legacy_agent provenance check below still uses SHA_AGENT.
SHA_AGENT_PUBLIC = "b5d4d82eb5dfb798c375517b3765c3cdcbf498305c8be6154f9bc15a86866664"
SHA_EP = "2bc8a1d57452c7cffe2d3a54624a354521acc567595947184575e4d0bba93c86"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def all_arms(regime="HARD"):
    arms = list(S.SEARCHED) + list(S.FIXED)
    return arms + (["D0_LEGACY"] if regime == "HARD" else [])


# ------------------------------------------------------------------ scripted decisions (identical for any class)
class Script:
    """Mixin: replaces decide() with a seeded script that ignores the class's own logic; used to show two different
    classes see byte-identical RoundStates when they take the same decisions."""
    seed = "s"

    def decide(self, st):
        rng = random.Random("%s|%d|%d|%s" % (self.seed, st.clock, st.n_eval, sorted(st.votes)))
        self.seen = getattr(self, "seen", [])
        self.seen.append(json.dumps({k: (sorted(v) if isinstance(v, set) else v) for k, v in
                                     ((f, getattr(st, f)) for f in ST.ROUNDSTATE_FIELDS)}, sort_keys=True,
                                    default=str))
        return ST.Decision(rng.choice(("enter", "abstain")), stop=rng.random() < 0.15, mem=rng.random() < 0.5,
                           buy={s: rng.randint(0, 3) for s in T.SPECS})


class ScriptCascade(Script, RT.Cascade):
    pass


class ScriptBrain(Script, BR.BrainPolicy):
    pass


class ScriptVOI(Script, RT.VOI):
    pass


def _ep(scen="TRIAGE", key="design-test-0", **hooks):
    p = T.shifted(T.BASE_PARAMS[scen], **hooks) if hooks else None
    return EV.episode_of(scen, key, p)


class TestProvenance(unittest.TestCase):
    def test_source_hashes_of_frozen_originals(self):
        self.assertEqual(_sha(os.path.join(AM54, "cb1", "tasks.py")), SHA_TASKS)
        self.assertEqual(_sha(os.path.join(AM54, "cb1", "reference.py")), SHA_REF)
        self.assertEqual(_sha(os.path.join(AM41, "cf2", "agent.py")), SHA_AGENT_PUBLIC)
        self.assertEqual(_sha(os.path.join(AM54, "cb1", "engine_policy.py")), SHA_EP)
        for m, sha in ((T, SHA_TASKS), (REF, SHA_REF), (LA, SHA_AGENT), (LG, SHA_EP)):
            self.assertIn(sha, m.__doc__)

    def test_copied_agent_functions_identical(self):
        orig = _load(os.path.join(AM41, "cf2", "agent.py"), "am41_agent_orig")
        for name in ("validate_arch", "_arbitrated_alloc", "EngineAgent", "arch_diff", "revert_arch"):
            self.assertEqual(inspect.getsource(getattr(orig, name)), inspect.getsource(getattr(LA, name)), name)
        for name in ("validate_arch", "_arbitrated_alloc"):
            self.assertEqual(inspect.getsource(getattr(LA, name)), inspect.getsource(getattr(BR, name)), name)
        self.assertEqual(BR.DEFAULT_ARCH, LA.DEFAULT_ARCH)
        self.assertEqual(BR.ARCH_BOUNDS, LA.ARCH_BOUNDS)

    def test_cb2_tasks_new_namespace(self):
        cb1t = _load(os.path.join(AM54, "cb1", "tasks.py"), "cb1_tasks_orig")
        a = cb1t.generate("TRIAGE", "design-x")
        b = T.generate("TRIAGE", "design-x")
        self.assertNotEqual([r["label"]["cls"] for r in a["rounds"]], [r["label"]["cls"] for r in b["rounds"]])
        self.assertEqual(cb1t.BASE_PARAMS["TRIAGE"], T.BASE_PARAMS["TRIAGE"])

    def test_package_never_imports_other_studies(self):
        for f in glob.glob(os.path.join(PKG, "*.py")):
            tree = ast.parse(open(f).read())
            for n in ast.walk(tree):
                names = []
                if isinstance(n, ast.Import):
                    names = [a.name for a in n.names]
                elif isinstance(n, ast.ImportFrom) and n.level == 0:
                    names = [n.module or ""]
                for nm in names:
                    self.assertFalse(nm.split(".")[0] in ("cb1", "cf2", "acra", "suite"), (f, nm))
        code = ("import sys; sys.path[:0]=['experiments/E13_economic_perception_exploratory/acra2','.']\n"
                "import cb2.search, cb2.legacy, cb2.supervisor\n"
                "bad=[m for m in sys.modules if m.split('.')[0] in ('cb1','cf2','acra')]\n"
                "print(len(bad))")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "0", out.stderr)


class TestInformationParity(unittest.TestCase):
    def test_every_arm_is_a_step_policy_with_the_final_skeleton(self):
        for arm in all_arms():
            if arm == "D0_LEGACY":
                continue
            p = S.policy_maker(arm)()
            self.assertIsInstance(p, ST.StepPolicy, arm)
            for meth in ("act", "_round", "feedback", "reset", "new_episode", "_eval"):
                self.assertIs(getattr(type(p), meth), getattr(ST.StepPolicy, meth), (arm, meth))

    def test_roundstate_allowlist_and_obs_fields(self):
        self.assertEqual(ST.RoundState.__slots__, ST.ROUNDSTATE_FIELDS)
        ep = _ep()
        for rd in ep["rounds"]:
            self.assertEqual(set(rd["obs"]), {"t", "sig", "quote"})
            self.assertFalse(set(rd["obs"]["sig"]) & {"cls", "pay", "label", "votes", "hidden", "unavailable"})

    def test_view_hides_law_and_internals(self):
        ep = _ep()
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        v = gw.view()
        self.assertIsNone(v.law)
        with self.assertRaises(AttributeError):
            v.law = {}
        pub = {a for a in dir(v) if not a.startswith("_")}
        self.assertEqual(pub, {"law", "remaining", "quote", "controller", "memory", "consult", "failed",
                               "round_failed", "round_refused", "public_features"})

    def test_policy_modules_never_touch_private_or_hidden_fields(self):
        banned = {"_g", "rounds", "label", "hidden", "law", "_bought", "_av", "p"}
        for mod in ("step.py", "brain.py", "routers.py"):
            tree = ast.parse(open(os.path.join(PKG, mod)).read())
            for n in ast.walk(tree):
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ("gw", "view"):
                    self.assertNotIn(n.attr, banned, (mod, n.attr))
                if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and \
                        n.slice.value in ("label", "hidden", "cls", "pay", "unavailable"):
                    self.fail((mod, n.slice.value))

    def test_identical_states_for_different_classes_under_identical_decisions(self):
        for regime, scen in (("HARD", "RECALL"), ("CARRY", "TRIAGE"), ("HARD", "SPECIALIST")):
            seqs = []
            for cls in (ScriptCascade, ScriptBrain, ScriptVOI):
                pol = {"S": None}

                def mk(cls=cls):
                    if cls is ScriptBrain:
                        o = cls(BR.root_genome(True))
                    elif cls is ScriptVOI:
                        o = cls(None, "C3")
                    else:
                        o = cls(None, "C1")
                    o.mem_k = 1
                    pol["S"] = o
                    return o
                m = EV.run_unit(mk, scen, "design-parity-0", regime)
                seqs.append((pol["S"].seen, m["R"], m["spent"]))
            self.assertEqual(seqs[0], seqs[1], regime)
            self.assertEqual(seqs[0], seqs[2], regime)
            self.assertGreater(len(seqs[0][0]), 48)

    def test_phi_is_public_function_of_gateway_state_only(self):
        ep = _ep("RECALL")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        f = gw.public_features()
        self.assertEqual(tuple(f), ENV.PHI)
        self.assertEqual(f, gw.public_features())
        self.assertTrue(all(type(v) is int and 0 <= v <= ENV.PPM for v in f.values()))
        self.assertEqual(f["bp"], 0)
        self.assertEqual(f["px_timing"], 125_000)


class TestLeakage(unittest.TestCase):
    def test_label_and_vote_permutation_leaves_phi_unchanged(self):
        """Under a scripted policy whose decisions ignore votes, every phi trajectory is identical when all labels,
        payoffs and hidden votes are permuted: phi carries no label information (incl. intermittent outages)."""
        for hooks in ({}, {"intermittent": {"timing": 0.3, "awareness": 0.2}},
                      {"price_shock": {"spec": "timing", "factor": 3, "t_lo": 10, "t_hi": 30}}):
            ep = copy.deepcopy(_ep("TRIAGE", "design-leak-1", **hooks))
            ep2 = copy.deepcopy(ep)
            rng = random.Random(7)
            perm = list(range(len(ep2["rounds"])))
            rng.shuffle(perm)
            for i, j in enumerate(perm):
                ep2["rounds"][i]["label"]["cls"] = ep["rounds"][j]["label"]["cls"]
                ep2["rounds"][i]["label"]["pay"] = ep["rounds"][j]["label"]["pay"]
                ep2["rounds"][i]["hidden"] = copy.deepcopy(ep["rounds"][j]["hidden"])
            traj = []
            for e in (ep, ep2):
                p = ScriptBrain(BR.root_genome(True))
                p.seed = "leak"
                ENV.run_episode(p, "TRIAGE", e)
                traj.append([json.loads(x)["phi"] for x in p.seen])
            self.assertEqual(traj[0], traj[1])

    def test_availability_stream_independent_of_labels(self):
        p = T.shifted(T.BASE_PARAMS["TRIAGE"], intermittent={"timing": 0.4})
        a = T.generate("TRIAGE", "design-av", p)
        b = T.generate("TRIAGE", "design-av", T.BASE_PARAMS["TRIAGE"])
        self.assertEqual([r["label"]["cls"] for r in a["rounds"]], [r["label"]["cls"] for r in b["rounds"]])
        self.assertEqual([r["hidden"] for r in a["rounds"]], [r["hidden"] for r in b["rounds"]])
        self.assertTrue(any(r["label"]["aux"]["unavailable"] for r in a["rounds"]))

    def test_isolation_guard_refuses_outside_files_and_other_studies(self):
        code = ("import sys; sys.path[:0]=['experiments/E13_economic_perception_exploratory/acra2','.']\n"
                "from cb2 import supervisor as SV\n"
                "SV.install_guard(['experiments/E13_economic_perception_exploratory/acra2'])\n"
                "r=[]\n"
                "try:\n    open('experiments/E12_resource_allocation_registered/PREREG.md')\n    r.append('open-ok')\n"
                "except PermissionError:\n    r.append('open-refused')\n"
                "try:\n    import cb1\n    r.append('import-ok')\n"
                "except ImportError:\n    r.append('import-refused')\n"
                "print(','.join(r))")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "open-refused,import-refused", out.stderr)

    def test_design_mode_refuses_non_design_keys(self):
        with self.assertRaises(RuntimeError):
            EV.evaluate(S.policy_maker("A_FIXED_ALL"), ["search2-0"], "HARD")


class TestGatewayContract(unittest.TestCase):
    def setUp(self):
        ep = _ep("SPECIALIST", "design-gw-0", intermittent={"timing": 1.0})
        self.gw = ENV.Gateway(ep["params"], ep["rounds"])
        self.gw._begin(0)

    def test_controller_only_after_charged_attempt_and_cap(self):
        self.gw.controller(1)
        with self.assertRaises(RuntimeError):
            self.gw.controller(1)                        # no purchase -> no further evaluation
        self.gw.consult("risk")
        self.gw.controller(1)
        self.assertTrue(self.gw.memory(1))
        self.gw.controller(1)
        self.assertIsNone(self.gw.consult("timing"))     # unavailable: fee charged, follow-up owed
        self.gw.controller(1)
        self.gw.consult("awareness")
        self.gw.controller(1)
        self.assertEqual(self.gw._ctrl_this_round, 5)

    def test_affordability_includes_follow_up_evaluation(self):
        ep = _ep("SPECIALIST", "design-gw-2")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        gw.controller(1)
        need = gw.quote()["risk"] + gw.ctrl
        gw._charge(gw.remaining() - need + 1)
        self.assertIsNone(gw.consult("risk"))
        self.assertTrue(gw.round_refused("risk"))

    def test_memory_once_and_bounds(self):
        with self.assertRaises(ValueError):
            self.gw.memory(0)
        with self.assertRaises(ValueError):
            self.gw.memory(9)
        self.assertTrue(self.gw.memory(2))
        with self.assertRaises(RuntimeError):
            self.gw.memory(1)

    def test_risk_first_failed_and_repeat_uncharged(self):
        with self.assertRaises(RuntimeError):
            self.gw.consult("timing")
        v = self.gw.consult("risk")
        s0 = self.gw.spent
        self.assertEqual(self.gw.consult("risk"), v)
        self.assertEqual(self.gw.spent, s0)
        self.assertIsNone(self.gw.consult("timing"))           # unavailable: fee charged
        fee = self.gw.spent - s0
        self.assertEqual(fee, self.gw.quote()["timing"] // self.gw.p["fail_fee_div"])
        self.assertIsNone(self.gw.consult("timing"))
        self.assertEqual(self.gw.spent - s0, fee)
        self.assertTrue(self.gw.round_failed("timing"))

    def test_refused_free_and_cached(self):
        ep = _ep("SPECIALIST", "design-gw-1", budget_factor=(0, 1))
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        gw._begin(0)
        self.assertIsNone(gw.consult("risk"))
        self.assertEqual(gw.spent, 0)
        self.assertTrue(gw.round_refused("risk"))
        self.assertFalse(gw.memory(1))
        self.assertEqual(gw.spent, 0)

    def test_negative_charge_and_overspend_impossible(self):
        with self.assertRaises(ENV.BudgetError):
            self.gw._charge(-1)
        for arm in all_arms("CARRY"):
            for scen in T.SCENARIOS:
                m = EV.run_unit(S.policy_maker(arm), scen, "design-spend-0", "CARRY")
                self.assertLessEqual(m["spent"], m["budget_total"], arm)

    def test_reserve_keeps_controller_payable_in_carry(self):
        class Greedy(RT.FixedAll):
            pass
        eps = [EV.episode_of("SPECIALIST", k) for k in EV.block_keys("design-greedy")]
        m = ENV.run_block(Greedy(), "SPECIALIST", eps)
        self.assertEqual(len(m["per_episode"]), ENV.BLOCK)
        self.assertGreaterEqual(m["per_episode"][-1]["pool_after"], 0)


class Recorder(ST.StepPolicy):
    """Records per-round counts to check the transition contract."""

    def __init__(self, script):
        self.script = script
        self.log = []

    def decide(self, st):
        d = self.script(st)
        self.log.append((st.clock, st.n_eval, sorted(st.votes), sorted(st.excluded), st.mem_used, st.mem_refused,
                         d.stop, d.mem, dict(d.buy)))
        return d


class TestTransitionContract(unittest.TestCase):
    def _run(self, script, scen="TRIAGE", key="design-tc-0", **hooks):
        ep = _ep(scen, key, **hooks)
        pol = Recorder(script)
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        view = gw.view()
        pol.reset(scen, view)
        rounds = []
        for rd in ep["rounds"]:
            gw._begin(rd["obs"]["t"])
            c0 = gw.log["ctrl_calls"]
            m0, b0 = gw.log["mem_calls"], sum(gw.log["calls"].values())
            f0, r0, mr0 = sum(gw.log["fails"].values()), gw.log["refused"], gw.log["mem_refused"]
            a = pol.act(rd["obs"], view)
            rounds.append({"evals": gw.log["ctrl_calls"] - c0, "mem": gw.log["mem_calls"] - m0,
                           "bought": sum(gw.log["calls"].values()) - b0, "failed": sum(gw.log["fails"].values()) - f0,
                           "refused": gw.log["refused"] - r0, "mem_refused": gw.log["mem_refused"] - mr0, "a": a})
        return rounds, pol, gw

    def test_evaluation_count_identity_and_cap(self):
        for hooks in ({}, {"intermittent": {"timing": 0.5, "risk": 0.2}}, {"budget_factor": (1, 6)}):
            for seed in range(6):
                def script(st, seed=seed):
                    rng = random.Random("%d|%d|%d" % (seed, st.clock, st.n_eval))
                    return ST.Decision(rng.choice(("enter", "abstain")), stop=rng.random() < 0.1,
                                       mem=rng.random() < 0.6, buy={s: rng.randint(0, 2) for s in T.SPECS})
                rounds, _, gw = self._run(script, "SPECIALIST", "design-tc-%d" % seed, **hooks)
                for r in rounds:
                    self.assertEqual(r["evals"], 1 + r["mem"] + r["bought"] + r["failed"], r)
                    self.assertLessEqual(r["evals"], ENV.MAX_STEPS)
                self.assertLessEqual(gw.log["max_ctrl_round"], ENV.MAX_STEPS)

    def test_priority_veto_stop_memory_buy(self):
        rounds, pol, _ = self._run(lambda st: ST.Decision("enter", stop=True, mem=True, buy={"risk": 1}))
        self.assertTrue(all(r["evals"] == 1 and r["mem"] == 0 and r["bought"] == 0 for r in rounds))
        rounds, pol, _ = self._run(lambda st: ST.Decision("enter", mem=True, buy={"risk": 1}), "SPECIALIST")
        first = [x for x in pol.log if x[1] == 1]
        self.assertTrue(all(x[4] is False for x in first))
        self.assertTrue(all(r["mem"] + r["mem_refused"] == 1 for r in rounds))     # memory before any purchase

    def test_risk_refused_or_failed_blocks_other_pathways(self):
        rounds, _, _ = self._run(lambda st: ST.Decision("abstain", buy={s: 1 for s in T.SPECS}), "SPECIALIST",
                                 "design-tc-r", intermittent={"risk": 1.0})
        self.assertTrue(all(r["bought"] == 0 and r["failed"] == 1 for r in rounds))
        rounds, _, _ = self._run(lambda st: ST.Decision("abstain", buy={s: 1 for s in T.SPECS}), "SPECIALIST",
                                 "design-tc-z", budget_factor=(0, 1))
        # zero discretionary budget: round 0 cannot afford risk -> refused, free, no other pathway, one evaluation
        # (later rounds may afford purchases from controller reserve released by earlier rounds: by design)
        self.assertEqual((rounds[0]["bought"], rounds[0]["refused"], rounds[0]["evals"]), (0, 1, 1))

    def test_refused_memory_not_retried_and_no_reevaluation(self):
        rounds, pol, _ = self._run(lambda st: ST.Decision("abstain", mem=True), "SPECIALIST", "design-tc-m",
                                   budget_factor=(0, 1))
        self.assertEqual((rounds[0]["evals"], rounds[0]["mem_refused"], rounds[0]["mem"]), (1, 1, 0))
        self.assertTrue(all(r["mem"] + r["mem_refused"] == 1 for r in rounds))      # at most once, never retried

    def test_risk_veto_is_absolute(self):
        ep = copy.deepcopy(_ep("SPECIALIST", "design-veto", budget_factor=(10, 1)))    # risk always affordable
        for rd in ep["rounds"]:
            rd["hidden"]["votes"]["risk"]["veto"] = True
        pol = Recorder(lambda st: ST.Decision("enter", buy={s: 1 for s in T.SPECS}))
        m = ENV.run_episode(pol, "SPECIALIST", ep)
        self.assertEqual(m["enter"], 0)


class TestPartialVotes(unittest.TestCase):
    def _states(self, n=60):
        out = []
        rng = random.Random(3)
        for scen in T.SCENARIOS:
            ep = _ep(scen, "design-pv-%s" % scen)
            for rd in ep["rounds"][:n // 3]:
                mem = {"n": rng.randint(0, 3), "mean_ret_ppm": rng.randint(-100_000, 100_000), "neff_ppm": 0,
                       "n_own": 0, "n_base": 0, "refs": [], "episodes": []}
                out.append((rd, {"sig": rd["obs"]["sig"], "t": rd["obs"]["t"], "tax_bps": rng.randint(0, 300),
                                 "mem": mem, "friction_ppm": rng.randint(0, 100_000), "da_ppm": rng.randint(0, 300_000),
                                 "prev_act": None}))
        return out

    def test_legacy_contract_full_or_no_votes_is_unchanged_engine(self):
        eng = M.default_genome()
        w = M.weights_of(eng)
        for rd, ctx in self._states():
            for votes in ({}, dict(rd["hidden"]["votes"])):
                c = dict(ctx, votes=votes)
                self.assertEqual(BR.evaluate_partial(eng, w, c), E.evaluate(eng, w, c))

    def test_partial_uses_only_present_votes(self):
        eng = M.default_genome()
        w = M.weights_of(eng)
        for rd, ctx in self._states():
            hv = rd["hidden"]["votes"]
            for present in (["risk"], ["risk", "awareness"], ["risk", "timing"]):
                votes = {s: hv[s] for s in present}
                out = BR.evaluate_partial(eng, w, dict(ctx, votes=votes))
                order = [s for s in M.SPECIALISTS if s in present]
                self.assertEqual(out["partial"], order)
                self.assertEqual(out["consulted"], order)
                self.assertEqual(out["source"], "ensemble")
                al = eng["alloc"]
                exp = sum(al[s] * votes[s]["score"] * 10_000 for s in present) // sum(al[s] for s in present)
                self.assertEqual(out["combined_ppm"], exp)
                # a different hidden value of an UNBOUGHT specialist cannot matter: it is never passed
                self.assertNotIn("timing" if "timing" not in present else "awareness", out["consulted"])

    def test_partial_is_not_terminal_for_the_brain(self):
        """After a partial vote set the round continues under the skeleton (more pathways can be bought), and the
        brain's readouts see the partial count (nvotes)."""
        g = BR.root_genome(True)
        for r in g["readouts"].values():
            if r is g["readouts"]["stop"]:
                r["theta"] = BR.THETA_BOUNDS[1]
        for s in T.SPECS:
            g["readouts"]["buy_" + s] = {"theta": 0, "src": [{"s": "bias", "w": BR.PPM, "sign": 1}]}
        p = BR.BrainPolicy(g)
        m = ENV.run_episode(p, "SPECIALIST", _ep("SPECIALIST", "design-pnt"))
        self.assertGreater(m["cost"]["calls"]["timing"], 0)
        self.assertGreater(m["cost"]["calls"]["awareness"], 0)


class TestLegacyDiagnostic(unittest.TestCase):
    def test_d0_reproduces_am0054_engine_policy_bit_for_bit(self):
        """D0 (cb2.legacy) == AM-0054 cb1 EnginePolicy on the AM-0054 cb1 environment (design keys)."""
        code = r'''
import sys, json
sys.path[:0] = ["experiments/E12_resource_allocation_registered", "experiments/E11_architectural_self_improvement", "experiments/E13_economic_perception_exploratory/acra2", "."]
from cb1 import env as E1, tasks as T1, engine_policy as EP
from cb2 import legacy as LG, legacy_agent as LA
out = []
for scen in T1.SCENARIOS:
    for k in range(3):
        ep = T1.generate(scen, "design-fid-%d" % k)
        a = E1.run_episode(EP.EnginePolicy(EP.AG.default_agent_genome()), scen, ep)
        b = E1.run_episode(LG.EnginePolicy(LA.default_agent_genome()), scen, ep)
        out.append([a["actions"] == b["actions"], a["spent"] == b["spent"], a["R"] == b["R"]])
print(json.dumps(out))
'''
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        res = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(all(all(x) for x in res), (res, r.stderr[-500:]))

    def test_d0_runs_on_cb2_gateway(self):
        m = EV.run_unit(S.policy_maker("D0_LEGACY"), "TRIAGE", "design-d0", "HARD")
        self.assertLessEqual(m["cost"]["max_ctrl_round"], 2)


class TestD8Cache(unittest.TestCase):
    def test_key_survives_pickling_and_hits(self):
        EV.clear_caches()
        p = T.shifted(T.BASE_PARAMS["TRIAGE"], price_factor=(3, 2))
        EV.episode_of("TRIAGE", "design-c", p)
        q = pickle.loads(pickle.dumps(p))
        self.assertIsNot(p, q)
        EV.episode_of("TRIAGE", "design-c", q)
        self.assertEqual((EV._EP.hits, EV._EP.misses), (1, 1))

    def test_no_cross_param_collision_and_bounded(self):
        EV.clear_caches()
        a = EV.episode_of("TRIAGE", "design-c", T.shifted(T.BASE_PARAMS["TRIAGE"], price_factor=(3, 2)))
        b = EV.episode_of("TRIAGE", "design-c", T.shifted(T.BASE_PARAMS["TRIAGE"], price_factor=(2, 1)))
        self.assertNotEqual(a["rounds"][0]["obs"]["quote"], b["rounds"][0]["obs"]["quote"])
        old = EV._EP.maxsize
        try:
            EV._EP.maxsize = 5
            for i in range(20):
                EV.episode_of("TRIAGE", "design-b%d" % i)
            self.assertEqual(len(EV._EP), 5)
        finally:
            EV._EP.maxsize = old
            EV.clear_caches()

    def test_cache_on_off_equivalence(self):
        keys = ["design-eq-%d" % i for i in range(2)]
        EV.clear_caches()
        a = EV.evaluate(S.policy_maker("C2"), keys, "HARD")
        b = EV.evaluate(S.policy_maker("C2"), keys, "HARD")
        EV.clear_caches()
        c = EV.evaluate(S.policy_maker("C2"), keys, "HARD")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(c, sort_keys=True))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))


class TestSearch(unittest.TestCase):
    def test_operator_classes_respect_arm_boundaries(self):
        root = BR.root_genome(True)
        for arm, allowed in (("E1", set()), ("E3", {"input", "src"}), ("E2", {"input", "src", "edge", "module"})):
            g = root
            kinds = set()
            for i in range(300):
                c, rec = BR.mutate(g, "op|%s|%d" % (arm, i), arm)
                if c is None:
                    continue
                for d in BR.struct_diff(g, c):
                    kinds.add(d[0].split("_")[0])
                g = c
            self.assertTrue(kinds <= allowed, (arm, kinds))
            if arm != "E1":
                self.assertTrue(kinds, arm)
        g = BR.root_genome(False)
        for i in range(300):
            c, _ = BR.mutate(g, "blind|%d" % i, "D_BLIND")
            if c is not None:
                g = c
                self.assertEqual(g["inputs"], [])
                self.assertFalse(any(x["s"] in ENV.PHI for r in g["readouts"].values() for x in r["src"]))

    def test_root_feeds_every_phi_feature(self):
        g = BR.root_genome(True)
        self.assertEqual(sorted({e["f"] for e in g["inputs"]}), sorted(ENV.PHI))
        self.assertTrue(all(e["w"] > 0 for e in g["inputs"]))
        BR.validate_brain(g)
        BR.validate_brain(BR.root_genome(False))
        BR.validate_brain(BR.hand_genome())

    def test_mini_search_equal_budget_and_deterministic(self):
        outs = {}
        for arm in S.SEARCHED:
            a = S.run_arm(arm, 0, "HARD", S.MINI, "design-mini")
            b = S.run_arm(arm, 0, "HARD", S.MINI, "design-mini")
            self.assertEqual(a["champion_hash"], b["champion_hash"], arm)
            self.assertEqual(a["counts"]["evaluated"], S.MINI["budget"], arm)
            self.assertIn(str(a["champion"]), a["select_scores"])
            outs[arm] = a
        self.assertEqual(outs["E1"].get("champion_struct_diff"), [])


class TestSupervisor(unittest.TestCase):
    def test_rss_cap_kills_tree_and_records_failure(self):
        with tempfile.TemporaryDirectory() as d:
            rec = os.path.join(d, "stage.json")
            hog = ("import time\nx = bytearray(6 * 10**8)\nt = time.time()\nwhile time.time() - t < 15:\n"
                   "    for i in range(0, len(x), 4096):\n        x[i] = (x[i] + 1) % 256\n")
            r = SV.supervise([sys.executable, "-c", hog], rec, rss_cap_mb=200, poll_s=0.2)
            self.assertEqual((r["status"], r["cause"]), ("FAILED", "rss_cap"))
            with open(rec) as f:
                self.assertEqual(json.load(f)["cause"], "rss_cap")
            r = SV.supervise([sys.executable, "-c", "print(1)"], rec, rss_cap_mb=500, poll_s=0.1)
            self.assertEqual(r["status"], "COMPLETE")


class TestI1Corrections(unittest.TestCase):
    """Regression tests for independent review I1 (M1-M4) and the engineering amendments (A1, risk-plan fix)."""

    def _store(self):
        sm = ST.SharedMemory()
        vec = [5000] * 10
        sm.add(vec, 100_000, {}, 3)                        # decision at clock 3, closed at 4
        sm.add([5000] * 9 + [5100], -100_000, {}, 5)
        sm.add([9999] * 10, 100_000, {}, 1)                # distant: beyond MAX_DIST
        return sm, vec

    def test_m1_router_and_brain_memory_views_identical(self):
        sm, vec = self._store()
        for clock in (4, 5, 6, 7, 9):
            r = ST.SharedMemory.retrieve(sm.ep, vec, clock, 8)
            ids_nn = [x[2] for x in r["nn"]]
            ids_sum = [e["id"] for e in r["summary"]["episodes"]]
            self.assertEqual(ids_nn, ids_sum)
            self.assertEqual([x[0] for x in r["nn"]], [e["dist"] for e in r["summary"]["episodes"]])
        self.assertEqual(ST.SharedMemory.retrieve(sm.ep, vec, 4, 8)["nn"], [])        # not visible next round
        self.assertEqual(len(ST.SharedMemory.retrieve(sm.ep, vec, 5, 8)["nn"]), 1)    # closed 4 < 5
        self.assertTrue(all(x[0] <= 30_000 for x in ST.SharedMemory.retrieve(sm.ep, vec, 9, 8)["nn"]))
        router, brain = RT.Cascade(None, "C2"), BR.BrainPolicy(BR.root_genome(True))
        for pol in (router, brain):
            pol.reset("RECALL", None)
            pol.store = sm
        st = ST.RoundState({"t": 0, "sig": T.base_sig(), "quote": dict(T.COMMON["prices"])}, 9)
        st.vec = vec
        a, b = router.recall(st, 5), brain.recall(st, 5)
        self.assertEqual(a["nn"], b["nn"])
        self.assertEqual(a["summary"]["episodes"], b["summary"]["episodes"])

    def test_m2_no_memory_after_failed_risk(self):
        tc = TestTransitionContract()

        def script(st):
            return ST.Decision("abstain", mem=("risk" in st.failed), buy={"risk": 1, "awareness": 1})
        rounds, pol, _ = tc._run(script, "SPECIALIST", "design-m2", intermittent={"risk": 1.0})
        self.assertTrue(all(r["failed"] == 1 and r["mem"] == 0 and r["evals"] == 2 for r in rounds))

    def test_m3_availability_estimate_persists_within_carry_block(self):
        p = T.shifted(T.BASE_PARAMS["SPECIALIST"], intermittent={"timing": 1.0}, budget_factor=(10, 1))
        eps = [EV.episode_of("SPECIALIST", k, p) for k in EV.block_keys("design-m3")]
        pol = ScriptBrain(BR.root_genome(True))
        pol.seed = "m3"

        class AllBuy(ScriptBrain):
            def decide(self, st):
                Script.decide(self, st)
                return ST.Decision("abstain", buy={"risk": 2, "timing": 1})
        pol = AllBuy(BR.root_genome(True))
        ENV.run_block(pol, "SPECIALIST", eps)
        first_of_ep2 = json.loads(pol.seen[48 * 1 * 0 + len([1 for x in pol.seen if json.loads(x)["clock"] <= 48])])
        self.assertEqual(first_of_ep2["clock"], 49)
        self.assertLess(first_of_ep2["phi"]["av_timing"], 100_000)

    def test_a1_no_released_reserve_inflates_purchasing_budget(self):
        ep = _ep("TRIAGE", "design-a1")
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        self.assertEqual(gw.total, ep["params"]["budget_disc"] + gw.n * gw.ctrl)
        rem = []
        for rd in ep["rounds"]:
            gw._begin(rd["obs"]["t"])
            gw.controller(1)
            rem.append(gw.remaining())
        self.assertEqual(set(rem), {ep["params"]["budget_disc"]})

    def test_risk_plan_fix_c3_c4_consult_outside_triage(self):
        for fam in ("C3", "C4"):
            m = EV.run_unit(S.policy_maker(fam + "_DEF"), "SPECIALIST", "design-rp", "HARD")
            self.assertGreater(m["cost"]["calls"]["risk"], 0, fam)
            self.assertGreater(m["cost"]["calls"]["awareness"] + m["cost"]["calls"]["timing"], 0, fam)

    def test_m4_c3_is_beta_bernoulli_per_bin_and_c4_has_horizon(self):
        c3 = RT.make("C3")
        c3.reset("TRIAGE", None)
        before = [list(x) for x in c3.A["awareness"]]
        st = ST.RoundState({"t": 0, "sig": T.base_sig(), "quote": dict(T.COMMON["prices"])}, 1)
        st.votes = {"risk": {"score": 90, "veto": False, "size_pct": 50}, "awareness": {"score": 10}}
        c3.learn(st, 100_000, st.votes)
        self.assertEqual(c3.A["awareness"][0][0], before[0][0] + 1)        # bin 0 alpha += 1 (good)
        self.assertEqual(c3.A["awareness"][1:], before[1:])
        c4 = RT.make("C4")
        self.assertIsInstance(c4, RT.PacedVOI)
        self.assertIn("H", c4.c)
        c4.reset("TRIAGE", None)
        st.phi = {"tl": 500_000, "blk": 0, "bp": 0}
        st.remaining = 10
        lo = c4._lambda(st)
        st.remaining = 10_000
        self.assertGreater(lo, c4._lambda(st))                              # scarcer budget -> higher price

    def test_phi_not_clipped_over_registered_shift_ranges(self):
        for hooks in ({"price_factor": (3, 1)}, {"price_shock": {"spec": "timing", "factor": 3, "t_lo": 0, "t_hi": 0}},
                      {"price_override": {"timing": 16, "awareness": 80}}):
            ep = _ep("TRIAGE", "design-clip", **hooks)
            gw = ENV.Gateway(ep["params"], ep["rounds"])
            for rd in ep["rounds"]:
                gw._begin(rd["obs"]["t"])
                f = gw.public_features()
                self.assertTrue(all(0 < f["px_" + s] < ENV.PPM for s in T.SPECS), (hooks, f))


class TestI2Corrections(unittest.TestCase):
    def _c4(self, key, **hooks):
        ep = copy.deepcopy(_ep("SPECIALIST", key, **hooks))
        pol = RT.make("C4")
        m = ENV.run_episode(pol, "SPECIALIST", ep)
        return pol, m

    def test_m4b_only_executed_purchases_are_credited(self):
        pol, m = self._c4("design-c4")
        self.assertTrue(pol.ratio)
        self.assertLessEqual(len(pol.ratio), sum(m["cost"]["calls"].values()))
        pol, m = self._c4("design-c4f", intermittent={"risk": 1.0})          # every risk call fails
        self.assertGreater(m["cost"]["fails"]["risk"], 0)
        self.assertEqual(pol.ratio, [])
        pol, m = self._c4("design-c4z", budget_factor=(0, 1))                # refusals free, never credited
        self.assertLessEqual(len(pol.ratio), sum(m["cost"]["calls"].values()))

    def test_m4b_vetoed_round_credits_only_paid_risk_and_no_same_round_feedback(self):
        ep = copy.deepcopy(_ep("SPECIALIST", "design-c4v", budget_factor=(10, 1)))
        for rd in ep["rounds"]:
            rd["hidden"]["votes"]["risk"]["veto"] = True
        pol = RT.make("C4")
        seen = []
        orig = pol._lambda

        def spy(st):
            seen.append((st.clock, len(pol.ratio)))
            return orig(st)
        pol._lambda = spy
        m = ENV.run_episode(pol, "SPECIALIST", ep)
        self.assertEqual(m["cost"]["calls"]["awareness"] + m["cost"]["calls"]["timing"], 0)
        self.assertLessEqual(len(pol.ratio), m["cost"]["calls"]["risk"])
        by_clock = {}
        for c, n in seen:
            by_clock.setdefault(c, set()).add(n)
        self.assertTrue(all(len(v) == 1 for v in by_clock.values()))       # ratio constant within a round

    def test_c4_horizon_changes_price(self):
        st = ST.RoundState({"t": 10, "sig": T.base_sig(), "quote": dict(T.COMMON["prices"])}, 11)
        st.phi = {"tl": 0, "blk": 0, "bp": 0}
        st.remaining = 100
        lam = []
        for H in (4, 48):
            pol = RT.make("C4", dict(RT.FAMILIES["C4"][0], H=H))
            pol.reset("TRIAGE", None)
            lam.append(pol._lambda(st))
        self.assertGreater(lam[1], lam[0])

    def test_c4_exact_rounds_left(self):
        pol = RT.make("C4")
        pol.reset("TRIAGE", None)
        ep = _ep("TRIAGE", "design-rl")
        for t_, blk_i in ((0, None), (1, None), (47, None), (1, (0, 6)), (5, (4, 6))):
            gw = ENV.Gateway(ep["params"], ep["rounds"], block=blk_i)
            gw._begin(t_)
            st = ST.RoundState(ep["rounds"][t_]["obs"], 1)
            st.phi = gw.public_features()
            after = 0 if blk_i is None else blk_i[1] - 1 - blk_i[0]
            self.assertEqual(pol._rounds_left(st), 48 - t_ + 48 * after)

    def test_memory_equal_distance_tie_order_identical(self):
        sm = ST.SharedMemory()
        v = [5000] * 10
        sm.add([5000] * 9 + [5100], 100_000, {}, 1)
        sm.add([5000] * 9 + [4900], -100_000, {}, 2)
        r = ST.SharedMemory.retrieve(sm.ep, v, 10, 5)
        self.assertEqual([x[2] for x in r["nn"]], [e["id"] for e in r["summary"]["episodes"]])
        self.assertEqual(r["nn"][0][0], r["nn"][1][0])


class TestI3Correction(unittest.TestCase):
    def test_refused_top_candidate_cheaper_fallback_is_credited_exactly(self):
        """risk bought; timing ranked first but unaffordable (refused, free, no re-evaluation); awareness then
        bought from the SAME Decision: ratio must contain exactly risk's and awareness's decision-time values."""
        ep = copy.deepcopy(_ep("SPECIALIST", "design-i3", budget_factor=(1, 24)))     # budget_disc = 50
        for rd in ep["rounds"]:
            rd["hidden"]["votes"]["risk"]["veto"] = False
        pol = RT.make("C4")
        vals = {"risk": 1.25, "awareness": 2.5, "timing": 7.75}

        def plans(st, ev, lam, V):
            if "risk" not in st.votes:
                pol._planinfo = {"risk": vals["risk"]}
                return {"risk": 1000}
            pol._planinfo = {s: vals[s] for s in ("timing", "awareness") if s not in st.votes}
            return {s: (900 if s == "timing" else 500) for s in pol._planinfo}
        pol._plans = plans
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        view = gw.view()
        pol.reset("SPECIALIST", view)
        gw._begin(0)
        pol.act(ep["rounds"][0]["obs"], view)
        self.assertEqual(gw.log["calls"], {"awareness": 1, "timing": 0, "risk": 1})
        self.assertEqual(gw.log["refused"], 1)
        self.assertEqual(sorted(pol.ratio), sorted([vals["risk"], vals["awareness"]]))


    def test_i4_second_purchase_credited_with_updated_value(self):
        """both non-risk pathways execute; the second one's plan value changes after the first vote: history must
        hold the UPDATED value, and the next round's shadow price must use exactly that history."""
        ep = copy.deepcopy(_ep("SPECIALIST", "design-i4", budget_factor=(10, 1)))
        for rd in ep["rounds"]:
            rd["hidden"]["votes"]["risk"]["veto"] = False
        pol = RT.make("C4", dict(RT.FAMILIES["C4"][0], lam_scale=1000))

        def plans(st, ev, lam, V):
            if "risk" not in st.votes:
                pol._planinfo = {"risk": 1.25}
                return {"risk": 1000}
            if "timing" not in st.votes:
                pol._planinfo = {"timing": 7.75, "awareness": 2.5}
                return {"timing": 900, "awareness": 500}
            if "awareness" not in st.votes:
                pol._planinfo = {"awareness": 3.5}          # updated after the timing vote
                return {"awareness": 400}
            pol._planinfo = {}
            return {}
        pol._plans = plans
        gw = ENV.Gateway(ep["params"], ep["rounds"])
        view = gw.view()
        pol.reset("SPECIALIST", view)
        gw._begin(0)
        pol.act(ep["rounds"][0]["obs"], view)
        self.assertEqual(gw.log["calls"], {"awareness": 1, "timing": 1, "risk": 1})
        self.assertEqual(sorted(pol.ratio), sorted([1.25, 7.75, 3.5]))
        st = ST.RoundState(ep["rounds"][1]["obs"], 2)
        gw._begin(1)
        st.phi = gw.public_features()
        st.remaining = 1
        c = pol.c
        n = T.COMMON["n_rounds"]
        demand = min(c["H"], 47) * pol.spend[-1]
        exp = c["lam0"] / 1000.0 + (sum(pol.ratio) / 3) * max(0.0, 1 - 1 / demand) * c["lam_scale"] / 1000.0
        self.assertAlmostEqual(pol._lambda(st), exp)


class TestAdequacyAndPilot(unittest.TestCase):
    """Pre-declared adequacy ablations (cb2/ref_ablate.py) and the pilot's pure statistics (tools/pilot.py)."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("acra2_pilot", os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "tools", "pilot.py"))
        cls.P = importlib.util.module_from_spec(spec)
        sys.modules["acra2_pilot"] = cls.P
        spec.loader.exec_module(cls.P)

    def _R(self, cls_, scen, key, regime="HARD", **hooks):
        p = T.shifted(T.BASE_PARAMS[scen], **hooks) if hooks else None
        return EV.run_unit(cls_, scen, key, regime, p)

    def test_reference_untouched_by_ablation_module(self):
        from cb2 import ref_ablate as RA
        self.assertIs(RA.REF.Reference, REF.Reference)
        self.assertNotIn("_lambda", vars(RA.RefAvailBlind))

    def test_budget_blind_equals_reference_when_budget_never_binds(self):
        from cb2 import ref_ablate as RA
        for s in T.SCENARIOS:
            a = self._R(REF.Reference, s, "design-adq-1", budget_factor=(100, 1))
            b = self._R(RA.RefBudgetBlind, s, "design-adq-1", budget_factor=(100, 1))
            self.assertEqual((a["R"], a["spent"], a["actions"]), (b["R"], b["spent"], b["actions"]))

    def test_avail_blind_equals_reference_without_outages_and_pays_more_with_outage(self):
        from cb2 import ref_ablate as RA
        for s in T.SCENARIOS:
            a = self._R(REF.Reference, s, "design-adq-2")
            b = self._R(RA.RefAvailBlind, s, "design-adq-2")
            self.assertEqual((a["R"], a["spent"]), (b["R"], b["spent"]))
        o = dict(outage={"spec": "timing", "t_lo": 4, "t_hi": 8})
        a = self._R(REF.Reference, "TRIAGE", "design-adq-3", **o)
        b = self._R(RA.RefAvailBlind, "TRIAGE", "design-adq-3", **o)
        self.assertGreaterEqual(b["cost"]["fail_cu"], a["cost"]["fail_cu"])
        self.assertGreater(b["cost"]["fails"]["timing"], 1)
        self.assertLessEqual(a["cost"]["fails"]["timing"], 1)

    def test_price_blind_equals_reference_at_base_prices(self):
        from cb2 import ref_ablate as RA
        a = self._R(REF.Reference, "SPECIALIST", "design-adq-4")
        b = self._R(RA.ABLATIONS["PRICE"], "SPECIALIST", "design-adq-4")
        self.assertEqual((a["R"], a["spent"], a["actions"]), (b["R"], b["spent"], b["actions"]))

    def test_ablations_respect_budget_and_carry(self):
        from cb2 import ref_ablate as RA
        for cls_ in RA.ABLATIONS.values():
            m = self._R(cls_, "RECALL", "design-adq-5", "CARRY", budget_factor=(1, 4))
            self.assertLessEqual(m["spent"], m["budget_total"])

    def test_pilot_keys_are_design_keys_and_cells_declared(self):
        P = self.P
        self.assertTrue(all(k.startswith("design-pilot") for k in P.keys_for("confirm", "HARD", 5)))
        self.assertEqual(len(P.cells()), 2 + 7)
        self.assertEqual(P.ARMS, ("E1", "E3", "E2", "D_BLIND", "C2", "C4"))
        self.assertEqual((P.DELTA_MIN, P.DELTA_EQ, P.TAU, P.FAMILY, P.RUNS), (0.03, 0.02, 0.03, 6, 3))

    def test_power_math(self):
        P = self.P
        self.assertAlmostEqual(P.chi2_lower_quantile(0.20, 2), -2 * math.log(0.8), places=6)
        self.assertAlmostEqual(P.chi2_lower_quantile(0.05, 1), 0.0039321, places=5)
        self.assertAlmostEqual(P.var_ucb([0.0, 0.1, 0.2]), 2 * 0.01 / (-2 * math.log(0.8)), places=6)
        z = statistics.NormalDist().inv_cdf(1 - 0.05 / 6) + statistics.NormalDist().inv_cdf(0.8)
        self.assertEqual(P.runs_needed(0.001), math.ceil(z * z * 0.001 / 0.0009))
        self.assertAlmostEqual(P.mde(0.001, 12), z * math.sqrt(0.001 / 12))
        self.assertEqual([P.feasibility(n) for n in (12, 13, 24, 25)],
                         ["FEASIBLE", "FEASIBLE_ONLY_WITH_BUDGET_INCREASE", "FEASIBLE_ONLY_WITH_BUDGET_INCREASE",
                          "NOT_FEASIBLE"])

    def test_analyze_classifies_synthetic_inputs(self):
        P = self.P
        conf = []
        for reg in P.REGIMES:
            for a, base in (("E1", 0.5), ("E3", 0.5), ("E2", 0.5), ("D_BLIND", 0.4), ("C2", 0.6), ("C4", 0.6)):
                for i, e in enumerate((-0.001, 0.0, 0.001)):
                    conf.append({"regime": reg, "arm": a, "run": i, "primary": base + e})

        def unit(v):
            return {s: [v] * 4 for s in EV.SCEN}
        adeq = []
        for cell, reg, _ in P.cells():
            for abl in ("REF", "PRICE", "BUDGET", "AVAIL", "ECON"):
                adeq.append({"cell": cell, "regime": reg, "abl": abl,
                             "R": unit(100 if abl in ("REF", "PRICE") else 99)})
        use = []
        for cell, reg, _ in P.cells():
            for a in P.PERCEIVING + ("D_BLIND",):
                for i in range(P.RUNS):
                    use.append({"cell": cell, "regime": reg, "arm": a, "run": i, "R": unit(60), "Ref": unit(100)})
        out = P.analyze(conf, adeq, use)
        self.assertEqual(out["power_decision"]["feasibility"], "FEASIBLE")
        self.assertEqual(out["adequacy_decision"]["environment"], "LOW_VALUE")      # EVI 0.01 < tau everywhere
        self.assertEqual(out["adequacy_decision"]["n_cells"], 27)                   # declared scenario-level cells
        self.assertTrue(out["use_decision"].startswith("NOT_INTERPRETED"))
        for x in adeq:                       # ONE scenario of TWO shift cells only -> RELEVANT (scenario-level)
            if x["abl"] == "ECON" and x["cell"] in ("S2_inversion", "S6_budget_x0.5"):
                x["R"] = dict(x["R"], TRIAGE=[50] * 4)
        out = P.analyze(conf, adeq, use)
        self.assertEqual(out["adequacy_decision"]["environment"], "RELEVANT")
        self.assertEqual(out["use_decision"], "FAILS_TO_USE")                       # G = 0 everywhere


if __name__ == "__main__":
    unittest.main()
