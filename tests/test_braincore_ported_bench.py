"""PORTED from the private test-suite (release-a-rc2 tests/test_bench.py); R2 overlay test file.

Only the harness changed: the private brain.Engine / benchmark.run_fixture are replaced by
degenbrain.braincore.fixture.run_fixture (ObservationHost instead of Engine; acceptance-checked to give identical
circuit hash chains), brain.SyntheticFeed by its verbatim copy degenbrain.braincore.feed.SyntheticFeed, and the
temporary-directory helper uses the system default location. Test bodies and assertions are verbatim. Tests that need
the private engine, store-backed engine replay, hosted inference, the HTTP server or the diagnose CLI were not ported
(listed in the R2 provenance record)."""
import ast
import json
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from degenbrain import bench_stats as ST
from degenbrain.store import Store, canon

ROOT = Path(__file__).resolve().parent.parent


VQ0, VT0 = 40 * 10 ** 18, 10 ** 27


class Gen:
    """Sequential synthetic tokens on exact constant-product curves. 'good' tokens pump after 8 early buys, 'bad' tokens are
    sold down. Every token has the SAME early shape (buy_pct 100 for 8 trades) so the frozen rule enters both kinds."""

    def __init__(self, store, n_tokens, seed=1, kinds="mixed", fee=None):
        self.s, self.rng, self.block, self.ts, self.n = store, random.Random(seed), 1000, 1_700_000_000, 0
        self.tokens = []          # [{token, kind, opps:[(obs, trade_idx)]}]
        for i in range(n_tokens):
            kind = {"mixed": "good" if self.rng.random() < 0.5 else "bad", "bad": "bad", "good": "good"}[kinds]
            self._token("0xT%03d" % i, kind, fee)

    def _add(self, tok, kind, payload, dblock=1):
        self.n += 1
        self.block += dblock
        self.ts += 3
        return self.s.add_obs({"block": self.block, "log_index": self.n, "kind": kind, "token": tok, "ts": self.ts,
                               "label": "NETWORK_OBSERVATION", "recorded": False, "source": "t", "tx": None,
                               "block_hash": None, "payload": payload})

    def _token(self, tok, kind, fee):
        p = {"symbol": "T", "name": "t", "virtualQuote": VQ0}
        if fee is not None:
            p.update(feeBps=fee[0], creatorTaxBps=fee[1])
        self._add(tok, "created", p, 3)
        st = {"vq": VQ0, "vt": VT0, "idx": 0}
        rec = {"token": tok, "kind": kind, "opps": []}

        def buy(amt):
            out = st["vt"] - -(-st["vq"] * st["vt"] // (st["vq"] + amt))
            st["vq"], st["vt"] = st["vq"] + amt, st["vt"] - out
            st["idx"] += 1
            return self._add(tok, "trade", {"isBuy": True, "quoteAmt": amt, "tokens": 0, "fee": 0, "vQuote": st["vq"],
                                            "vToken": st["vt"], "trader": "0xb%d" % (st["idx"] % 7)}, self.rng.randint(1, 2))

        def sell(g):
            nvq = st["vq"] - g
            nvt = -(-st["vq"] * st["vt"] // nvq)
            st["vq"], st["vt"] = nvq, nvt
            st["idx"] += 1
            return self._add(tok, "trade", {"isBuy": False, "quoteAmt": g, "tokens": 0, "fee": 0, "vQuote": st["vq"],
                                            "vToken": st["vt"], "trader": "0xs%d" % (st["idx"] % 7)}, self.rng.randint(1, 2))
        for _ in range(8):
            oid = buy(int(3e17 * self.rng.uniform(0.8, 1.2)))
            rec["opps"].append((oid, st["idx"]))
        scale = self.rng.uniform(0.9, 1.6)
        for _ in range(5):
            if kind == "good":
                buy(int(1.5e18 * scale))
            else:
                sell(int(0.7e18 * scale))
        self._add(tok, "mark", {"vQuote": st["vq"], "vToken": st["vt"]}, 260)     # pushes the stream past max-hold for open walks
        self.tokens.append(rec)


def ctl(store, policy, token, obs_id, action, cost=50, gen=1):
    it = {"intent": "%d:%s" % (obs_id, policy), "policy": policy, "token": token, "obs_id": obs_id, "block": 0, "ts": 1.0,
          "gen": gen, "mode": "genuine", "recorded": False, "data_label": "NETWORK_OBSERVATION",
          "result": {"decision": {"action": action, "size_micro": 1000 if action == "enter" else 0, "rationale": "x"},
                     "reason": "model_decision", "evidence": {"latency_ms": 10, "buyer_cost_micro": cost}}}
    store.add_control(obs_id, "model_apply", canon(it))


class TestStats(unittest.TestCase):
    def test_student_t_tail_and_quantile(self):
        self.assertAlmostEqual(ST.t_sf(0.0, 7), 0.5, places=9)
        self.assertAlmostEqual(ST.t_sf(2.228139, 10), 0.025, places=4)       # textbook t(10) 97.5% quantile
        self.assertAlmostEqual(ST.t_upper(0.025, 10), 2.228139, places=4)
        self.assertAlmostEqual(ST.t_upper(0.05, 4), 2.131847, places=4)

    def test_no_ci_below_five_clusters_and_duplicates_do_not_inflate(self):
        xs, gs = [1.0, 2.0, 3.0, 4.0], ["a", "b", "c", "d"]
        r = ST.mean_test(xs, gs)
        self.assertIsNone(r["ci"])
        self.assertIsNone(r["p_one_sided"])
        self.assertEqual(r["ci_reason"], "clusters<5")
        xs, gs = [1.0, 2.0, 3.0, 4.0, 5.5, 2.2], list("abcdef")
        one = ST.mean_test(xs, gs)
        twice = ST.mean_test(xs + xs, gs + gs)                  # the SAME data presented twice
        self.assertEqual(one["n_clusters"], twice["n_clusters"])
        self.assertAlmostEqual(one["se"], twice["se"], places=12)
        self.assertAlmostEqual(one["p_one_sided"], twice["p_one_sided"], places=12)
        self.assertAlmostEqual(one["ess"], twice["ess"], places=12)
        iid = ST.mean_test(xs + xs, list(range(12)))            # an (invalid) iid treatment WOULD inflate: this is what we avoid
        self.assertLess(iid["p_one_sided"], one["p_one_sided"])

    def test_ess_counts_clusters_not_rows(self):
        self.assertAlmostEqual(ST.kish_ess([5, 5, 5, 5]), 4.0)
        self.assertLess(ST.kish_ess([97, 1, 1, 1]), 1.1)

    def test_holm_and_bonferroni(self):
        adj, bonf = ST.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": None}, 3)
        self.assertAlmostEqual(adj["a"], 0.03)                 # 3 * .01
        self.assertAlmostEqual(adj["c"], 0.06)                 # max(.03, 2 * .03)
        self.assertAlmostEqual(adj["b"], 0.06)                 # monotone: max(prev, 1 * .04)
        self.assertIsNone(adj["d"])
        self.assertAlmostEqual(bonf["b"], 0.12)
        a2, _ = ST.holm({"a": 0.01}, 10)
        self.assertAlmostEqual(a2["a"], 0.1)                    # m_eff larger than the tested count stays conservative

    def test_drawdown_and_overlap_collapse(self):
        self.assertEqual(ST.max_drawdown([10, -30, 5, -10, 40], 100), (35, 35 * 1_000_000 // 110))
        tr = [{"token": "A", "entry_obs": 1, "exit_obs": 10}, {"token": "A", "entry_obs": 5, "exit_obs": 12},
              {"token": "A", "entry_obs": 11, "exit_obs": 20}, {"token": "B", "entry_obs": 2, "exit_obs": 3}]
        kept, dropped = ST.collapse_overlaps(tr)
        self.assertEqual((len(kept), dropped), (3, 1))


def weights_hash_of(c):
    from degenbrain.circuits.model import weights_hash
    return weights_hash(c.weights)


if __name__ == "__main__":
    unittest.main()
