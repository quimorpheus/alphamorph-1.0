#!/usr/bin/env python3
"""TEST-ONLY demo checks: the AlphaMorph verifiers never accept demo output as an AlphaMorph attestation.

    demo_checks.py DEMO_DIR --python "PY ../verifier/python/alphamorph_verify.py" --go GO_BINARY [--report FILE]

DEMO_DIR is the output of make_demo.py (or the committed sample-output/). Checks, in both verifier lineages:
  1. pin required: without a pinned root key id the verifiers refuse to run (usage error, exit 2);
  2. pin isolation: every demo release, ledger and checkpoint envelope FAILS (E_ROOT_UNTRUSTED) under any root pin other
     than the demo root: an all-zero key id, five random key ids, the demo recovery key id used as root, and the demo
     release key-set id used as root; the same envelope passes only under the demo pin (positive control);
  3. test-only predicate: a statement with predicateType urn:alphamorph:test-only, validly signed by the delegated TEST
     key sets, FAILS in release, paper and checkpoint modes (E_STATEMENT or E_SCOPE; same code in both lineages);
  4. markers: every signed demo payload carries the TEST-ONLY marker (release/ledger: predicate.test_only and
     predicate.issuer = urn:alphamorph:test-only; checkpoints: origin and software.attestor), ROOT.json's label is TEST-ONLY;
  5. no private key material: no *.key file and no "PRIVATE KEY" anywhere in DEMO_DIR.
Validity is evaluated at DEMO.json verify_at (generation time + 1 h) so that committed sample output stays checkable after
its TEST delegations and revocation lists expire. Exit 0 iff every check passes.
"""
import argparse
import base64
import glob
import json
import os
import secrets
import shlex
import subprocess
import sys

MARK = "TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION"
TEST_URN = "urn:alphamorph:test-only"


def run(impl, cmd, pins, trust, args, at):
    argv = list(impl) + [cmd] + pins + ["--trust-dir", trust] + list(args) + ["--json"] + (["--at", at] if at else [])
    p = subprocess.run(argv, capture_output=True, text=True)
    out = None
    if p.stdout.strip():
        try:
            out = json.loads(p.stdout.strip().splitlines()[-1])
        except ValueError:
            out = None
    status = (out or {}).get("status") or ("USAGE" if p.returncode == 2 else "?")
    code = (out or {}).get("code") or ""
    return p.returncode, status, code, (p.stderr or "").strip()[-200:]


