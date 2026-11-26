"""E8 (study AM-0014) outer tests (plain stdlib; no `degenbrain` import in this interpreter).

Public adaptation of the study's outer test module. W1 runs the inner suite (`experiments/E8_memory_port/inner_tests.py`) in a CLEAN
interpreter whose only `degenbrain` is this release tree (verified file by file against the pinned r3 hashes); W2 compares the stored
registered report with the stored original report; W3 scans the study's own imports; W4 checks the scope string and the wording.
Removed for the public tree (they need the private development history): W0 (pre-registration committed first and alone, checked
against a private freeze record) and W3 `test_diff_subset_and_no_engine_files` (diff scope against the private base revision).
See experiments/E8_memory_port/README.md and PROVENANCE.md.
Run: python3 -m unittest discover -s tests -t . -p 'test_e8_*.py' -v        (W1 takes about 10-30 minutes)
Env: AM0014_PUBLIC_ROOT = the published release tree (default: this checkout).
     AM0014_SKIP_INNER=1 skips W1 only.
"""
import ast
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
AM = os.path.join(ROOT, "experiments", "E8_memory_port")
INNER_TESTS = 65                       # number of tests in inner_tests.py, pinned after the first green run
DEFAULT_PUBLISHED = ROOT
DEV_DIFFERS = {"degenbrain.config", "degenbrain.brain", "degenbrain.store", "degenbrain.circuits.store", "degenbrain.research_eval"}
FORBIDDEN = ("degenbrain.bench_replay", "degenbrain.circuits.benchmark", "degenbrain.brain", "degenbrain.bridge")


def sha_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def has_git():
    return os.path.exists(os.path.join(ROOT, ".git"))


