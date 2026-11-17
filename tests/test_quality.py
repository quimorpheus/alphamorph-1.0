"""P0 data integrity: validator (degenbrain/quality.py) rules, version selection and the paper real-reserve guard."""
import os
import tempfile
import unittest

from degenbrain import quality as Q
from degenbrain.paper import Book, guarded_sell_wei, curve_sell
from degenbrain.config import load_risk
from degenbrain.store import Store

TH = 4_200_000_000_000_000_000
PH = TH * 2 // 5                       # 1.68 ETH phantom
SUP = 10 ** 27
K = PH * SUP
TOK = "0x" + "ab" * 20


def created(vq=PH, vt=SUP, th=TH):
    return {"id": 1, "kind": "created", "token": TOK, "block": 1,
            "payload": {"graduationThreshold": th, "vQuote": vq, "vToken": vt, "feeBps": 100, "creatorTaxBps": 200}}


def on_curve(vq):
    return vq, K // vq


def obs(kind, vq, vt, i=2, **extra):
    p = {"vQuote": vq, "vToken": vt}
    p.update(extra)
    if kind == "trade":
        p.setdefault("isBuy", True)
    return {"id": i, "kind": kind, "token": TOK, "block": 100 + i, "payload": p}


def tracker():
    t = Q.Tracker()
    t.observe(created())
    return t


