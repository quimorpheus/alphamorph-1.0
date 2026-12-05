"""alphamorph-verify tests (both lineages). Python >= 3.9 with pyca/cryptography; OpenSSL >= 3.5 CLI for disposable SLH-DSA
keys (fixtures, cross-checks); Go 1.27.4 to build the Go lineage (otherwise the prebuilt binary for this host is used).

    python -m unittest -v tests.test_public_verifier          (from the package directory)

  * SLH-DSA-SHA2-256s pure-Python verifier: NIST ACVP sigVer (internal, external/pure, pre-hash rejected as pure) and
    OpenSSL-made signatures (valid, tampered, wrong context, wrong length);
  * conformance vectors (154 cases + 23 state steps) in both lineages, and in the Python lineage with the OpenSSL backend;
  * CLI parity for every subcommand (incl. `paper`, paper:v1) on disposable fixtures: identical status, code, exit code and result fields;
  * usage errors exit 2 in both;
  * checkpoint statement-log differential: mutated, re-linked and re-signed logs (compromised-signer model) classify
    identically in both;
  * acceptance (fixtures, --require-all) passes, and FAILS when a verifier accepts a negative;
  * state files written by one lineage are read by the other; bin/SHA256SUMS matches the prebuilt binaries.
All keys are disposable and deleted in tearDownModule.
"""
import base64
import copy
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PKG, "python"))
sys.path.insert(0, os.path.join(PKG, "selftest"))
import evoprov as E          # noqa: E402
import make_fixtures as MF   # noqa: E402
import pqr_verify as V       # noqa: E402
import slhdsa                # noqa: E402

PY = [sys.executable, os.path.join(PKG, "python", "alphamorph_verify.py")]
SCRATCH = os.environ.get("TMPDIR") or tempfile.gettempdir()
W = GO = FX = PUB = ROOT = REC = None
AT = None


