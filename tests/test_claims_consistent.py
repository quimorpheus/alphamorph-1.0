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

    def test_negative_control_a_changed_e7_number_is_detected(self):
        orig = cc.read

        def tampered(p):
            t = orig(p)
            return t.replace("borderline_nogo 8", "borderline_nogo 9") if p == "EXPERIMENTS.md" else t
        cc.read = tampered
        try:
            self.assertTrue(any("borderline_nogo 8" in x for x in cc.problems()))
        finally:
            cc.read = orig

    def test_negative_control_a_changed_e7_engine_number_is_detected(self):
        orig = cc.read

        def tampered(p):
            t = orig(p)
            return t.replace("| 27 / 50 | 0.54 |", "| 28 / 50 | 0.56 |") if p == "docs/INTERVENTIONS.md" else t
        cc.read = tampered
        try:
            self.assertTrue(any("27 / 50" in x for x in cc.problems()))
        finally:
            cc.read = orig

    def test_negative_control_a_changed_e7_engine_result_is_detected(self):
        orig = cc.js

        def tampered(p):
            d = orig(p)
            if p.endswith("expected_e7_engine.json"):
                d["results"]["controls"]["placebo_unread_genome_key"]["flips"] = 1
            return d
        cc.js = tampered
        try:
            self.assertTrue(any("control arm" in x for x in cc.problems()))
        finally:
            cc.js = orig

    def test_negative_control_a_changed_e8_band_value_is_detected(self):
        orig = cc.read

        def tampered(p):
            t = orig(p)
            return t.replace("A6_shuf_planted_lcb 0.34", "A6_shuf_planted_lcb 0.04") if p == "EXPERIMENTS.md" else t
        cc.read = tampered
        try:
            self.assertTrue(any("A6_shuf_planted_lcb 0.34" in x for x in cc.problems()))
        finally:
            cc.read = orig

    def test_negative_control_a_changed_e9_registered_value_is_detected(self):
        orig = cc.js

        def tampered(p):
            d = orig(p)
            if p.endswith("report_v1_defective_q1q2q3q4.json"):
                d["gates"]["fpr_cr1"]["ci_hi"] = 0.049
            return d
        cc.js = tampered
        try:
            self.assertTrue(any("E9: registered and exploratory" in x for x in cc.problems()))
        finally:
            cc.js = orig

    def test_negative_control_a_wrong_c37_status_is_detected(self):
        orig = cc.read

        def tampered(p):
            t = orig(p)
            return t.replace("| Inconclusive (strict size not established", "| Negative (strict size not established") if p == "CLAIMS.md" else t
        cc.read = tampered
        try:
            self.assertTrue(any(x.startswith("C37: status must be Inconclusive") for x in cc.problems()))
        finally:
            cc.read = orig


if __name__ == "__main__":
    unittest.main()
