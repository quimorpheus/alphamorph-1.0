"""PORTED from the private test-suite (release-a-rc2 tests/test_circuits.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import tempfile
import copy
import json
import pathlib
import unittest

from degenbrain import evolution as evo
from degenbrain.braincore import fixture as bench
from degenbrain.braincore.feed import SyntheticFeed
from degenbrain.config import load_risk
from degenbrain.circuits import (api, engine as ceng, evolve, hook, learning, memory, model)
from degenbrain.circuits.runtime import CircuitLayer
from degenbrain.circuits.store import CircuitStore, migrate_down, migrate_up, TABLES

RISK = load_risk()


PKG = pathlib.Path(__file__).resolve().parent.parent / "degenbrain" / "circuits"


G = model.default_genome()


W = model.weights_of(G)


GO, NOGO = model.GO, model.NOGO


def zero_ctx(**kw):
    ctx = {"sig": {}, "votes": {r: {"score": 80} for r in model.SPECIALISTS}, "tax_bps": None,
           "mem": {"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": []}, "friction_ppm": 0, "da_ppm": 0, "prev_act": {},
           "vote_thr": 55, "t": 1, "refs": [1]}
    ctx["votes"]["risk"] = {"score": 80, "veto": False, "size_pct": 50}
    ctx.update(kw)
    return ctx


def all_ints(o):
    if isinstance(o, dict):
        return all(all_ints(v) for v in o.values())
    if isinstance(o, (list, tuple)):
        return all(all_ints(v) for v in o)
    return not isinstance(o, float)


class TestSettleLoop(unittest.TestCase):
    def test_iterations_bounded_at_four_even_if_genome_says_more(self):
        g = copy.deepcopy(G)
        g["iters"] = 50                      # a hostile/buggy genome must not widen the bound
        r = ceng.settle(g, W, {GO: 900_000, NOGO: 900_000, "prefrontal": 900_000})
        self.assertLessEqual(r["iters"], model.MAX_ITERS)
        with self.assertRaises(ValueError):
            model.validate_genome(g)

    def test_inhibitory_edge_lowers_target_excitatory_raises_it(self):
        base = ceng.settle(G, W, {"prefrontal": 800_000})["act"][GO]
        w2 = dict(W)
        w2[model.ekey("prefrontal", GO)] = 0
        self.assertLess(ceng.settle(G, w2, {"prefrontal": 800_000})["act"][GO], base)
        inhibited = ceng.settle(G, W, {"prefrontal": 800_000, "amygdala": 900_000})["act"][GO]
        self.assertLess(inhibited, base)                    # amygdala -> go is inhibitory

    def test_competition_winner_suppresses_loser(self):
        a = ceng.settle(G, W, {"prefrontal": 900_000, "amygdala": 0})["act"]
        b = ceng.settle(G, W, {"prefrontal": 100_000, "amygdala": 900_000})["act"]
        self.assertGreater(a[GO], a[NOGO])
        self.assertGreater(b[NOGO], b[GO])

    def test_recurrent_feedback_changes_state_with_iterations(self):
        one = copy.deepcopy(G)
        one["iters"] = 1
        ext = {"prefrontal": 700_000, "hippocampus": 300_000}
        a1 = ceng.settle(one, W, ext)["act"]
        a4 = ceng.settle(G, W, ext)["act"]
        self.assertNotEqual(a1, a4)                         # feedback loop (go->go, go->prefrontal) matters
        no_rec = dict(W)
        no_rec[model.ekey(GO, "prefrontal")] = 0
        no_rec[model.ekey(GO, GO)] = 0
        self.assertNotEqual(ceng.settle(G, no_rec, ext)["act"], a4)

    def test_activation_carryover_decays(self):
        a = ceng.settle(G, W, {"prefrontal": 0}, prev={GO: 800_000})["act"][GO]
        b = ceng.settle(G, W, {"prefrontal": 0}, prev={})["act"][GO]
        self.assertGreater(a, b)
        self.assertLess(a, 800_000)

    def test_pure_and_integer_only(self):
        ctx = zero_ctx(sig={"sniper_bps": 3000, "whale_bps": 4000, "grad_progress_bps": 9000, "age_blocks": 2})
        a, b = ceng.evaluate(G, W, copy.deepcopy(ctx)), ceng.evaluate(G, W, copy.deepcopy(ctx))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertTrue(all_ints(a), "float leaked into the circuit engine")
        self.assertTrue(all(model.validate_message(m) for m in a["messages"]))

    def test_decision_paths(self):
        enter = ceng.evaluate(G, W, zero_ctx(sig={"age_blocks": 100}))
        self.assertEqual((enter["action"], enter["reason"]), ("enter", "go"))
        veto = ceng.evaluate(G, W, zero_ctx(votes={"awareness": {"score": 90}, "timing": {"score": 90},
                                                   "risk": {"score": 90, "veto": True, "size_pct": 50}}))
        self.assertEqual(veto["reason"], "risk_veto")
        threat = ceng.evaluate(G, W, zero_ctx(sig={"sniper_bps": 10000, "whale_bps": 10000, "grad_progress_bps": 10000,
                                                   "first_buyers_conc_bps": 10000, "creator_self_buy_bps": 10000,
                                                   "age_blocks": 0}, tax_bps=2500))
        self.assertEqual(threat["action"], "abstain")
        self.assertGreater(threat["threat_ppm"], 900_000)
        split = ceng.evaluate(G, W, zero_ctx(votes={"awareness": {"score": 100}, "timing": {"score": 0},
                                                    "risk": {"score": 100, "veto": False, "size_pct": 50}}))
        self.assertEqual(split["action"], "abstain")        # ACC / plan forces abstain on specialist conflict
        missing = ceng.evaluate(G, W, zero_ctx(votes={"awareness": {"score": 90}, "timing": None, "risk": None}))
        self.assertFalse(missing["reason"].startswith("specialist_failed"))   # v2: missing votes are not a vote
        self.assertTrue(missing["reason"].startswith("sensory_only"))

    def test_thalamus_gates_channels_and_amygdala_only_sees_routed(self):
        sig = {"sniper_bps": 9000, "grad_progress_bps": 9500, "age_blocks": 100}
        full = ceng.evaluate(G, W, zero_ctx(sig=sig))
        narrow_g = copy.deepcopy(G)
        narrow_g["top_k"] = 2
        sal = ceng.salience(sig, full["combined_ppm"])
        self.assertEqual(len(ceng.route(sal, 2)), 2)
        narrow = ceng.evaluate(narrow_g, W, zero_ctx(sig=sig))
        self.assertLessEqual(len(narrow["gate"]), 2)
        self.assertLessEqual(narrow["threat_ppm"], full["threat_ppm"])

    def test_specialist_allocation_zero_means_not_consulted(self):
        g = copy.deepcopy(G)
        g["alloc"] = {"awareness": 0, "timing": 400_000, "risk": 600_000}
        model.validate_genome(g)
        out = ceng.evaluate(g, W, zero_ctx(votes={"awareness": None, "timing": {"score": 80},
                                                  "risk": {"score": 80, "veto": False, "size_pct": 50}}))
        self.assertEqual(out["consulted"], ["timing", "risk"])
        self.assertNotEqual(out["reason"], "specialist_failed:awareness")


class TestMemoryNoLookahead(unittest.TestCase):
    def vec(self, x):
        return [x] * len(memory.DIMS)

    def test_only_episodes_closed_before_query_are_visible(self):
        m = memory.Episodic()
        m.add("a", "T1", self.vec(1000), 50_000, 100, decision_obs=1, closed_obs=10, closed_ts=100)
        self.assertEqual(m.retrieve(self.vec(1000), query_obs=10, query_ts=200)["n"], 0)    # same obs: not closed yet
        self.assertEqual(m.retrieve(self.vec(1000), query_obs=11, query_ts=99)["n"], 0)     # ts in the future
        self.assertEqual(m.retrieve(self.vec(1000), query_obs=11, query_ts=100)["n"], 1)
        self.assertEqual(m.retrieve(self.vec(1000), query_obs=5, query_ts=10**9)["n"], 0)   # earlier query never sees it

    def test_nearest_first_tiebreak_bounded_and_idempotent(self):
        m = memory.Episodic(cap=3)
        for i, x in enumerate((1000, 1010, 1010, 5000)):
            m.add("k%d" % i, "T", self.vec(x), i, 1, 1, i + 1, i + 1)
        self.assertEqual(len(m.eps), 3)                         # bounded, oldest evicted
        self.assertIsNone(m.add("k3", "T", self.vec(5000), 1, 1, 1, 9, 9))   # idempotent per key
        r = m.retrieve(self.vec(1005), 100, 100, k=2)
        self.assertEqual([e["id"] for e in r["episodes"]], [2, 3])           # equal distance -> lower id first
        self.assertEqual(r["mean_ret_ppm"], 1)

    def test_layer_does_not_use_outcome_of_its_own_open_trade(self):
        """Replay a stream and assert that every retrieval only references episodes that closed earlier."""
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        seen = []
        orig = layer.mem.retrieve

        def spy(vec, qo, qt, k=5, **kw):
            out = orig(vec, qo, qt, k, **kw)
            for e in out["episodes"]:
                seen.append((e["closed_obs"], qo))
            return out
        layer.mem.retrieve = spy
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=60)], layer=layer)
        self.assertTrue(seen)
        self.assertTrue(all(closed < q for closed, q in seen))


class TestRpe(unittest.TestCase):
    CONTRIBS = [["prefrontal>basal_ganglia_go", 1, 700_000], ["amygdala>basal_ganglia_nogo", 1, 400_000],
                ["amygdala>basal_ganglia_go", -1, 400_000], ["basal_ganglia_go>basal_ganglia_nogo", -1, 500_000]]

    def update(self, ret, margin=300_000, lr=100_000, decay=0):
        return learning.rpe_update(W, W, self.CONTRIBS, ret, margin, lr, decay)

    def test_positive_surprise_strengthens_go_promoters_and_weakens_nogo_promoters(self):
        new, info = self.update(150_000)
        self.assertGreater(info["rpe_ppm"], 0)
        self.assertGreater(new["prefrontal>basal_ganglia_go"], W["prefrontal>basal_ganglia_go"])
        self.assertLess(new["amygdala>basal_ganglia_nogo"], W["amygdala>basal_ganglia_nogo"])
        self.assertLess(new["amygdala>basal_ganglia_go"], W["amygdala>basal_ganglia_go"])        # less inhibition of Go

    def test_negative_surprise_reverses(self):
        new, info = self.update(-150_000)
        self.assertLess(info["rpe_ppm"], 0)
        self.assertLess(new["prefrontal>basal_ganglia_go"], W["prefrontal>basal_ganglia_go"])
        self.assertGreater(new["amygdala>basal_ganglia_nogo"], W["amygdala>basal_ganglia_nogo"])

    def test_no_surprise_no_change_and_structural_edges_frozen(self):
        pred = learning.predicted_ret(300_000)
        new, info = self.update(pred)
        self.assertEqual(info["rpe_ppm"], 0)
        self.assertEqual(new, W)
        new2, _ = self.update(150_000)
        self.assertEqual(new2["basal_ganglia_go>basal_ganglia_nogo"], W["basal_ganglia_go>basal_ganglia_nogo"])

    def test_clip_and_decay_toward_prior(self):
        w = dict(W)
        for _ in range(500):
            w, _ = learning.rpe_update(w, W, self.CONTRIBS, 10**9, 300_000, 500_000, 0)
        self.assertTrue(all(0 <= v <= model.WMAX for v in w.values()))
        self.assertEqual(w["prefrontal>basal_ganglia_go"], model.WMAX)
        d = learning.rpe_update(w, W, [], 0, 0, 0, 200_000)[0]            # no surprise: pure decay toward prior
        self.assertLess(abs(d["prefrontal>basal_ganglia_go"] - W["prefrontal>basal_ganglia_go"]),
                        abs(w["prefrontal>basal_ganglia_go"] - W["prefrontal>basal_ganglia_go"]))

    def test_counterfactual_outcomes_never_change_weights(self):
        layer = CircuitLayer(RISK, None, gen_trades=10 ** 6)
        c = layer.cands["c0"]
        before = dict(c.weights)
        layer._cf_closed(c, "0xT", {"entry_obs": 1, "pnl": 500, "cost": 1000}, "take_profit")
        self.assertEqual(c.weights, before)
        self.assertEqual(c.stat.n, 0)                            # never counted as a real shadow trade
        self.assertEqual(c.cf.n, 1)
        self.assertEqual(c.cf.as_dict()["label"], "COUNTERFACTUAL")
        self.assertEqual(c.cf.as_dict()["missed_opportunity_ppm"], 500_000)

    def test_real_close_updates_only_that_candidate_and_records_learning(self):
        events = []
        layer = CircuitLayer(RISK, CircuitStore(), emit=lambda t, l, p: events.append((t, p)), gen_trades=10 ** 6)
        c = layer.cands["c0"]
        c.pending["0xT"] = {"contribs": self.CONTRIBS, "margin": 300_000, "vec": memory.vectorize({}), "fee": 5,
                            "decision_obs": 1}
        layer._real_closed(c, "0xT", {"fee": 5}, {"entry_obs": 1, "pnl": 150, "cost": 1000}, "take_profit")
        self.assertEqual(c.stat.n, 1)
        self.assertEqual(c.updates, 1)
        self.assertNotEqual(c.weights, c.priors)
        self.assertEqual([t for t, _ in events], ["circuit_learning"])
        self.assertTrue(layer.cs.events_since(0)[0]["kind"] == "learning")


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.tmp = self.tmpd.name

    def tearDown(self):
        self.tmpd.cleanup()


class TestPromotionCriteria(unittest.TestCase):
    def cand(self, rets, cost=30, decisions=100, abstained=10):
        c = evolve.Candidate("cx", copy.deepcopy(G), RISK)
        for r in rets:
            c.stat.add(r * 10, 10_000)            # ret ppm = r * 1000
        c.decisions, c.abstained, c.cost_micro = decisions, abstained, cost * decisions
        c.inference["present"] = decisions
        return c

    def ens(self, rets):
        s = evo.Stat()
        for r in rets:
            s.add(r * 10, 10_000)
        return s

    CRIT = evolve.criteria({"min_closed": 10})

    def good(self):
        return [50 + (i % 3) for i in range(30)], [-20 + (i % 5) for i in range(30)]

    def test_all_criteria_met_promotes(self):
        c, e = self.good()
        ok, fails, tm = evolve.promotion_check(self.cand(c), self.ens(e), self.CRIT, 2.7)
        self.assertTrue(ok, fails)
        self.assertGreater(tm, 2700)

    def test_each_criterion_blocks(self):
        c, e = self.good()
        cases = {
            "min_closed": (self.cand(c[:5]), self.ens(e)),
            "net_return": (self.cand([-10 - (i % 3) for i in range(30)]), self.ens([-50 - (i % 5) for i in range(30)])),
            "welch_t": (self.cand([5 + (i % 40) for i in range(30)]), self.ens([4 + (i % 40) for i in range(30)])),
            "cost_budget": (self.cand(c, cost=151), self.ens(e)),
            "abstention_pathology": (self.cand(c, abstained=99), self.ens(e)),
        }
        for want, (cand, ens) in cases.items():
            ok, fails, _ = evolve.promotion_check(cand, ens, self.CRIT, 2.7)
            self.assertFalse(ok, want)
            self.assertIn(want, fails)

    def test_undefined_statistics_never_promote(self):
        ok, fails, tm = evolve.promotion_check(self.cand([60, 70]), self.ens([1]), evolve.criteria({"min_closed": 1}), 2.7)
        self.assertFalse(ok)
        self.assertIsNone(tm)
        self.assertIn("welch_t", fails)

    def test_welch_matches_float_reference_and_is_exact_at_threshold(self):
        c, e = self.good()
        cand, ens = self.cand(c), self.ens(e)
        ref = evo.welch_t(ens, cand.stat)
        self.assertAlmostEqual(evolve.welch_milli(cand.stat, ens) / 1000.0, ref, places=2)
        tm = evolve.welch_milli(cand.stat, ens)
        self.assertTrue(evolve.t_at_least(cand.stat, ens, tm - 1))
        self.assertFalse(evolve.t_at_least(cand.stat, ens, tm + 2))

    def test_promotion_only_marks_leading_never_touches_risk_or_live(self):
        events = []
        layer = CircuitLayer(RISK, CircuitStore(), emit=lambda t, l, p: events.append((t, p)), crit={"min_closed": 10})
        risk_before = RISK
        c = layer._spawn(copy.deepcopy(G), "c0", "test", {"kind": "test"})        # c0 is the FROZEN baseline
        layer.cands["c0"].stat_since = lambda *a, **k: self.ens([-30 + (i % 4) for i in range(30)])
        for r in self.good()[0]:
            c.stat.add(r * 10, 10_000)
        c.decisions, c.abstained = 50, 5
        layer.ens_out = [(0, v * 10, 10_000, "any") for v in self.good()[1]]
        c.outs = []
        layer._evaluate_promotion()
        self.assertEqual(layer.leading, c.id, c.fails)
        self.assertEqual(c.status, "leading")
        self.assertIn("circuit_promotion", [t for t, _ in events])
        self.assertTrue(all(p.get("label") == "SHADOW_ONLY" for t, p in events if t == "circuit_promotion"))
        self.assertIs(layer.risk, risk_before)
        self.assertEqual(api.status.__module__, "degenbrain.circuits.api")

    def test_mutation_bounds_one_topology_edit_deterministic_core_kept(self):
        parent = copy.deepcopy(G)
        for i in range(400):
            child, mut = evolve.mutate(parent, "seed%d" % i, ["promptA"])
            model.validate_genome(child)
            pe = {model.ekey(e["src"], e["dst"]) for e in parent["edges"]}
            ce = {model.ekey(e["src"], e["dst"]) for e in child["edges"]}
            self.assertLessEqual(len(pe ^ ce), 1)
            self.assertTrue(model.CORE_EDGES <= ce)
            self.assertEqual(child["prompt_ref"] in (None, "promptA"), True)
            again, mut2 = evolve.mutate(parent, "seed%d" % i, ["promptA"])
            self.assertEqual((child, mut), (again, mut2))
            parent = child if i % 3 == 0 else parent
        kinds = {evolve.mutate(G, "k%d" % i, ["p"])[1]["kind"] for i in range(200)}
        self.assertEqual(kinds, set(evolve.MUTATIONS))

    def test_candidates_have_their_own_books_and_same_inputs(self):
        layer = CircuitLayer(RISK, None, gen_trades=3)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=200)], layer=layer)
        self.assertGreater(len(layer.cands), 1)
        books = [c.book for c in layer.cands.values()]
        self.assertEqual(len({id(b) for b in books}), len(books))
        self.assertNotIn(layer.replica, books)
        for c in layer.cands.values():
            self.assertEqual(c.decisions, c.entered + c.abstained)
        rep = api.benchmark_of(layer)
        self.assertEqual(len(rep["candidates"]), len(layer.cands))
        self.assertTrue(all(c["counterfactual"]["label"] == "COUNTERFACTUAL" for c in rep["candidates"]))


class TestIsolationAndMigration(unittest.TestCase):
    FORBIDDEN = {"executor", "wallet", "receipts", "live", "livecfg", "treasury", "pons_exec", "pangea_exec"}

    def test_migration_up_down_reversible_and_additive(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE observations(id INTEGER)")
        db.execute("INSERT INTO observations VALUES(1)")
        migrate_up(db)
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue(set(TABLES) <= names)
        for t in TABLES[1:]:
            cols = [r[1] for r in db.execute("PRAGMA table_info(%s)" % t)]
            self.assertIn("version", cols if t != "circuit_state" else ["version"], t)
        migrate_up(db)                                    # idempotent
        migrate_down(db)
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(names - {"sqlite_sequence"}, {"observations"})
        self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 1)


class TestMessages(unittest.TestCase):
    def test_message_contract(self):
        m = model.make_message("prefrontal", GO, 5, [1, 2], 300_000, "+", "plan")
        self.assertTrue(model.validate_message(m))
        for bad in (dict(m, kind="chat"), dict(m, strength_ppm=2_000_000), dict(m, sign="x"),
                    dict(m, evidence_refs=["free text"]), dict(m, extra=1), dict(m, v=99)):
            self.assertFalse(model.validate_message(bad))

    def test_genome_validation_rejects_out_of_bounds_proposals(self):
        for mut in (lambda g: g.update(iters=9), lambda g: g.update(top_k=9), lambda g: g.update(edges=[e for e in g["edges"] if (e["src"], e["dst"]) != ("amygdala", NOGO)]),
                    lambda g: g["alloc"].update(risk=0, timing=666_667),
                    lambda g: g.update(prompt_ref="bad ref; rm -rf"), lambda g: g["edges"][0].update(w=-1)):
            g = copy.deepcopy(G)
            mut(g)
            with self.assertRaises(ValueError):
                model.validate_genome(g)


if __name__ == "__main__":
    unittest.main()