class Checks:
    def __init__(self, demo, py, go, report=None):
        self.d = os.path.abspath(demo)
        self.impls = [("python", shlex.split(py)), ("go", [go])]
        with open(os.path.join(self.d, "DEMO.json")) as f:
            self.meta = json.load(f)
        self.at = self.meta["verify_at"]
        self.pub = os.path.join(self.d, "published")
        self.trust = os.path.join(self.pub, "trust")
        self.rows, self.report = [], report

    def pins(self, root, recovery=None):
        return ["--root-keyid", root, "--recovery-keyid", recovery or self.meta["recovery_keyid"]]

    def targets(self):
        r = os.path.join(self.pub, "releases", "r901")
        led = glob.glob(os.path.join(self.pub, "ledger", "*.dsse.json"))[0]
        st = sorted(glob.glob(os.path.join(self.pub, "checkpoints", "statements", "*.dsse.json")))
        return [("release r901", "release", ["--envelope", os.path.join(r, "r901.release.intoto.dsse.json"), "--release", "r901",
                                            "--tarball", os.path.join(r, "alphamorph-research-r901.tar.gz")], "ARTIFACT_VERIFIED"),
                ("ledger", "ledger", ["--envelope", led, "--release", "r901", "--signature-only"], "SIGNATURE_ONLY"),
                ("checkpoint (envelope)", "checkpoint", ["--envelope", st[-1]], "SIGNATURE_ONLY")]

    def row(self, cid, desc, expected, res, ok):
        self.rows.append({"id": cid, "description": desc, "expected": expected,
                          "python": "%s %s (exit %d)" % (res["python"][1], res["python"][2], res["python"][0]),
                          "go": "%s %s (exit %d)" % (res["go"][1], res["go"][2], res["go"][0]), "result": "PASS" if ok else "FAIL"})

    def both(self, cmd, pins, args, trust=None):
        return {n: run(i, cmd, pins, trust or self.trust, args, self.at) for n, i in self.impls}

    def go_(self):
        demo_pins = self.pins(self.meta["root_keyid"])
        # 1. pin required
        name, cmd, args, _ = self.targets()[0]
        res = {n: run(i, cmd, [], self.trust, args, self.at) for n, i in self.impls}
        self.row("pin-required", "no --root-keyid / --trust-file: verifier refuses", "usage error (exit 2)", res,
                 all(r[0] == 2 for r in res.values()))
        # 2. pin isolation (+ positive control)
        others = [("zero", "sha256:" + "0" * 64)] + [("random-%d" % i, "sha256:" + secrets.token_hex(32)) for i in range(5)] + \
                 [("recovery-as-root", self.meta["recovery_keyid"]), ("rel-keyset-as-root", self.meta["rel_keyset_id"])]
        for name, cmd, args, want in self.targets():
            res = self.both(cmd, demo_pins, args)
            self.row("demo-pin:" + name, "%s under the demo pin (positive control)" % name, want, res,
                     all(r[0] in (0, 4) and r[1] == want for r in res.values()))
            for oname, pin in others:
                res = self.both(cmd, self.pins(pin), args)
                self.row("other-pin:%s:%s" % (oname, name.split()[0]), "%s under root pin %s" % (name, oname),
                         "FAIL E_ROOT_UNTRUSTED", res, all(r[0] == 1 and r[2] == "E_ROOT_UNTRUSTED" for r in res.values()))
        # 3. test-only predicate rejected in every mode
        ex = os.path.join(self.d, "extra")
        r = os.path.join(self.pub, "releases", "r901")
        for env in ("test-only-predicate.rel.dsse.json", "test-only-predicate.ops.dsse.json"):
            e = os.path.join(ex, env)
            for mode, args in (("release", ["--envelope", e, "--release", "r901", "--tarball",
                                            os.path.join(r, "alphamorph-research-r901.tar.gz")]),
                               ("paper", ["--envelope", e, "--signature-only"]),
                               ("checkpoint", ["--envelope", e])):
                res = self.both(mode, demo_pins, args)
                ok = all(x[0] == 1 and x[2] in ("E_STATEMENT", "E_SCOPE") for x in res.values()) and \
                    res["python"][2] == res["go"][2]
                self.row("test-only-predicate:%s:%s" % (env.split(".")[1], mode),
                         "predicateType %s signed by the TEST %s key set, %s mode" % (TEST_URN, env.split(".")[1].upper(), mode),
                         "FAIL E_STATEMENT|E_SCOPE", res, ok)
        # 4. markers
        bad = []
        with open(os.path.join(self.trust, "ROOT.json")) as f:
            if MARK not in json.load(f).get("label", ""):
                bad.append("ROOT.json label")
        for p in sorted(glob.glob(os.path.join(self.pub, "**", "*.dsse.json"), recursive=True)):
            with open(p) as f:
                env = json.load(f)
            st = json.loads(base64.b64decode(env["payload"]))
            if "_type" in st and st.get("_type", "").startswith("urn:alphamorph:trust:"):
                continue      # root-signed trust statements carry no free-text field; ROOT.json label is checked above
            pr = st.get("predicate", {})
            okm = (pr.get("test_only") == MARK and pr.get("issuer") == TEST_URN) or \
                  (pr.get("origin") == self.meta["checkpoint_origin"] and pr.get("software", {}).get("attestor") == MARK)
            if not okm:
                bad.append(os.path.relpath(p, self.d))
        self.rows.append({"id": "markers", "description": "every signed demo payload and ROOT.json carry the TEST-ONLY marker",
                          "expected": "all marked", "python": "-", "go": "-",
                          "result": "PASS" if not bad else "FAIL"})
        if bad:
            self.rows[-1]["python"] = "unmarked: " + ", ".join(bad[:3])
        # 5. no private key material
        leaks = []
        for dp, dn, fn in os.walk(self.d):
            for f in fn:
                p = os.path.join(dp, f)
                with open(p, "rb") as fh:
                    if f.endswith(".key") or b"PRIVATE KEY" in fh.read():
                        leaks.append(os.path.relpath(p, self.d))
        self.rows.append({"id": "no-private-keys", "description": "no *.key file and no 'PRIVATE KEY' in the demo output",
                          "expected": "none", "python": "-", "go": "-", "result": "PASS" if not leaks else "FAIL"})
        return self.print()

    def print(self):
        w = [max(len(str(r[k])) for r in self.rows + [{"id": "id", "expected": "expected", "python": "python", "go": "go"}])
             for k in ("id", "expected", "python", "go")]
        lines = ["%-*s  %-*s  %-*s  %-*s  %s" % (w[0], "id", w[1], "expected", w[2], "python", w[3], "go", "result"),
                 "-" * (sum(w) + 16)]
        for r in self.rows:
            lines.append("%-*s  %-*s  %-*s  %-*s  %s" % (w[0], r["id"], w[1], r["expected"], w[2], r["python"], w[3], r["go"],
                                                        r["result"]))
        n_fail = sum(r["result"] != "PASS" for r in self.rows)
        lines.append("")
        lines.append("demo checks: %d rows, %d PASS, %d FAIL" % (len(self.rows), len(self.rows) - n_fail, n_fail))
        lines.append("DEMO ISOLATION: %s" % ("PASS" if n_fail == 0 else "FAIL"))
        text = "\n".join(lines)
        print(text)
        if self.report:
            with open(self.report, "w") as f:
                f.write(MARK + "\n\n" + text + "\n")
        return 0 if n_fail == 0 else 1


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("demo")
    ap.add_argument("--python", required=True)
    ap.add_argument("--go", required=True)
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    return Checks(a.demo, a.python, a.go, a.report).go_()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
