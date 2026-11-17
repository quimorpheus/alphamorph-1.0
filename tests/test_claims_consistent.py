"""CLAIMS.md is consistent with the repository and the stored experiment outputs (tools/claim_check.py); the checker can fail (negative control)."""
import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("claim_check", os.path.join(ROOT, "tools", "claim_check.py"))
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)


class ClaimsConsistent(unittest.TestCase):
    def test_claims_hold(self):
        self.assertEqual(cc.problems(), [])

    def test_negative_control_a_changed_number_is_detected(self):
        orig = cc.read

        def tampered(p):
            t = orig(p)
            return t.replace("+1,626,380", "+9,999,999") if p == "EXPERIMENTS.md" else t
        cc.read = tampered
        try:
            self.assertTrue(any("1,626,380" in x for x in cc.problems()))
        finally:
            cc.read = orig


if __name__ == "__main__":
    unittest.main()
