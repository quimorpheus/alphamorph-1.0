"""Lab evaluator semantics on hand-built streams: latency-shifted entries, no-trade counterfactual rows, unfilled,
graduation policy, validity filter (corrupt / post-graduation quotes), exits, determinism."""
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import features as F
from degenbrain.lab import genome as G
from degenbrain.lab.data import Obs
from degenbrain.lab.validity import MinimalValidity, from_callable
from tests.support.fixtures_lab_evaluate import E18, StreamBuilder, VQ0, VT0, rising_stream  # noqa: F401


class TestEvaluator(unittest.TestCase):
    def test_latency_changes_entry_price(self):
        ds = F.build(rising_stream())
        self.assertGreater(len(ds.opps), 3)
        g = G.make([], time_s=30)
        ev0 = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(0)))
        ev10 = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(10)))
        i = 0
        o0, o10 = ev0.outcome(g, i), ev10.outcome(g, i)
        self.assertEqual(o0[E.O_ENTRY_ID], ds.opps[i]["id"])                 # zero latency: decision obs
        self.assertGreater(o10[E.O_ENTRY_ID], ds.opps[i]["id"])
        self.assertGreater(o10[E.O_ENTRY_PX], o0[E.O_ENTRY_PX])              # market rose during the latency
        self.assertIn("entry_px_moved", o10[E.O_FLAGS])
        self.assertNotEqual(ev0.evaluate(g, [i]).result_hash(), ev10.evaluate(g, [i]).result_hash())
        # empirical latency is deterministic per opportunity id
        lat = C.EmpiricalLatency([5, 10, 15], seed=3)
        self.assertEqual([lat.draw(o["id"]) for o in ds.opps], [lat.draw(o["id"]) for o in ds.opps])

    def test_no_trade_rows_for_every_opportunity(self):
        ds = F.build(rising_stream())
        ev = E.Evaluator(ds, C.default())
        idx = list(range(len(ds.opps)))
        for g in (B.B0, B.b1(), G.make([G.cond("trades", ">=", 20, null="fail")], time_s=20)):
            r = ev.evaluate(g, idx)
            self.assertEqual([row[0] for row in r.rows], idx)
            for row in r.rows:
                if row[3] == "no_trade":
                    self.assertEqual(row[6], 0)
        r0 = ev.evaluate(B.B0, idx)
        self.assertTrue(all(row[3] == "no_trade" and row[5] == "entry_predicate" for row in r0.rows))
        rmix = ev.evaluate(G.make([G.cond("trades", ">=", 20, null="fail")], time_s=20), idx)
        acts = {row[3] for row in rmix.rows}
        self.assertEqual(acts, {"enter", "no_trade"})
        # token cap: at most one entry per token
        rcap = ev.evaluate(G.make([], time_s=20, max_entries_per_token=1), idx)
        self.assertEqual(sum(1 for row in rcap.rows if row[3] == "enter"), 1)
        self.assertTrue(any(row[5] == "token_cap" for row in rcap.rows))

    def test_unfilled_when_no_quote_after_latency(self):
        sb = StreamBuilder()
        sb.created("B", 1000)
        sb.trades("B", 1001, 6, 2)             # last trade at 1011, then silence
        sb.created("Z", 1000)
        sb.trades("Z", 1001, 5, 100)           # keeps the stream going to 1401
        ds = F.build(sb.build())
        ib = [o["i"] for o in ds.opps if o["token"] == "B"]
        self.assertTrue(ib)
        ev = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(10)))
        r = ev.evaluate(G.make([], time_s=21), ib)
        self.assertTrue(all(row[4] == "unfilled" and row[6] == 0 for row in r.rows))

    def test_graduation_policy(self):
        sb = StreamBuilder()
        sb.created("C", 1000)
        st = sb.trades("C", 1001, 10, 2)
        sb.raw("C", 1025, "graduated", {})
        sb.raw("C", 1026, "mark", {"vQuote": st[0] * 3, "vToken": st[1] // 3})      # post-graduation quote
        sb.raw("C", 1030, "mark", {"vQuote": VQ0, "vToken": 0})                     # corrupt (vToken = 0)
        ds = F.build(sb.build(), validity=MinimalValidity(), marks="include")      # stop-gap variant
        self.assertEqual(ds.quarantine["post_graduation_quote"], 1)
        self.assertEqual(ds.quarantine["nonpositive_reserve"], 1)
        dq = F.build(sb.build())                                                   # default: quality v1
        self.assertEqual(dq.meta["validity_version"], "quality-v1")
        self.assertEqual(dq.quarantine["post_graduation"], 1)
        self.assertEqual(dq.quarantine["nonpositive_vtoken"], 1)
        self.assertEqual([p[2] for p in dq.paths["C"]][-1], "G")
        self.assertEqual([p[2] for p in ds.paths["C"]][-1], "G")              # nothing after graduation
        ev = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(0)))
        g = G.make([], time_s=600)
        o = ev.outcome(g, 0)
        self.assertEqual(o[E.O_REASON], "graduated_unquoted")
        self.assertIn("graduated_unquoted", o[E.O_FLAGS])
        gz = G.make([], time_s=600, grad="zero")
        oz = ev.outcome(gz, 0)
        self.assertEqual(oz[E.O_PNL], -oz[E.O_COST] - ev.cost.gas_wei)

    def test_corrupt_zero_reserve_quarantined_without_graduation(self):
        sb = StreamBuilder()
        sb.created("D", 1000)
        sb.trades("D", 1001, 8, 2)
        sb.raw("D", 1020, "mark", {"vQuote": VQ0, "vToken": 0})
        ds = F.build(sb.build(), validity=MinimalValidity(), marks="include")
        self.assertEqual(ds.quarantine["nonpositive_reserve"], 1)
        self.assertEqual(F.build(sb.build()).quarantine["nonpositive_vtoken"], 1)
        self.assertTrue(all(p[4] > 0 for p in ds.paths["D"]))
        # the filter is pluggable: a stricter one drops every mark
        strict = from_callable(lambda o, st: (False, "no_marks") if o.kind == "mark" else MinimalValidity().is_valid(o, st),
                               "test-strict")
        ds2 = F.build(sb.build(), validity=strict, marks="include")
        self.assertEqual(ds2.meta["validity_version"], "test-strict")
        self.assertEqual(ds2.quarantine["no_marks"], 1)

    def test_take_profit_and_stop_loss(self):
        ds = F.build(rising_stream())
        ev = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(0)))
        o = ev.outcome(G.make([], tp_bps=200, time_s=100), 0)
        self.assertEqual(o[E.O_REASON], "take_profit")
        self.assertGreater(o[E.O_PNL], 0)
        sb = StreamBuilder()
        sb.created("F", 1000)
        st = sb.trades("F", 1001, 4, 2)
        sb.trades("F", 1009, 30, 2, buy=False, start=st)
        ds2 = F.build(sb.build())
        ev2 = E.Evaluator(ds2, C.CostModel(2, C.FixedLatency(0)))
        o2 = ev2.outcome(G.make([], sl_bps=1000, time_s=100), 0)
        self.assertEqual(o2[E.O_REASON], "stop_loss")
        self.assertLess(o2[E.O_PNL], 0)
        # costs: zero price move round trip loses fees + 2 gas
        o3 = ev.outcome(G.make([], time_s=1), len(ds.opps) - 1)
        self.assertIn(o3[E.O_REASON], ("time_stop", "open_at_data_end"))

    def test_quiet_time_stop_at_deadline_state(self):
        sb = StreamBuilder()
        sb.created("Q", 1000)
        sb.trades("Q", 1001, 6, 2)                 # last trade 1011
        sb.trades("Q", 2000, 3, 2)                 # trades resume much later at a new price
        ds = F.build(sb.build())
        ev = E.Evaluator(ds, C.CostModel(2, C.FixedLatency(0)))
        i = [o["i"] for o in ds.opps if o["ts"] < 1012][0]
        o = ev.outcome(G.make([], time_s=30), i)
        self.assertEqual(o[E.O_REASON], "time_stop")
        self.assertLessEqual(o[E.O_HOLD], 30)

    def test_determinism(self):
        s = rising_stream()
        h = []
        for _ in range(2):
            ds = F.build(s)
            ev = E.Evaluator(ds, C.default())
            h.append((ds.meta["feature_hash"], ev.evaluate(B.b1(), list(range(len(ds.opps)))).result_hash()))
        self.assertEqual(h[0], h[1])
        ev2 = E.Evaluator(F.build(s), C.CostModel(10, C.FixedLatency(10)))
        self.assertNotEqual(h[0][1], ev2.evaluate(B.b1(), list(range(len(ev2.ds.opps)))).result_hash())

    def test_opportunity_rule(self):
        ds = F.build(rising_stream())
        ts = [o["ts"] for o in ds.opps]
        self.assertTrue(all(t - 1000 > 5 for t in ts))
        self.assertTrue(all(b - a >= 10 for a, b in zip(ts, ts[1:])))
        self.assertTrue(all(o["feat"]["trades"] >= 3 for o in ds.opps))
        self.assertTrue(all(o["as_of_id"] == o["id"] for o in ds.opps))
        self.assertEqual(ds.opps[0]["fee"], 300)
        self.assertIsNotNone(ds.opps[0]["feat"]["breakeven_bps"])
        self.assertGreater(ds.opps[0]["feat"]["breakeven_bps"], 600)    # 2 x 300 bps fee + gas


if __name__ == "__main__":
    unittest.main()
