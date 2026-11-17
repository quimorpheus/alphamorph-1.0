"""Lab self-validation (P1-5): the search recovers a planted edge OUT OF SAMPLE (DEV_HOLDOUT, never used for
selection) with LCB > 0, and an all-losing world promotes nothing. Deterministic under a fixed seed."""
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import evolve as V
from degenbrain.lab import features as F
from degenbrain.lab import folds as FO
from degenbrain.lab import genome as G
from degenbrain.lab import stats as S
from degenbrain.lab import synth


def run_world(world, seed=1, search_seed=1, gens=6):
    s, hot = synth.make_world(world, seed=seed)
    ds = F.build(s, role="SYNTHETIC")
    ev = E.Evaluator(ds, C.default())
    fl, hold = FO.walk_forward(ds, n_segments=5, max_horizon_s=1800)
    se = V.Search(ev, FO.validation_union(fl), seed=search_seed, pop=24, min_tokens=20, seeds=[B.b1()])
    se.run(gens)
    return ds, ev, fl, hold, se, hot


class TestPlantedEdge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds, cls.ev, cls.fl, cls.hold, cls.se, cls.hot = run_world("planted")

    def test_world_is_hard_for_naive_rules(self):
        # always-enter loses at every horizon, and so does the frozen rule: the edge needs the right feature+horizon
        for ek in ("model_tp600_sl400_21s", "hold_60s", "hold_300s", "hold_1800s"):
            r = self.ev.evaluate(G.always_enter(B.EXITS[ek]), self.hold.idxs)
            self.assertLess(S.clustered(r.values_eth())["mean"], 0, ek)

    def test_planted_edge_recovered_on_holdout(self):
        pr = self.se.promoted()
        self.assertTrue(pr, "planted edge not promoted on validation folds")
        champ = pr[0]
        r = self.ev.evaluate(champ, self.hold.idxs, window=self.hold)
        c = S.clustered(r.values_eth())
        self.assertGreater(c["lcb95"], 0, "champion LCB on held-out fold not > 0: %r" % c)
        ent = r.entries()
        hot_share = sum(1 for x in ent if self.hot[x[1]]) / len(ent)
        base = sum(1 for o in self.hold.idxs if self.hot[self.ds.opps[o]["token"]]) / len(self.hold.idxs)
        self.assertGreater(hot_share, base + 0.3)       # it found the hot tokens, not luck
        b0 = self.ev.evaluate(B.B0, self.hold.idxs)
        d = S.paired([(x[0], x[1], x[6]) for x in r.rows], [(x[0], x[1], x[6]) for x in b0.rows])
        self.assertGreater(d["lcb95"], 0)

    def test_search_deterministic(self):
        _, _, _, _, se2, _ = run_world("planted", gens=2)
        _, _, _, _, se3, _ = run_world("planted", gens=2)
        self.assertEqual([G.genome_hash(g) for g in se2.final], [G.genome_hash(g) for g in se3.final])
        self.assertEqual(se2.history, se3.history)


class TestAllLosingWorld(unittest.TestCase):
    def test_promotes_nothing(self):
        # 'null' world: iid symmetric walk with creator inventory. The older 'losing' world caps sells by the inventory
        # bought so far, which reflects young tokens' prices upward -- a genuine (synthetic) drift that the search finds
        # once it is forced to trade (activity floor) under realistic fills; it is not a null world (see synth.py).
        for seed in (1, 2):
            ds, ev, fl, hold, se, _ = run_world("null", seed=seed, search_seed=seed)
            self.assertEqual(se.promoted(), [], "seed %d promoted a strategy in an all-losing world" % seed)
            for name, g in [("B1", B.b1())] + [(n, g) for n, g in B.compositions()[:6]]:
                c = S.clustered(ev.evaluate(g, FO.validation_union(fl)).values_eth())
                self.assertLessEqual(c["lcb95"], 0, name)


if __name__ == "__main__":
    unittest.main()
