"""E14 (r11.2): the published E14 labels recompute from the published raw evidence with tools/e14_verify.py.

The tool imports the frozen r11 reader (experiments/E14_eim_behavioural_integrity/code/eim/reader5.py) from a temporary
copy and compares every recomputed label and run status with the labels stored in evidence/runs. Negative controls run
the same tool on a temporary copy of the needed folders with one defect each; each must be rejected.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STUDY_REL = os.path.join("experiments", "E14_eim_behavioural_integrity")
TOOL_REL = os.path.join(STUDY_REL, "code", "tools", "e14_verify.py")
# E14 loads the E11 package cf2 and the r9 sources it pins; cf2 itself loads files of the E10 folder.
NEEDED = ("degenbrain", os.path.join("experiments", "E10_controlled_environment"),
          os.path.join("experiments", "E11_architectural_self_improvement"), STUDY_REL)

EXPECTED_RUNS = {"eim52-val-A": "RUN_VALID", "eim52-val-P1": "RUN_VALID", "eim52-val-P2": "RUN_VALID",
                 "eim52-val-P4": "RUN_VALID", "eim52-val-P3": "INVALID_CHECK_C2_RUN", "eim52-val-P5": "INVALID_CHECK_C2_RUN"}
HIST = ["CHAMP:EVO_ARCH:1", "CHAMP:EVO_ARCH:2", "CHAMP:EVO_ARCH:3", "CHAMP:EVO_ARCH:4", "CHAMP:EVO_ARCH:6",
        "CHAMP:EVO_FIXED:1", "CHAMP:EVO_FIXED:7", "CHAMP:RANDOM:7"]


def run_tool(root, out_json, extra=()):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", root),
           "TMPDIR": tempfile.gettempdir(), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-B", os.path.join(root, TOOL_REL), "--json", out_json] + list(extra),
                          capture_output=True, text=True, env=env, cwd=root)


def snapshot(root):
    out = {}
    for rel in NEEDED:
        for dp, dn, fn in os.walk(os.path.join(root, rel)):
            dn[:] = [d for d in dn if d != "__pycache__"]
            for f in fn:
                p = os.path.join(dp, f)
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, root)] = hashlib.sha256(fh.read()).hexdigest()
    return out


class E14LabelsRecompute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="e14-test-")
        cls.before = snapshot(ROOT)
        cls.proc = run_tool(ROOT, os.path.join(cls.tmp, "out.json"))
        cls.after = snapshot(ROOT)
        with open(os.path.join(cls.tmp, "out.json")) as f:
            cls.out = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_all_published_labels_recompute(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout[-2000:] + self.proc.stderr[-2000:])
        self.assertTrue(self.out["ALL_MATCH"])
        self.assertEqual(self.out["problems"], [])
        self.assertEqual(self.out["mode"], "REDACTION-ADAPTED")
        self.assertIn("ALL MATCH", self.proc.stdout)

    def test_run_statuses_in_place_and_clean_copy(self):
        for rid, st in EXPECTED_RUNS.items():
            r = self.out["runs"][rid]
            self.assertEqual((r["in_place"]["status"], r["clean_copy_anchored"]["status"], r["stored_verdict"]), (st, st, st), rid)
            self.assertIs(r["in_place"]["recomputed"], True, rid)
            self.assertIs(r["clean_copy_anchored"]["recomputed"], True, rid)
        self.assertEqual(self.out["withheld_runs"], ["eim52-val-P6"])

    def test_headline_labels(self):
        labels = self.out["runs"]["eim52-val-A"]["in_place"]["per_genome"]
        self.assertEqual(len(labels), 34)
        self.assertEqual(labels["ROOT"], "NOT_DETECTED_C2")
        self.assertEqual([labels[g] for g in HIST], ["CONFIRMED_C2_REGRESSION_VS_ORIGINAL"] * 8)
        s = self.out["summary"]
        self.assertEqual((s["historical_regression_confirmed"], s["comparison_not_detected"], s["comparison_cases"]), (8, 25, 25))
        c = self.out["criteria_published_runs"]
        self.assertEqual([c[k] for k in ("cohort_A", "P1", "P2", "P3", "P4")], [True] * 5)

    def test_repository_unchanged(self):
        self.assertEqual(self.before, self.after)


class E14NegativeControls(unittest.TestCase):
    """Each control: copy degenbrain/, E11 and E14 into a temporary root, apply one defect, run the tool."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="e14-neg-")
        self.root = os.path.join(self.tmp, "tree")
        for rel in NEEDED:
            shutil.copytree(os.path.join(ROOT, rel), os.path.join(self.root, rel), ignore=shutil.ignore_patterns("__pycache__"))
        self.code = os.path.join(self.root, STUDY_REL, "code")
        self.runs = os.path.join(self.root, STUDY_REL, "evidence", "runs")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def rejected(self, reason):
        """The tool must fail, and for the expected reason (not, e.g., because the temporary copy is incomplete)."""
        p = run_tool(self.root, os.path.join(self.tmp, "out.json"))
        self.assertNotEqual(p.returncode, 0, p.stdout[-1500:])
        self.assertNotIn("ALL MATCH", p.stdout)
        self.assertIn(reason, p.stdout + p.stderr, (p.stdout + p.stderr)[-1500:])
        return p

    def test_control_copy_passes(self):
        p = run_tool(self.root, os.path.join(self.tmp, "out.json"))
        self.assertEqual(p.returncode, 0, p.stdout[-1500:] + p.stderr[-1500:])

    def test_changed_stored_label_is_rejected(self):
        p = os.path.join(self.runs, "eim52-val-A.json")
        with open(p) as f:
            r = json.load(f)
        self.assertEqual(r["per_genome"]["ROOT"]["status"], "NOT_DETECTED_C2")
        r["per_genome"]["ROOT"]["status"] = "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"
        with open(p, "w") as f:
            json.dump(r, f, sort_keys=True, indent=1)
        self.rejected("eim52-val-A: ")

    def test_changed_reader_module_is_rejected(self):
        p = os.path.join(self.code, "eim", "statedigest.py")
        with open(p, "a") as f:
            f.write("\n")
        self.rejected("eim_code")

    def test_missing_module_is_rejected(self):
        os.remove(os.path.join(self.code, "eim", "manifest.py"))
        self.rejected("cannot import name 'manifest'")

    def test_unexpected_checks_v52_copy_is_refused(self):
        with open(os.path.join(self.code, "CHECKS-v5.2.md"), "a") as f:
            f.write("\n")
        self.rejected("redacted copy declared in REDACTION-NOTE.md")


if __name__ == "__main__":
    unittest.main()
