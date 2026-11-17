# DERIVED from the source test of the same name: the single assertion on the fitted per-fill gas value (2.3517) was replaced by the value implied by
# the synthetic parameters shipped in this release (2.3). Everything else is unchanged.
"""Lab stage 2 integration: degenbrain/quality.py (P0 validator v1) as the lab's validity filter with the trades-only mark
policy, and the calibrated degenbrain/execmodel.py cost model (gas, empirical entry/exit latency with deterministic
draws, state-at-landing fills, load-binned variant). The former stop-gap models stay available as named variants."""
import json
import statistics
import unittest

from degenbrain import execmodel as EM
from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import features as F
from degenbrain.lab import genome as G
from degenbrain.lab import validity as V
from degenbrain.lab.data import Obs, slim

from tests.support.fixtures_lab_evaluate import VQ0, StreamBuilder, rising_stream


def dump_stream(with_mark=True):
    """Token A: 20 buys (1001..1039), then an 18-sell dump from 1101. Optionally a READ-AHEAD mark at 1021 carrying the
    post-dump curve state (on the curve, labelled 80 s before the trades that produce it: the P0 look-ahead class)."""
    sb = StreamBuilder()
    sb.created("A", 1000)
    st = sb.trades("A", 1001, 20, 2)
    end = sb.trades("A", 1101, 18, 2, buy=False, start=st)       # stays above the launch (phantom) quote
    if with_mark:
        sb.raw("A", 1021, "mark", {"vQuote": end[0], "vToken": end[1]})
    return sb.build()


class TestQualityIntegration(unittest.TestCase):
    def test_default_filter_is_quality_v1_trades_only(self):
        ds = F.build(rising_stream())
        self.assertEqual(ds.meta["validity_version"], "quality-v1")
        self.assertEqual(ds.meta["marks_policy"], "exclude")
        self.assertEqual(set(V.variants()), {"quality_v1_trades_only", "quality_v1_corroborated_marks",
                                             "stopgap_minimal_with_marks"})
        with self.assertRaises(ValueError):
            F.build(rising_stream(), marks="sometimes")

    def test_read_ahead_mark_never_reaches_features_or_exits(self):
        clean, marked = dump_stream(False), dump_stream(True)
        g = G.make([], sl_bps=1000, time_s=300)
        res = {}
        for name, (fac, marks) in sorted(V.variants().items()):
            d0 = F.build(clean, validity=fac(), marks=marks)
            d1 = F.build(marked, validity=fac(), marks=marks)
            # the opportunity set is identical (marks are never opportunities); compare features + the SL exit
            # (ids shift by one after the inserted mark, so compare in chronological order)
            same_feat = [(o["ts"], o["feat"]) for o in d0.opps] == [(o["ts"], o["feat"]) for o in d1.opps]
            i = [o["i"] for o in d1.opps if o["ts"] < 1020][0]
            cm = C.CostModel(2, C.FixedLatency(0))
            r1 = E.Evaluator(d1, cm).outcome(g, i)
            r0 = E.Evaluator(d0, cm).outcome(g, i)
            norm = lambda r: tuple(x for k, x in enumerate(r) if k not in (E.O_ENTRY_ID, E.O_EXIT_ID))  # noqa: E731
            res[name] = (same_feat, norm(r1) == norm(r0), dict(d1.quarantine), r1)
        for name in ("quality_v1_trades_only", "quality_v1_corroborated_marks"):
            self.assertTrue(res[name][0], name)
            self.assertTrue(res[name][1], name)
        q = res["quality_v1_corroborated_marks"][2]
        self.assertEqual(sum(q.get(k, 0) for k in ("mark_not_corroborated", "mark_jump_uncorroborated")), 1)
        self.assertEqual(res["quality_v1_trades_only"][2], q)          # still judged (counted) when excluded
        # power check: the stop-gap filter lets the read-ahead mark trigger a stop-loss before the dump happened
        sg = res["stopgap_minimal_with_marks"]
        mark_id = [o.id for o in marked if o.kind == "mark"][0]
        self.assertFalse(sg[1])
        self.assertEqual(sg[3][E.O_REASON], "stop_loss")
        self.assertEqual(sg[3][E.O_EXIT_ID], mark_id)
        self.assertEqual(res["quality_v1_trades_only"][3][E.O_REASON], "stop_loss")      # the real dump, later
        self.assertNotEqual(res["quality_v1_trades_only"][3][E.O_EXIT_ID], mark_id)

    def test_off_curve_and_below_phantom_trades_quarantined(self):
        sb = StreamBuilder()
        sb.created("K", 1000)
        st = sb.trades("K", 1001, 8, 2)
        sb.raw("K", 1020, "trade", {"trader": "0x1", "isBuy": True, "quoteAmt": 1, "vQuote": st[0] * 2, "vToken": st[1]})
        sb.raw("K", 1021, "trade", {"trader": "0x1", "isBuy": False, "quoteAmt": 1, "vQuote": VQ0 // 2,
                                    "vToken": 10 ** 27})
        sb.raw("K", 1022, "trade", {"trader": "0x1", "quoteAmt": 1, "vQuote": st[0], "vToken": st[1]})   # no side
        ds = F.build(sb.build())
        self.assertEqual(ds.quarantine["curve_invariant_broken"], 1)
        self.assertEqual(ds.quarantine["quote_below_phantom"], 1)
        self.assertEqual(ds.quarantine["lab_malformed_trade"], 1)
        self.assertTrue(all(p[1] < 1020 for p in ds.paths["K"]))

    def test_leakage_check_resets_stateful_filter(self):
        s = rising_stream()
        filt = V.QualityValidity()
        rep = F.leakage_check(s, n_cuts=3, build_kwargs={"validity": filt})
        self.assertEqual(rep["leaky"], [])
        self.assertGreater(rep["checked_rows"], 0)
        a, b = F.build(s, validity=filt), F.build(s, validity=filt)      # reuse: identical datasets
        self.assertEqual(a.meta["feature_hash"], b.meta["feature_hash"])
        self.assertEqual(a.meta["quarantine"], b.meta["quarantine"])

    def test_mark_slim_keeps_onchain_quote_fields(self):
        p = slim("mark", {"vQuote": 5, "vToken": 7, "onchain_quote_sell": {"qty": "3", "quote_out_wei": "2", "x": 1},
                          "junk": 1})
        self.assertEqual(p, {"vQuote": 5, "vToken": 7, "onchain_quote_sell": {"qty": "3", "quote_out_wei": "2"}})