def load_compare():
    spec = importlib.util.spec_from_file_location("am0014_compare", os.path.join(AM, "compare.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clean_env(root):
    env = dict((k, v) for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"))
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", AM0014_PUBLIC_ROOT=root)
    return env


class W1InnerSuite(unittest.TestCase):
    @unittest.skipIf(os.environ.get("AM0014_SKIP_INNER") == "1", "AM0014_SKIP_INNER=1")
    def test_inner_suite_green_in_clean_interpreter(self):
        root = os.environ.get("AM0014_PUBLIC_ROOT") or DEFAULT_PUBLISHED
        self.assertTrue(os.path.isfile(os.path.join(root, "degenbrain", "braincore", "fixture.py")),
                        "published tree not found (set AM0014_PUBLIC_ROOT): %s" % root)
        r = subprocess.run([sys.executable, "-W", "ignore::ResourceWarning", "-m", "unittest", "-v", "inner_tests"], cwd=AM, env=clean_env(root),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        tail = r.stderr[-3000:]
        self.assertEqual(r.returncode, 0, tail)
        self.assertRegex(r.stderr, r"\nRan %d tests in " % INNER_TESTS)
        self.assertTrue(r.stderr.rstrip().endswith("OK"), tail)                       # "OK (skipped=n)" would not end with OK
        self.assertNotIn("skipped", r.stderr.split("\nRan ")[-1])
        self.assertNotIn("... skipped", r.stderr)


class W2CommittedReport(unittest.TestCase):
    def test_committed_report_equals_original_outside_allow_list(self):
        cmp = load_compare()
        port = json.load(open(os.path.join(AM, "report.json")))
        orig = json.load(open(os.path.join(AM, "ref", "original_report.json")))
        self.assertEqual(sha_file(os.path.join(AM, "ref", "original_report.json")),
                         "15c7d3e7836f155d13c215cdd3eb9ebbe4b853fcbe3edf86b305c87cd8e22569")
        self.assertEqual(cmp.diff_paths(port, orig, ("/item", "/base", "/port")), [])
        self.assertEqual(port["comparative_result_word"], orig["comparative_result_word"])
        r = subprocess.run([sys.executable, os.path.join(AM, "compare.py"), os.path.join(AM, "report.json"),
                            os.path.join(AM, "ref", "original_report.json")], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(": 0\n", r.stdout)

    def test_comparator_cli_fails_on_a_wrong_report(self):
        import copy
        import tempfile
        port = json.load(open(os.path.join(AM, "report.json")))
        bad = copy.deepcopy(port)
        bad["r6_engagement_table_synthetic"]["n_decisions"] += 1
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.json")
            json.dump(bad, open(p, "w"))
            r = subprocess.run([sys.executable, os.path.join(AM, "compare.py"), p, os.path.join(AM, "ref", "original_report.json")],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("/r6_engagement_table_synthetic/n_decisions", r.stdout)


class W3Scope(unittest.TestCase):
    def test_import_scan_of_added_python_files(self):
        man = json.load(open(os.path.join(AM, "public_manifest.json")))["files"]
        self.assertEqual(len(man), 66)
        scanned, imports = [], []
        for d, _, fs in os.walk(AM):
            for f in fs:
                if f.endswith(".py"):
                    scanned.append(f)
                    tree = ast.parse(open(os.path.join(d, f)).read())
                    for n in ast.walk(tree):
                        if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == "degenbrain":
                            imports.append(n.module)
                            imports += [n.module + "." + a.name for a in n.names if (n.module + "." + a.name).replace(".", "/") + ".py" in man]
                        elif isinstance(n, ast.Import):
                            imports += [a.name for a in n.names if a.name.split(".")[0] == "degenbrain"]
        self.assertTrue({"memory_audit.py", "public_boot.py", "inner_tests.py"} <= set(scanned), scanned)
        self.assertGreaterEqual(len(imports), 5)
        for nm in imports:
            r = nm.replace(".", "/")
            self.assertTrue(r + ".py" in man or r + "/__init__.py" in man, "not in the pinned published manifest: " + nm)
            self.assertNotIn(nm, DEV_DIFFERS, "module differs between dev base and published tree: " + nm)
            self.assertNotIn(nm, FORBIDDEN)

    def test_negative_control_import_scan_would_flag_non_public_names(self):
        man = json.load(open(os.path.join(AM, "public_manifest.json")))["files"]
        for nm in ("degenbrain.bench_replay", "degenbrain.circuits.benchmark", "degenbrain.slots", "degenbrain.spend_ledger"):
            r = nm.replace(".", "/")
            self.assertFalse(r + ".py" in man or r + "/__init__.py" in man, nm)

    def test_no_pycache_or_artifacts_committed(self):
        if not has_git():
            self.skipTest("no git metadata")
        names = git("ls-files", "experiments/E8_memory_port").stdout.split()
        self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])


class W4Wording(unittest.TestCase):
    def test_scope_string_everywhere(self):
        for f in ("memory_audit.py", "report.json", "REPORT.md", "README.md"):
            txt = open(os.path.join(AM, f)).read()
            self.assertIn("SHADOW_CIRCUIT_SYNTHETIC", txt, f)
            self.assertIn("they say nothing about production decisions", txt, f)

    def test_improvement_wording_and_verdict_word(self):
        allowed = re.compile(r"no evidence of improvement|improved decision quality|_improvement_rate|false_improvement|"
                             r"IMPROVEMENT_ON_SYNTHETIC_WORLD")
        for f in ("report.json", "REPORT.md"):
            txt = open(os.path.join(AM, f)).read()
            self.assertNotRegex(allowed.sub("", txt), r"improv(e|ement)", f)
        md = open(os.path.join(AM, "REPORT.md")).read()
        self.assertIn("Tests passing is not evidence of improved decision quality", md)
        self.assertEqual(len(re.findall(r"^PORT VERDICT: (REPRODUCED|NOT REPRODUCED|VOID)$", md, re.M)), 1)
        self.assertIn("no evidence of improvement", md)
        rep = json.load(open(os.path.join(AM, "report.json")))
        self.assertTrue(rep["comparative_result_word"].startswith("no evidence of improvement"))


if __name__ == "__main__":
    unittest.main()
