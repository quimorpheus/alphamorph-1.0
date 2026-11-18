"""PORTED from the private test-suite (release-a-rc2 tests/test_circuits2.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import copy
import json
import os
import pathlib
import random
import tempfile
import unittest

from degenbrain import evolution as evo
from degenbrain.braincore import fixture as bench
from degenbrain.braincore.feed import SyntheticFeed
from degenbrain.config import load_risk
from degenbrain.circuits import (api, engine as ceng, evolve, learning, memory, model)
from degenbrain.circuits.runtime import CircuitLayer
from degenbrain.circuits.store import CircuitStore, TABLES
from degenbrain.store import Store

RISK = load_risk()


G = model.default_genome()


W = model.weights_of(G)


GO, NOGO = model.GO, model.NOGO


GOOD = {"age_blocks": 100, "buy_flow_short_bps": 8000, "trades_per_100b": 10, "price_chg_20_bps": 800,
        "grad_progress_bps": 2000, "creator_tier": "proven", "trades": 10, "impact_small_bps": 30}


HOT = dict(GOOD, sniper_bps=10000, whale_bps=10000, grad_progress_bps=10000, first_buyers_conc_bps=10000,
           creator_self_buy_bps=10000, age_blocks=0)


NOMEM = {"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": [], "neff_ppm": 0}


def ctx(sig=GOOD, votes="ok", mem=NOMEM, tax=None, **kw):
    v = ({r: {"score": 80} for r in model.SPECIALISTS} if votes == "ok" else {} if votes == "none" else votes)
    if votes == "ok":
        v["risk"] = {"score": 80, "veto": False, "size_pct": 50}
    d = {"sig": sig, "votes": v, "tax_bps": tax, "mem": mem, "friction_ppm": 0, "da_ppm": 0, "prev_act": {},
         "vote_thr": 55, "t": 1, "refs": [1]}
    d.update(kw)
    return d


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.tmp = self.tmpd.name

    def tearDown(self):
        self.tmpd.cleanup()


class TestGoPathway(unittest.TestCase):
    def test_saturated_nogo_cannot_clamp_go_to_zero_but_legacy_did(self):
        ext = {"prefrontal": 900_000, "amygdala": 900_000, "acc": 900_000}
        legacy = ceng.settle_wta(G, W, ext)["act"]
        self.assertEqual(legacy[GO], 0)                       # the measured live failure: winner-take-all lock-in
        self.assertEqual(legacy[NOGO], 1_000_000)
        now = ceng.settle(G, W, ext)["act"]
        self.assertGreater(now[GO], 0)                        # bounded competition: GO keeps a positive drive
        self.assertLess(now[NOGO], 1_000_000)
        self.assertGreater(now[NOGO], now[GO])                # ... and still loses to the stronger No-Go

    def test_strong_low_threat_evidence_enters_with_votes_and_sensory_only(self):
        a = ceng.evaluate(G, W, ctx())
        self.assertEqual((a["action"], a["reason"]), ("enter", "go"))
        b = ceng.evaluate(G, W, ctx(votes="none"))
        self.assertEqual((b["action"], b["reason"]), ("enter", "sensory_only"))
        self.assertGreater(b["go_ppm"], b["nogo_ppm"])
        self.assertLessEqual(b["size_pct"], ceng.SENS_SIZE_CAP_PCT)       # sensory-only entries are size-capped

    def test_high_threat_abstains_fail_closed(self):
        for sn in (8000, 10000):
            o = ceng.evaluate(G, W, ctx(sig=dict(GOOD, sniper_bps=sn, whale_bps=sn, first_buyers_conc_bps=sn,
                                                creator_self_buy_bps=sn)))
            self.assertEqual(o["action"], "abstain", sn)
        o = ceng.evaluate(G, W, ctx(sig=HOT, tax=2500))
        self.assertEqual((o["action"], o["reason"]), ("abstain", "threat_veto"))
        o = ceng.evaluate(G, W, ctx(sig=HOT, votes="none", tax=2500))
        self.assertEqual((o["action"], o["reason"]), ("abstain", "threat_veto"))

    def test_high_conflict_abstains(self):
        v = {"awareness": {"score": 100}, "timing": {"score": 0}, "risk": {"score": 100, "veto": False, "size_pct": 50}}
        o = ceng.evaluate(G, W, ctx(votes=v))
        self.assertEqual(o["action"], "abstain")

    def test_negative_memory_lowers_go_but_does_not_annihilate_it(self):
        neg = {"n": 5, "k": 5, "mean_ret_ppm": -150_000, "refs": [1], "neff_ppm": 5_000_000}
        a, b = ceng.evaluate(G, W, ctx()), ceng.evaluate(G, W, ctx(mem=neg))
        self.assertLess(b["go_ppm"], a["go_ppm"])
        self.assertGreater(b["go_ppm"], 0)
        self.assertGreater(b["go_ppm"], a["go_ppm"] // 4)     # lowers, does not annihilate
        # and a thin baseline-only memory (low neff) lowers it far less than the same count of own episodes
        thin = dict(neg, neff_ppm=int(5 * 250_000))
        c = ceng.evaluate(G, W, ctx(mem=thin))
        self.assertGreater(c["go_ppm"], b["go_ppm"])

    def test_inhibitory_edges_still_change_decisions(self):
        sig = dict(GOOD, sniper_bps=3000, whale_bps=6500)
        base = ceng.evaluate(G, W, ctx(sig=sig))
        self.assertEqual(base["action"], "enter")
        no_inh = dict(W)
        for k in ("amygdala>%s" % GO, "acc>%s" % GO, "cerebellum>%s" % GO):
            no_inh[k] = 0
        self.assertGreater(ceng.evaluate(G, no_inh, ctx(sig=sig))["go_ppm"], base["go_ppm"])
        strong = dict(W)
        strong["amygdala>%s" % GO] = model.WMAX
        strong["cerebellum>%s" % GO] = model.WMAX
        strong["amygdala>%s" % NOGO] = model.WMAX
        self.assertLess(ceng.evaluate(G, strong, ctx(sig=sig))["go_ppm"], base["go_ppm"])
        # mutual inhibition still matters: remove NOGO->GO and GO rises
        nomut = dict(W)
        nomut["%s>%s" % (NOGO, GO)] = 0
        self.assertGreater(ceng.evaluate(G, nomut, ctx(sig=sig))["go_ppm"], base["go_ppm"])
        # extreme inhibition flips a marginal decision to abstain
        marginal = dict(GOOD, sniper_bps=4500, whale_bps=7000)
        self.assertEqual(ceng.evaluate(G, W, ctx(sig=marginal))["action"], "enter")
        self.assertEqual(ceng.evaluate(G, strong, ctx(sig=marginal))["action"], "abstain")

    def test_vetoes_are_absolute_whatever_the_weights(self):
        rng = random.Random(5)
        keys = sorted(W)
        vetoed = {"awareness": {"score": 100}, "timing": {"score": 100}, "risk": {"score": 100, "veto": True,
                                                                                   "size_pct": 100}}
        for _ in range(60):
            w = {k: rng.randint(0, model.WMAX) for k in keys}
            g = copy.deepcopy(G)
            g["enter_ppm"], g["go_margin_ppm"], g["go_floor_ppm"] = 400_000, 0, 0
            o = ceng.evaluate(g, w, ctx(votes=vetoed))
            self.assertEqual((o["action"], o["reason"]), ("abstain", "risk_veto"))
            for votes in ("ok", "none"):
                o = ceng.evaluate(g, w, ctx(sig=HOT, votes=votes, tax=2500))
                self.assertEqual((o["action"], o["reason"]), ("abstain", "threat_veto"))
        # a risk specialist that answered keeps its veto even when the other specialists are missing
        part = {"awareness": None, "timing": None, "risk": {"score": 100, "veto": True, "size_pct": 100}}
        self.assertEqual(ceng.evaluate(G, W, ctx(votes=part))["reason"], "risk_veto")

    def test_integer_only_and_pure(self):
        a, b = ceng.evaluate(G, W, ctx(votes="none")), ceng.evaluate(G, W, ctx(votes="none"))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

        def ints(o):
            if isinstance(o, dict):
                return all(ints(v) for v in o.values())
            if isinstance(o, (list, tuple)):
                return all(ints(v) for v in o)
            return not isinstance(o, float)
        self.assertTrue(ints(a))
        self.assertTrue(all(model.validate_message(m) for m in a["messages"]))


class TestSensoryIndependence(TmpCase):
    def test_missing_votes_are_sensory_only_never_specialist_failed(self):
        o = ceng.evaluate(G, W, ctx(sig=dict(GOOD, sniper_bps=4500, whale_bps=7000),
                                    votes={"awareness": None, "timing": None, "risk": None}))
        self.assertFalse(o["reason"].startswith("specialist_failed"))
        self.assertEqual(o["inference"], "missing")
        self.assertEqual(o["source"], "sensory")
        # the old behaviour is still reproducible for the diagnostic harness only
        self.assertTrue(ceng.evaluate(G, W, ctx(votes="none"), legacy=True)["reason"].startswith("specialist_failed"))

    def test_inference_field_values_and_request(self):
        present = ceng.evaluate(G, W, ctx())
        self.assertEqual(present["inference"], "present")
        self.assertIsNone(present["request"])
        low = ceng.evaluate(G, W, ctx(sig={"age_blocks": 100}, votes="none"))
        self.assertEqual(low["inference"], "not_requested")           # attention too low to be worth asking
        self.assertIsNone(low["request"])
        hi = ceng.evaluate(G, W, ctx(sig=dict(GOOD, sniper_bps=4500, whale_bps=7000), votes="none"))
        self.assertEqual(hi["inference"], "missing")
        self.assertEqual(sorted(hi["request"]["specialists"]), sorted(model.SPECIALISTS))
        self.assertGreaterEqual(hi["request"]["attention_ppm"], G["attn_request_ppm"])
        self.assertIn("request", {m["kind"] for m in hi["messages"]})
        self.assertTrue(all(m["kind"] in model.KINDS for m in hi["messages"]))
        self.assertTrue(set(model.INFERENCE) >= {present["inference"], low["inference"], hi["inference"]})

    def test_votes_when_present_are_blended_by_the_planner(self):
        high = ceng.evaluate(G, W, ctx(sig=dict(GOOD, buy_flow_short_bps=2000, trades_per_100b=0, price_chg_20_bps=-500)))
        same = ceng.evaluate(G, W, ctx(sig=GOOD))
        self.assertLess(high["plan_ppm"], same["plan_ppm"])           # sensory evidence moves the plan
        self.assertEqual(high["combined_ppm"], same["combined_ppm"])  # specialists unchanged

    def test_layer_processes_every_eligible_token_without_any_votes(self):
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=40)], layer=layer,
                          votes_fn=lambda sig: {})                    # specialists never answer anything
        rows = [json.loads(r["body"])["body"] for r in cs.chain_rows() if r["type"] == "decision"]
        self.assertGreater(layer.sensory_decisions, 20)
        self.assertGreater(len(rows), 20)
        self.assertFalse(any(r["reason"].startswith("specialist_failed") for r in rows))
        self.assertTrue(all(r["inference"] in model.INFERENCE for r in rows))
        self.assertTrue(all(r["inference"] != "present" for r in rows))
        self.assertTrue({r["reason"].split(":")[0] for r in rows} & {"sensory_only", "threat_veto", "acc_conflict"})
        self.assertGreater(layer.cands["c0"].entered, 0)                # it does trade on sensory evidence alone
        self.assertGreater(layer.cands["c0"].stat.n, 0)                 # and learns from those closed outcomes

    def test_request_queue_is_read_only_deduplicated_and_never_calls_a_provider(self):
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=40)], layer=layer, votes_fn=lambda sig: {})
        self.assertIn("circuit_requests", TABLES)
        q = cs.requests("pending", 500)
        self.assertTrue(q, "attention never asked for inference")
        self.assertEqual(len({r["token"] for r in q}), len(q))          # merged per token
        self.assertTrue(all(set(r["specialists"]) <= set(model.SPECIALISTS) for r in q))
        self.assertEqual([r["attention_ppm"] for r in q], sorted((r["attention_ppm"] for r in q), reverse=True))
        src = (pathlib.Path(__file__).resolve().parent.parent / "degenbrain" / "circuits" / "runtime.py").read_text()
        for bad in ("inference", "model_adapter", "urllib", "requests.", "socket", "transport"):
            self.assertNotIn("import %s" % bad, src)
        self.assertNotIn("adapter.decide", src)

    def test_sense_is_bounded_per_token(self):
        layer = CircuitLayer(RISK, None, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=30)], layer=layer, votes_fn=lambda s: {})
        self.assertTrue(all(n <= 12 for n in layer.sens_n.values()))

    def test_sensory_path_replay_is_deterministic(self):
        obs = [dict(o) for o in SyntheticFeed(5, n_tokens=40)]
        a = bench.run_fixture(copy.deepcopy(obs), votes_fn=lambda s: {})
        b = bench.run_fixture(copy.deepcopy(obs), votes_fn=lambda s: {})
        self.assertEqual((a.chain.head, a.chain.n), (b.chain.head, b.chain.n))
        c = bench.run_fixture(copy.deepcopy(obs), votes_fn=lambda s: {}, sensory=False)
        self.assertNotEqual(a.chain.head, c.chain.head)                 # the sensory path actually contributes


class TestMemorySources(unittest.TestCase):
    def vec(self, x=1000):
        return [x] * len(memory.DIMS)

    def mem(self, own, base, own_ret=80_000, base_ret=-150_000):
        m = memory.Episodic()
        i = 0
        for _ in range(own):
            i += 1
            m.add("o%d" % i, "T", self.vec(1000 + i), own_ret, 1, 1, i, i, source=memory.own_source("c1"))
        for _ in range(base):
            i += 1
            m.add("b%d" % i, "T", self.vec(1000 + i), base_ret, 1, 1, i, i, source=memory.BASELINE)
        return m

    def test_own_first_baseline_labelled_lower_weight_prior(self):
        m = self.mem(own=2, base=5)
        r = m.retrieve(self.vec(), 10_000, 10_000, k=5, cand="c1", base_w_ppm=250_000)
        srcs = [e["source"] for e in r["episodes"]]
        self.assertEqual(srcs[:2], [memory.own_source("c1")] * 2)
        self.assertEqual([e["role"] for e in r["episodes"]], ["own", "own", "baseline", "baseline", "baseline"])           # own episodes first
        self.assertEqual(r["n_own"], 2)
        self.assertEqual(r["n_base"], 3)                                   # baseline only fills remaining slots
        self.assertTrue(all(e["weight_ppm"] < 1_000_000 for e in r["episodes"] if e["source"] == memory.BASELINE))
        self.assertTrue(all(e["weight_ppm"] == 1_000_000 for e in r["episodes"] if e["source"] != memory.BASELINE))
        self.assertTrue(all(e["source"] == memory.BASELINE for e in r["episodes"] if e["role"] == "baseline"))

    def test_baseline_never_dominates_when_own_episodes_exist(self):
        m = self.mem(own=1, base=4, own_ret=80_000, base_ret=-150_000)
        r = m.retrieve(self.vec(), 10_000, 10_000, k=5, cand="c1", base_w_ppm=500_000)
        base_total = sum(e["weight_ppm"] for e in r["episodes"] if e["source"] == memory.BASELINE)
        own_total = sum(e["weight_ppm"] for e in r["episodes"] if e["source"] != memory.BASELINE)
        self.assertLessEqual(base_total, own_total)
        self.assertGreaterEqual(r["mean_ret_ppm"], -35_000)                # not the baseline's -150k
        # the old single pool would have been dominated: 4 of 5 neighbours negative
        old = m.retrieve(self.vec(), 10_000, 10_000, k=5)
        self.assertLess(old["mean_ret_ppm"], r["mean_ret_ppm"])

    def test_baseline_only_prior_is_weak_and_other_candidates_own_is_not_used(self):
        m = self.mem(own=0, base=5)
        for i in range(3):
            m.add("x%d" % i, "T", self.vec(1001), 900_000, 1, 1, 50 + i, 50 + i, source=memory.own_source("c2"))
        r = m.retrieve(self.vec(), 10_000, 10_000, k=5, cand="c1", base_w_ppm=250_000)
        self.assertEqual(r["n_own"], 0)
        self.assertEqual({e["source"] for e in r["episodes"]}, {memory.BASELINE})   # c2's episodes are not c1's
        self.assertEqual(r["neff_ppm"], 5 * 250_000)
        self.assertEqual(ceng.hippo_drive(r), (0, 1))                       # 1.25 own-equivalents: silent
        r2 = m.retrieve(self.vec(), 10_000, 10_000, k=5, cand="c1", base_w_ppm=500_000)
        act, pol = ceng.hippo_drive(r2)
        self.assertEqual(pol, -1)
        own5 = self.mem(own=5, base=0, own_ret=-150_000).retrieve(self.vec(), 10_000, 10_000, k=5, cand="c1")
        self.assertLess(act, ceng.hippo_drive(own5)[0])                     # a baseline-only prior whispers vs own

    def test_no_lookahead_per_source(self):
        m = self.mem(own=2, base=2)
        r = m.retrieve(self.vec(), 3, 3, k=5, cand="c1")                    # only episodes closed before obs 3
        self.assertTrue(all(e["closed_obs"] < 3 for e in r["episodes"]))
        self.assertEqual(m.retrieve(self.vec(), 1, 10 ** 9, k=5, cand="c1")["n"], 0)

    def test_episodes_are_recorded_by_source_and_persisted(self):
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=60)], layer=layer)
        counts = layer.mem.counts()
        self.assertIn(memory.own_source("c0"), counts)
        self.assertIn(memory.BASELINE, counts)
        self.assertEqual({e["source"] for e in cs.load_memory()}, set(counts))
        own = [e for e in layer.mem.eps if e["source"] == memory.own_source("c0")]
        self.assertEqual(len(own), layer.cands["c0"].stat.n)                # one own episode per closed shadow trade

    def test_genome_controls_retrieval_k_and_weight(self):
        g = copy.deepcopy(G)
        g["mem_k"], g["mem_base_w_ppm"] = 3, 100_000
        model.validate_genome(g)
        for key, bad in (("mem_k", 99), ("mem_base_w_ppm", 900_000), ("regime", "moon")):
            h = copy.deepcopy(G)
            h[key] = bad
            with self.assertRaises(ValueError):
                model.validate_genome(h)


class TestLearningPersistence(TmpCase):
    def run_layer(self, path, n=60):
        st = Store(path)
        cs = CircuitStore(st)
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=n)], layer=layer)
        return st, cs, layer

    def test_every_closed_shadow_trade_updates_weights_memory_state_and_chain(self):
        st, cs, layer = self.run_layer(os.path.join(self.tmp, "a.db"))
        c = layer.cands["c0"]
        self.assertGreater(c.stat.n, 5)
        self.assertEqual(c.updates, c.stat.n)                               # one RPE update per closed trade
        self.assertNotEqual(c.weights, c.priors)                            # weights actually moved
        rows = [json.loads(r["body"]) for r in cs.chain_rows() if r["type"] == "learning"]
        mine = [r for r in rows if r["cand"] == "c0"]
        self.assertEqual(len(mine), c.stat.n)
        self.assertTrue(all(r["body"]["label"] == "REALIZED_SHADOW" and "rpe_ppm" in r["body"] for r in mine))
        own_eps = [e for e in cs.load_memory() if e["source"] == memory.own_source("c0")]
        self.assertEqual(len(own_eps), c.stat.n)
        self.assertEqual(cs.load_weights()["c0"]["weights"], c.weights)
        self.assertEqual(cs.load_weights()["c0"]["updates"], c.updates)
        self.assertTrue(layer.persisted_state_matches())
        # chain integrity: every row hashes from the previous one
        prev = None
        for r in cs.chain_rows():
            if prev is not None:
                self.assertEqual(r["prev"], prev)
            prev = r["hash"]
        st.close()

    def test_weights_persist_across_restart_and_replay_reproduces_identical_state(self):
        path = os.path.join(self.tmp, "b.db")
        st, cs, layer = self.run_layer(path)
        head, n = layer.chain.head, layer.chain.n
        w_live = {i: dict(layer.cands[i].weights) for i in layer.order}
        eps_live = [(e["id"], e["key"], e["source"], e["ret_ppm"]) for e in layer.mem.eps]
        st.close()
        # restart: a brand new Store/CircuitStore/Runtime on the same file; persisted rows are readable ...
        st2 = Store(path)
        cs2 = CircuitStore(st2)
        persisted = cs2.load_weights()
        self.assertEqual({i: persisted[i]["weights"] for i in w_live}, w_live)
        self.assertEqual([(e["id"], e["key"], e["source"], e["ret_ppm"]) for e in cs2.load_memory()], eps_live)
        # ... and a new Runtime replaying the same inputs against the persisted chain verifies row by row
        layer2 = CircuitLayer(RISK, cs2, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=60)], layer=layer2)
        self.assertIsNone(cs2.mismatch)
        self.assertEqual((layer2.chain.head, layer2.chain.n), (head, n))
        self.assertEqual({i: layer2.cands[i].weights for i in layer2.order}, w_live)
        self.assertEqual([(e["id"], e["key"], e["source"], e["ret_ppm"]) for e in layer2.mem.eps], eps_live)
        self.assertTrue(layer2.persisted_state_matches())
        st2.close()
        # an in-memory replay (no DB at all) gives the same chain
        fresh = bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=60)],
                                  layer=CircuitLayer(RISK, None, gen_trades=10 ** 6))
        self.assertEqual((fresh.chain.head, fresh.chain.n), (head, n))

    def test_a_different_history_does_not_verify_against_the_stored_chain(self):
        path = os.path.join(self.tmp, "c.db")
        st, cs, layer = self.run_layer(path, n=40)
        st.close()
        st2 = Store(path)
        cs2 = CircuitStore(st2)
        layer2 = CircuitLayer(RISK, cs2, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(8, n_tokens=40)], layer=layer2)
        self.assertIsNotNone(cs2.mismatch)                                   # tampering/other inputs are detected
        st2.close()

    def test_invalid_outcomes_never_teach(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6)
        c = layer.cands["c0"]
        before = dict(c.weights)
        for closed in ({"pnl": 5, "cost": 0, "entry_obs": 1}, {"pnl": "x", "cost": 10, "entry_obs": 1}, None,
                       {"pnl": 5, "cost": 10, "entry_obs": None}):
            layer._real_closed(c, "0xT", {"fee": 1}, closed, "take_profit")
        self.assertEqual((c.weights, c.stat.n, c.updates), (before, 0, 0))
        self.assertEqual(layer.mem.eps, [])

    def test_counterfactuals_are_strictly_future_labelled_and_never_learn(self):
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=60)], layer=layer)
        c = layer.cands["c0"]
        self.assertGreater(c.cf.n, 0)
        rows = [json.loads(r["body"]) for r in cs.chain_rows() if r["type"] == "counterfactual"
                and json.loads(r["body"])["cand"] == "c0"]     # research challengers (circuits3) have their own
        self.assertEqual(len(rows), c.cf.n)
        self.assertTrue(all(r["body"]["label"] == "COUNTERFACTUAL" for r in rows))
        # counterfactual closes never became episodes/trades/updates
        self.assertEqual(c.updates, c.stat.n)
        self.assertEqual(len([e for e in layer.mem.eps if e["source"] == memory.own_source("c0")]), c.stat.n)
        # each counterfactual was opened at a decision obs and closed at a strictly later obs
        for r in rows:
            self.assertLess(r["body"]["entry_obs"], r["t"] + 10 ** 9)
        ent = {json.loads(r["body"])["body"]["obs"] for r in cs.chain_rows() if r["type"] == "decision"}
        self.assertTrue(all(r["body"]["entry_obs"] in ent for r in rows))

    def test_counterfactual_report_has_n_band_label_and_bias_note(self):
        s = learning.CFStats()
        self.assertIsNone(s.as_dict()["band95_ppm"])
        for r in (-40_000, 30_000, 10_000, -20_000, 60_000, -10_000):
            s.add(r)
        d = s.as_dict()
        self.assertEqual((d["n"], d["label"]), (6, "COUNTERFACTUAL"))
        lo, hi = d["band95_ppm"]
        self.assertLess(lo, d["mean_ret_ppm"])
        self.assertGreater(hi, d["mean_ret_ppm"])
        self.assertIn("self-selected", d["selection_bias"])
        wide = learning.CFStats()
        for r in (-400_000, 300_000):
            wide.add(r)
        self.assertGreater(wide.band_ppm()[1] - wide.band_ppm()[0], hi - lo)     # fewer/noisier samples => wider band


class TestEvolutionV2(unittest.TestCase):
    def _cand(self, rets, cid="cx"):
        c = evolve.Candidate(cid, copy.deepcopy(G), RISK)
        for r in rets:
            c.stat.add(r * 10, 10_000)
        c.decisions, c.abstained = 100, 10
        c.inference["present"] = 100
        return c

    def _stat(self, rets):
        s = evo.Stat()
        for r in rets:
            s.add(r * 10, 10_000)
        return s

    CRIT = evolve.criteria({"min_closed": 10})

    def test_new_mutation_kinds_are_bounded_deterministic_and_validated(self):
        seen = set()
        parent = copy.deepcopy(G)
        for i in range(600):
            child, mut = evolve.mutate(parent, "s%d" % i, ["p"])
            model.validate_genome(child)
            seen.add(mut["kind"])
            self.assertEqual((child, mut), evolve.mutate(parent, "s%d" % i, ["p"]))
            pe = {model.ekey(e["src"], e["dst"]) for e in parent["edges"]}
            ce = {model.ekey(e["src"], e["dst"]) for e in child["edges"]}
            self.assertLessEqual(len(pe ^ ce), 1)
            for k, (lo, hi) in model.GENOME_BOUNDS.items():
                self.assertTrue(lo <= child[k] <= hi, k)
            self.assertGreaterEqual(child["veto_ppm"], 500_000)
            parent = child if i % 2 == 0 else parent
        self.assertEqual(seen, set(evolve.MUTATIONS))
        self.assertTrue({"attention", "memory", "regime"} <= seen)

    def test_each_new_mutation_changes_only_its_own_keys(self):
        want = {"attention": set(evolve.ATTENTION_KEYS), "memory": set(evolve.MEMORY_KEYS), "regime": {"regime"},
                "thresholds": set(evolve.THRESHOLD_KEYS), "alloc": {"alloc"}}
        for i in range(400):
            child, mut = evolve.mutate(G, "k%d" % i, ["p"])
            if mut["kind"] in want:
                diff = {k for k in G if G[k] != child[k]}
                self.assertTrue(diff and diff <= want[mut["kind"]], (mut, diff))

    def test_regime_is_deterministic_from_signals(self):
        self.assertEqual(ceng.regime_of({"trades_per_100b": 20, "price_chg_20_bps": 100}), "hot_up")
        self.assertEqual(ceng.regime_of({"trades_per_100b": 20, "price_chg_20_bps": -100}), "hot_down")
        self.assertEqual(ceng.regime_of({"trades_per_100b": 1, "price_chg_20_bps": 100}), "cold_up")
        self.assertEqual(ceng.regime_of({}), "cold_up")
        self.assertTrue({ceng.regime_of({"trades_per_100b": v, "price_chg_20_bps": c}) for v in (0, 50) for c in (-1, 1)}
                        == set(model.REGIMES) - {"any"})

    def test_regime_candidates_abstain_off_regime(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6)
        g = copy.deepcopy(G)
        g["regime"] = "hot_down"
        c = layer._spawn(g, "c0", "test", {"kind": "test"})
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=40)], layer=layer)
        self.assertGreater(c.off_regime, 0)
        rows = [json.loads(r["body"])["body"] for r in layer.cs.chain_rows()
                if r["type"] == "decision" and json.loads(r["body"])["cand"] == c.id]
        self.assertTrue(all(r["reason"] == "off_regime" for r in rows if r["regime"] != "hot_down"))
        self.assertTrue(all(r["action"] == "abstain" for r in rows if r["regime"] != "hot_down"))
        self.assertTrue(all(layer.cands[i].genome["regime"] == "any" for i in ("c0",)))

    def test_frozen_baseline_is_never_mutated_rejected_or_promoted(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=3, crit={"min_closed": 5, "reject_closed": 12})
        c0 = layer.cands["c0"]
        g0 = copy.deepcopy(c0.genome)
        self.assertTrue(c0.frozen)
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=150)], layer=layer)
        self.assertEqual(c0.genome, g0)
        self.assertEqual(c0.priors, model.weights_of(model.default_genome()))   # the reference genome is untouched
        self.assertEqual(c0.status, "shadow")
        self.assertNotEqual(layer.leading, "c0")
        self.assertGreater(len(layer.cands), 3)
        self.assertTrue(all(layer.cands[i].parent_id is not None for i in layer.order[1:]))
        self.assertIn("frozen_baseline", evolve.promotion_check(c0, evo.Stat(), evolve.criteria(), 2.7)[1])

    def test_critical_t_grows_with_number_of_candidates(self):
        ts = [evolve.t_eff_milli(2.7, n) for n in (1, 2, 5, 20, 100)]
        self.assertEqual(ts[0], 2700)
        self.assertEqual(ts, sorted(ts))
        self.assertTrue(all(b > a for a, b in zip(ts, ts[1:])))
        # a borderline candidate passes alone but fails when many candidates were tested
        c = self._cand([30 + (i % 7) * 2 for i in range(40)])
        e = self._stat([27 + (i % 7) * 2 for i in range(40)])
        tm = evolve.welch_milli(c.stat, e)
        crit = evolve.criteria({"min_closed": 10, "ci_required": False})
        one = evolve.promotion_check(c, e, crit, tm / 1000.0 - 0.05, n_tested=1)
        many = evolve.promotion_check(c, e, crit, tm / 1000.0 - 0.05, n_tested=50)
        self.assertTrue(one[0], one[1])
        self.assertIn("welch_t", many[1])
        self.assertFalse(many[0])

    def test_ci_lower_bound_must_beat_baselines_means(self):
        e = self._stat([10 + (i % 3) for i in range(30)])
        e = self._stat([-500 + (i % 3) for i in range(30)])                          # ensemble: tightly negative
        noisy = self._cand([20 + ((i * 37) % 200) - 100 for i in range(30)])        # small positive mean, wide spread
        self.assertTrue(evolve.t_at_least(noisy.stat, e, 2700))                      # Welch vs ensemble alone passes
        ok, fails, _ = evolve.promotion_check(noisy, e, self.CRIT, 2.7)
        self.assertIn("ci_lower", fails)                                             # but the profit is not significant
        self.assertFalse(ok)
        tight = self._cand([60 + (i % 3) for i in range(30)])
        self.assertTrue(evolve.promotion_check(tight, e, self.CRIT, 2.7)[0])
        off = evolve.criteria({"min_closed": 10, "ci_required": False})
        self.assertNotIn("ci_lower", evolve.promotion_check(noisy, e, off, 2.7)[1])

    def test_must_beat_the_frozen_baseline_too(self):
        e = self._stat([-20 + (i % 3) for i in range(30)])
        c = self._cand([50 + (i % 3) for i in range(30)])
        strong_base = self._stat([50 + (i % 3) for i in range(30)])                  # same as the candidate
        ok, fails, _ = evolve.promotion_check(c, e, self.CRIT, 2.7, base_stat=strong_base)
        self.assertFalse(ok)
        self.assertIn("welch_t_frozen", fails)
        weak_base = self._stat([-30 + (i % 3) for i in range(30)])
        self.assertTrue(evolve.promotion_check(c, e, self.CRIT, 2.7, base_stat=weak_base)[0])

    def test_never_promotes_when_every_candidate_is_losing(self):
        layer = CircuitLayer(RISK, CircuitStore(), crit={"min_closed": 10, "min_mean_ret_ppm": -10 ** 9})
        c = layer._spawn(copy.deepcopy(G), "c0", "test", {"kind": "test"})
        for r in [-5 - (i % 3) for i in range(30)]:
            c.stat.add(r * 10, 10_000)
        c.decisions, c.abstained = 50, 5
        c.inference["present"] = 50
        layer.ens_out = [(0, -90 - (i % 5), 10_000, "any") for i in range(30)]   # the ensemble loses even more
        layer._evaluate_promotion()
        self.assertGreater(evolve.welch_milli(c.stat, layer.ens_stat_since(0)), 2700)   # Welch alone WOULD promote
        self.assertIsNone(layer.leading)
        self.assertEqual(c.status, "shadow")

    def test_promotion_is_shadow_marker_only_and_checks_window_per_regime(self):
        layer = CircuitLayer(RISK, CircuitStore(), crit={"min_closed": 10})
        g = copy.deepcopy(G)
        g["regime"] = "hot_up"
        c = layer._spawn(g, "c0", "test", {"kind": "test"})
        layer.cands["c0"].outs = [(0, -300, 10_000, "hot_up") for _ in range(30)]
        layer.cands["c0"].stat_since = lambda b, r="any": self._stat([-30 + (i % 4) for i in range(30)])
        c.outs = [(0, 500 + 10 * (i % 3), 10_000, "hot_up") for i in range(30)]
        for pnl in [(500 + 10 * (i % 3)) for i in range(30)]:
            c.stat.add(pnl, 10_000)
        c.decisions, c.abstained = 50, 5
        c.inference["present"] = 50
        layer.ens_out = ([(0, -200 - i, 10_000, "hot_up") for i in range(30)]
                         + [(0, 900, 10_000, "cold_down") for _ in range(30)])   # off-regime wins must not count
        layer._evaluate_promotion()
        self.assertEqual(layer.leading, c.id, c.fails)
        self.assertEqual(c.status, "leading")
        self.assertIs(layer.risk, RISK)
        self.assertEqual(layer.cands["c0"].status, "shadow")

    def test_lineage_record_exposes_hash_parent_mutation_fitness_and_weight_deltas(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=4, crit={"min_closed": 5})
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=100)], layer=layer)
        self.assertGreater(len(layer.cands), 2)
        rows = api.lineage_rows(layer) if hasattr(api, "lineage_rows") else [api.lineage_row(layer, layer.cands[i])
                                                                             for i in layer.order]
        old_keys = {"id", "parent_id", "born_gen", "mutation", "status", "reason", "ghash"}
        for r in rows:
            self.assertTrue(old_keys <= set(r))                             # additive only
            self.assertTrue({"genome_hash", "parent_hash", "regime", "frozen", "closed", "fitness", "weight_deltas",
                             "updates", "inference", "shadow_only"} <= set(r))
            json.dumps(r)
        c0 = rows[0]
        self.assertTrue(c0["frozen"])
        self.assertIsNone(c0["parent_hash"])
        child = rows[1]
        par = next(r for r in rows if r["id"] == child["parent_id"])
        self.assertEqual(child["parent_hash"], par["genome_hash"])
        self.assertTrue(any(r["weight_deltas"] for r in rows))
        persisted = {r["id"]: json.loads(r["meta"]) for r in layer.cs.db.execute("SELECT id, meta FROM circuit_lineage")}
        self.assertEqual(set(persisted), set(layer.cands))
        self.assertEqual(persisted["c0"]["genome_hash"], layer.cands["c0"].ghash)


if __name__ == "__main__":
    unittest.main()
