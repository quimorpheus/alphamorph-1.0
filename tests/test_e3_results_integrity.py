"""E3: the four published (redacted) benchmark artefacts are intact and say what the docs say (experiments/E3_benchmark_results)."""
import contextlib
import importlib.util
import io
import json
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("verify_results", os.path.join(ROOT, "experiments", "E3_benchmark_results", "verify_results.py"))
vr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vr)


class ResultsIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cls.rc = vr.main()
        cls.out = json.loads(buf.getvalue())

    def test_all_hashes_match(self):
        self.assertEqual(self.rc, 0)
        self.assertTrue(self.out["all_published_files_match"])
        self.assertEqual([r["run"] for r in self.out["runs"]], [1, 2, 3, 4])

    def test_every_verdict_is_no_improvement(self):
        for r in self.out["runs"]:
            self.assertEqual(r["overall_verdict"], "NO_IMPROVEMENT")
            self.assertGreater(r["verdict_counts"]["INSUFFICIENT_EVIDENCE"], r["verdict_counts"]["NO_IMPROVEMENT"])

    def test_class_b_paper_returns_are_negative_with_intervals_below_zero(self):
        for r in self.out["runs"]:
            for w in ("evolution_window", "test_window"):
                c = r["class_B_paper_executed"][w]
                self.assertLess(c["mean_return_per_trade_ppm"], 0)
                self.assertLess(c["ci95_ppm"][1], 0)

    def test_no_real_trade_aggregate_is_present(self):
        import gzip
        for n in (1, 2, 3, 4):
            with gzip.open(os.path.join(vr.RES, "bench_run_%d.json.gz" % n)) as f:
                self.assertNotIn(b"LIVE_EXECUTED", f.read())

    def test_negative_control_a_modified_file_fails_the_hash_check(self):
        import gzip
        with gzip.open(os.path.join(vr.RES, "bench_run_4.json.gz")) as f:
            raw = f.read()
        with open(os.path.join(vr.RES, "bench_run_4.meta.json")) as f:
            stored = json.load(f)["published_body_sha256"]
        self.assertEqual(vr.body_sha256(raw), stored)
        self.assertNotEqual(vr.body_sha256(raw.replace(b"NO_IMPROVEMENT", b"IMPROVEMENT_SUPPORTED", 1)), stored)


if __name__ == "__main__":
    unittest.main()