class Rules(unittest.TestCase):
    def reason(self, o, t=None):
        t = t or tracker()
        return t.observe(o).reason

    def test_zero_negative_malformed(self):
        self.assertEqual(self.reason(obs("mark", PH, 0)), "nonpositive_vtoken")      # the CLOVER quote
        self.assertEqual(self.reason(obs("trade", PH, 0)), "nonpositive_vtoken")     # graduating trade, post-grad reserves
        self.assertEqual(self.reason(obs("mark", 0, SUP)), "nonpositive_vquote")
        self.assertEqual(self.reason(obs("mark", -5, SUP)), "nonpositive_vquote")
        self.assertEqual(self.reason(obs("trade", 5, -1)), "nonpositive_vtoken")
        self.assertEqual(self.reason(obs("mark", "1", SUP)), "malformed_reserves")
        self.assertEqual(self.reason({"id": 3, "kind": "mark", "token": TOK, "payload": {}}), "malformed_reserves")

    def test_supply_graduation_phantom_invariant(self):
        self.assertEqual(self.reason(obs("trade", PH - 1, SUP + 1)), "vtoken_above_supply")
        self.assertEqual(self.reason(obs("trade", *on_curve(PH * 4))), "graduation_state")   # vt = SUP/4 <= 2/7 SUP
        self.assertEqual(self.reason(obs("trade", PH - 10 ** 9, SUP - 5)), "quote_below_phantom")
        self.assertEqual(self.reason(obs("trade", 2 * PH, SUP // 3 * 2)), "curve_invariant_broken")

    def test_post_graduation_quote(self):
        t = tracker()
        t.observe({"id": 5, "kind": "graduated", "token": TOK, "payload": {}})
        self.assertEqual(t.observe(obs("trade", *on_curve(2 * PH), i=6)).reason, "post_graduation")
        self.assertEqual(t.observe(obs("mark", *on_curve(2 * PH), i=7)).reason, "post_graduation")

    def test_genuine_pump_of_trades_is_valid_true_negative(self):
        t = tracker()
        # price ~ vq^2: 1.1 -> 3.3 x phantom is a 9x pump, then a 5x dump; every state on the curve, below graduation (3.5x)
        for i, m in enumerate((11, 20, 33, 15, 11), 2):
            self.assertTrue(t.observe(obs("trade", *on_curve(PH * m // 10), i=i)).valid)
        last = t.tokens[TOK].last
        self.assertTrue(t.observe(obs("mark", *last, i=20)).valid)                   # mark == last trade: corroborated

    def test_isolated_mark_jump_true_positive(self):
        t = tracker()
        t.observe(obs("trade", *on_curve(2 * PH), i=2))
        self.assertEqual(t.observe(obs("mark", *on_curve(PH + PH // 50), i=3)).reason, "mark_jump_uncorroborated")
        self.assertEqual(t.observe(obs("mark", *on_curve(2 * PH + 10 ** 15), i=4)).reason, "mark_not_corroborated")
        # quarantined rows never move the validated state: the next consistent trade is judged against the trade at i=2
        self.assertEqual(t.tokens[TOK].last, on_curve(2 * PH))

    def test_non_pons_token_jump_guard_only(self):
        t = Q.Tracker()
        t.observe({"id": 1, "kind": "created", "token": TOK, "payload": {"symbol": "X"}})
        self.assertTrue(t.observe(obs("trade", 10 ** 18, 10 ** 27, i=2)).valid)
        self.assertTrue(t.observe(obs("mark", 11 * 10 ** 17, 10 ** 27, i=3)).valid)              # small move ok
        self.assertEqual(t.observe(obs("mark", 10 ** 19, 10 ** 26, i=4)).reason, "mark_jump_uncorroborated")

    def test_onchain_quote_sell_consistency_and_real_reserve_flag(self):
        vq, vt = on_curve(2 * PH)
        qty = 10 ** 24
        good = {"qty": str(qty), "quote_out_wei": str(qty * vq // (vt + qty)), "fee_wei": "0"}
        t = tracker()
        t.observe(obs("trade", vq, vt, i=2))
        self.assertTrue(t.observe(obs("mark", vq, vt, i=3, onchain_quote_sell=good)).valid)
        bad = dict(good, quote_out_wei=str(qty * vq // (vt + qty) + 10 ** 12))
        self.assertEqual(t.observe(obs("mark", vq, vt, i=4, onchain_quote_sell=bad)).reason, "onchain_quote_mismatch")
        big = 2 * SUP
        v = t.observe(obs("mark", vq, vt, i=5, onchain_quote_sell={"qty": str(big), "quote_out_wei": str(big * vq // (vt + big))}))
        self.assertTrue(v.valid)
        self.assertIn("quote_sell_exceeds_real_reserve", v.flags)

    def test_validate_is_pure(self):
        t = tracker()
        tq = t.tokens[TOK]
        before = (tq.last, tq.graduated, tq.k)
        o = obs("mark", PH, 0)
        self.assertEqual(Q.validate(o, tq).reason, Q.validate(o, tq).reason)
        self.assertEqual((tq.last, tq.graduated, tq.k), before)
        self.assertTrue(set(t.counts) <= set(Q.REASONS))


class Versioning(unittest.TestCase):
    def test_enforced_rule(self):
        self.assertFalse(Q.enforced(None, 5))
        self.assertFalse(Q.enforced(5, 5))
        self.assertTrue(Q.enforced(5, 6))
        self.assertFalse(Q.enforced(0, True))
        self.assertEqual(Q.version_for(None, 9), 0)
        self.assertEqual(Q.version_for(0, 9), 1)

    def test_parse_strict_and_activate_write_once(self):
        for bad in ('{"epoch": -1, "version": 1}', '{"epoch": 3, "version": 2}', '{"epoch": "3", "version": 1}', '[]'):
            with self.assertRaises(ValueError):
                Q.parse_epoch(bad)
        with tempfile.TemporaryDirectory() as d:
            st = Store(os.path.join(d, "degen.db"))
            for i in range(3):
                st.add_obs({"block": i, "log_index": 0, "kind": "trade", "token": TOK, "ts": i, "label": "NETWORK_OBSERVATION",
                            "recorded": False, "source": "t", "payload": {}})
            self.assertIsNone(Q.epoch_of(st))
            with self.assertRaises(ValueError):
                Q.activate(st, obs_id=1)                       # mid-stream refused without allow_mid_stream
            self.assertEqual(Q.activate(st), 3)
            self.assertEqual(Q.epoch_of(st), 3)
            with self.assertRaises(ValueError):
                Q.activate(st)
            st.close()


class PaperGuard(unittest.TestCase):
    RISK = load_risk()

    def test_guarded_sell(self):
        self.assertEqual(guarded_sell_wei(PH, 0, 10 ** 24, PH), (0, True))       # CLOVER: legacy curve_sell pays all of vq
        self.assertEqual(curve_sell(PH, 0, 10 ** 24), PH)
        vq, vt = on_curve(2 * PH)
        g = curve_sell(vq, vt, 10 ** 24)
        self.assertEqual(guarded_sell_wei(vq, vt, 10 ** 24, PH), (g, False))
        self.assertEqual(guarded_sell_wei(vq, vt, 3 * SUP, PH), (vq - PH, True))  # capped at the real reserve
        self.assertEqual(guarded_sell_wei(vq, vt, 10 ** 24, None), (g, False))

    def test_book_guard_only_when_quote_floor_set(self):
        vq, vt = on_curve(2 * PH)
        legacy, guarded = Book("c", self.RISK), Book("c", self.RISK)
        guarded.quote_floor = lambda tok: PH
        for b in (legacy, guarded):
            self.assertIsNotNone(b.buy(TOK, "T", 1_000_000, vq, vt, 1, 1, 1, fee_bps=300))
        self.assertEqual(legacy.mark(TOK, {TOK: (vq, vt)}), guarded.mark(TOK, {TOK: (vq, vt)}))
        self.assertGreater(legacy.mark(TOK, {TOK: (PH, 0)}), 1_000_000)          # the phantom: 1.68 ETH for a 1 ETH entry
        self.assertEqual(guarded.mark(TOK, {TOK: (PH, 0)}), 0)
        f_legacy, _ = legacy.sell(TOK, PH, 0)
        f_guard, closed = guarded.sell(TOK, PH, 0)
        self.assertGreater(f_legacy["pnl_micro"], 0)
        self.assertLess(f_guard["pnl_micro"], 0)
        self.assertTrue(f_guard["real_reserve_cap"])
        self.assertNotIn("real_reserve_cap", f_legacy)
        self.assertEqual(guarded.capped, 1)

    # Real STACKR state (production obs 3, token 0x2ddf...6f10): vQuote = phantom + 79,678,715,556,157 wei of real quote.
    STACKR = (1680079678715556157, 999952574442411522971040448)

    def test_cap_counts_own_buy_round_trip_matches_chain(self):
        """First v0/v1 divergence of the old guard (pnl -54 vs -782): an 840 µ paper buy sold back at the same observed state.
        On chain the buy would have booked its net quote into the curve, so the real reserve covers the round trip; the cap
        must not clip it to the observed 79 µ real reserve (paper must not be more pessimistic than the chain)."""
        vq, vt = self.STACKR
        legacy, guarded = Book("c", self.RISK), Book("c", self.RISK)
        guarded.quote_floor = lambda tok: PH
        for b in (legacy, guarded):
            self.assertIsNotNone(b.buy(TOK, "STACKR", 840, vq, vt, 1, 1, 2, fee_bps=200))
        p = guarded.positions[TOK]
        net_wei = 840 * 10_000 // 10_200 * 10 ** 12                     # 823 µ booked into the curve, the 17 µ fee is not
        self.assertEqual(guarded._own_net_wei(p), net_wei)
        chain_gross = curve_sell(vq + net_wei, vt - p.qty, p.qty)        # the chain's state had the paper buy been real
        self.assertLessEqual(chain_gross, vq + net_wei - PH)             # no underflow of the real reserve: the chain pays
        f_legacy, _ = legacy.sell(TOK, vq, vt)
        f_guard, _ = guarded.sell(TOK, vq, vt)
        self.assertEqual(f_guard["pnl_micro"], f_legacy["pnl_micro"])
        self.assertEqual(f_guard["pnl_micro"], -54)
        self.assertNotIn("real_reserve_cap", f_guard)
        self.assertEqual(guarded.capped, 0)

    def test_cap_excludes_own_buy_fee(self):
        """When the cap binds it equals observed real reserve + the position's NET quote (fee excluded), for v1 and v2 positions."""
        b = Book("c", self.RISK)
        b.quote_floor = lambda tok: PH
        vq, vt = self.STACKR
        self.assertIsNotNone(b.buy(TOK, "STACKR", 840, vq, vt, 1, 1, 2, fee_bps=200))
        p = b.positions[TOK]
        real = vq - PH
        gross, capped = b._gross_wei(TOK, PH + real, 1, p.qty, p)         # drained curve: formula pays ~all of vq
        self.assertTrue(capped)
        self.assertEqual(gross, real + 823 * 10 ** 12)
        p.version = 2                                                     # v2 buy: fee off the input, X - X*r//1e4
        self.assertEqual(b._own_net_wei(p), 840 * 10 ** 12 - 840 * 10 ** 12 * 200 // 10_000)


if __name__ == "__main__":
    unittest.main()
