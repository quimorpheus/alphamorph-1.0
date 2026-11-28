"""r9: the published E11 seal salts match the pre-registered commitments, and the exploratory re-computation tool
(tools/e11_heldout_recompute.py) refuses a scratch directory inside the repository or a non-empty one. Opens no sealed set."""
import importlib.util
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
E11 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
spec = importlib.util.spec_from_file_location("e11_heldout_recompute", os.path.join(ROOT, "tools", "e11_heldout_recompute.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
sys.path.insert(0, E11)
from cf2 import sealed as SE  # noqa: E402


class SaltsAndTool(unittest.TestCase):
    def test_published_salts_match_the_commitments(self):
        self.assertEqual(tool.commitments_ok(SE), {"FINAL": True, "ABL": True, "SHIFTED": True})
        prereg = open(os.path.join(E11, "PREREG.md")).read().split("## 10.", 1)[1]
        for k, v in SE.COMMITMENTS.items():
            self.assertIn(v, prereg, k)

    def test_negative_control_a_changed_salt_is_detected(self):
        import json
        salts = json.load(open(tool.SALTS))
        salts["FINAL"] = salts["FINAL"][:-1] + ("0" if salts["FINAL"][-1] != "0" else "1")
        self.assertNotEqual(tool.sha_text(salts["FINAL"]), SE.COMMITMENTS["FINAL"])

    def test_refuses_scratch_inside_repository_or_non_empty(self):
        with self.assertRaises(SystemExit):
            tool.prepare(os.path.join(ROOT, "tests"))
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "x"), "w").close()
            with self.assertRaises(SystemExit):
                tool.prepare(d)

    def test_tolerance_comparison(self):
        self.assertEqual(tool.TOLERANCE, 1e-12)
        self.assertEqual(tool.max_abs_diff({"a": [0.5, 0.25], "b": "x"}, {"a": [0.5, 0.25], "b": "x"}), 0.0)
        self.assertLessEqual(tool.max_abs_diff({"a": [0.43875503283627104]}, {"a": [0.4387550328362711]}), 1.2e-16)
        self.assertGreater(tool.max_abs_diff({"a": [0.4387]}, {"a": [0.4388]}), tool.TOLERANCE)   # negative control
        self.assertEqual(tool.max_abs_diff({"a": 1}, {"a": "1"}), float("inf"))
        self.assertEqual(tool.max_abs_diff([1.0], [1.0, 2.0]), float("inf"))
        self.assertEqual(tool.max_abs_diff({"a": True}, {"a": False}), float("inf"))

    def test_prepare_writes_only_into_scratch(self):
        with tempfile.TemporaryDirectory() as d:
            scratch, out = tool.prepare(d)
            self.assertEqual(sorted(os.listdir(scratch)), ["out", "seal.json"])
            self.assertEqual(open(os.path.join(scratch, "seal.json"), "rb").read(), open(tool.SALTS, "rb").read())
            self.assertTrue(os.path.isfile(os.path.join(out, "champions.json")))


if __name__ == "__main__":
    unittest.main()
