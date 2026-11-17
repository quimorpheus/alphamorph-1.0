"""The release imports only the standard library and itself; no network, process or signing modules (tools/check_stdlib_only.py)."""
import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("check_stdlib_only", os.path.join(ROOT, "tools", "check_stdlib_only.py"))
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)


class StdlibOnly(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(chk.scan(), [])

    def test_negative_control_the_checker_can_fail(self):
        import tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "degenbrain"))
        with open(os.path.join(d, "degenbrain", "x.py"), "w") as f:
            f.write("import socket\nimport requests\nimport subprocess\n")
        old = chk.ROOT
        chk.ROOT = d
        try:
            self.assertEqual({b[1] for b in chk.scan()}, {"socket", "requests", "subprocess"})
        finally:
            chk.ROOT = old


if __name__ == "__main__":
    unittest.main()
