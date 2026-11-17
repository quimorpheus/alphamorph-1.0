"""The shipped execution-cost parameters are the synthetic ones (no real trade) and equal the generator's output."""
import importlib.util
import json
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("msp", os.path.join(ROOT, "tools", "make_synthetic_params.py"))
msp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(msp)


class SyntheticParams(unittest.TestCase):
    def test_files_equal_generator_output(self):
        self.assertEqual(msp.main(True), 0)

    def test_marked_synthetic(self):
        with open(os.path.join(ROOT, "docs", "execmodel-params.json")) as f:
            p = json.load(f)
        self.assertTrue(p["provenance"]["synthetic"])
        self.assertNotIn("holdout", p["gas_model"])


if __name__ == "__main__":
    unittest.main()
