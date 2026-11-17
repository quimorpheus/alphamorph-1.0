"""Lab genome schema: strict validation, bounds, hashing, reference genomes (baselines expressible)."""
import json
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import genome as G


class TestGenomeSchema(unittest.TestCase):
    def test_roundtrip_and_hash_ignores_meta(self):
        g = G.make([G.cond("buy_pct", ">=", 60)], tp_bps=600, sl_bps=400, time_s=21, meta={"name": "a"})
        g2 = G.loads(G.dumps(g))
        self.assertEqual(G.genome_hash(g), G.genome_hash(g2))
        g3 = G.deepcopy(g)
        g3["meta"] = {"name": "renamed"}
        self.assertEqual(G.genome_hash(g), G.genome_hash(g3))
        g3["exit"]["time_s"] = 22
        self.assertNotEqual(G.genome_hash(g), G.genome_hash(g3))
        json.dumps(g)

    def test_rejects_bad_genomes(self):
        good = G.make([G.cond("trades", ">=", 6)])
        bad_cases = []
        for path, val in ((("entry", "mode"), "any"), (("exit", "time_s"), 0), (("exit", "time_s"), 10 ** 9),
                          (("exit", "tp_bps"), 1.5), (("exit", "grad"), "sell"), (("size", "notional_wei"), 1),
                          (("exit", "sl_bps"), -5)):
            g = G.deepcopy(good)
            g[path[0]][path[1]] = val
            bad_cases.append(g)
        g = G.deepcopy(good)
        g["entry"]["conds"][0]["f"] = "future_return"
        bad_cases.append(g)
        g = G.deepcopy(good)
        g["entry"]["conds"][0]["x"] = 10 ** 9
        bad_cases.append(g)
        g = G.deepcopy(good)
        g["surprise"] = 1
        bad_cases.append(g)
        g = G.deepcopy(good)
        g["entry"]["conds"] = [G.cond("trades", ">=", 1)] * (G.MAX_CONDS + 1)
        bad_cases.append(g)
        g = G.deepcopy(good)
        del g["exit"]["time_s"]
        bad_cases.append(g)
        g = G.deepcopy(good)
        g["regime"]["conds"] = [G.cond("buy_pct", ">=", 1)]      # entry feature not allowed in regime
        bad_cases.append(g)
        for b in bad_cases:
            with self.assertRaises(G.GenomeError):
                G.validate(b)

    def test_all_exit_kinds_and_sizes_expressible(self):
        g = G.make([G.cond("ret_60s_bps", ">=", 500), G.cond("age_s", "<=", 300, null="fail", w=2)], mode="score",
                   min_score=2, max_entries_per_token=1, tp_bps=3000, sl_bps=1500, trail_bps=1000, time_s=600,
                   flow_rev={"window_s": 30, "max_buy_bps": 3000, "min_trades": 3}, grad="zero",
                   size={"mode": "depth", "frac_bps": 100, "impact_bps": 500, "min_wei": 10 ** 14, "max_wei": 10 ** 18},
                   regime=[G.cond("mkt_trades_300s", ">=", 10)])
        self.assertEqual(G.species(g), "short<=10m")

    def test_model_exit_and_b1(self):
        b1 = B.b1()
        self.assertEqual((b1["exit"]["tp_bps"], b1["exit"]["sl_bps"], b1["exit"]["time_s"]), (600, 400, 21))
        self.assertEqual(sorted((c["f"], c["x"]) for c in b1["entry"]["conds"]), [("buy_pct", 60), ("trades", 6)])

    def test_brain_compositions_expressible(self):
        comps = B.compositions()
        self.assertEqual(len(comps), 54)
        # with the declared fixed notional, risk.size_pct is irrelevant and some compositions collapse to the same
        # behaviour (same hash). With the engine's depth sizing 53 are distinct: the six-region composition whose
        # flow/curve/provenance seeds are all '*-open' (neutral) behaves exactly like its base composition.
        self.assertLess(len({G.genome_hash(g) for _, g in comps}), 54)
        self.assertEqual(len({G.genome_hash(g) for _, g in B.compositions(sizing="engine")}), 53)
        names = dict(comps)
        g = names["C:aw-momentum|ti-scalp|ri-cautious"]
        self.assertEqual((g["exit"]["tp_bps"], g["exit"]["sl_bps"], g["exit"]["time_s"]), (600, 400, 21))
        conds = {(c["f"], c["op"]): c["x"] for c in g["entry"]["conds"]}
        self.assertEqual(conds[("buy_pct", ">=")], 60)       # max(min_buy_pct 60, conviction 60)
        self.assertEqual(conds[("trades", ">=")], 4)
        self.assertEqual(g["entry"]["max_entries_per_token"], 1)
        six = [n for n, _ in comps if n.count("|") == 5]
        self.assertEqual(len(six), 27)
        eng = B.compositions(sizing="engine")
        self.assertEqual(eng[0][1]["size"]["mode"], "depth")

    def test_b0_never_enters_and_grid(self):
        self.assertEqual(B.B0["entry"]["conds"][0]["f"], "trades")
        self.assertEqual(len(B.grid_genomes()), len(B.GRID_CONDS) * len(B.GRID_EXITS))


if __name__ == "__main__":
    unittest.main()
