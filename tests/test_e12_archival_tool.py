"""R10: refusals, output boundary, strict comparator and key derivation of tools/e12_archival_reproduction.py
(no evaluation is run here)."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
E12 = os.path.join(ROOT, "experiments", "E12_resource_allocation_registered")
TOOL = os.path.join(ROOT, "tools", "e12_archival_reproduction.py")


def _tool():
    spec = importlib.util.spec_from_file_location("e12_archival_tool", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class TestE12ArchivalTool(unittest.TestCase):
    def setUp(self):
        self.m = _tool()
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def _main(self, salts, out):
        sp = os.path.join(self.d, "s.json")
        json.dump(salts, open(sp, "w"))
        with self.assertRaises(SystemExit) as cm:
            self.m.main(sp, out)
        return str(cm.exception)

    def test_shifted_is_refused(self):
        msg = self._main({"FINAL": "0" * 64, "ABL": "1" * 64, "SHIFTED": "2" * 64}, os.path.join(self.d, "out"))
        self.assertIn("SHIFTED is excluded", msg)
        self.assertFalse(os.path.exists(os.path.join(self.d, "out")))

    def test_wrong_salt_is_refused(self):
        msg = self._main({"FINAL": "0" * 64, "ABL": "1" * 64}, os.path.join(self.d, "out"))
        self.assertIn("does not match its frozen commitment", msg)

    def test_output_inside_study_tree_is_refused_before_creation(self):
        out = os.path.join(E12, "archival-out-should-not-exist")
        msg = self._main({"FINAL": "0" * 64, "ABL": "1" * 64}, out)
        self.assertIn("outside the study tree", msg)
        self.assertFalse(os.path.lexists(out))

    def test_output_through_symlinked_ancestor_into_study_is_refused(self):
        alias = os.path.join(self.d, "alias-study")
        os.symlink(E12, alias)
        out = os.path.join(alias, "archival-out")
        msg = self._main({"FINAL": "0" * 64, "ABL": "1" * 64}, out)
        self.assertIn("outside the study tree", msg)
        self.assertFalse(os.path.lexists(os.path.join(E12, "archival-out")))

    def test_existing_output_is_refused(self):
        msg = self._main({"FINAL": "0" * 64, "ABL": "1" * 64}, self.d)
        self.assertIn("must not exist", msg)

    def test_strict_comparator(self):
        same = self.m.same
        self.assertFalse(same(True, 1))
        self.assertFalse(same(1, 1.0))
        self.assertFalse(same(float("inf"), float("inf")))
        self.assertFalse(same(float("nan"), float("nan")))
        self.assertTrue(same(1.0, 1.0 + 5e-13))
        self.assertFalse(same(1.0, 1.0 + 2e-12))
        self.assertTrue(same(None, None) and same("x", "x") and same(3, 3) and same(False, False))
        self.assertEqual(self.m.diff({"a": [1, 2]}, {"a": [1]})[0]["len"], [2, 1])
        self.assertEqual(self.m.diff({"a": 1}, {"b": 1})[0]["only_in"], "recomputed")

    def test_key_format_equals_sealed4_open_set(self):
        src = open(os.path.join(E12, "cb1", "sealed4.py")).read()
        self.assertIn('keys = ["%s:%s:%d" % (name.lower(), salt[:16], i) for i in range(SETS[name])]', src)
        self.assertIn('"%s:%s:%d" % (name.lower(), salts[name][:16], i) for i in range(S4.SETS[name])', open(TOOL).read())

    def test_tool_never_calls_seal_or_ledger_functions(self):
        code = open(TOOL).read().split('"""', 2)[2]          # code after the module docstring
        for name in ("open_set(", "_load_salt(", "openings(", "create_seal(", "openings.jsonl", "cmd_transfer"):
            self.assertNotIn(name, code)


if __name__ == "__main__":
    unittest.main()