def host_bin():
    osn = {"Darwin": "darwin", "Linux": "linux"}.get(platform.system())
    arch = {"x86_64": "amd64", "AMD64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine())
    return os.path.join(PKG, "bin", "alphamorph-verify-%s-%s" % (osn, arch))


def setUpModule():
    global W, GO, FX, PUB, ROOT, REC, AT
    W = tempfile.mkdtemp(prefix="amv-test-", dir=SCRATCH)
    GO = os.path.join(W, "alphamorph-verify-go")
    env = dict(os.environ, GOTOOLCHAIN="local", CGO_ENABLED="0", GOFLAGS="-mod=readonly", GOCACHE=os.path.join(W, "gocache"))
    try:
        subprocess.run(["go", "-C", os.path.join(PKG, "go"), "build", "-trimpath", "-o", GO, "."], check=True, env=env,
                       capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        GO = host_bin()
    FX = os.path.join(W, "fx")
    p = subprocess.run([sys.executable, os.path.join(PKG, "selftest", "make_fixtures.py"), FX, "--keydir-parent", W],
                       check=True, capture_output=True, text=True)
    assert "removed: True" in p.stdout, p.stdout
    PUB = os.path.join(FX, "published")
    pins = dict(ln.split() for ln in readtext(os.path.join(FX, "PINS.txt")).splitlines()[1:])
    ROOT, REC = pins["root_keyid"], pins["recovery_keyid"]
    AT = MF.utc(MF.datetime.datetime.now(MF.UTC) + MF.datetime.timedelta(hours=1))


def tearDownModule():
    shutil.rmtree(W, ignore_errors=True)


def cli(impl, args):
    p = subprocess.run((PY if impl == "py" else [GO]) + args, capture_output=True, text=True)
    out = None
    if p.stdout.strip():
        try:
            out = json.loads(p.stdout.strip().splitlines()[-1])
        except ValueError:
            pass
    return p.returncode, out, p.stderr


def pin_args(trust=None):
    return ["--root-keyid", ROOT, "--recovery-keyid", REC, "--trust-dir", trust or os.path.join(PUB, "trust"), "--at", AT, "--json"]


NORMALISE_DROP = ("verifier", "detail", "warnings")


def jload(p):
    with open(p) as f:
        return json.load(f)


def jdump(o, p):
    with open(p, "w") as f:
        json.dump(o, f)


def readtext(p):
    with open(p) as f:
        return f.read()


def readbytes(p):
    with open(p, "rb") as f:
        return f.read()


def norm(o):
    return None if o is None else {k: v for k, v in o.items() if k not in NORMALISE_DROP}


# ---------------------------------------------------------------- SLH-DSA (pure Python, stdlib)
class SlhDsa(unittest.TestCase):
    def test_acvp_sigver(self):
        with open(os.path.join(PKG, "vectors", "acvp", "SLH-DSA-sigVer-FIPS205.internalProjection.json")) as f:
            doc = json.load(f)
        n = 0
        for g in doc["testGroups"]:
            self.assertEqual(g["parameterSet"], "SLH-DSA-SHA2-256s")
            for t in g["tests"]:
                pk, m, s = (bytes.fromhex(t[k]) for k in ("pk", "message", "signature"))
                if g["signatureInterface"] == "internal":
                    got, want = slhdsa.verify_internal(m, s, pk), t["testPassed"]
                else:
                    got = slhdsa.verify(m, s, pk, bytes.fromhex(t.get("context", "")))
                    want = t["testPassed"] if g["preHash"] == "pure" else False      # pre-hash never passes as pure
                self.assertEqual(got, want, "tcId %d (%s)" % (t["tcId"], t.get("reason")))
                n += 1
        self.assertEqual(n, 42)

    @unittest.skipUnless(os.path.exists(V.OPENSSL), "OpenSSL CLI not available")
    def test_openssl_signatures(self):
        k = MF.SlhKey(W)
        try:
            alg, raw = V.spki_parse(k.spki)
            for msg in (b"\x00", b"x", os.urandom(1000), V.pae(V.PT_TRUST, b'{"a":1}')):
                sig = k.sign(msg)
                self.assertTrue(slhdsa.verify(msg, sig, raw))
                self.assertFalse(slhdsa.verify(msg + b"\0", sig, raw))
                bad = bytearray(sig)
                bad[random.randrange(len(bad))] ^= 0x10
                self.assertFalse(slhdsa.verify(msg, bytes(bad), raw))
                self.assertFalse(slhdsa.verify(msg, sig, raw, ctx=b"c"))
                self.assertFalse(slhdsa.verify(msg, sig[:-1], raw))
                self.assertFalse(slhdsa.verify(msg, sig, raw[:-1]))
        finally:
            os.remove(k.path)


# ---------------------------------------------------------------- conformance vectors
class Vectors(unittest.TestCase):
    def check(self, argv, n):
        p = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout[-2000:])
        self.assertIn("%d cases, 0 mismatches" % n, p.stdout)

    def test_both_lineages(self):
        for f, n in (("pqr3-conformance-v2.json", 154), ("pqr3-state-scenarios-v1.json", 23)):
            path = os.path.join(PKG, "vectors", f)
            self.check(PY + ["vectors", path], n)
            self.check([GO, "vectors", path], n)

    @unittest.skipUnless(os.path.exists(V.OPENSSL), "OpenSSL CLI not available")
    def test_python_with_openssl_backend(self):
        self.check(PY + ["vectors", os.path.join(PKG, "vectors", "pqr3-conformance-v2.json"), "--backend", "openssl-cli"], 154)


# ---------------------------------------------------------------- CLI parity
class CliParity(unittest.TestCase):
    def same(self, args, want_exit, want_status=None, want_code=None):
        r = {impl: cli(impl, args) for impl in ("py", "go")}
        for impl, (rc, out, err) in r.items():
            self.assertEqual(rc, want_exit, "%s %s: %s %s" % (impl, args[:1], out, err[-300:]))
            if want_status:
                self.assertEqual(out["status"], want_status, (impl, out))
            if want_code:
                self.assertEqual(out["code"], want_code, (impl, out))
        self.assertEqual(norm(r["py"][1]), norm(r["go"][1]))
        return r["py"][1]

    def rel(self, tag="r901"):
        d = os.path.join(PUB, "releases", tag)
        return d, os.path.join(d, "%s.release.intoto.dsse.json" % tag)

    def test_trust(self):
        o = self.same(["trust"] + pin_args(), 0, "TRUST_RESOLVED", "OK")
        self.assertEqual(o["current_root"]["keyid"], ROOT)
        self.assertEqual(len(o["delegations"]), 2)
        self.assertTrue(o["pinned_root"]["fingerprint"].startswith("SLH-DSA-SHA2-256S "))
        self.same(["trust", "--trust-file", os.path.join(PUB, "trust", "ROOT.json"), "--trust-dir", os.path.join(PUB, "trust"),
                   "--at", AT, "--json"], 0, "TRUST_RESOLVED")
        far = MF.utc(MF.datetime.datetime.now(MF.UTC) + MF.datetime.timedelta(days=200))
        self.same(["trust"] + pin_args()[:-3] + ["--at", far, "--json"], 3, "STALE_REVOCATION_DATA")
        self.same(["trust", "--root-keyid", "sha256:" + "0" * 64, "--trust-dir", os.path.join(PUB, "trust"), "--json"], 1, "FAIL",
                  "E_ROOT_UNTRUSTED")

    def test_release(self):
        d, env = self.rel()
        tb = os.path.join(d, "alphamorph-research-r901.tar.gz")
        o = self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--tarball", tb], 0, "ARTIFACT_VERIFIED")
        self.assertEqual(o["verified_subjects"], ["alphamorph-research-r901.tar.gz"])
        self.same(["release"] + pin_args() + ["--envelope", env, "--latest", "--tree", os.path.join(d, "tree")], 0, "ARTIFACT_VERIFIED")
        self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--signature-only"], 4, "SIGNATURE_ONLY")
        self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r900", "--signature-only"], 1, "FAIL", "E_RELEASE_MISMATCH")
        self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--tarball", tb, "--expected-tarball-sha256",
                                               "0" * 64], 1, "FAIL", "E_RELEASE_MISMATCH")
        far = MF.utc(MF.datetime.datetime.now(MF.UTC) + MF.datetime.timedelta(days=200))
        self.same(["release"] + pin_args()[:-3] + ["--at", far, "--allow-stale-revocations", "--json", "--envelope", env,
                                                   "--release", "r901", "--tarball", tb], 3, "STALE_REVOCATION_DATA")
        # tree tamper
        t2 = os.path.join(W, "tree-tamper")
        shutil.rmtree(t2, ignore_errors=True)
        shutil.copytree(os.path.join(d, "tree"), t2)
        with open(os.path.join(t2, "README.md"), "a") as f:
            f.write("x")
        self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--tree", t2], 1, "FAIL", "E_TREE_MISMATCH")
        os.remove(os.path.join(t2, "README.md"))
        with open(os.path.join(t2, "EXTRA"), "w") as f:
            f.write("x")
        self.same(["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--tree", t2], 1, "FAIL", "E_TREE_MISMATCH")

    def test_checkpoint(self):
        cd = os.path.join(PUB, "checkpoints")
        base = ["checkpoint"] + pin_args() + ["--log-dir", cd, "--policy", os.path.join(cd, "policy.json")]
        ops = [os.path.join(cd, "openings", f) for f in sorted(os.listdir(os.path.join(cd, "openings")))]
        o = self.same(base + sum((["--opening", x] for x in ops), []), 0, "ARTIFACT_VERIFIED")
        self.assertEqual(o["statements"], 3)
        self.assertEqual(len(o["openings"]), 2)
        self.same(base + ["--signature-only"], 4, "SIGNATURE_ONLY")
        # policy pins: wrong origin, wrong mode, unknown key set
        for mut in (lambda p: p.update(origin="other"), lambda p: p["families"]["engine_ledger"].update(mode="public"),
                    lambda p: p.update(keyset_ids=["sha256:" + "1" * 64])):
            pol = jload(os.path.join(cd, "policy.json"))
            mut(pol)
            pp = os.path.join(W, "policy-mut.json")
            jdump(pol, pp)
            self.same(["checkpoint"] + pin_args() + ["--log-dir", cd, "--policy", pp, "--signature-only"], 1, "FAIL", "E_LOG_INVALID")
        # an opening against a size no statement attests, a wrong row, a wrong salt
        o1 = jload(ops[0])
        for mut, code in ((lambda o: o.update(size=o["size"] + 1), "E_OPENING_INVALID"),
                          (lambda o: o["row"].update(body=o["row"]["body"] + " "), "E_OPENING_INVALID"),
                          (lambda o: o.update(salt="00" * 32), "E_OPENING_INVALID"),
                          (lambda o: o.update(salt=None), "E_OPENING_INVALID"),
                          (lambda o: o.update(seq=o["seq"] + 1), "E_OPENING_INVALID")):
            x = copy.deepcopy(o1)
            mut(x)
            p = os.path.join(W, "opening-mut.json")
            jdump(x, p)
            self.same(base + ["--opening", p], 1, "FAIL", code)

    def test_ledger(self):
        led = os.path.join(PUB, "ledger")
        env = os.path.join(led, [f for f in os.listdir(led) if f.endswith(".dsse.json")][0])
        ls = os.path.join(led, "ls-remote-git.txt")
        o = self.same(["ledger"] + pin_args() + ["--envelope", env, "--tarball-dir", os.path.join(led, "tarballs"),
                                                  "--ls-remote", "git=" + ls], 0, "ARTIFACT_VERIFIED")
        self.assertEqual(len(o["verified_identifiers"]), 4)
        self.assertEqual(len(o["verified_subjects"]), 2)
        o = self.same(["ledger"] + pin_args() + ["--envelope", env, "--release", "r901", "--ls-remote", "git=" + ls], 0,
                      "ARTIFACT_VERIFIED")
        self.assertEqual(o["verified_identifiers"], ["r901:git.commit", "r901:git.tag_object"])
        self.same(["ledger"] + pin_args() + ["--envelope", env, "--signature-only"], 4, "SIGNATURE_ONLY")
        ident = os.path.join(W, "ident.json")
        for doc, code in (({"r900": {"tarball.bytes": 1}}, "E_IDENTIFIER_MISMATCH"),
                          ({"r900": {"git.nosuch": "x"}}, "E_IDENTIFIER_MISMATCH"),
                          ({"r5": {"git.commit": "0" * 40}}, "E_IDENTIFIER_MISMATCH")):
            with open(ident, "w") as f:
                json.dump(doc, f)
            self.same(["ledger"] + pin_args() + ["--envelope", env, "--identifiers", ident], 1, "FAIL", code)
        with open(env) as f:
            st = json.loads(base64.b64decode(json.load(f)["payload"]))
        good = {"r900": {"tarball.bytes": st["predicate"]["releases"][0]["tarball"]["bytes"], "tree_sha256":
                         st["predicate"]["releases"][0]["tree_sha256"]}}
        with open(ident, "w") as f:
            json.dump(good, f)
        o = self.same(["ledger"] + pin_args() + ["--envelope", env, "--identifiers", ident], 0, "ARTIFACT_VERIFIED")
        self.assertEqual(o["verified_identifiers"], ["r900:tarball.bytes", "r900:tree_sha256"])
        # a tarball of another release than the requested one
        self.same(["ledger"] + pin_args() + ["--envelope", env, "--release", "r901", "--tarball",
                                              os.path.join(led, "tarballs", "alphamorph-research-r900.tar.gz")], 1, "FAIL",
                  "E_SUBJECT_MISMATCH")

    def test_usage_errors_exit_2(self):
        d, env = self.rel()
        cd = os.path.join(PUB, "checkpoints")
        for args in (["release"] + pin_args() + ["--envelope", env, "--release", "r901"],          # no artifact, no --signature-only
                     ["release"] + pin_args() + ["--envelope", env, "--tarball", "x"],             # no binding
                     ["release", "--trust-dir", os.path.join(PUB, "trust"), "--envelope", env, "--release", "r901", "--signature-only"],
                     ["release"] + pin_args() + ["--trust-file", "x", "--envelope", env, "--release", "r901", "--signature-only"],
                     ["checkpoint"] + pin_args() + ["--log-dir", cd, "--policy", os.path.join(cd, "policy.json")],
                     ["ledger"] + pin_args() + ["--envelope", env],
                     ["release"] + pin_args() + ["--envelope", env, "--release", "r901", "--tarball", "/nonexistent"],
                     ["nosuch"], []):
            for impl in ("py", "go"):
                self.assertEqual(cli(impl, args)[0], 2, (impl, args))

    def test_state_files_interchangeable(self):
        st = os.path.join(W, "state-x.json")
        d0, e0 = self.rel("r900")
        d1, e1 = self.rel("r901")
        self.assertEqual(cli("py", ["release"] + pin_args() + ["--envelope", e1, "--latest", "--signature-only", "--state", st])[0], 4)
        rc, out, _ = cli("go", ["release"] + pin_args() + ["--envelope", e0, "--latest", "--signature-only", "--state", st])
        self.assertEqual((rc, out["code"]), (1, "E_RELEASE_ROLLBACK"))
        with open(st) as f:
            self.assertEqual(json.load(f)["release_high_water"], 901)
        rc, out, _ = cli("go", ["release"] + pin_args() + ["--envelope", e1, "--latest", "--signature-only", "--state", st])
        self.assertEqual(rc, 4)
        rc, out, _ = cli("py", ["release"] + pin_args() + ["--envelope", e0, "--latest", "--signature-only", "--state", st])
        self.assertEqual((rc, out["code"]), (1, "E_RELEASE_ROLLBACK"))


