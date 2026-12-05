#!/usr/bin/env python3
"""Tests over the committed TEST-ONLY demo output (post-quantum/demo/sample-output/).

    python3 post-quantum/demo/tests/test_sample_output.py -v

Needs Python >= 3.9 with pyca/cryptography >= 48 (ML-DSA) and the Go verifier binary for this host
(post-quantum/verifier/bin/alphamorph-verify-<os>-<arch>, or AMV_GO). Env PYTHON selects the interpreter used to run the
Python verifier lineage (default: this interpreter).

What is proved, in both verifier lineages:
  * the demo envelopes FAIL against ANY root pin other than the demo root (zero, random, recovery-as-root,
    key-set-id-as-root), and the verifiers refuse to run without a pin at all;
  * they pass only under the demo pin (positive control), evaluated at the recorded verify_at time;
  * a urn:alphamorph:test-only statement FAILS in release, paper and checkpoint modes;
  * every signed demo payload is marked TEST-ONLY and no private key material is present;
  * the demo root is not a placeholder of the real root: the sample output pins differ from every value printed in the
    verifier documents (which carry placeholders only, the real root being published in Milestone B).
"""
import glob
import json
import os
import platform
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.dirname(HERE)
PQ = os.path.dirname(DEMO)
SAMPLE = os.path.join(DEMO, "sample-output")
VER = os.path.join(PQ, "verifier")
sys.path.insert(0, DEMO)
import demo_checks  # noqa: E402


def go_binary():
    if os.environ.get("AMV_GO"):
        return os.environ["AMV_GO"]
    osn = {"Linux": "linux", "Darwin": "darwin"}.get(platform.system(), "?")
    arch = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine(), "?")
    return os.path.join(VER, "bin", "alphamorph-verify-%s-%s" % (osn, arch))


def have_crypto():
    try:
        import cryptography.hazmat.primitives.asymmetric.mldsa  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(have_crypto() and os.access(go_binary(), os.X_OK), "needs pyca/cryptography >= 48 and the Go verifier")
class SampleOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        py = os.environ.get("PYTHON", sys.executable)
        cls.checks = demo_checks.Checks(SAMPLE, "%s %s" % (py, os.path.join(VER, "python", "alphamorph_verify.py")), go_binary())
        os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        cls.rc = cls.checks.go_()
        cls.by_id = {r["id"]: r for r in cls.checks.rows}

    def test_all_demo_checks_pass(self):
        self.assertEqual(self.rc, 0, [r for r in self.checks.rows if r["result"] != "PASS"])

    def test_demo_envelopes_fail_under_any_other_pin(self):
        rows = [r for r in self.checks.rows if r["id"].startswith("other-pin:")]
        self.assertEqual(len(rows), 24)          # 8 foreign pins x (release, ledger, checkpoint)
        for r in rows:
            self.assertEqual(r["result"], "PASS", r)
            self.assertIn("E_ROOT_UNTRUSTED", r["python"])
            self.assertIn("E_ROOT_UNTRUSTED", r["go"])

    def test_pin_is_required(self):
        self.assertEqual(self.by_id["pin-required"]["result"], "PASS")

    def test_positive_control_only_under_demo_pin(self):
        for k in ("demo-pin:release r901", "demo-pin:ledger", "demo-pin:checkpoint (envelope)"):
            self.assertEqual(self.by_id[k]["result"], "PASS", self.by_id[k])

    def test_test_only_predicate_rejected_everywhere(self):
        rows = [r for r in self.checks.rows if r["id"].startswith("test-only-predicate:")]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["result"] == "PASS" for r in rows), rows)


class StaticSampleOutput(unittest.TestCase):
    def test_no_private_key_material(self):
        for dp, dn, fn in os.walk(SAMPLE):
            for f in fn:
                self.assertFalse(f.endswith(".key"), f)
                with open(os.path.join(dp, f), "rb") as fh:
                    b = fh.read()
                self.assertNotIn(b"PRIVATE KEY", b, f)
                self.assertNotIn(b"AGE-SECRET-KEY", b, f)

    def test_marked_test_only(self):
        with open(os.path.join(SAMPLE, "DEMO.json")) as f:
            meta = json.load(f)
        self.assertEqual(meta["marker"], demo_checks.MARK)
        with open(os.path.join(SAMPLE, "published", "trust", "ROOT.json")) as f:
            self.assertIn(demo_checks.MARK, json.load(f)["label"])
        for name in ("README.md", "PINS.txt", "acceptance-report.txt", "demo-checks-report.txt"):
            with open(os.path.join(SAMPLE, name)) as f:
                self.assertIn(demo_checks.MARK, f.read(), name)

    def test_demo_root_is_not_published_as_a_real_root_anywhere(self):
        with open(os.path.join(SAMPLE, "DEMO.json")) as f:
            meta = json.load(f)
        hexes = {meta["root_keyid"].split(":")[1], meta["recovery_keyid"].split(":")[1]}
        for p in glob.glob(os.path.join(PQ, "*.md")) + glob.glob(os.path.join(PQ, "spec", "*.md")) + \
                glob.glob(os.path.join(VER, "*.md")) + [os.path.join(os.path.dirname(PQ), "POST-QUANTUM.md")]:
            if not os.path.exists(p):
                continue
            with open(p) as f:
                text = f.read()
            for h in hexes:
                self.assertNotIn(h, text, p)
            # documents carry placeholders for the real root, never a concrete root fingerprint
            self.assertIsNone(re.search(r"root (key ?id|fingerprint)[^\n]{0,40}sha256:[0-9a-f]{64}", text, re.I), p)


if __name__ == "__main__":
    unittest.main()
