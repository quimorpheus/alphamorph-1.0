"""E1: the phantom-pricing mechanism on a fully synthetic graduation-shaped token history (experiments/E1_phantom_close)."""
import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("phantom_diag", os.path.join(ROOT, "experiments", "E1_phantom_close", "phantom_diagnostic.py"))
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)
FIX = os.path.join(ROOT, "fixtures", "phantom", "synthetic_graduation.json")
PHANTOM_MICRO = 1_680_000


class PhantomDiagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cls.out = pd.main(FIX)

    def test_fixture_shape(self):
        self.assertEqual(self.out["rows"], 23)
        self.assertEqual(self.out["kinds"], {"created": 1, "graduated": 2, "trade": 20})

    def test_fixture_is_exactly_what_the_generator_produces(self):
        import json
        spec2 = importlib.util.spec_from_file_location("mk", os.path.join(ROOT, "experiments", "E1_phantom_close", "make_synthetic_stream.py"))
        mk = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(mk)
        with open(FIX) as f:
            self.assertEqual(f.read(), json.dumps(mk.build(), indent=1, sort_keys=True) + "\n")

    def test_validator_flags_exactly_the_phantom_shaped_rows(self):
        bad = [f for f in self.out["rows_flagged_by_validator"] if f["reason"] == "nonpositive_vtoken"]
        self.assertEqual(len(bad), 5)
        self.assertEqual([f["orig_id"] for f in bad], [17, 18, 19, 20, 21])
        self.assertTrue(self.out["nonpositive_vtoken_rows_are_phantom_shaped"])
        self.assertEqual(self.out["phantom_quote_wei"], 1_680_000_000_000_000_000)
        self.assertEqual(self.out["flag_counts"], {"nonpositive_vtoken": 5})

    def test_legacy_pricing_pays_the_whole_phantom_reserve(self):
        c = self.out["close_on_phantom_state"]["legacy_v0_quote_floor_none"]
        self.assertEqual(c["sell_quote_micro"], PHANTOM_MICRO)
        self.assertEqual(c["pnl_micro"], 1_626_380)
        self.assertGreater(c["pnl_micro"], 50 * c["cost_micro"])          # ~81x the cost of a 20,000-micro position

    def test_v1_pricing_does_not(self):
        c = self.out["close_on_phantom_state"]["quality_v1_quote_floor_set"]
        self.assertEqual((c["sell_quote_micro"], c["pnl_micro"]), (0, -20_020))
        self.assertTrue(c["payout_capped_at_real_reserve"])

    def test_negative_control_a_valid_state_is_priced_alike_under_both_rules(self):
        c = self.out["close_on_last_valid_state"]
        self.assertFalse(c["payout_capped_at_real_reserve"])
        self.assertLess(abs(c["pnl_micro"]), 0.05 * c["cost_micro"])       # ordinary state: small loss, no windfall


if __name__ == "__main__":
    unittest.main()