# ---------------------------------------------------------------- checkpoint --envelope (envelope-only mode) in both lineages
class CheckpointEnvelopeOnly(unittest.TestCase):
    """One operational envelope (checkpoint statement or PQR-4 discontinuity declaration) verified for signature, schema and
    role without a statement log: the public way to check the two signed discontinuity declarations. Fixtures are the
    conformance-vector objects (disposable keys), so the same bytes are judged by the vector runner and by both CLIs."""

    @classmethod
    def setUpClass(cls):
        vec = jload(os.path.join(PKG, "vectors", "pqr3-conformance-v2.json"))
        cls.O = vec["objects"]
        cls.case = [c for c in vec["cases"] if c["id"] == "ops-discontinuity-declaration-valid"][0]
        cls.trust = os.path.join(W, "vec-trust")
        os.makedirs(cls.trust)
        jdump({"spki": cls.case["anchors"]["root_spki"]}, os.path.join(cls.trust, "ROOT.json"))
        for t in cls.case["trust"]:
            jdump(cls.O[t], os.path.join(cls.trust, t + ".dsse.json"))

    def both(self, obj, want_exit, want_code, want_kind=None):
        p = os.path.join(W, "vec-" + obj + ".json")
        jdump(self.O[obj], p)
        args = ["checkpoint", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust, "--envelope", p,
                "--at", self.case["at"], "--json"]
        r = {impl: cli(impl, args) for impl in ("py", "go")}
        for impl, (rc, out, err) in r.items():
            self.assertEqual((rc, out["code"]), (want_exit, want_code), (impl, out, err[-300:]))
            self.assertEqual(out.get("kind"), want_kind, (impl, out))
        self.assertEqual(norm(r["py"][1]), norm(r["go"][1]))
        return r["py"][1]

    def test_declaration_signature_only(self):
        o = self.both("e_ops_decl", 4, "OK", "discontinuity-declaration")
        self.assertEqual(o["status"], "SIGNATURE_ONLY")
        self.assertEqual(o["declaration"]["declaration_id"], "TEST-DD-1")
        self.assertEqual((o["declaration"]["closed_log_id"], o["declaration"]["successor_log_id"], o["declaration"]["final_size"]), ("test#1", "test#2", 3))
        self.assertEqual([o["declaration"][k] for k in ("bridged", "predecessor_rows_carried", "history_inferred")], [False, False, False])

    def test_plain_checkpoint_envelope(self):
        self.both("e_ops", 4, "OK", "checkpoint")

    def test_declaration_negatives(self):
        self.both("e_ops_decl_bridged", 1, "E_STATEMENT")           # bridged = true
        self.both("e_ops_decl_noflag", 1, "E_STATEMENT")            # history_inferred missing
        self.both("e_ops_decl_same", 1, "E_STATEMENT")              # successor == closed instance
        self.both("e_ops_kind", 1, "E_STATEMENT")                   # unknown predicate.kind
        self.both("e_rel_decl", 1, "E_SCOPE")                       # signed by the release key set
        self.both("e_rel", 1, "E_STATEMENT")                        # a release statement is not a checkpoint envelope

    def test_envelope_mode_is_exclusive(self):
        p = os.path.join(W, "vec-e_ops_decl.json")
        jdump(self.O["e_ops_decl"], p)
        for impl in ("py", "go"):
            rc, _, _ = cli(impl, ["checkpoint", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust,
                                  "--envelope", p, "--signature-only", "--json"])
            self.assertEqual(rc, 2, impl)
            rc, _, _ = cli(impl, ["checkpoint", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust, "--json"])
            self.assertEqual(rc, 2, impl)


