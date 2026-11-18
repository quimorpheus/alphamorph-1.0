"""PORTED from the private test-suite (release-a-rc2 tests/test_circuits3.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import copy
import json
import os
import tempfile
import unittest
from degenbrain import evolution as evo
from degenbrain.braincore.feed import SyntheticFeed
from degenbrain.braincore import fixture as bench
from degenbrain.config import load_risk
from types import SimpleNamespace
from unittest import mock
from degenbrain.circuits import (api, engine as ceng, evolve, model, research as rsh,
                                 runtime as rt)
from degenbrain.circuits.runtime import CircuitLayer
from degenbrain.circuits.store import CircuitStore
from degenbrain.store import Store

RISK = load_risk()


G = model.default_genome()


GO, NOGO = model.GO, model.NOGO


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.tmp = self.tmpd.name

    def tearDown(self):
        self.tmpd.cleanup()


def decisions(cs):
    return [dict(json.loads(r["body"])["body"], cand=json.loads(r["body"])["cand"], seq=r["seq"])
            for r in cs.chain_rows() if r["type"] == "decision"]


class TestAbstentionDistribution(unittest.TestCase):
    def test_stage_of_classifies_reasons_into_closed_stages(self):
        self.assertEqual(model.stage_of("enter", "go"), "enter")
        self.assertEqual(model.stage_of("enter", "sensory_only"), "enter")
        for r in ("risk_veto", "threat_veto", "acc_conflict"):
            self.assertEqual(model.stage_of("abstain", r), "veto")
        self.assertEqual(model.stage_of("abstain", "sensory_only:threat_veto"), "veto")
        for r in ("nogo", "no_plan", "no_attention", "sensory_only:no_plan", "sensory_only:nogo"):
            self.assertEqual(model.stage_of("abstain", r), "threshold")
        for r in ("no_quote", "below_min_size", "position_cap", "risk_gate", "no_fill"):
            self.assertEqual(model.stage_of("abstain", r), "execution")
        self.assertEqual(model.stage_of("abstain", "off_regime"), "regime")
        self.assertTrue(set(model.STAGES) >= {model.stage_of("abstain", r) for r in ("zzz", "nogo")})

    def test_execution_constraint_reasons_are_distinct(self):
        cs = CircuitStore()
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6)
        c = layer.cands["c0"]
        c.book.cash = 1000                      # no cash => caps tiny => cannot reach min order
        bench.run_fixture([dict(o) for o in SyntheticFeed(7, n_tokens=30)], layer=layer)
        reasons = {r["reason"] for r in decisions(cs) if r["stage"] == "execution"}
        self.assertTrue(reasons, "starved book must hit an execution constraint")
        self.assertTrue(reasons <= set(model.EXECUTION_REASONS))
        self.assertNotIn("below_min_order", reasons)


FAST = dict(research_obs_per_gen=50, research_min_opps=5, research_min_gens=1, research_eval_block=10, research_pop=3,
            research_retire_min_opps=20)


def feed(n=120, seed=7):
    return [dict(o) for o in SyntheticFeed(seed, n_tokens=n)]


def run(n=120, seed=7, research=None, cs=None, layer=None, crit=None, gen_trades=10 ** 6, votes_fn=bench.fixture_votes):
    layer = layer or CircuitLayer(RISK, cs, gen_trades=gen_trades, research=research or FAST, crit=crit)
    bench.run_fixture(feed(n, seed), layer=layer, votes_fn=votes_fn)
    return layer


def lineage(layer):
    return [(i, layer.cands[i].parent_id, layer.cands[i].ghash, layer.cands[i].mutation, layer.cands[i].status,
             layer.cands[i].kind) for i in layer.order]


def force_c0_abstain(layer):
    """c0 sees the real evaluation but is FORCED to abstain on every observation."""
    orig = ceng.evaluate
    c0g = layer.cands["c0"].genome

    def ev(genome, weights, ctx, **kw):
        o = orig(genome, weights, ctx, **kw)
        if genome is c0g:
            o = dict(o, action="abstain", reason="nogo")
        return o
    return mock.patch.object(rt.eng, "evaluate", ev)


class TestResearchTrigger(unittest.TestCase):
    def test_trigger_fires_and_spawns_even_when_c0_abstains_on_every_observation(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST)
        with force_c0_abstain(layer):
            run(layer=layer, n=100)
        c0 = layer.cands["c0"]
        self.assertEqual((c0.entered, c0.stat.n), (0, 0))                     # the deadlock precondition
        self.assertEqual(layer.gen, 0)                                          # no performance generation ever ran
        self.assertGreater(layer.rgen, 0)
        self.assertGreater(len(layer.cands), 1)
        self.assertTrue(all(c.kind == "research" for c in layer.cands.values() if not c.frozen))
        self.assertTrue(all(c.parent_id == "c0" for c in layer.cands.values() if not c.frozen))

    def test_old_rule_alone_is_deadlocked_in_the_same_scenario(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=40, research=dict(FAST, research_enabled=0))
        with force_c0_abstain(layer):
            run(layer=layer, n=100)
        self.assertEqual(len(layer.cands), 1)                                   # nobody is ever born without research

    def test_all_three_conditions_are_required(self):
        def spawned(over):
            layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=dict(FAST, **over))
            with force_c0_abstain(layer):
                run(layer=layer, n=100)
            return layer.rgen
        self.assertGreater(spawned({}), 0)
        self.assertEqual(spawned({"research_obs_per_gen": 10 ** 6}), 0)         # not enough eligible observations
        self.assertEqual(spawned({"research_min_opps": 10 ** 5}), 0)            # not enough priced opportunities
        self.assertEqual(spawned({"research_min_gens": 10 ** 4}), 0)            # not enough evaluation generations
        self.assertEqual(spawned({"research_enabled": 0}), 0)

    def test_counters_reset_after_each_research_generation(self):
        layer = run(n=100)
        self.assertGreater(layer.rgen, 1)
        r = layer.research
        self.assertLess(layer.r_obs, r["research_obs_per_gen"] + 1)

    def test_config_has_safe_defaults_and_hard_bounds(self):
        d = rsh.normalize()
        self.assertEqual((d["research_pop"], rsh.HARD_MAX_POP), (3, 6))
        self.assertEqual(rsh.normalize({"research_pop": 99})["research_pop"], 6)
        self.assertEqual(rsh.normalize({"research_pop": -4})["research_pop"], 1)
        self.assertEqual(rsh.normalize({"research_obs_per_gen": 1})["research_obs_per_gen"], 50)
        self.assertEqual(rsh.normalize({"research_pop": "junk"})["research_pop"], 3)
        self.assertEqual(rsh.from_config(None, environ={"DEGEN_RESEARCH_POP": "5"})["research_pop"], 5)
        self.assertEqual(rsh.from_config(None, environ={"DEGEN_RESEARCH_POP": "50"})["research_pop"], 6)
        self.assertEqual(rsh.from_config(SimpleNamespace(research_min_opps=77), environ={})["research_min_opps"], 77)

    def test_generation_records_distinguish_kind(self):
        cs = CircuitStore()
        layer = run(n=120, cs=cs, gen_trades=5)
        kinds = [json.loads(r["body"])["body"]["gen_kind"] for r in cs.chain_rows() if r["type"] == "generation"]
        self.assertIn("research", kinds)
        self.assertIn("performance", kinds)
        self.assertEqual(kinds.count("research"), layer.rgen)
        self.assertEqual(kinds.count("performance"), layer.gen)
        evo_kinds = {json.loads(r["body"])["body"].get("gen_kind") for r in cs.chain_rows() if r["type"] == "evolution"}
        self.assertTrue(evo_kinds <= {"research", "performance"})


class TestResearchDeterminism(TmpCase):
    def test_replay_from_empty_db_reproduces_identical_genomes_and_lineage(self):
        a = run(n=120, cs=CircuitStore())
        b = run(n=120, cs=CircuitStore())
        self.assertGreater(len(a.order), 3)
        self.assertEqual(lineage(a), lineage(b))
        self.assertEqual((a.chain.head, a.chain.n), (b.chain.head, b.chain.n))
        self.assertEqual([c["seq"] for c in a.gen_log], [c["seq"] for c in b.gen_log])

    def test_replay_against_a_persisted_db_verifies_row_by_row(self):
        path = os.path.join(self.tmp, "r.db")
        st = Store(path)
        a = run(n=100, cs=CircuitStore(st))
        head, n, lin = a.chain.head, a.chain.n, lineage(a)
        st.close()
        st2 = Store(path)
        cs2 = CircuitStore(st2)
        b = run(n=100, cs=cs2)
        self.assertIsNone(cs2.mismatch)
        self.assertEqual((b.chain.head, b.chain.n), (head, n))
        self.assertEqual(lineage(b), lin)
        self.assertTrue(b.persisted_state_matches())
        st2.close()

    def test_mutation_seed_derives_from_generation_number_and_parent_hash(self):
        a = run(n=100)
        for i in a.order[1:]:
            c = a.cands[i]
            key = "%s:research:%d:%s:%d" % (a.seed, c.mutation["rgen"], a.cands["c0"].ghash, c.mutation["attempt"])
            g, m = evolve.research_mutate(a.cands["c0"].genome, key)
            self.assertEqual(g, c.genome)
            self.assertEqual({k: m[k] for k in m}, {k: c.mutation[k] for k in m})

    def test_different_observations_give_different_chain(self):
        a, b = run(n=100, seed=7), run(n=100, seed=8)
        self.assertNotEqual(a.chain.head, b.chain.head)


class TestPopulation(unittest.TestCase):
    def test_c0_genome_hash_and_weights_priors_unchanged_after_many_research_generations(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST)
        h0, g0 = layer.cands["c0"].ghash, copy.deepcopy(layer.cands["c0"].genome)
        run(layer=layer, n=160)
        c0 = layer.cands["c0"]
        self.assertGreaterEqual(layer.rgen, 5)
        self.assertEqual(c0.ghash, h0)
        self.assertEqual(model.genome_hash(c0.genome), h0)
        self.assertEqual(c0.genome, g0)
        self.assertEqual(g0, model.default_genome())
        self.assertEqual(c0.priors, model.weights_of(model.default_genome()))
        self.assertEqual((c0.status, c0.reason, c0.kind), ("shadow", None, "root"))
        self.assertNotEqual(layer.leading, "c0")
        self.assertEqual(layer.c0_hash, h0)
        # its learned weights live in its own state only: children start from the genome priors, not from c0's learned state
        self.assertNotEqual(c0.weights, c0.priors)
        for i in layer.order[1:]:
            ch = layer.cands[i]
            for e in ch.genome["edges"]:
                k = model.ekey(e["src"], e["dst"])
                if k not in (ch.mutation.get("changes") or {}):
                    self.assertEqual(e["w"], g0_edge(g0, k), k)
        # c0 can never be retired/rejected/promoted, even by an explicit request
        layer._set_status(c0, "retired", "x")
        layer._set_status(c0, "rejected", "x")
        layer._set_status(c0, "leading", "x")
        self.assertEqual(c0.status, "shadow")

    def test_population_never_exceeds_cap_and_total_is_pop_plus_control(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST)
        seen = []
        orig = layer._research_generation

        def spy():
            orig()
            seen.append(len(layer.challengers()))
        layer._research_generation = spy
        run(layer=layer, n=150)
        self.assertGreater(len(seen), 5)
        self.assertLessEqual(max(seen), 3)
        self.assertEqual(max(seen), 3)                                          # the cap is actually reached ...
        self.assertLessEqual(len(layer.alive()), 4)                             # ... c0 + 3
        self.assertGreater(len([c for c in layer.cands.values() if c.status == "retired"]), 0)   # ... then retirement

    def test_hard_cap_is_enforced_in_code_whatever_the_config(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=dict(FAST, research_pop=1000))
        self.assertEqual(layer.research["research_pop"], 6)
        run(layer=layer, n=200)
        self.assertLessEqual(len(layer.challengers()), 6)
        self.assertEqual(len(layer.challengers()), 6)
        with self.assertRaises(RuntimeError):                                   # direct spawn past the cap is refused
            layer._spawn(copy.deepcopy(G), "c0", "test", {"kind": "test"})
        self.assertEqual(len(layer.challengers()), 6)

    def test_retirement_rule_protects_improving_challengers_and_ignores_young_ones(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST)
        g1, m1 = evolve.research_mutate(layer.cands["c0"].genome, "t1")
        g2, m2 = evolve.research_mutate(layer.cands["c0"].genome, "t2")
        a = layer._spawn(g1, "c0", "t", dict(m1, rgen=1), kind="research")
        b = layer._spawn(g2, "c0", "t", dict(m2, rgen=2), kind="research")
        self.assertIsNone(layer._retirable())                                   # nobody has enough evaluated opportunities
        for c in (a, b):
            for _ in range(25):
                c.cf.add(-1000)
        self.assertIs(layer._retirable(), a)                                    # oldest first
        for _ in range(6):
            a.stat.add(5000, 10_000)                                            # a shows (real) improvement evidence
        self.assertTrue(layer.has_improvement_evidence(a, layer.cands["c0"]))
        self.assertIs(layer._retirable(), b)

    def test_diversity_no_duplicate_hash_or_near_identical_mutation(self):
        layer = run(n=200)
        alive = layer.challengers()
        self.assertGreaterEqual(len(alive), 2)
        self.assertEqual(len({c.ghash for c in alive}), len(alive))
        self.assertEqual(len({c.ghash for c in layer.cands.values()}), len(layer.cands))     # also across retired
        for i, a in enumerate(alive):
            for b in alive[i + 1:]:
                self.assertFalse(evolve.too_similar(a.mutation, b.mutation), (a.id, b.id))
        # unit: same family+param within tolerance is identical, a different param or a far value is not
        m = {"family": "nogo_bias", "param": "nogo_bias_ppm", "changes": {"nogo_bias_ppm": [100_000, 150_000]}}
        self.assertTrue(evolve.too_similar(m, dict(m, changes={"nogo_bias_ppm": [100_000, 160_000]})))
        self.assertFalse(evolve.too_similar(m, dict(m, changes={"nogo_bias_ppm": [100_000, 400_000]})))
        self.assertFalse(evolve.too_similar(m, dict(m, param="other")))
        layer2 = CircuitLayer(RISK, None, research=FAST)
        g, mu = evolve.research_mutate(layer2.cands["c0"].genome, "d1")
        self.assertFalse(layer2._diverse(layer2.cands["c0"].genome, mu))        # same hash as an existing genome
        self.assertTrue(layer2._diverse(g, mu))


def g0_edge(g, key):
    return next(e["w"] for e in g["edges"] if model.ekey(e["src"], e["dst"]) == key)


class TestResearchMutations(unittest.TestCase):
    def test_bounded_valid_deterministic_and_never_touch_c0_or_the_parent(self):
        seen_fam, seen_param = set(), set()
        for i in range(600):
            parent = copy.deepcopy(G)
            before = copy.deepcopy(parent)
            try:
                child, mut = evolve.research_mutate(parent, "s%d" % i)
            except ValueError:
                continue
            self.assertEqual(parent, before)
            model.validate_genome(child)
            again = evolve.research_mutate(parent, "s%d" % i)
            self.assertEqual((child, mut), again)
            seen_fam.add(mut["family"])
            seen_param.add(mut["param"])
            self.assertNotEqual(child, parent)
            self.assertEqual(mut["kind"], "research:" + mut["family"])
            self.assertEqual(sum(child["alloc"].values()), model.PPM)
            for k, v in child["alloc"].items():
                self.assertTrue(v == 0 or v >= model.MIN_ALLOC_PPM)
            self.assertGreaterEqual(child["alloc"]["risk"], model.MIN_ALLOC_PPM)
            self.assertTrue(set(child["edges"][0]) == {"src", "dst", "w", "sign", "decay"})
            for e in child["edges"]:
                self.assertTrue(0 <= e["w"] <= model.WMAX)
            for k, (lo, hi) in model.GENOME_BOUNDS.items():
                self.assertTrue(lo <= child[k] <= hi, k)
        self.assertEqual(seen_fam, set(evolve.RESEARCH_FAMILIES))
        want = {"nogo_bias_ppm", "go_floor_ppm", "go_margin_ppm", "acc_abstain_ppm", "veto_ppm", "alloc", "top_k",
                "req_floor_ppm", "mem_base_w_ppm", "mem_k", "sens_enter_ppm",
                "edge:amygdala>basal_ganglia_nogo", "edge:amygdala>basal_ganglia_go", "edge:acc>basal_ganglia_go",
                "edge:cerebellum>basal_ganglia_go", "edge:basal_ganglia_go>basal_ganglia_nogo",
                "edge:basal_ganglia_nogo>basal_ganglia_go"}
        self.assertTrue(want <= seen_param, want - seen_param)

    def test_only_the_named_param_changes(self):
        for i in range(200):
            try:
                child, mut = evolve.research_mutate(G, "p%d" % i)
            except ValueError:
                continue
            p = mut["param"]
            for k in G:
                if k == "edges" or k == "alloc":
                    continue
                if k != p:
                    self.assertEqual(child[k], G[k], (p, k))
            if p.startswith("edge:"):
                diff = [model.ekey(a["src"], a["dst"]) for a, b in zip(G["edges"], child["edges"]) if a != b]
                self.assertEqual(diff, [p[5:]])
            else:
                self.assertEqual(child["edges"], G["edges"])
            if p != "alloc":
                self.assertEqual(child["alloc"], G["alloc"])

    def test_risk_gate_is_never_a_mutated_parameter(self):
        keys = {p for ps in evolve.FAMILY_KEYS.values() for p in ps}
        self.assertFalse([k for k in keys if "risk" in k.replace("req_floor", "")])
        self.assertFalse([k for k in G if "risk_gate" in k or "risk_veto" in k or "min_order" in k or "cap" in k])
        self.assertNotIn("risk", evolve.FAMILY_KEYS)
        # alloc mutation can reallocate but the risk specialist stays consulted (its veto stays active)
        for i in range(400):
            try:
                child, mut = evolve.research_mutate(G, "a%d" % i)
            except ValueError:
                continue
            self.assertGreaterEqual(child["alloc"]["risk"], model.MIN_ALLOC_PPM)

    def test_mutated_genome_never_weakens_the_risk_veto_or_threat_veto_in_evaluate(self):
        votes = {"awareness": {"score": 100}, "timing": {"score": 100}, "risk": {"score": 100, "veto": True, "size_pct": 100}}
        sig = {"age_blocks": 100, "buy_flow_short_bps": 9000, "trades_per_100b": 10, "price_chg_20_bps": 900,
               "grad_progress_bps": 2000, "creator_tier": "proven", "trades": 10, "impact_small_bps": 30}
        ctx = {"sig": sig, "votes": votes, "tax_bps": None, "mem": {"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": [], "neff_ppm": 0},
               "friction_ppm": 0, "da_ppm": 0, "prev_act": {}, "vote_thr": 55, "t": 1, "refs": [1]}
        n = 0
        for i in range(300):
            try:
                child, mut = evolve.research_mutate(G, "v%d" % i)
            except ValueError:
                continue
            o = ceng.evaluate(child, model.weights_of(child), ctx)
            self.assertEqual((o["action"], o["reason"]), ("abstain", "risk_veto"), mut)
            n += 1
        self.assertGreater(n, 100)
        loose = copy.deepcopy(G)
        loose.update(veto_ppm=500_000, go_floor_ppm=0, go_margin_ppm=0, nogo_bias_ppm=0, enter_ppm=400_000,
                     sens_enter_ppm=300_000, acc_abstain_ppm=1_000_000)
        model.validate_genome(loose)
        hot = dict(sig, sniper_bps=10_000, whale_bps=10_000, grad_progress_bps=10_000, first_buyers_conc_bps=10_000,
                   creator_self_buy_bps=10_000, age_blocks=0)
        o = ceng.evaluate(loose, model.weights_of(loose), dict(ctx, sig=hot, votes={}, tax_bps=2500))
        self.assertEqual((o["action"], o["reason"]), ("abstain", "threat_veto"))


LOOSE = dict(enter_ppm=400_000, sens_enter_ppm=300_000, go_floor_ppm=0, go_margin_ppm=0, nogo_bias_ppm=0,
             acc_abstain_ppm=1_000_000, req_floor_ppm=0, sens_blend_ppm=0)


def loose_genome():
    g = copy.deepcopy(G)
    g.update(LOOSE)
    model.validate_genome(g)
    return g


def _lab(o):
    return dict(o, label="SYNTHETIC_TEST", recorded=False, source="synthetic", tx=None, block_hash=None, log_index=0)


def uptrend_obs(n_tokens=6, steps=40):
    """Deterministic synthetic uptrend: steady buying, price rising."""
    out, blk, ts = [], 1_000_000, 1_700_000_000
    for i in range(n_tokens):
        tok = "0x%040x" % (0x5900000000000000000000000000000000000000 + i)
        vq, vt = 40 * 10 ** 18, 10 ** 27
        blk += 5
        ts += 1
        out.append({"kind": "created", "token": tok, "block": blk, "ts": ts,
                    "payload": {"symbol": "UP%d" % i, "name": "up", "virtualQuote": vq}})
        for k in range(steps):
            blk += 3
            ts += 1
            net = (20 + k % 5) * 10 ** 16
            outq = vt - -(-vq * vt // (vq + net))
            vq, vt = vq + net, vt - outq
            out.append({"kind": "trade", "token": tok, "block": blk, "ts": ts,
                        "payload": {"isBuy": True, "quoteAmt": net, "tokens": 0, "fee": net * 2 // 100, "vQuote": vq,
                                    "vToken": vt}})
    return [_lab(dict(o, log_index=i + 1)) for i, o in enumerate(out)]


class TestRealEntriesAndGate(unittest.TestCase):
    def layer_with_loose(self, cs=None):
        layer = CircuitLayer(RISK, cs, gen_trades=10 ** 6, research=dict(FAST, research_enabled=0))
        c = layer._spawn(loose_genome(), "c0", "test", {"kind": "research:test", "family": "test", "param": "x"},
                         kind="research")
        return layer, c

    def drive(self, layer, obs=None, votes_fn=lambda s: {}):
        bench.run_fixture(obs or uptrend_obs(), layer=layer, votes_fn=votes_fn)

    def test_loose_challenger_takes_real_paper_entries_that_all_passed_the_paper_gate(self):
        cs = CircuitStore()
        layer, c = self.layer_with_loose(cs)
        self.drive(layer)
        self.assertGreater(c.entered, 0)
        self.assertGreater(c.stat.n + len(c.book.positions), 0)
        rows = [r for r in decisions(cs) if r["cand"] == c.id and r["action"] == "enter"]
        self.assertEqual(len(rows), c.entered)
        for r in rows:
            self.assertTrue(r["quote"]["ok"])
            self.assertEqual(r["gate_violations"], [])
            self.assertGreaterEqual(r["size_micro"], RISK.min_order_micro)
            self.assertLessEqual(r["size_micro"], r["quote"]["size_micro"])
            self.assertIn(r["quote"]["binding_cap"], ("per_token", "gross", "depth", "cash"))
        # c0 stayed the control with its own (default) thresholds
        self.assertEqual(layer.cands["c0"].genome, G)

    def test_gate_failure_means_no_entry_and_an_explicit_execution_reason(self):
        cs = CircuitStore()
        layer, c = self.layer_with_loose(cs)
        with mock.patch.object(rt, "risk_gate", lambda *a, **k: ["per_token_limit"]):
            self.drive(layer)
        self.assertEqual(c.entered, 0)
        self.assertEqual(layer.cands["c0"].entered, 0)
        rs = [r for r in decisions(cs) if r["stage"] == "execution"]
        self.assertTrue(rs)
        self.assertEqual({r["reason"] for r in rs}, {"risk_gate"})
        self.assertTrue(all(r["gate_violations"] == ["per_token_limit"] for r in rs))
        self.assertTrue(all(not b.book.positions and b.book.n_closed == 0 for b in layer.cands.values()))

    def test_no_quote_and_position_cap_and_min_size_reasons(self):
        for cash, want in ((1000, {"position_cap", "below_min_size", "risk_gate"}), (None, None)):
            cs = CircuitStore()
            layer, c = self.layer_with_loose(cs)
            if cash is not None:
                c.book.cash = cash
                self.drive(layer)
                rs = {r["reason"] for r in decisions(cs) if r["cand"] == c.id and r["stage"] == "execution"}
                self.assertTrue(rs and rs <= want | {"no_quote"}, rs)
                self.assertEqual(c.entered, 0)
        # no quote
        cs = CircuitStore()
        layer, c = self.layer_with_loose(cs)
        with mock.patch.object(layer, "reserves", {}):
            self.assertEqual(layer.reserves, {})
        rec = {"token": "0xnoq", "ts": 1, "obs_id": 1, "apply_obs": 1, "sig": {"trades": 10, "age_blocks": 100,
               "buy_flow_short_bps": 9000, "trades_per_100b": 10, "price_chg_20_bps": 900, "grad_progress_bps": 2000,
               "creator_tier": "proven"}, "votes": {}, "cost_by": {}, "thr": 55, "ens": {}, "queried": False}
        layer._dispatch(rec, sensory=True)
        rows = [r for r in decisions(cs) if r["cand"] == c.id]
        self.assertEqual(rows[-1]["action"], "abstain")
        self.assertEqual((rows[-1]["reason"], rows[-1]["quote"], rows[-1]["stage"]), ("no_quote", {"ok": False}, "execution"))

    def test_a_veto_is_never_overridden_by_a_loose_genome_in_the_layer(self):
        cs = CircuitStore()
        layer, c = self.layer_with_loose(cs)
        c.genome["veto_ppm"] = 500_000
        votes = lambda sig: {"awareness": {"score": 100}, "timing": {"score": 100},
                             "risk": {"score": 100, "veto": True, "size_pct": 100}}
        orig = layer.on_votes

        def withvotes(rec):
            rec = dict(rec, votes=votes(rec["sig"]))
            return orig(rec)
        layer.on_votes = withvotes
        bench.run_fixture(uptrend_obs(), layer=layer, votes_fn=votes, sensory=False)    # votes path only
        rows = [r for r in decisions(cs) if r["cand"] == c.id and r["inference"] == "present"]
        self.assertTrue(rows)
        self.assertTrue(all(r["action"] == "abstain" and r["reason"] == "risk_veto" for r in rows))


class TestEvidence(TmpCase):
    def research_layer(self, path=None, n=150):
        st = Store(path) if path else None
        cs = CircuitStore(st)
        layer = run(n=n, cs=cs)
        return st, cs, layer

    def test_closed_shadow_trade_has_rpe_weight_delta_memory_insert_and_is_restart_identical(self):
        path = os.path.join(self.tmp, "e.db")
        st, cs, layer = self.research_layer(path)
        ch = [layer.cands[i] for i in layer.order[1:] if layer.cands[i].stat.n > 0]
        self.assertTrue(ch, "some research challenger must have closed a real shadow trade")
        c = ch[0]
        rows = [json.loads(r["body"]) for r in cs.chain_rows() if r["type"] == "learning" and json.loads(r["body"])["cand"] == c.id]
        self.assertEqual(len(rows), c.stat.n)
        for r in rows:
            b = r["body"]
            self.assertEqual(b["label"], "REALIZED_SHADOW")
            self.assertEqual((b["cand_kind"], b["ghash"]), ("research", c.ghash))
            self.assertEqual(b["parent_hash"], layer.cands["c0"].ghash)
            self.assertIn("rpe_ppm", b)
            self.assertEqual(b["net_pnl_micro"], int(b["net_pnl_micro"]))
            self.assertTrue(b["entry"]["quote"]["ok"])
            self.assertIn("price", b["entry"])
            self.assertIn("quote_micro", b["exit"])
            self.assertIsNotNone(b["decision_seq"])
            self.assertIsNotNone(b["memory_insert"])
            self.assertEqual(set(b["w_before"]), set(b["w_after"]))
            self.assertTrue(all(b["w_before"][k] != b["w_after"][k] for k in b["w_before"]))
            self.assertNotEqual(b["whash_before"], b["whash"]) if b["w_before"] else None
        self.assertTrue(any(r["body"]["w_before"] for r in rows), "at least one measurable weight delta")
        self.assertEqual(c.updates, c.stat.n)
        self.assertNotEqual(c.weights, c.priors)
        # the decision that opened the trade is the one named by the learning record
        by_seq = {r["seq"]: json.loads(r["body"]) for r in cs.chain_rows()}
        for r in rows:
            d = by_seq[r["body"]["decision_seq"]]
            self.assertEqual((d["type"], d["cand"], d["body"]["action"]), ("decision", c.id, "enter"))
        # persisted and restart-identical
        self.assertTrue(layer.persisted_state_matches())
        w_live = {i: dict(layer.cands[i].weights) for i in layer.order}
        head, n, lin = layer.chain.head, layer.chain.n, lineage(layer)
        st.close()
        st2 = Store(path)
        cs2 = CircuitStore(st2)
        self.assertEqual({i: v["weights"] for i, v in cs2.load_weights().items()}, w_live)
        layer2 = run(n=150, cs=cs2)
        self.assertIsNone(cs2.mismatch)
        self.assertEqual((layer2.chain.head, layer2.chain.n, lineage(layer2)), (head, n, lin))
        self.assertEqual({i: layer2.cands[i].weights for i in layer2.order}, w_live)
        self.assertTrue(layer2.persisted_state_matches())
        st2.close()

    def test_counterfactuals_are_separate_labelled_and_never_count_or_learn(self):
        cs = CircuitStore()
        layer = run(n=150, cs=cs)
        cfs = [json.loads(r["body"]) for r in cs.chain_rows() if r["type"] == "counterfactual"]
        self.assertGreater(len(cfs), 20)
        self.assertTrue(all(r["body"]["label"] == "COUNTERFACTUAL" and r["body"]["counts_as_trade"] is False
                            and r["body"]["changes_weights"] is False for r in cfs))
        learn = [json.loads(r["body"]) for r in cs.chain_rows() if r["type"] == "learning"]
        self.assertTrue(all(r["body"]["label"] == "REALIZED_SHADOW" for r in learn))
        for c in layer.cands.values():
            n_cf = sum(1 for r in cfs if r["cand"] == c.id)
            self.assertEqual(c.cf.n, n_cf)
            self.assertEqual(c.updates, c.stat.n)                               # counterfactuals never moved a weight
            self.assertEqual(c.book.n_closed, c.stat.n)                         # ... and never became a trade
            eps = [e for e in layer.mem.eps if e["source"] == "own:" + c.id]
            self.assertEqual(len(eps), c.stat.n)                                # ... or a memory episode
        # linked to the decision that opened them
        by_seq = {r["seq"]: json.loads(r["body"]) for r in cs.chain_rows()}
        linked = [r for r in cfs if r["body"]["decision_seq"] is not None]
        self.assertTrue(linked)
        for r in linked:
            d = by_seq[r["body"]["decision_seq"]]
            self.assertEqual((d["type"], d["cand"], d["body"]["cf_opened"]), ("decision", r["cand"], True))

    def test_every_decision_records_identity_activations_reason_and_memory_state(self):
        cs = CircuitStore()
        layer = run(n=120, cs=cs)
        rows = decisions(cs)
        self.assertGreater(len(rows), 100)
        self.assertTrue({r["cand"] for r in rows} - {"c0"}, "challengers decided too")
        for r in rows:
            c = layer.cands[r["cand"]]
            self.assertEqual(r["ghash"], c.ghash)
            self.assertEqual(r["cand_kind"], c.kind)
            self.assertEqual(r["parent_hash"], layer.cands[c.parent_id].ghash if c.parent_id else None)
            self.assertEqual(len(r["sig_hash"]), 64)
            self.assertEqual(len(r["inputs"]), 64)
            self.assertIsInstance(r["obs"], int)
            for f in ("go", "nogo", "acc", "threat", "plan", "attn", "mem_n", "mem_own", "whash", "updates", "reason",
                      "stage", "last_learn_seq"):
                self.assertIn(f, r)
            self.assertTrue(r["reason"])
            self.assertEqual(r["label"], "REAL_SHADOW_DECISION")
            if r["action"] == "enter":
                self.assertTrue(r["quote"]["ok"] and r["gate_violations"] == [])
        self.assertEqual(sum(1 for r in rows if r["action"] == "enter"), sum(c.entered for c in layer.cands.values()))

    def test_later_decision_marker_shows_a_weight_or_memory_change_reached_a_later_decision(self):
        cs = CircuitStore()
        layer = run(n=150, cs=cs)
        recs = [dict(seq=r["seq"], type=r["type"], token=r["token"], body=json.loads(r["body"])["body"])
                for r in cs.chain_rows() if json.loads(r["body"])["cand"] == "c0" and r["type"] in ("decision", "learning")]
        eff = api.decision_effects(recs)
        self.assertTrue(eff)
        self.assertTrue(any(e["weights_changed"] for e in eff))
        self.assertTrue(any(e["memory_grew"] for e in eff))
        for e in eff:
            self.assertGreater(e["next_decision_seq"], e["learning_seq"])
            if e["weights_changed"]:
                self.assertNotEqual(e["whash_before"], e["whash_at_decision"])


class TestPromotionContract(unittest.TestCase):
    def test_research_generation_never_promotes_even_when_a_challenger_would_pass(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST,
                             crit={"min_closed": 5, "min_mean_ret_ppm": -10 ** 9, "multiple_testing": False,
                                   "ci_required": False, "reject_closed": 10 ** 6})
        events = []
        layer.emit = lambda t, l, p: events.append(t)
        run(layer=layer, n=150)
        self.assertGreater(layer.rgen, 3)
        self.assertEqual(layer.gen, 0)
        self.assertIsNone(layer.leading)
        self.assertNotIn("circuit_promotion", events)
        self.assertTrue(all(c.status in ("shadow", "retired") for c in layer.cands.values()))
        # even a direct non-promoting evaluation of a hand-made passing candidate leaves the marker alone
        c = next(c for c in layer.cands.values() if not c.frozen and c.status == "shadow")
        for i in range(30):
            c.stat.add(50 * 10 + i, 10_000)
        c.decisions, c.abstained = 50, 5
        layer.ens_out = [(0, -200 + i, 10_000, "any") for i in range(30)]
        layer._evaluate_promotion(promote=False)
        self.assertIsNone(layer.leading)
        layer._research_generation()
        self.assertIsNone(layer.leading)

    def test_only_a_performance_generation_can_promote_and_never_when_everyone_loses(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST, crit={"min_closed": 10})
        c0 = layer.cands["c0"]
        g, m = evolve.research_mutate(c0.genome, "pp")
        c = layer._spawn(g, "c0", "t", dict(m, rgen=1), kind="research")
        c0.stat_since = lambda *a, **k: self_ens([-30 + (i % 4) for i in range(30)])
        for r in [50 + (i % 3) for i in range(30)]:
            c.stat.add(r * 10, 10_000)
        c.decisions, c.abstained = 50, 5
        c.inference["present"] = 50
        layer.ens_out = [(0, v * 10, 10_000, "any") for v in [-20 + (i % 5) for i in range(30)]]
        c.outs = []
        layer._evaluate_promotion(promote=False)
        self.assertIsNone(layer.leading)
        layer._research_generation()
        self.assertIsNone(layer.leading)
        layer._evaluate_promotion(promote=True)                                  # the performance path
        self.assertEqual(layer.leading, c.id, c.fails)
        self.assertEqual(c.status, "leading")
        # now the same candidate loses: nobody is promoted, the marker is released
        c2 = CircuitLayer(RISK, CircuitStore(), crit={"min_closed": 10})
        g2, m2 = evolve.research_mutate(c2.cands["c0"].genome, "pp")
        x = c2._spawn(g2, "c0", "t", dict(m2, rgen=1), kind="research")
        for r in [-50 - (i % 3) for i in range(30)]:
            x.stat.add(r * 10, 10_000)
        x.decisions, x.abstained = 50, 5
        c2.ens_out = [(0, v * 10, 10_000, "any") for v in [-80 + (i % 5) for i in range(30)]]
        c2._evaluate_promotion(promote=True)
        self.assertIsNone(c2.leading)

    def test_a_candidate_that_merely_trades_more_is_not_promoted(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=10 ** 6, research=FAST, crit={"min_closed": 10})
        g, m = evolve.research_mutate(layer.cands["c0"].genome, "q")
        c = layer._spawn(g, "c0", "t", dict(m, rgen=1), kind="research")
        c.decisions, c.entered, c.abstained = 500, 400, 100
        for i in range(60):
            c.stat.add(-100 - i % 7, 10_000)                                      # trades a lot, loses
        layer._evaluate_promotion(promote=True)
        self.assertIsNone(layer.leading)

    def test_performance_generation_still_follows_the_closed_trade_rule(self):
        layer = CircuitLayer(RISK, CircuitStore(), gen_trades=5, research=dict(FAST, research_enabled=0))
        run(layer=layer, n=120, research=None)
        self.assertGreater(layer.gen, 0)
        self.assertEqual(layer.rgen, 0)
        self.assertTrue(all(c.kind in ("root", "performance") for c in layer.cands.values()))


def self_ens(rets):
    s = evo.Stat()
    for r in rets:
        s.add(r * 10, 10_000)
    return s


if __name__ == "__main__":
    unittest.main()
