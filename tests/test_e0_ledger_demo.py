"""E0: the synthetic hash-chained ledger builds, verifies, and every tamper is detected (experiments/E0_ledger)."""
import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("ledger_demo", os.path.join(ROOT, "experiments", "E0_ledger", "ledger_demo.py"))
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

EXPECTED_HEAD = "c30798f1b2fc46924b00d889599d7c2663f28f58e490ef5e66db40db7fc4264d"


class LedgerDemo(unittest.TestCase):
    def test_head_is_reproducible_and_clean_ledger_verifies(self):
        import tempfile
        d = tempfile.mkdtemp()
        head = demo.build(os.path.join(d, "l.db"))
        self.assertEqual(head, EXPECTED_HEAD)
        from degenbrain.store import verify_ledger
        r = verify_ledger(os.path.join(d, "l.db"))
        self.assertTrue(r["ok"])
        self.assertEqual((r["rows"], r["head"]), (200, EXPECTED_HEAD))

    def test_each_tamper_is_detected_with_the_right_location(self):
        import tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "l.db")
        demo.build(p)
        self.assertEqual(demo.tampered(p, "flip_body_byte"), {"ok": False, "first_bad_seq": 117, "field": "body"})
        self.assertEqual(demo.tampered(p, "swap_content"), {"ok": False, "first_bad_seq": 40, "field": "hash"})
        self.assertEqual(demo.tampered(p, "delete_row"), {"ok": False, "first_bad_seq": 150, "field": "seq"})

    def test_negative_control_an_unmodified_copy_is_not_flagged(self):
        import shutil
        import tempfile
        from degenbrain.store import verify_ledger
        d = tempfile.mkdtemp()
        p = os.path.join(d, "l.db")
        demo.build(p)
        shutil.copyfile(p, p + ".copy")
        self.assertTrue(verify_ledger(p + ".copy")["ok"])


if __name__ == "__main__":
    unittest.main()