# ---------------------------------------------------------------- paper (separately published paper / reproduction package)
class PaperCli(unittest.TestCase):
    """`paper`: one REL-signed paper:v1 envelope (e.g. the AM-RP-001 Zenodo record) checked against the downloaded files.
    Fixtures are the conformance-vector objects (disposable keys): the real AM-RP-001 template filled with disposable values
    (signature-only; its published files are not in the repository) and the synthetic TEST-PAPER statement with its bytes."""

    @classmethod
    def setUpClass(cls):
        vec = jload(os.path.join(PKG, "vectors", "pqr3-conformance-v2.json"))
        cls.O = vec["objects"]
        cls.case = [c for c in vec["cases"] if c["id"] == "paper-valid-artifacts-verified"][0]
        cls.real = [c for c in vec["cases"] if c["id"] == "paper-am-rp-001-template-signature-only"][0]
        cls.trust = os.path.join(W, "paper-trust")
        os.makedirs(cls.trust)
        jdump({"spki": cls.case["anchors"]["root_spki"]}, os.path.join(cls.trust, "ROOT.json"))
        for t in cls.case["trust"]:
            jdump(cls.O[t], os.path.join(cls.trust, t + ".dsse.json"))
        cls.files = os.path.join(W, "paper-files")
        os.makedirs(cls.files)
        for n, b in cls.case["artifacts"].items():
            with open(os.path.join(cls.files, n), "wb") as f:
                f.write(base64.b64decode(b))

    def both(self, obj, extra, want_exit, want_code, at=None):
        p = os.path.join(W, "paper-" + obj + ".json")
        jdump(self.O[obj], p)
        args = ["paper", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust, "--envelope", p,
                "--at", at or self.case["at"], "--json"] + extra
        r = {impl: cli(impl, args) for impl in ("py", "go")}
        for impl, (rc, out, err) in r.items():
            self.assertEqual((rc, out["code"]), (want_exit, want_code), (impl, out, err[-300:]))
        self.assertEqual(norm(r["py"][1]), norm(r["go"][1]))
        return r["py"][1]

    def test_files_verified(self):
        fl = [x for n in sorted(os.listdir(self.files)) for x in ("--file", os.path.join(self.files, n))]
        o = self.both("e_paper", fl, 0, "OK")
        self.assertEqual(o["status"], "ARTIFACT_VERIFIED")
        self.assertEqual(o["verified_subjects"], sorted(os.listdir(self.files)))
        self.assertEqual(o["unverified_subjects"], [])
        self.assertEqual((o["paper"]["id"], o["paper"]["doi"], o["paper"]["version"]), ("TEST-PAPER", "10.5281/zenodo.99999999", "1.0"))
        self.assertIsNone(o["release"])

    def test_one_file_and_signature_only(self):
        one = os.path.join(self.files, "TEST-PAPER_v1.0_paper.pdf")
        o = self.both("e_paper", ["--file", one], 0, "OK")
        self.assertEqual((o["verified_subjects"], o["unverified_subjects"]), (["TEST-PAPER_v1.0_paper.pdf"], ["TEST-PAPER_v1.0_package.zip"]))
        o = self.both("e_paper", ["--signature-only"], 4, "OK")
        self.assertEqual(o["status"], "SIGNATURE_ONLY")

    def test_negatives(self):
        bad = os.path.join(W, "TEST-PAPER_v1.0_paper.pdf")              # same base name, different bytes
        with open(bad, "wb") as f:
            f.write(b"not the published bytes")
        self.both("e_paper", ["--file", bad], 1, "E_SUBJECT_MISMATCH")
        other = os.path.join(W, "unknown.pdf")
        shutil.copy(os.path.join(self.files, "TEST-PAPER_v1.0_paper.pdf"), other)
        self.both("e_paper", ["--file", other], 1, "E_SUBJECT_MISMATCH")      # a file that is not a subject
        self.both("e_paper_tamper", ["--signature-only"], 1, "E_BAD_SIGNATURE")
        self.both("e_paper_ops", ["--signature-only"], 1, "E_SCOPE")
        self.both("e_paper_sig", ["--signature-only"], 1, "E_STATEMENT")
        self.both("e_rel", ["--signature-only"], 1, "E_STATEMENT")           # a release statement is not a paper
        for impl in ("py", "go"):                                             # a paper envelope is refused by `release`
            p = os.path.join(W, "paper-e_paper.json")
            rc, out, _ = cli(impl, ["release", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust, "--envelope", p,
                                    "--release", "r99", "--signature-only", "--at", self.case["at"], "--json"])
            self.assertEqual((rc, out["code"]), (1, "E_STATEMENT"), impl)

    def test_real_am_rp_001_template(self):
        o = self.both("e_paper_real", ["--signature-only"], 4, "OK", at=self.real["at"])
        self.assertEqual((o["paper"]["id"], o["paper"]["doi"], o["paper"]["record_id"]), ("AM-RP-001", "10.5281/zenodo.24838408", 24838408))
        self.assertEqual(len(o["unverified_subjects"]), 4)

    def test_usage(self):
        p = os.path.join(W, "paper-e_paper.json")
        jdump(self.O["e_paper"], p)
        for impl in ("py", "go"):
            rc, _, _ = cli(impl, ["paper", "--root-keyid", self.case["anchors"]["root_keyid"], "--trust-dir", self.trust, "--envelope", p, "--json"])
            self.assertEqual(rc, 2, impl)


