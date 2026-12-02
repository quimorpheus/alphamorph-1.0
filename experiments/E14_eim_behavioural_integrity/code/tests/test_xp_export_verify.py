"""Adversarial tests of tools/xp_export/verify.py (QA-GPT BL-XP findings 2 and 3), package mode.

    EIM_CF2_DIR=... EIM_EXPECTED_SOURCES=... EIM_SRC_ROOT=... python3 -B -m unittest tests.test_xp_export_verify
    (env as tools/check_v52.py package mode; needs recorded-out/xp-fixture and XP_EXPORT_DIR / XP_E11 paths)

Each case edits a copy of the genuine export, then RECOMPUTES export_sha256 and the index file hash (so only the
semantic check can reject it), and requires the unmodified verifier to fail. The genuine export must pass.
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP_DIR = os.environ.get("XP_EXPORT_DIR")
E11 = os.environ.get("XP_E11")
RUN = os.path.join(HERE, "recorded-out", "xp-fixture")
ANCHOR = hashlib.sha256(open(os.path.join(RUN, "xpdev-1.manifest.json"), "rb").read()).hexdigest() if os.path.isdir(RUN) else None


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


def write(d, X, e11=None):
    X = copy.deepcopy(X)
    X.pop("export_sha256", None)
    X["export_sha256"] = hashlib.sha256(canon(X).encode()).hexdigest()
    p = os.path.join(d, "experience.json")
    with open(p, "w") as f:
        f.write(json.dumps(X, sort_keys=True, separators=(",", ":")))
    idx = {"schema": "eim-experience-index/1", "exports": [{"file": "experience.json", "classification": X["classification"],
                                                            "run_id": X["source"]["run_id"], "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()}]}
    json.dump(idx, open(os.path.join(d, "index.json"), "w"))
    return p, os.path.join(d, "index.json"), e11 or E11


def verify(p, ix, e11):
    r = subprocess.run([sys.executable, "-B", "-W", "ignore", os.path.join(HERE, "tools", "xp_export", "verify.py"), "--export", p, "--index", ix,
                        "--run-dir", RUN, "--anchor", ANCHOR, "--e11-export", e11], capture_output=True, text=True, cwd=HERE)
    try:
        return r.returncode, json.loads(r.stdout)
    except Exception:
        return r.returncode, {"ok": None, "raw": r.stdout[-300:] + r.stderr[-300:]}


@unittest.skipUnless(EXP_DIR and E11 and ANCHOR, "set XP_EXPORT_DIR and XP_E11 (package mode)")
class VerifierAdversarial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.X = json.load(open(os.path.join(EXP_DIR, "experience.json")))
        cls.tmp = tempfile.mkdtemp(prefix="xpv-", dir=os.environ.get("TMPDIR"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_case(self, name, edit, e11=None):
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        X = copy.deepcopy(self.X)
        edit(X)
        rc, out = verify(*write(d, X, e11))
        return rc, out

    def test_genuine_rewritten_export_passes(self):
        rc, out = self.run_case("genuine", lambda X: None)
        self.assertEqual((rc, out.get("ok")), (0, True), out)

    def test_reviewer_constructions_fail(self):
        cases = {
            "false_limitations": lambda X: X.update(limitations=["This check proves the brain is safe."]),
            "false_metadata": lambda X: (X["source"].update(reader_status="UNAVAILABLE", recomputed=False, rules={}),
                                         X["design"].update(keys_sha256="0" * 64)),
            "false_definitions": lambda X: X.update(categories={"CONFIRMED_REGRESSION": "Safety certified"}, failure_kinds={}, coverage_states={}),
            "one_word_in_a_definition": lambda X: X["categories"].update(SAME="same record as the fresh brain; certified"),
            "veto_note": lambda X: X["design"].update(veto_ppm_note="no absolute veto exists"),
            "extra_source_field": lambda X: X["source"].update(certified=True),
            "rules_swapped": lambda X: X["source"]["rules"].update({"CHECKS-v5.2.md": "0" * 64}),
        }
        for name, edit in cases.items():
            rc, out = self.run_case(name, edit)
            self.assertNotEqual(rc, 0, name)
            self.assertFalse(out.get("ok"), (name, out))

    def test_forged_e11_input_fails(self):
        e = json.load(open(E11))
        e["release"]["id"] = "forged-release"
        p = os.path.join(self.tmp, "forged-e11.json")
        open(p, "w").write(json.dumps(e))
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        rc, out = self.run_case("forged_e11", lambda X: X.update(e11_export_sha256=h), e11=p)
        self.assertNotEqual(rc, 0)
        self.assertTrue(any("pinned published r9" in x for x in out.get("problems", [])), out)


if __name__ == "__main__":
    unittest.main()
