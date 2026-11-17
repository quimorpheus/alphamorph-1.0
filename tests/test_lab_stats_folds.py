"""Lab statistics and folds: token clustering (duplicated data does not inflate evidence), paired differences, Holm,
half-split, concentration, MDE; chronological folds with purge/embargo; TEST refusal + frozen manifest + one-shot log."""
import os
import random
import tempfile
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import evaluate as E
from degenbrain.lab import features as F
from degenbrain.lab import folds as FO
from degenbrain.lab import genome as G
from degenbrain.lab import stats as S
from degenbrain.lab import synth


class TestStats(unittest.TestCase):
    def test_clustered_basic(self):
        rng = random.Random(1)
        pairs = [("t%d" % (i % 40), rng.gauss(1.0, 2.0)) for i in range(400)]
        c = S.clustered(pairs)
        self.assertEqual((c["n"], c["k"]), (400, 40))
        self.assertLess(c["ci95"][0], c["mean"])
        self.assertLess(c["lcb95"], c["mean"])
        self.assertGreater(c["lcb95"], c["ci95"][0])

    def test_duplicated_rows_do_not_inflate_evidence(self):
        rng = random.Random(2)
        pairs = [("t%d" % (i % 30), rng.gauss(0.2, 1.0)) for i in range(300)]
        a = S.clustered(pairs)
        b = S.clustered(pairs * 2)
        c = S.clustered(pairs * 5)
        self.assertAlmostEqual(a["mean"], b["mean"], places=12)
        self.assertAlmostEqual(a["se"], b["se"], places=12)
        self.assertAlmostEqual(a["se"], c["se"], places=12)
        self.assertAlmostEqual(a["lcb95"], c["lcb95"], places=12)
        # naive iid SE would shrink by sqrt(5): clustering does not
        self.assertEqual(a["k"], c["k"])

    def test_duplicated_stream_does_not_inflate_evidence(self):
        s1, _ = synth.make_world("planted", n_tokens=80, span_s=6 * 3600, seed=9)
        s2, _ = synth.make_world("planted", n_tokens=80, span_s=6 * 3600, seed=9, dup=True)
        out = []
        for s in (s1, s2):
            ds = F.build(s)
            ev = E.Evaluator(ds, C.default())
            r = ev.evaluate(G.make([], time_s=60), list(range(len(ds.opps))))
            out.append((len(ds.opps), S.clustered(r.entry_rets_bps())))
        self.assertGreater(len(s2), 1.8 * len(s1))
        self.assertLessEqual(out[1][0], out[0][0] * 1.1)                 # opportunity sampling: no doubling
        self.assertEqual(out[0][1]["k"], out[1][1]["k"])
        self.assertGreater(out[1][1]["se"], 0.8 * out[0][1]["se"])         # no sqrt(2) shrink of the SE

    def test_paired_requires_identical_opportunities(self):
        a = [(i, "t%d" % (i % 5), 1.0) for i in range(20)]
        b = [(i, "t%d" % (i % 5), 0.5) for i in range(20)]
        d = S.paired(a, b)
        self.assertAlmostEqual(d["mean"], 0.5)
        with self.assertRaises(ValueError):
            S.paired(a, b[:-1])

    def test_holm(self):
        h = S.holm({"a": 0.001, "b": 0.02, "c": 0.04, "d": 0.5}, alpha=0.05)
        self.assertTrue(h["a"]["reject"])
        self.assertFalse(h["b"]["reject"])            # 0.02 > 0.05/3
        self.assertFalse(h["c"]["reject"])
        self.assertAlmostEqual(h["a"]["p_holm"], 0.004)
        self.assertAlmostEqual(h["b"]["p_holm"], 0.06)
        self.assertGreaterEqual(h["c"]["p_holm"], h["b"]["p_holm"])

    def test_half_split_and_concentration(self):
        tr = [(t, "t%d" % (t % 10), 1.0 if t < 50 else -1.0) for t in range(100)]
        hs = S.half_split(tr)
        self.assertFalse(hs["same_sign"])
        conc = S.concentration([("a", 100.0), ("b", 1.0), ("c", 1.0)])
        self.assertFalse(conc["ok"])
        conc2 = S.concentration([("t%d" % i, 1.0) for i in range(10)])
        self.assertTrue(conc2["ok"])

    def test_mde_and_power(self):
        self.assertAlmostEqual(S.norm_ppf(0.975), 1.959964, places=5)
        m1 = S.mde(10.0)
        m12 = S.mde(10.0, n_tests=12)
        self.assertGreater(m12, m1)
        self.assertAlmostEqual(S.power_at(m1, 10.0), 0.8, places=3)
        self.assertAlmostEqual(S.fold_se([1.0, 2.0, 3.0]), (1.0 / 3) ** 0.5)


