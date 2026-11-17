"""DEV evolution runner mechanics (evorun) and the search changes of lab stage 2: activity floor in the selection key,
bounded outcome cache, human-readable genomes, end-to-end run on synthetic worlds written to a temporary sqlite DB
(planted edge: the holdout check works; null world: nothing beats no-trade and the statement says so)."""
import json
import os
import sqlite3
import tempfile
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import evolve as V
from degenbrain.lab import evorun
from degenbrain.lab import features as F
from degenbrain.lab import folds as FO
from degenbrain.lab import genome as G
from degenbrain.lab import synth
from tests.support.fixtures_lab_evolution import write_db  # noqa: F401


class TestSearchMechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s, _ = synth.make_world("null", seed=3)
        cls.ds = F.build(s, role="SYNTHETIC")
        cls.fl, cls.hold = FO.walk_forward(cls.ds, n_segments=5, max_horizon_s=1800)
        cls.val = FO.validation_union(cls.fl)

    def test_activity_floor_ranks_non_trading_genomes_last(self):
        ev = E.Evaluator(self.ds, C.default())
        never = G.make([G.cond("trades", ">=", 10 ** 6, null="fail")], time_s=21)     # B0 in disguise, LCB = 0
        se = V.Search(ev, self.val, seed=1, pop=12, min_tokens=20, seeds=[never, B.b1()])
        se.run(2)
        top = se.ranked_all()[0]
        f = se.fitness(top)
        self.assertTrue(f["eligible"])
        self.assertGreaterEqual(f["tokens"], 20)
        self.assertFalse(se.fitness(never)["eligible"])
        se0 = V.Search(ev, self.val, seed=1, pop=12, min_tokens=20, seeds=[never, B.b1()], activity_floor=False)
        se0.run(2)
        self.assertGreaterEqual(se0.fitness(se0.ranked_all()[0])["lcb"], 0)       # without it: abstention wins
        self.assertEqual(se.promoted(), [])                                         # the floor never promotes

    def test_bounded_cache_same_results(self):
        a = E.Evaluator(self.ds, C.default())
        b = E.Evaluator(self.ds, C.default(), max_cached_exits=1)
        gs = [G.always_enter(B.EXITS[k]) for k in ("hold_10s", "hold_60s", "model_tp600_sl400_21s")] * 2
        for g in gs:
            self.assertEqual(a.evaluate(g, self.val).result_hash(), b.evaluate(g, self.val).result_hash())
        self.assertLessEqual(len(b._cache), 1)
        self.assertGreater(b.sim_calls, a.sim_calls)

    def test_describe(self):
        d = evorun.describe(B.b1())
        self.assertIn("trades >= 6", d)
        self.assertIn("buy_pct >= 60", d)
        self.assertIn("TP +600 bps", d)
        self.assertIn("time stop 21 s", d)
        self.assertIn("fixed 0.0010 ETH", d)


class TestEvorunEndToEnd(unittest.TestCase):
    def _run(self, world, seed):
        s, _ = synth.make_world(world, seed=seed)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "synth.db")
            write_db(s, p)
            res = evorun.run(p, seeds=(1,), pop=16, gens=4, min_tokens=20, log=lambda m: None)
            md = evorun.render_md(res)
        return res, md

    def test_null_world_nothing_beats_no_trade(self):
        # 'null' = iid symmetric walk without the reflecting inventory floor of 'losing' (which leaves a real
        # young-token drift that realistic fills can harvest; see synth.py)
        res, md = self._run("null", 1)
        v = res["verdict"]
        self.assertFalse(v["any_selected_holdout_value_lcb_gt_0"])
        self.assertEqual(v["promoted_under_lab_rule"], [])
        self.assertTrue(v["statement"].startswith("Nothing beat no-trade"))
        self.assertIn("Nothing beat no-trade", md)
        self.assertEqual(len(res["selected"]), 3)
        comp_hashes = {c["hash"] for c in res["competitors"].values()}
        self.assertFalse(comp_hashes & {c["hash"] for c in res["selected"].values()})
        self.assertEqual(len(res["holdout_holm_one_sided"]), 12)

    def test_planted_world_report_and_determinism(self):
        r1, _ = self._run("planted", 1)
        r2, _ = self._run("planted", 1)
        for k in ("selected", "validation", "holdout", "holdout_paired_vs_baselines", "verdict", "budget"):
            self.assertEqual(json.dumps(r1[k], sort_keys=True, default=str), json.dumps(r2[k], sort_keys=True, default=str))
        self.assertTrue(r1["verdict"]["any_selected_holdout_value_lcb_gt_0"], r1["verdict"])
        c1 = r1["holdout"]["C1"]
        self.assertGreater(c1["value_per_opp_micro_eth"]["lcb95"], 0)
        self.assertGreater(r1["holdout_paired_vs_baselines"]["C1"]["B0"]["lcb95"], 0)


if __name__ == "__main__":
    unittest.main()
