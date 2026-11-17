"""Lab leakage guard: built-in features are point-in-time; a canary feature equal to the FUTURE return is detected by the
truncation test and every genome using it is refused (evaluator and search)."""
import unittest

from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import evolve as V
from degenbrain.lab import features as F
from degenbrain.lab import folds as FO
from degenbrain.lab import genome as G
from degenbrain.lab import synth


def canary_future_ret(ctx):
    """LEAKY on purpose: price change over the NEXT 20 observations of this token (reads the future)."""
    s, pos, tok = ctx.stream, ctx.pos, ctx.obs.token
    p0 = ctx.obs.p["vQuote"] * 10 ** 18 // ctx.obs.p["vToken"]
    seen, last = 0, None
    for o in s[pos + 1:]:
        if o.token == tok and o.kind == "trade":
            last = o.p["vQuote"] * 10 ** 18 // o.p["vToken"]
            seen += 1
            if seen >= 20:
                break
    return None if last is None else (last - p0) * 10000 // p0


def honest_plugin(ctx):
    """Point-in-time plugin: reads only the past through the stream (must pass)."""
    return ctx.st.trades % 7


EXTRA = {"canary_future_ret_bps": (canary_future_ret, (-10000, 10 ** 6)), "honest_mod7": (honest_plugin, (0, 6))}


class TestLeakage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stream, _ = synth.make_world("planted", n_tokens=80, span_s=6 * 3600, seed=5)
        cls.rep = F.leakage_check(cls.stream, n_cuts=3, build_kwargs={"extra_features": EXTRA})

    def test_canary_detected_builtins_clean(self):
        self.assertGreater(self.rep["checked_rows"], 100)
        self.assertEqual(self.rep["leaky"], ["canary_future_ret_bps"])

    def test_genome_with_canary_refused(self):
        ds = F.build(self.stream, extra_features=EXTRA)
        g = G.make([G.cond("canary_future_ret_bps", ">=", 1000)], time_s=30,
                   extra_features={"canary_future_ret_bps": (-10000, 10 ** 6)})
        ev = E.Evaluator(ds, C.default(), leak_report=self.rep)
        with self.assertRaises(F.LeakageError):
            ev.evaluate(g, list(range(len(ds.opps))))
        # without the guard the canary looks like a miracle: that is exactly why the guard exists
        ev_unguarded = E.Evaluator(ds, C.default())
        r = ev_unguarded.evaluate(g, list(range(len(ds.opps))))
        self.assertGreater(r.summary()["pnl_eth"], 0)
        ok = G.make([G.cond("honest_mod7", ">=", 1)], time_s=30, extra_features={"honest_mod7": (0, 6)})
        ev.evaluate(ok, list(range(len(ds.opps))))

    def test_search_never_uses_leaky_feature(self):
        ds = F.build(self.stream, extra_features=EXTRA)
        ev = E.Evaluator(ds, C.default(), leak_report=self.rep)
        fl, _ = FO.walk_forward(ds, n_segments=4, max_horizon_s=1800)
        se = V.Search(ev, FO.validation_union(fl), seed=1, pop=12, min_tokens=5, leak_report=self.rep)
        self.assertNotIn("canary_future_ret_bps", se.features)
        se.run(2)
        for g in se.final:
            self.assertNotIn("canary_future_ret_bps", F.genome_features(g))

    def test_feature_rows_carry_as_of(self):
        ds = F.build(self.stream)
        for o in ds.opps[:200]:
            self.assertEqual(o["as_of_id"], o["id"])
            ob = self.stream[o["id"] - 1]
            self.assertEqual((ob.id, ob.token, ob.kind), (o["id"], o["token"], "trade"))


if __name__ == "__main__":
    unittest.main()
