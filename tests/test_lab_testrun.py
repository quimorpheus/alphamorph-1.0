"""EXP-TI-1 TEST runner (degenbrain/lab/testrun.py): manifest roles, refusal when the code's cost model / validator differ
from the frozen manifest, refusal when the snapshot cannot close every TEST position, one-shot log, and the
pre-registered verdict on a synthetic null world (must not be IMPROVEMENT_SUPPORTED)."""
import json
import os
import tempfile
import unittest

from degenbrain.lab import baselines as B
from degenbrain.lab import costs as C
from degenbrain.lab import folds as FO
from degenbrain.lab import genome as G
from degenbrain.lab import synth
from degenbrain.lab import testrun as T
from degenbrain.lab.validity import default as default_validity

from tests.support.fixtures_lab_evolution import write_db


def roles_spec():
    comps = B.compositions()
    return {"B0": B.B0, "B1": B.b1(), "B2": comps[0][1], "B3": B.grid_genomes()[0],
            "C1": G.make([G.cond("buy_pct", ">=", 80, null="fail")], tp_bps=1000, sl_bps=500, time_s=120),
            "C2": G.make([G.cond("trades_60s", ">=", 6, null="fail")], time_s=60)}


def manifest(spec=None, cost_hash=None, validator=None, mde=0.5):
    spec = spec or roles_spec()
    gs = list(spec.values())
    roles = {G.genome_hash(g): r for r, g in spec.items()}
    return FO.make_manifest(gs, "T0-placeholder", "sha", cost_hash or C.default().hash(),
                            validator or default_validity().version, "protocol", roles=roles,
                            extra={"mde_target_micro_eth": mde})


class TestTestRunner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        s, _ = synth.make_world("null", seed=5)
        cls.db = os.path.join(cls.tmp.name, "null.db")
        write_db(s, cls.db)
        cls.first, cls.last = s[0].ts, s[-1].ts
        cls.t0 = cls.first + 6 * 3600
        cls.t1 = cls.t0 + 24 * 3600

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def log(self, name):
        return os.path.join(self.tmp.name, name)

    def test_refusals(self):
        m = manifest()
        with self.assertRaises(FO.RefusedError):                                   # cost model changed after freeze
            T.run_test(self.db, manifest(cost_hash=C.stopgap().hash()), self.t0, self.t1, self.log("a.jsonl"))
        with self.assertRaises(FO.RefusedError):                                   # validator changed after freeze
            T.run_test(self.db, manifest(validator="lab-minimal-v1"), self.t0, self.t1, self.log("b.jsonl"))
        bad = dict(m)
        bad["roles"] = {h: r for h, r in m["roles"].items() if r != "B3"}
        with self.assertRaises(FO.RefusedError):                                   # edited: integrity hash fails
            T.run_test(self.db, bad, self.t0, self.t1, self.log("c.jsonl"))
        spec = roles_spec()
        spec.pop("B3")
        with self.assertRaises(FO.RefusedError):                                   # frozen without a B3
            T.run_test(self.db, manifest(spec), self.t0, self.t1, self.log("d.jsonl"))
        with self.assertRaises(FO.RefusedError):                                   # data end before t1 + gap
            T.run_test(self.db, m, self.t0, self.last - 60, self.log("e.jsonl"))
        mw = FO.make_manifest(list(roles_spec().values()), "T0", "sha", C.default().hash(), default_validity().version,
                              "protocol", roles=m["roles"], extra={"mde_target_micro_eth": 0.5,
                                                                   "test_window": {"t0": self.t0, "t1": self.t1}})
        with self.assertRaises(FO.RefusedError):                                   # window differs from the frozen one
            T.run_test(self.db, mw, self.t0, self.t1 - 3600, self.log("f.jsonl"))
        for name in "abcdef":
            self.assertFalse(os.path.exists(self.log("%s.jsonl" % name)))         # refusals never register a run

    def test_one_shot_and_null_verdict(self):
        m = manifest()
        out = T.run_test(self.db, m, self.t0, self.t1, self.log("run.jsonl"))
        v = out["verdict"]
        self.assertIn(v["verdict"], ("NO_EDGE", "INSUFFICIENT_EVIDENCE"))
        self.assertEqual(v["successful_candidates"], [])
        self.assertEqual(len(v["holm_one_sided"]), 2 * 4)
        self.assertEqual(sorted(v["candidates"]), ["C1", "C2"])
        self.assertEqual(out["cost_model_hash"], C.default().hash())
        self.assertEqual(out["data"]["validity_version"], "quality-v1")
        json.dumps(out, default=str)
        with self.assertRaises(FO.RefusedError):                                   # second run refused
            T.run_test(self.db, m, self.t0, self.t1, self.log("run.jsonl"))
        out2 = T.run_test(self.db, m, self.t0, self.t1, self.log("run.jsonl"), deviation="bugfix #1")
        self.assertEqual(out2["run"]["run_no"], 2)
        self.assertEqual(out2["result_hashes"], out["result_hashes"])            # deterministic

    def test_manifest_genome_outside_roles_refused_by_guard(self):
        m = manifest()
        ev_g = G.make([G.cond("buy_pct", ">=", 81, null="fail")], time_s=120)
        self.assertNotIn(G.genome_hash(ev_g), m["genome_hashes"])
        with self.assertRaises(FO.RefusedError):
            FO.guard(FO.Window("TEST", self.t0, self.t1, []), ev_g, m)


if __name__ == "__main__":
    unittest.main()