# ---------------------------------------------------------------- checkpoint statement-log differential
class CheckpointDifferential(unittest.TestCase):
    """Compromised-signer model: a statement is altered, every later statement re-linked (prev digests, statement-log roots,
    optionally subjects), all re-signed with the delegated operational keys. Both lineages must classify identically."""

    @classmethod
    def setUpClass(cls):
        cls.kd = tempfile.mkdtemp(prefix="amv-diff-keys-", dir=W)
        os.chmod(cls.kd, 0o700)
        root = MF.SlhKey(cls.kd)
        cls.ops = [MF.PycaKey(V.CLASSICAL), MF.PycaKey(V.PQ)]
        now = MF.datetime.datetime.now(MF.UTC).replace(microsecond=0)
        d = MF.datetime.timedelta(days=1)
        cls.trust = os.path.join(W, "diff-trust")
        os.makedirs(cls.trust)
        MF.write_json(os.path.join(cls.trust, "ROOT.json"), {"spki": MF.b64e(root.spki)})
        tenv = lambda st: MF.envelope(V.canon(st), V.PT_TRUST, [root])          # noqa: E731
        MF.write_json(os.path.join(cls.trust, "d.dsse.json"), tenv(MF.delegation(root, 1, "operational", cls.ops, now - d, now + 90 * d)))
        MF.write_json(os.path.join(cls.trust, "r.dsse.json"), tenv(MF.revocations(root, 1, now - d, now + 100 * d)))
        cls.root = root.keyid
        shutil.rmtree(cls.kd)                                     # the root key is no longer needed
        cd = os.path.join(PUB, "checkpoints")
        cls.payloads = [base64.b64decode(jload(os.path.join(cd, "statements", f))["payload"])
                        for f in sorted(os.listdir(os.path.join(cd, "statements")))]
        cls.proofs = os.path.join(cd, "proofs")
        pol = jload(os.path.join(cd, "policy.json"))
        pol["keyset_ids"] = [V.keyset_id([k.keyid for k in cls.ops])]
        cls.policy = os.path.join(W, "diff-policy.json")
        jdump(pol, cls.policy)
        cls.n = 0

    def relink(self, stmts, i, mut, resubject):
        """Re-sign-ready payloads: every statement names the new key set; statements >= 1 get correct prev digests and
        statement-log roots; the mutation is applied to statement i AFTER its links are set; subjects optionally recomputed."""
        ks = V.keyset_id([k.keyid for k in self.ops])
        out = []
        for j, s in enumerate(stmts):
            p = s["predicate"]
            p["attestor"]["keyset_id"] = ks
            if j > 0:
                dg = E.digests(out[j - 1])
                p["prev"] = {"statement_seq": j - 1, "sha256": dg["sha256"], "sha3_512": dg["sha3_512"]}
                t = E.Tree()
                for x in out:
                    t.append(E.statement_leaf_input(x))
                p["statement_log"] = {"size": t.size, "root": t.root().hex()}
            if j == i and mut is not None:
                mut(p)
            if resubject and j == i and isinstance(p.get("families"), list):
                subs = [{"name": "%s/%s@%d" % (p["origin"], f["log_id"], f["size"]), "digest": {"rfc9162_sha256": f["root"]}}
                        for f in p["families"] if isinstance(f, dict) and type(f.get("size")) is int and f["size"] > 0
                        and isinstance(f.get("root"), str) and isinstance(f.get("log_id"), str)]
                if subs:
                    s["subject"] = subs
            out.append(V.canon(s))
        return out

    def run_both(self, payloads):
        self.n += 1
        d = os.path.join(W, "diff-%03d" % self.n)
        os.makedirs(os.path.join(d, "statements"))
        shutil.copytree(self.proofs, os.path.join(d, "proofs"))
        for i, p in enumerate(payloads):
            MF.write_json(os.path.join(d, "statements", "%06d.dsse.json" % i), MF.envelope(p, V.PT_INTOTO, self.ops))
        args = ["checkpoint", "--root-keyid", self.root, "--trust-dir", self.trust, "--log-dir", d, "--policy", self.policy,
                "--signature-only", "--json"]
        r = {impl: cli(impl, args) for impl in ("py", "go")}
        shutil.rmtree(d)
        return {impl: (rc, out["status"] if out else None, out["code"] if out else None) for impl, (rc, out, _) in r.items()}

    def test_baseline_relinked_passes(self):
        stmts = [json.loads(p) for p in self.payloads]
        r = self.run_both(self.relink(stmts, -1, None, False))
        self.assertEqual(r["py"], r["go"])
        self.assertEqual(r["py"][1], "SIGNATURE_ONLY", r)

    def test_boolean_for_integer_is_rejected(self):
        """Strict integers: JSON true where the integer 1 is expected (statement_seq, statement_log.size) FAILS in both lineages."""
        for mut in (lambda p: p.update(statement_seq=True), lambda p: p["statement_log"].update(size=True),
                    lambda p: p["prev"].update(statement_seq=True)):
            stmts = [json.loads(p) for p in self.payloads]
            r = self.run_both(self.relink(stmts, 1, mut, False))
            self.assertEqual(r["py"], r["go"])
            self.assertEqual(r["py"][1:], ("FAIL", "E_LOG_INVALID"), r)

    def test_mutations_agree(self):
        rng = random.Random(20261204)
        values = [True, False, None, 0, 1, 2, -1, "", "x", "normal", "withheld", [], {}, "engine_ledger#1\n", "0" * 64,
                  "0" * 64 + "\n", "public", "salted", "gap"]
        targeted = [
            lambda p: p.update(statement_seq=True),
            lambda p: p["families"][0].update(size=True),
            lambda p: p["families"][0].update(size=p["families"][0]["size"] + 1),
            lambda p: p["families"][0].update(log_id=p["families"][0]["log_id"] + "\n"),
            lambda p: p["families"].pop(),
            lambda p: p["families"].append(copy.deepcopy(p["families"][0])),
            lambda p: p["epoch"].update(id=p["epoch"]["id"] + 1),
            lambda p: p["epoch"].update(kind="gap"),
            lambda p: p.update(closed_logs=[{"log_id": 5, "final_size": 0, "final_root": "", "reason": "x", "successor": None,
                                             "predecessor_rows_carried": False, "authorisation": None}]),
            lambda p: p.update(opened_logs=[{"log_id": "engine_ledger#2", "reason": "first_seen", "predecessor": [1]}]),
            lambda p: p.update(spec="PQR-4/1"),
            lambda p: p["families"][0].update(completeness=3),
            lambda p: p["families"][0].update(status="withheld"),
            lambda p: p["families"][0].update(status="withheld", withheld="x"),
            lambda p: p["families"][0].update(mode="public"),
            lambda p: p["families"][0].update(new_leaves=True),
            lambda p: p["families"][0].update(first_seq=None, last_seq=None),
            lambda p: p["families"][0].update(leafstream_sha3_512="zz"),
            lambda p: p.pop("software"),
            lambda p: p.update(prev=None),
            lambda p: p["statement_log"].update(size=True),
            lambda p: p["families"][0].update(root=p["families"][0]["root"] + "\n"),
            lambda p: p["families"][0].update(consistency_from=0),
            lambda p: p["families"][1].update(log_id="releases#2"),
        ]
        results, outcomes = [], set()
        for k, mut in enumerate(targeted + [None] * 16):
            stmts = [json.loads(p) for p in self.payloads]
            i = 1 + k % 2
            if mut is None:                             # random type substitution in a random family field
                fi, key_pick, val = rng.randrange(2), rng.random(), copy.deepcopy(rng.choice(values))

                def mut(p, fi=fi, key_pick=key_pick, val=val):
                    f = p["families"][fi]
                    keys = sorted(f)
                    f[keys[int(key_pick * len(keys))]] = val
            try:
                payloads = self.relink(stmts, i, mut, resubject=bool(k % 3))
            except (V.Fail, KeyError, IndexError, TypeError):
                continue
            r = self.run_both(payloads)
            results.append((k, r))
            outcomes.add((r["py"][1], r["py"][2]))
            self.assertEqual(r["py"], r["go"], "mutation %d" % k)
        self.assertGreaterEqual(len(results), 30)
        self.assertIn(("FAIL", "E_LOG_INVALID"), outcomes)
        passed = [k for k, r in results if r["py"][1] != "FAIL"]
        print("\n    [measured] %d mutated, re-linked, re-signed checkpoint logs; identical in both lineages; outcomes: %s; "
              "accepted mutation ids: %s" % (len(results), sorted(outcomes, key=str), passed), end=" ")