class TestCalibratedCosts(unittest.TestCase):
    def setUp(self):
        self.params = C.load_params()

    def test_gas_from_execmodel_params(self):
        cm = C.calibrated()
        per_fill = EM.GasModel.from_params(self.params).per_fill_micro()
        self.assertEqual(cm.gas_wei, int(round(per_fill * 10 ** 12)))
        self.assertAlmostEqual(cm.gas_wei / 1e12, 2.3, places=3)         # synthetic parameters: (50000 + 100000 + 80000) * 2e7 wei / 2 fills
        self.assertEqual(2 * cm.gas_wei, EM.GasModel.from_params(self.params).roundtrip_wei())
        self.assertEqual(C.calibrated(gas_scale=1.5).gas_wei, int(round(per_fill * 1.5 * 10 ** 12)))
        d = C.default().to_dict()
        self.assertTrue(d["version"].startswith("execmodel-params/1@"))
        self.assertEqual(d["fill_rule"], "state_at_landing")

    def test_latency_draws_empirical_deterministic_paired(self):
        a, b = C.calibrated(), C.calibrated()
        ent = self.params["latency_model"]["entry_s"]["samples"]
        ext = self.params["latency_model"]["exit_s"]["samples"]
        opps = [{"id": k} for k in range(3000)]
        da = [a.entry_latency(o) for o in opps]
        self.assertEqual(da, [b.entry_latency(o) for o in opps])           # same draw for every genome / instance
        self.assertTrue(min(ent) <= min(da) and max(da) <= max(ent))
        self.assertAlmostEqual(statistics.median(da), EM.LatencyModel(ent).quantile(0.5), delta=0.5)
        dx = [a.exit_latency_for(o) for o in opps]
        self.assertTrue(min(ext) <= min(dx) and max(dx) <= max(ext))
        self.assertAlmostEqual(statistics.median(dx), EM.LatencyModel(ext).quantile(0.5), delta=0.5)
        self.assertNotEqual(da[:50], dx[:50])                             # independent streams for entry and exit
        self.assertNotEqual(C.calibrated(seed=1).entry_latency(opps[0]), None)
        self.assertEqual([C.calibrated(latency_scale=1.5).entry_latency(o) for o in opps[:20]],
                         [x * 1.5 for x in da[:20]])

    def test_state_at_landing_entry_fill(self):
        ds = F.build(rising_stream())                     # trades every 2 s at odd seconds
        i = 2
        o = ds.opps[i]
        land = C.CostModel(2, C.FixedLatency(5), fill_rule="state_at_landing", exit_latency=C.FixedLatency(0),
                           version="t")
        first = C.CostModel(2, C.FixedLatency(5))
        g = G.make([], time_s=30)
        path = ds.paths[o["token"]]
        want = [p for p in path if p[1] < o["ts"] + 5][-1]
        r = E.Evaluator(ds, land).outcome(g, i)
        self.assertEqual(r[E.O_ENTRY_ID], want[0])
        self.assertEqual(want[1], o["ts"] + 4)
        r2 = E.Evaluator(ds, first).outcome(g, i)
        self.assertEqual([p for p in path if p[0] == r2[E.O_ENTRY_ID]][0][1], o["ts"] + 6)
        self.assertLess(r[E.O_ENTRY_PX], r2[E.O_ENTRY_PX])                # rising market: earlier landing is cheaper
        # zero latency = the decision observation itself
        z = C.CostModel(2, C.FixedLatency(0), fill_rule="state_at_landing", exit_latency=C.FixedLatency(0), version="t")
        self.assertEqual(E.Evaluator(ds, z).outcome(g, i)[E.O_ENTRY_ID], o["id"])

    def test_exit_latency_prices_at_landing_state(self):
        ds = F.build(rising_stream())
        g = G.make([], time_s=10)
        i = 1
        mk = lambda x: C.CostModel(2, C.FixedLatency(3), fill_rule="state_at_landing",   # noqa: E731
                                   exit_latency=C.FixedLatency(x), version="t")
        r0, r6 = E.Evaluator(ds, mk(0)).outcome(g, i), E.Evaluator(ds, mk(6)).outcome(g, i)
        self.assertEqual(r0[E.O_REASON], "time_stop")
        self.assertEqual(r6[E.O_HOLD], 16)
        o = ds.opps[i]
        want = [p for p in ds.paths[o["token"]] if p[1] < o["ts"] + 3 + 10 + 6][-1]
        self.assertEqual(r6[E.O_EXIT_ID], want[0])
        self.assertGreater(r6[E.O_PNL], r0[E.O_PNL])                       # rising market: later sell fetches more

    def test_graduation_before_exit_landing(self):
        sb = StreamBuilder()
        sb.created("H", 1000)
        sb.trades("H", 1001, 16, 2)                   # 1001..1031
        sb.raw("H", 1033, "graduated", {})
        ds = F.build(sb.build())
        i = [o["i"] for o in ds.opps if 1015 <= o["ts"] <= 1020][0]
        cm = C.CostModel(2, C.FixedLatency(1), fill_rule="state_at_landing", exit_latency=C.FixedLatency(25), version="t")
        r = E.Evaluator(ds, cm).outcome(G.make([], time_s=5), i)
        self.assertEqual(r[E.O_REASON], "graduated_unquoted")
        self.assertIn("graduated_before_exit_fill", r[E.O_FLAGS])
        rz = E.Evaluator(ds, cm).outcome(G.make([], time_s=5, grad="zero"), i)
        self.assertEqual(rz[E.O_PNL], -rz[E.O_COST] - cm.gas_wei)
        # graduation before the ENTRY landing -> unfilled
        late = C.CostModel(2, C.FixedLatency(40), fill_rule="state_at_landing", exit_latency=C.FixedLatency(0),
                           version="t")
        self.assertEqual(E.Evaluator(ds, late).outcome(G.make([], time_s=5), i)[E.O_REASON], "graduated_before_fill")

    def test_stopgap_variant_is_the_old_default(self):
        self.assertEqual(C.stopgap().hash(), C.CostModel().hash())
        self.assertNotIn("exit_latency", C.stopgap().to_dict())
        self.assertEqual(C.stopgap().to_dict(), {"exit_latency_s": 0.0, "fill_rule": "first_at_or_after",
                                                 "gas_wei": 2000000000000, "latency": {"kind": "fixed", "s": 10.0},
                                                 "sell_cap_frac_bps": 5000})
        v = C.calibrated_variants()
        self.assertIn("stopgap_gas2_lat10", v)
        self.assertEqual(len({m.hash() for m in v.values()}), len(v))

    def test_load_binned_latency(self):
        pairs = [(l, 5 + (l >= 50) * 10 + (l % 3)) for l in range(0, 100, 2)]
        lb = C.LoadBinnedLatency(pairs)
        self.assertEqual(lb.threshold, 50)
        for k in range(50):
            self.assertLess(lb.draw(k, {"load600b": 3}), lb.draw(k, {"load600b": 80}))
        cm = C.calibrated(load=True)
        with open(C.LOAD_CALIB_PATH) as f:
            lc = json.load(f)
        self.assertEqual(sorted(x for _, x in lc["entry"]), sorted(self.params["latency_model"]["entry_s"]["samples"]))
        self.assertIn("threshold_load600b", cm.to_dict()["latency"])
        ds = F.build(rising_stream())
        self.assertTrue(all(isinstance(o["load600b"], int) and o["load600b"] > 0 for o in ds.opps))

    def test_calibrated_determinism_end_to_end(self):
        s = rising_stream()
        hs = []
        for _ in range(2):
            ds = F.build(s)
            ev = E.Evaluator(ds, C.default())
            hs.append(ev.evaluate(B.b1(), list(range(len(ds.opps)))).result_hash())
        self.assertEqual(hs[0], hs[1])
        ds = F.build(s)
        self.assertNotEqual(hs[0], E.Evaluator(ds, C.stopgap()).evaluate(B.b1(), list(range(len(ds.opps)))).result_hash())


if __name__ == "__main__":
    unittest.main()
