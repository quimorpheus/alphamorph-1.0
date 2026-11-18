"""League lineage read model (verbatim degenbrain/league/model.py) on synthetic rows (R2 overlay test file).

The private source had no direct test of this module (its league tests go through the product service); this test uses
synthetic lineage rows only."""
import unittest

from degenbrain.keccak import keccak256
from degenbrain.league import model as LM


def row(pid, parent=None, kind="model", status="active", born=1, **kw):
    r = {"policy_id": pid, "parent_id": parent, "kind": kind, "status": status, "born_gen": born,
         "model": "synthetic-model", "provider": "synthetic", "family": "syn", "prompt_hash": "p0"}
    r.update(kw)
    return r


class TestLineageModel(unittest.TestCase):
    def test_roots_and_descendants_by_parent_links_only(self):
        rows = [row("m1"), row("m1.a", "m1", born=2), row("m1.a.x", "m1.a", born=3, status="eliminated", eliminated_gen=4),
                row("m2", status="challenger"), row("ens", kind="ensemble"), row("seed1", kind="rule"),
                row("bad", status="rejected"), row("orph", "missing-parent", born=2)]
        out, orphans = LM.build(rows)
        self.assertEqual(sorted(out), ["m1", "m2"])
        self.assertEqual([m["policy_id"] for m in out["m1"]["members"]], ["m1", "m1.a", "m1.a.x"])
        self.assertEqual(out["m1"]["status"], "active")
        self.assertEqual(out["m1"]["active_members"], ["m1", "m1.a"])
        self.assertEqual(out["m2"]["status"], "candidate")
        self.assertEqual(orphans, ["orph"])                       # no invented descendants

    def test_descendants_of_non_lineage_roots_are_not_lineages(self):
        rows = [row("ens", kind="ensemble"), row("child", "ens", born=2), row("r", status="rejected"),
                row("rchild", "r", born=2)]
        out, orphans = LM.build(rows)
        self.assertEqual(out, {})
        self.assertEqual(orphans, [])                            # descends from a non-lineage root: neither member nor orphan

    def test_lineage_id_is_keccak_of_the_root_id(self):
        self.assertEqual(LM.lineage_id_of("m1"), "0x" + keccak256(b"m1").hex())
        self.assertEqual(len(LM.lineage_id_of("m1")), 66)
        self.assertNotEqual(LM.lineage_id_of("m1"), LM.lineage_id_of("m2"))
        # Keccak-256 (not SHA3-256) of the empty string
        self.assertEqual(keccak256(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")

    def test_active_after_is_conservative(self):
        self.assertFalse(LM.active_after({"born_gen": None, "status": "active"}, 3))
        self.assertFalse(LM.active_after({"born_gen": 5, "status": "active"}, 3))
        self.assertTrue(LM.active_after({"born_gen": 1, "status": "active"}, 3))
        self.assertTrue(LM.active_after({"born_gen": 1, "status": "eliminated", "eliminated_gen": 4}, 3))
        self.assertFalse(LM.active_after({"born_gen": 1, "status": "eliminated", "eliminated_gen": 3}, 3))
        self.assertFalse(LM.active_after({"born_gen": 1, "status": "eliminated"}, 3))

    def test_cycles_and_depth_are_bounded(self):
        rows = [row("a", "b", born=2), row("b", "a", born=2), row("root")]
        out, orphans = LM.build(rows)
        self.assertEqual(list(out), ["root"])
        self.assertEqual(sorted(orphans), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
