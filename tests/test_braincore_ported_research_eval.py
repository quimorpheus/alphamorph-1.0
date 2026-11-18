"""PORTED from the private test-suite (release-a-rc2 tests/test_research_eval.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from degenbrain import research_eval as R
from degenbrain.store import Store, canon

VQ0, VT0 = 40 * 10 ** 18, 10 ** 27


WEI = 10 ** 12


class Risk:
    fee_bps, gas_micro = 200, 10
    initial_equity_micro, per_token_bps, depth_order_bps, depth_impact_bps, min_order_micro = 1_000_000_000, 200, 100, 500, 100


class Curve:
    """Writes created/trade observations of ONE token with exact constant-product reserves into a Store."""
    def __init__(self, store, token="0xTOK", fee=None, block=1000):
        self.s, self.token, self.block, self.n = store, token, block, 0
        self.vq, self.vt = VQ0, VT0
        self.ts = 1_700_000_000
        p = {"symbol": "T", "name": "t", "virtualQuote": VQ0}
        if fee is not None:
            p.update(feeBps=fee[0], creatorTaxBps=fee[1])
        self.created = self._add("created", p)

    def _add(self, kind, payload, dblock=1, block=None):
        self.n += 1
        self.block = block if block is not None else self.block + dblock
        self.ts += 1
        return self.s.add_obs({"block": self.block, "log_index": self.n, "kind": kind, "token": self.token, "ts": self.ts,
                               "label": "NETWORK_OBSERVATION", "recorded": False, "source": "t", "tx": None,
                               "block_hash": None, "payload": payload})

    def buy(self, amt_wei, dblock=1):
        out = self.vt - -(-self.vq * self.vt // (self.vq + amt_wei))
        self.vq, self.vt = self.vq + amt_wei, self.vt - out
        return self._add("trade", {"isBuy": True, "quoteAmt": amt_wei, "tokens": 0, "fee": 0, "vQuote": self.vq, "vToken": self.vt}, dblock)

    def sell(self, tokens, dblock=1):
        g = self.vq - -(-self.vq * self.vt // (self.vt + tokens))
        self.vq, self.vt = self.vq - g, self.vt + tokens
        return self._add("trade", {"isBuy": False, "quoteAmt": g, "tokens": 0, "fee": 0, "vQuote": self.vq, "vToken": self.vt}, dblock)

    def graduate(self):
        return self._add("graduated", {})


def expect_ret(vq, vt, later_res, fee_bps, size=None, gas=10):
    """Independent re-derivation (no helper from paper.py)."""
    size = size if size is not None else R.research_size(vq, vt, Risk)
    net = size * 10000 // (10000 + fee_bps)
    nw = net * WEI
    qty = vt - -(-vq * vt // (vq + nw))
    cost = size + gas
    lq, lt = later_res
    gross = (lq - -(-lq * lt // (lt + qty))) // WEI
    fee = gross * fee_bps // 10000
    return (gross - fee - gas - cost) * 1_000_000 // cost


def ctl(store, policy, token, obs_id, action, gen=1, lat=100, cost=20, reason="model_decision", label="NETWORK_OBSERVATION"):
    it = {"intent": "%d:%s" % (obs_id, policy), "policy": policy, "token": token, "obs_id": obs_id, "block": 0, "ts": 1.0,
          "gen": gen, "mode": "genuine", "recorded": False, "data_label": label,
          "result": {"decision": {"action": action, "size_micro": 1000 if action == "enter" else 0,
                                  "rationale": "momentum" if action == "enter" else "hold"},
                     "reason": reason, "evidence": {"latency_ms": lat, "buyer_cost_micro": cost}}}
    store.add_control(obs_id, "model_apply", canon(it))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "r.db"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def rows(self):
        return {(r["policy"], r["obs_id"]): r for r in R.load_rows(self.store)}


class Maths(Base):
    def test_take_profit_on_synthetic_curve_matches_independent_formula(self):
        c = Curve(self.store)
        c.buy(10 ** 18)
        dec = c.buy(10 ** 18)                                       # decision observation: entry quote = THESE reserves
        entry = (c.vq, c.vt)
        path = []
        for amt in (3 * 10 ** 18, 5 * 10 ** 18, 10 ** 19, 10 ** 19):    # pump
            path.append((c.buy(amt), (c.vq, c.vt)))
        ctl(self.store, "m1", c.token, dec, "enter")
        R.run(self.store, Risk)
        r = self.rows()[("m1", dec)]
        self.assertEqual((r["status"], r["exit_reason"], r["label"]), ("resolved", "take_profit", "RESEARCH_HYPOTHETICAL"))
        first = next((oid, res) for oid, res in path if expect_ret(entry[0], entry[1], res, 200) >= 60000)
        self.assertEqual(r["exit_obs_id"], first[0])                  # exits at the FIRST breach, not the end of the pump
        self.assertLess(first[0], path[-1][0])
        self.assertEqual(r["ret_ppm"], expect_ret(entry[0], entry[1], first[1], 200))
        self.assertGreaterEqual(r["ret_ppm"], R.TAKE_PROFIT_BPS * 100)

    def test_stop_loss_and_per_token_fee(self):
        c = Curve(self.store, fee=(100, 50))                        # 150 bps total, not the legacy 200
        c.buy(2 * 10 ** 18)
        dec = c.buy(10 ** 18)
        entry = (c.vq, c.vt)
        c.sell(c.vt // 400 * 0 + 6 * 10 ** 24)
        c.sell(2 * 10 ** 25)
        last = c.sell(3 * 10 ** 25)
        ctl(self.store, "m1", c.token, dec, "hold")
        R.run(self.store, Risk)
        r = self.rows()[("m1", dec)]
        self.assertEqual((r["status"], r["exit_reason"], r["fee_bps"]), ("resolved", "stop_loss", 150))
        self.assertLessEqual(r["ret_ppm"], -R.STOP_BPS * 100)
        # the stop fires at the FIRST observation that breaches -400 bps, with that observation's reserves
        self.assertLessEqual(r["exit_obs_id"], last)
        self.assertEqual(r["action"], "hold")

    def test_max_hold_and_pending_and_graduation(self):
        c = Curve(self.store, fee=(5, 0))                          # low fee so that a flat token does not stop out
        dec = c.buy(10 ** 18)
        c.buy(10 ** 15)                                             # flat: no exit
        ctl(self.store, "m1", c.token, dec, "enter")
        R.run(self.store, Risk)
        self.assertEqual(self.rows()[("m1", dec)]["status"], "pending")     # censored, not scored
        self.assertIsNone(self.rows()[("m1", dec)]["ret_ppm"])
        c.buy(10 ** 15, dblock=250)                                 # past 200 blocks
        R.run(self.store, Risk)
        r = self.rows()[("m1", dec)]
        self.assertEqual((r["status"], r["exit_reason"]), ("resolved", "max_hold"))
        self.assertGreaterEqual(r["hold_blocks"], 200)
        c2 = Curve(self.store, token="0xG", fee=(5, 0))
        d2 = c2.buy(10 ** 18)
        c2.graduate()
        ctl(self.store, "m1", "0xG", d2, "enter")
        R.run(self.store, Risk)
        self.assertEqual(self.rows()[("m1", d2)]["exit_reason"], "graduation_unquoted")

    def test_stats_ci_quantiles(self):
        m = R.mean_ci([1, 2, 3, 4, 5, 6], ["a", "b", "c", "d", "e", "f"])
        self.assertAlmostEqual(m["mean"], 3.5, 1)
        self.assertAlmostEqual(m["se"], 0.8, 1)                     # sd 1.87 / sqrt(6) = 0.76
        self.assertTrue(m["ci95"][0] < 3.5 < m["ci95"][1])
        self.assertIsNone(R.mean_ci([5], ["a"])["ci95"])
        self.assertEqual(R.mean_ci([], [])["n"], 0)
        self.assertEqual(R.quantile([1, 2, 3, 4, 5], 0.5), 3)
        self.assertEqual(R.worst_decile_mean(list(range(-10, 90))), -5.5)

    def test_clustering_widens_ci(self):
        xs = [100, 100, 100, 100, -100, -100, -100, -100]
        indep = R.mean_ci(xs)
        clus = R.mean_ci(xs, ["a"] * 4 + ["b"] * 4)
        self.assertGreater(clus["se"], indep["se"])


class NoLeakage(Base):
    def _scenario(self, store, tail):
        c = Curve(store)
        for i in range(4):
            c.buy(10 ** 18 + i)
        dec = c.buy(10 ** 18)
        for amt in tail:
            c.buy(amt)
        return c, dec

    def test_outcome_depends_only_on_decision_obs_and_later_rows(self):
        c, dec = self._scenario(self.store, [3 * 10 ** 18, 5 * 10 ** 18, 10 ** 19, 10 ** 19])
        ctl(self.store, "m1", c.token, dec, "enter")
        R.run(self.store, Risk)
        base = self.rows()[("m1", dec)]
        # (a) rewrite EVERY observation strictly before the decision (reserves, flags): outcome must not move
        with self.store.lock:
            for r in self.store.db.execute("SELECT id,payload FROM observations WHERE id<? AND kind='trade'", (dec,)).fetchall():
                p = json.loads(r["payload"])
                p["vQuote"], p["vToken"], p["isBuy"] = p["vQuote"] // 3, p["vToken"] * 2, False
                self.store.db.execute("UPDATE observations SET payload=? WHERE id=?", (canon(p), r["id"]))
            self.store.db.execute("DELETE FROM research_outcomes")
        R.run(self.store, Risk)
        again = self.rows()[("m1", dec)]
        for k in ("status", "ret_ppm", "exit_reason", "exit_obs_id", "hold_blocks", "size_micro"):
            self.assertEqual(base[k], again[k], k)
        # (b) sanity: rewriting rows AFTER the decision does move it (the walk does read later rows)
        with self.store.lock:
            self.store.db.execute("DELETE FROM observations WHERE id>?", (dec,))
            self.store.db.execute("DELETE FROM research_outcomes")
        R.run(self.store, Risk)
        self.assertEqual(self.rows()[("m1", dec)]["status"], "pending")

    def test_walk_query_never_selects_rows_at_or_before_decision(self):
        c, dec = self._scenario(self.store, [10 ** 18] * 3)
        ctl(self.store, "m1", c.token, dec, "enter")
        seen = []
        self.store.db.set_trace_callback(seen.append)
        R.run(self.store, Risk)
        self.store.db.set_trace_callback(None)
        walk = [q for q in seen if "FROM observations" in q and "token=" in q.replace(" ", "") and "kind IN" in q]
        self.assertTrue(walk)
        for q in walk:
            self.assertIn("id>%d" % dec, q.replace(" ", ""))                 # strictly later rows only
        # and the guard inside the pure function: rows at/before the decision id are ignored even if passed in
        later = [{"id": dec - 1, "block": 1, "kind": "trade", "payload": {"vQuote": 10 ** 30, "vToken": 1}}]
        out = R.hypothetical_outcome({"vQuote": VQ0, "vToken": VT0, "block": 5}, later, 200, 10, 20000, None, decision_id=dec)
        self.assertEqual(out["status"], "pending")

    def test_evaluator_features_equal_decision_time_values(self):
        c = Curve(self.store)
        for _ in range(5):
            c.buy(10 ** 18)
        c.sell(10 ** 24)
        dec = c.buy(10 ** 18)
        for _ in range(6):
            c.sell(10 ** 24)                       # later sells must not change buy_pct at the decision
        ctl(self.store, "m1", c.token, dec, "enter")
        R.run(self.store, Risk)
        r = self.rows()[("m1", dec)]
        self.assertEqual((r["trades"], r["buy_pct"]), (7, 85))     # 7 trades up to and including the decision; last 7 -> 6 buys


def rr(policy, action, ret, tok, k=None):
    return {"k": k or "%s:%s:%d" % (policy, tok, hash(tok) % 999), "policy": policy, "token": tok, "action": action,
            "status": "resolved", "ret_ppm": ret, "cost_micro": 20, "latency_ms": 100}


class Fairness(unittest.TestCase):
    def cohort(self, market, rule, n=60, policy="m"):
        """market: ret per token (same cohort for every model); rule: token index -> 'enter'/'hold'."""
        return [rr(policy, rule(i), market(i), "t%d" % i) for i in range(n)]

    def test_hold_in_bad_market_is_not_penalised(self):
        bad = lambda i: -60000 - (i % 5) * 1000                   # every token loses ~6%
        holder = R.score_model(self.cohort(bad, lambda i: "hold", policy="h"), 1000)
        trader = R.score_model(self.cohort(bad, lambda i: "enter", policy="e"), 1000)
        self.assertEqual(holder["policy_value_ppm"]["mean"], 0)
        self.assertLess(trader["policy_value_ppm"]["mean"], -50000)
        self.assertGreater(holder["cost_adjusted_value_ppm"], trader["cost_adjusted_value_ppm"])
        self.assertGreater(holder["abstention"]["avoided_loss_ppm"], 50000)
        self.assertEqual(holder["abstention"]["missed_gain_ppm"], 0.0)
        self.assertTrue(holder["inactive"])                       # reported, but it is only a flag...
        self.assertGreaterEqual(holder["cost_adjusted_value_ppm"], -1000 * holder["inference_cost_per_decision_micro"])  # ...no penalty

    def test_selective_model_beats_indiscriminate_and_selection_quality_is_positive(self):
        mkt = lambda i: 80000 if i % 2 == 0 else -80000
        sel = R.score_model(self.cohort(mkt, lambda i: "enter" if i % 2 == 0 else "hold", policy="s"))
        allin = R.score_model(self.cohort(mkt, lambda i: "enter", policy="a"))
        self.assertGreater(sel["selection_quality_ppm"]["diff"], 100000)
        self.assertGreater(sel["policy_value_ppm"]["mean"], allin["policy_value_ppm"]["mean"])
        self.assertGreater(sel["abstention"]["avoided_loss_ppm"], 0)
        self.assertIsNone(allin["selection_quality_ppm"]["diff"])   # nothing to compare against

    def test_activity_is_not_rewarded(self):
        """Adding losing entries only ever lowers the value; no term grows with the number of entries."""
        base = [rr("m", "hold", 0, "h%d" % i) for i in range(40)]
        prev = R.score_model(base)["policy_value_ppm"]["mean"]
        for extra in (5, 20, 60):
            rows = base + [rr("m", "enter", -30000, "e%d" % i) for i in range(extra)]
            v = R.score_model(rows)["policy_value_ppm"]["mean"]
            self.assertLess(v, prev)
            prev = v
        # a winning entry is rewarded exactly by what it earned (per-decision average), nothing more
        win = R.score_model(base + [rr("m", "enter", 50000, "w")])["policy_value_ppm"]["mean"]
        self.assertAlmostEqual(win, 50000 / 41, 0)
        # more decisions of the same quality do not raise the mean
        a = R.score_model([rr("m", "enter", 1000, "x%d" % i) for i in range(10)])["policy_value_ppm"]["mean"]
        b = R.score_model([rr("m", "enter", 1000, "x%d" % i) for i in range(100)])["policy_value_ppm"]["mean"]
        self.assertEqual(a, b)

    def test_inactive_flag_needs_30_evaluated_decisions_and_all_holds(self):
        self.assertFalse(R.score_model([rr("m", "hold", 0, "t%d" % i) for i in range(29)])["inactive"])
        self.assertTrue(R.score_model([rr("m", "hold", 0, "t%d" % i) for i in range(30)])["inactive"])
        mixed = [rr("m", "hold", 0, "t%d" % i) for i in range(40)] + [rr("m", "enter", 10, "e")]
        self.assertFalse(R.score_model(mixed)["inactive"])
        pend = [rr("m", "hold", 0, "t%d" % i) for i in range(29)] + [dict(rr("m", "hold", None, "p"), status="pending")]
        self.assertFalse(R.score_model(pend)["inactive"])           # pending decisions are not evaluated decisions

    def test_latency_cost_worst_decile_and_calibration(self):
        rows = [dict(rr("m", "enter" if i % 2 else "hold", (i - 50) * 1000, "t%d" % i), latency_ms=100 + i, cost_micro=10 + i % 3)
                for i in range(100)]
        s = R.score_model(rows)
        self.assertEqual(s["latency_ms"]["p50"], 149.5)
        self.assertAlmostEqual(s["latency_ms"]["p90"], 189.1, 1)
        self.assertAlmostEqual(s["inference_cost_per_decision_micro"], 10.99, 2)
        pv = sorted((i - 50) * 1000 if i % 2 else 0 for i in range(100))
        self.assertEqual(s["worst_decile_ppm"]["all_decisions"], round(sum(pv[:10]) / 10, 1))
        self.assertLessEqual(s["worst_decile_ppm"]["enter"], -40000)
        self.assertIsNotNone(s["calibration"]["enter_win_rate"])
        self.assertEqual(s["label"], "RESEARCH_HYPOTHETICAL")
        json.dumps(s)


class Persistence(Base):
    def test_migration_additive_idempotent_and_repeat_evaluation_counts_once(self):
        with self.store.lock:
            n0 = {r[0] for r in self.store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        R.migrate(self.store)
        R.migrate(self.store)
        with self.store.lock:
            n1 = {r[0] for r in self.store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(n1 - n0, {"research_outcomes", "research_scores"})
        c = Curve(self.store)
        dec = c.buy(10 ** 18)
        c.buy(10 ** 19)
        c.buy(10 ** 19)
        c.buy(10 ** 19)
        for _ in range(3):
            ctl(self.store, "m1", c.token, dec, "enter")            # same decision recorded/evaluated repeatedly
            R.run(self.store, Risk)
        self.assertEqual(len(R.load_rows(self.store)), 1)
        self.assertEqual(R.stored_scores(self.store)["m1"]["n_evaluated"], 1)

    def test_failed_calls_and_synthetic_data_are_not_decisions(self):
        c = Curve(self.store)
        dec = c.buy(10 ** 18)
        ctl(self.store, "m1", c.token, dec, "hold", reason="inference_failed")
        ctl(self.store, "m2", c.token, dec, "hold", label="SYNTHETIC_TEST")
        self.assertEqual(R.collect_decisions(self.store), [])
        self.assertEqual(len(R.collect_decisions(self.store, allow_synthetic=True)), 1)

    def test_never_touches_observations_books_or_controls(self):
        c = Curve(self.store)
        dec = c.buy(10 ** 18)
        c.buy(10 ** 19)
        ctl(self.store, "m1", c.token, dec, "enter")
        snap = lambda: [self.store.db.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in
                        ("observations", "controls", "ledger", "events", "meta")]
        before = snap()
        R.run(self.store, Risk)
        self.assertEqual(before, snap())


if __name__ == "__main__":
    unittest.main()