# ---------------------------------------------------------------- acceptance
class Acceptance(unittest.TestCase):
    def acc(self, go, extra=()):
        return subprocess.run([sys.executable, os.path.join(PKG, "acceptance.py"), "--root-keyid", ROOT, "--recovery-keyid", REC,
                               "--published", PUB, "--adversarial", os.path.join(FX, "adversarial"), "--python",
                               " ".join(PY), "--go", go, "--workdir-parent", W] + list(extra), capture_output=True, text=True)

    def test_fixtures_require_all_pass(self):
        p = self.acc(GO, ["--require-all"])
        self.assertEqual(p.returncode, 0, p.stdout[-3000:])
        self.assertIn("required negative classes exercised: 11/11", p.stdout)
        self.assertIn("ACCEPTANCE: PASS", p.stdout)

    def test_accepting_verifier_is_caught(self):
        fake = os.path.join(W, "fake-go.sh")
        with open(fake, "w") as f:                 # a "verifier" that accepts everything
            f.write("#!/bin/sh\ncase \"$1\" in vectors) echo '154 cases, 0 mismatches'; exit 0;; esac\n"
                    "echo '{\"status\":\"ARTIFACT_VERIFIED\",\"code\":\"OK\"}'; exit 0\n")
        os.chmod(fake, 0o755)
        p = self.acc(fake)
        self.assertEqual(p.returncode, 1)
        self.assertIn("ACCEPTANCE: FAIL", p.stdout)


class Binaries(unittest.TestCase):
    def test_bin_sha256sums(self):
        sums = os.path.join(PKG, "bin", "SHA256SUMS")
        lines = readtext(sums).split("\n")
        n = 0
        for ln in filter(None, lines):
            h, name = ln.split()
            self.assertEqual(hashlib.sha256(readbytes(os.path.join(PKG, "bin", name))).hexdigest(), h, name)
            n += 1
        self.assertEqual(n, 3)

    def test_host_binary_runs_vectors(self):
        b = host_bin()
        if not os.path.exists(b):
            self.skipTest("no prebuilt binary for this host")
        p = subprocess.run([b, "vectors", os.path.join(PKG, "vectors", "pqr3-conformance-v2.json")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn("154 cases, 0 mismatches", p.stdout)


if __name__ == "__main__":
    unittest.main()