class TestFolds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s, _ = synth.make_world("planted", n_tokens=120, span_s=86400, seed=4)
        cls.ds = F.build(s)

    def test_walk_forward_purge_embargo(self):
        fl, hold = FO.walk_forward(self.ds, n_segments=5, max_horizon_s=1800, max_latency_s=15)
        gap = FO.required_gap_s(1800, 15)
        self.assertGreaterEqual(gap, 1800 + FO.EMBARGO_S)
        self.assertEqual(len(fl), 3)
        for tr, va in fl:
            self.assertEqual((tr.role, va.role), ("DEV_TRAIN", "DEV_VALIDATE"))
            if tr.idxs and va.idxs:
                self.assertLessEqual(max(self.ds.opps[i]["ts"] for i in tr.idxs) + gap,
                                     min(self.ds.opps[i]["ts"] for i in va.idxs))
        last_val = fl[-1][1]
        self.assertLessEqual(max(self.ds.opps[i]["ts"] for i in last_val.idxs) + gap,
                             min(self.ds.opps[i]["ts"] for i in hold.idxs))
        self.assertTrue(set(hold.idxs).isdisjoint(FO.validation_union(fl)))
        with self.assertRaises(ValueError):
            FO.walk_forward(self.ds, gap_s=600, max_horizon_s=1800)

    def test_test_window_refusal_and_manifest(self):
        ev = E.Evaluator(self.ds, C.default())
        idx = list(range(len(self.ds.opps)))
        test_w = FO.Window("TEST", 0, 10 ** 10, idx)
        g = B.b1()
        with self.assertRaises(FO.RefusedError):
            ev.evaluate(g, idx, window=test_w)                         # no manifest
        m = FO.make_manifest([g, B.B0], "2026-11-20T00:00:00Z", "deadbeef", C.default().hash(),
                             "lab-minimal-v1", "protocol text")
        FO.verify_manifest(m)
        ev_m = E.Evaluator(self.ds, C.default(), manifest=m)
        ev_m.evaluate(g, idx, window=test_w)                           # frozen genome: allowed
        other = G.make([G.cond("trades", ">=", 7)], time_s=21)
        with self.assertRaises(FO.RefusedError):
            ev_m.evaluate(other, idx, window=test_w)                   # not in manifest
        bad = dict(m)
        bad["genome_hashes"] = sorted(bad["genome_hashes"] + [G.genome_hash(other)])
        with self.assertRaises(FO.RefusedError):
            FO.verify_manifest(bad)                                    # tampered after freeze
        ev_bad = E.Evaluator(self.ds, C.default(), manifest=bad)
        with self.assertRaises(FO.RefusedError):
            ev_bad.evaluate(other, idx, window=test_w)
        # DEV windows never need a manifest
        ev.evaluate(other, idx, window=FO.Window("DEV_VALIDATE", 0, 10 ** 10, idx))

    def test_one_shot_test_log(self):
        m = FO.make_manifest([B.b1()], "t", "sha", "c", "v", "p")
        d = tempfile.mkdtemp()
        log = FO.TestRunLog(os.path.join(d, "test_runs.jsonl"))
        log.begin(m, "datahash")
        with self.assertRaises(FO.RefusedError):
            log.begin(m, "datahash")
        rec = log.begin(m, "datahash", deviation="bugfix: labelled deviation")
        self.assertEqual(rec["run_no"], 2)


if __name__ == "__main__":
    unittest.main()
