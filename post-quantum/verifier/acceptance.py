#!/usr/bin/env python3
"""Post-ceremony acceptance for alphamorph-verify (run through acceptance.sh). Python standard library only.

Runs BOTH verifier implementations over a directory of published outputs, then runs tamper and signature-downgrade
negatives on COPIES of those outputs and requires every negative to FAIL in both implementations with the same code.
Nothing in the published directory is modified. See VERIFY.md section 6 for the directory layout.

    acceptance.py --root-keyid sha256:<hex> [--recovery-keyid sha256:<hex> ... --recovery-threshold N]
                  --published DIR [--adversarial DIR] --python "CMD" --go BIN [--at UTC] [--require-all] [--report FILE]
"""
import argparse
import base64
import datetime
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RE_TAG = re.compile(r"r(0|[1-9][0-9]{0,5})(\.[1-9][0-9]{0,5})?")   # rN or point release rN.M (policy v2.1)
RE_HEX64 = re.compile(rb"[0-9a-f]{64}")
ED_SIG, ML_SIG = 64, 3309
# negatives the task list requires; with --require-all none of them may be N/A
REQUIRED = ["payload-byte-flip", "sig-flip-mldsa", "sig-flip-ed25519", "strip-mldsa", "strip-ed25519", "wrong-keyset",
            "wrong-role", "expired-delegation", "revoked-key", "trust-rollback", "replayed-old-release"]


def utc(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def tag_key(tag):
    return tuple(int(x) for x in tag[1:].split("."))


def tag_index(tag):
    """Latest-mode index of rN / rN.M: the major N (point releases share their major's index)."""
    return tag_key(tag)[0]


def parse_utc(s):
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)


class Acceptance:
    def __init__(self, a, work):
        self.a, self.work = a, work
        self.impls = [("py", shlex.split(a.python)), ("go", [a.go])]
        self.pins = ["--root-keyid", a.root_keyid] + sum((["--recovery-keyid", k] for k in a.recovery_keyid), []) + \
            ["--recovery-threshold", str(a.recovery_threshold)]
        self.at = a.at
        self.rows = []
        self.pub = os.path.abspath(a.published)
        self.trust = os.path.join(self.pub, "trust")
        self.n = 0
        self.papers = []

    # ------------------------------------------------------------ running
    def run(self, impl, cmd, args, pins=True, trust=None, at=True):
        argv = list(dict(self.impls)[impl]) + [cmd]
        if pins:
            argv += self.pins
        argv += ["--trust-dir", trust or self.trust] + list(args) + ["--json"]
        if at and self.at and "--at" not in args:
            argv += ["--at", self.at]
        p = subprocess.run(argv, capture_output=True, text=True)
        try:
            out = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None
        except ValueError:
            out = None
        return p.returncode, out, p.stderr.strip()[-300:]

    def both(self, cmd, args, **kw):
        return {impl: self.run(impl, cmd, args, **kw) for impl, _ in self.impls}

    def row(self, rid, kind, desc, results, expected, ok, note=""):
        self.rows.append({"id": rid, "kind": kind, "description": desc, "expected": expected, "result": ok, "note": note,
                          "py": self._fmt(results.get("py")), "go": self._fmt(results.get("go"))})

    @staticmethod
    def _fmt(r):
        if r is None:
            return "-"
        rc, out, err = r
        if out is None:
            return "exit %d (%s)" % (rc, err[:60] or "no output")
        return "%s %s (exit %d)" % (out.get("status"), out.get("code"), rc)

    def positive(self, rid, desc, cmd, args, want=("ARTIFACT_VERIFIED",), **kw):
        res = self.both(cmd, args, **kw)
        outs = [r[1] for r in res.values()]
        ok = all(o is not None and o.get("status") in want for o in outs)
        keys = ("status", "code", "verified_subjects", "verified_identifiers", "statement_log", "openings", "release")
        same = ok and len({json.dumps({k: o.get(k) for k in keys}, sort_keys=True) for o in outs}) == 1
        self.row(rid, "positive", desc, res, "/".join(want), "PASS" if ok and same else "FAIL",
                 "" if same or not ok else "implementations disagree")
        return res

    def negative(self, rid, desc, cmd, args, expected=None, **kw):
        res = self.both(cmd, args, **kw)
        outs = [r[1] for r in res.values()]
        codes = {o.get("code") for o in outs if o}
        ok = (all(o is not None and o.get("status") == "FAIL" and r[0] == 1 for o, r in zip(outs, res.values()))
              and len(codes) == 1 and (expected is None or codes <= set(expected if isinstance(expected, (list, tuple)) else [expected])))
        exp = "FAIL" + (" " + "|".join(expected if isinstance(expected, (list, tuple)) else [expected]) if expected else "")
        self.row(rid, "negative", desc, res, exp, "PASS" if ok else "FAIL")
        return res

    def na(self, rid, desc, reason):
        self.rows.append({"id": rid, "kind": "negative", "description": desc, "expected": "FAIL", "result": "N/A", "note": reason,
                          "py": "-", "go": "-"})

    # ------------------------------------------------------------ copies and mutations
    def tmp(self, name):
        self.n += 1
        p = os.path.join(self.work, "%03d-%s" % (self.n, name))
        os.makedirs(p)
        return p

    @staticmethod
    def load(p):
        with open(p, "rb") as f:
            return json.loads(f.read())

    def write_env(self, env, name):
        p = os.path.join(self.tmp(name), "envelope.dsse.json")
        with open(p, "w") as f:
            json.dump(env, f)
        return p

    @staticmethod
    def payload(env):
        return base64.b64decode(env["payload"])

    def flip_payload(self, env):
        """Flip the last hex digit of the last 64-hex digest inside the payload: still canonical JSON, different bytes."""
        b = bytearray(self.payload(env))
        m = list(RE_HEX64.finditer(bytes(b)))[-1]
        i = m.end() - 1
        b[i] = ord("1") if b[i] != ord("1") else ord("2")
        return dict(env, payload=base64.b64encode(bytes(b)).decode())

    @staticmethod
    def sig_len(s):
        return len(base64.b64decode(s["sig"] + "=" * (-len(s["sig"]) % 4)))

    def flip_sig(self, env, length):
        sigs = []
        for s in env["signatures"]:
            if self.sig_len(s) == length:
                b = bytearray(base64.b64decode(s["sig"]))
                b[len(b) // 2] ^= 0x01
                s = dict(s, sig=base64.b64encode(bytes(b)).decode())
            sigs.append(s)
        return dict(env, signatures=sigs)

    def strip(self, env, length):
        return dict(env, signatures=[s for s in env["signatures"] if self.sig_len(s) != length])

    def trust_items(self, d=None):
        out = []
        d = d or self.trust
        for f in sorted(os.listdir(d)):
            if f.endswith(".dsse.json"):
                try:
                    st = json.loads(self.payload(self.load(os.path.join(d, f))))
                except (ValueError, KeyError):
                    continue
                out.append((f, st))
        return out

    def trust_copy(self, name, drop=()):
        dst = os.path.join(self.tmp(name), "trust")
        shutil.copytree(self.trust, dst)
        for f in drop:
            os.remove(os.path.join(dst, f))
        return dst

    def attestor(self, env):
        return json.loads(self.payload(env))["predicate"]["attestor"]["keyset_id"]

    # ------------------------------------------------------------ discovery
    def discover(self):
        rels = []
        rd = os.path.join(self.pub, "releases")
        if os.path.isdir(rd):
            for tag in os.listdir(rd):
                d = os.path.join(rd, tag)
                envs = sorted(f for f in os.listdir(d) if f.endswith(".dsse.json")) if os.path.isdir(d) else []
                if RE_TAG.fullmatch(tag) and envs:
                    tb = os.path.join(d, "alphamorph-research-%s.tar.gz" % tag)
                    rels.append({"tag": tag, "env": os.path.join(d, envs[0]), "tarball": tb if os.path.exists(tb) else None,
                                 "tree": os.path.join(d, "tree") if os.path.isdir(os.path.join(d, "tree")) else None})
        rels.sort(key=lambda r: tag_key(r["tag"]))
        led = None
        ld = os.path.join(self.pub, "ledger")
        if os.path.isdir(ld):
            envs = sorted(f for f in os.listdir(ld) if f.endswith(".dsse.json"))
            if envs:
                led = {"env": os.path.join(ld, envs[0]), "tarballs": os.path.join(ld, "tarballs"),
                       "ls": [(ch, os.path.join(ld, "ls-remote-%s.txt" % ch)) for ch in ("git", "huggingface")
                              if os.path.exists(os.path.join(ld, "ls-remote-%s.txt" % ch))],
                       "identifiers": os.path.join(ld, "identifiers.json")}
        cp = None
        cd = os.path.join(self.pub, "checkpoints")
        if os.path.isdir(os.path.join(cd, "statements")):
            od = os.path.join(cd, "openings")
            cp = {"dir": cd, "policy": os.path.join(cd, "policy.json"),
                  "openings": [os.path.join(od, f) for f in sorted(os.listdir(od))] if os.path.isdir(od) else [],
                  "n": len([f for f in os.listdir(os.path.join(cd, "statements")) if f.endswith(".dsse.json")])}
        papers = []                                  # papers/<id>/<id>.dsse.json + files/<published file> (VERIFY.md sec. 6)
        pd = os.path.join(self.pub, "papers")
        if os.path.isdir(pd):
            for pid in sorted(os.listdir(pd)):
                d = os.path.join(pd, pid)
                envs = sorted(f for f in os.listdir(d) if f.endswith(".dsse.json")) if os.path.isdir(d) else []
                if envs:
                    fd = os.path.join(d, "files")
                    files = sorted(os.path.join(fd, f) for f in os.listdir(fd) if not f.startswith(".")) if os.path.isdir(fd) else []
                    papers.append({"id": pid, "env": os.path.join(d, envs[0]), "files": files})
        self.papers = papers
        return rels, led, cp

    def paper_args(self, pp, env=None, files=None):
        a = ["--envelope", env or pp["env"]]
        fl = pp["files"] if files is None else files
        return a + sum((["--file", f] for f in fl), []) if fl else a + ["--signature-only"]

    def rel_args(self, r, tag=None):
        a = ["--envelope", r["env"], "--release", tag or r["tag"]]
        return a + (["--tarball", r["tarball"]] if r["tarball"] else ["--signature-only"])

    def led_args(self, led, env=None):
        a = ["--envelope", env or led["env"]]
        if os.path.isdir(led["tarballs"]):
            a += ["--tarball-dir", led["tarballs"]]
        for ch, p in led["ls"]:
            a += ["--ls-remote", "%s=%s" % (ch, p)]
        if os.path.exists(led["identifiers"]):
            a += ["--identifiers", led["identifiers"]]
        return a if len(a) > 2 else a + ["--signature-only"]

    def cp_args(self, cp, log_dir=None, openings=None):
        a = ["--log-dir", log_dir or cp["dir"], "--policy", cp["policy"]]
        ops = cp["openings"] if openings is None else openings
        return a + sum((["--opening", o] for o in ops), []) if ops else a + ["--signature-only"]

    # ------------------------------------------------------------ the run
    def go(self):
        a = self.a
        rels, led, cp = self.discover()
        vec = os.path.join(HERE, "vectors")
        for vf in ("pqr3-conformance-v2.json", "pqr3-state-scenarios-v1.json"):
            res = {}
            for impl, argv in self.impls:
                p = subprocess.run(list(argv) + ["vectors", os.path.join(vec, vf)], capture_output=True, text=True)
                last = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
                res[impl] = (p.returncode, {"status": last, "code": ""}, "")
            ok = all(r[0] == 0 and ", 0 mismatches" in r[1]["status"] for r in res.values())
            self.rows.append({"id": "vectors:" + vf.split(".")[0], "kind": "positive", "description": "conformance vectors " + vf,
                              "expected": "0 mismatches", "result": "PASS" if ok else "FAIL", "note": "",
                              "py": res["py"][1]["status"][:40], "go": res["go"][1]["status"][:40]})
        tr = self.positive("trust", "trust resolves under the pinned root (fingerprints printed by `trust`)", "trust", [],
                           want=("TRUST_RESOLVED",))
        tj = tr["py"][1] or {}
        if not (rels or led or cp or self.papers):
            print("no published envelopes found under %s" % self.pub, file=sys.stderr)
        # ---- every published envelope, both implementations
        for r in rels:
            self.positive("release:" + r["tag"], "release %s (%s)" % (r["tag"], "tarball" if r["tarball"] else "signature only"),
                          "release", self.rel_args(r), want=("ARTIFACT_VERIFIED",) if r["tarball"] else ("SIGNATURE_ONLY",))
            if r["tree"]:
                self.positive("release-tree:" + r["tag"], "release %s extracted tree" % r["tag"], "release",
                              ["--envelope", r["env"], "--release", r["tag"], "--tree", r["tree"]])
        if led:
            self.positive("ledger", "retrospective ledger vs tarballs / published identifiers", "ledger", self.led_args(led),
                          want=("ARTIFACT_VERIFIED", "SIGNATURE_ONLY"))
        if cp:
            self.positive("checkpoint-log", "checkpoint statements + statement-log consistency + leaf openings", "checkpoint",
                          self.cp_args(cp), want=("ARTIFACT_VERIFIED",) if cp["openings"] else ("SIGNATURE_ONLY",))
        for pp in self.papers:
            self.positive("paper:" + pp["id"], "paper %s (%s)" % (pp["id"], "%d published files" % len(pp["files"]) if pp["files"] else "signature only"),
                          "paper", self.paper_args(pp), want=("ARTIFACT_VERIFIED",) if pp["files"] else ("SIGNATURE_ONLY",))
        # ---- negatives on copies
        target = rels[-1] if rels else None
        targets = []
        if target:
            targets.append(("release", target["env"], lambda e: self.rel_args(dict(target, env=e))))
        if led:
            targets.append(("ledger", led["env"], lambda e: self.led_args(led, e)))
        if cp:
            st0 = os.path.join(cp["dir"], "statements", "%06d.dsse.json" % (cp["n"] - 1))

            def cp_mut(e, cp=cp, st0=st0):
                d = os.path.join(self.tmp("cp-copy"), "log")
                shutil.copytree(cp["dir"], d)
                shutil.copyfile(e, os.path.join(d, "statements", os.path.basename(st0)))
                return self.cp_args(cp, log_dir=d)
            targets.append(("checkpoint", st0, cp_mut))
        for pp in self.papers:
            targets.append(("paper", pp["env"], lambda e, pp=pp: self.paper_args(pp, env=e)))
        if not targets:
            for rid in REQUIRED:
                self.na(rid, rid, "no published envelope found")
        for kind, path, argf in targets:
            env = self.load(path)
            for rid, desc, mut, exp in (
                    ("payload-byte-flip", "payload byte flipped (canonical JSON kept)", self.flip_payload, "E_BAD_SIGNATURE"),
                    ("sig-flip-mldsa", "ML-DSA-65 signature byte flipped", lambda e: self.flip_sig(e, ML_SIG), "E_BAD_SIGNATURE"),
                    ("sig-flip-ed25519", "Ed25519 signature byte flipped", lambda e: self.flip_sig(e, ED_SIG), "E_BAD_SIGNATURE"),
                    ("strip-mldsa", "ML-DSA-65 signature removed -> classical-only", lambda e: self.strip(e, ML_SIG), "E_MISSING_COMPONENT"),
                    ("strip-ed25519", "Ed25519 signature removed -> pq-only", lambda e: self.strip(e, ED_SIG), "E_MISSING_COMPONENT"),
                    ("strip-all", "all signatures removed", lambda e: dict(e, signatures=[]), "E_NO_SIGNATURES")):
                self.negative("%s:%s" % (rid, kind), "%s: %s" % (kind, desc), kind, argf(self.write_env(mut(env), rid)), exp)
        delegs = [(f, st) for f, st in self.trust_items() if st.get("_type") == "urn:alphamorph:trust:delegation:v1"]
        if target:
            env = self.load(target["env"])
            ks = self.attestor(env)
            # wrong key set: same signatures relabelled to another delegated key set's components
            other = [st for _, st in delegs if st.get("keyset_id") != ks]
            relabel = {}
            if other:
                for k in other[0]["keys"]:
                    relabel[{"ed25519": ED_SIG, "ml-dsa-65": ML_SIG}.get(k["alg"])] = k["keyid"]
            sigs = [dict(s, keyid=relabel.get(self.sig_len(s), "sha256:" + secrets.token_hex(32))) for s in env["signatures"]]
            self.negative("wrong-keyset:relabel", "release signatures relabelled to %s" % (
                "another delegated key set" if other else "random keyids"), "release",
                self.rel_args(dict(target, env=self.write_env(dict(env, signatures=sigs), "relabel"))),
                ["E_MISSING_SIGNATURE", "E_BAD_SIGNATURE"])
            mine = [f for f, st in delegs if st.get("keyset_id") == ks]
            self.negative("wrong-keyset:withheld", "delegation of the signing key set withheld", "release", self.rel_args(target),
                          "E_NOT_DELEGATED", trust=self.trust_copy("no-deleg", drop=mine))
            self.negative("wrong-root", "verifier pinned to a different root keyid", "release",
                          ["--root-keyid", "sha256:" + secrets.token_hex(32)] + self.rel_args(target), "E_ROOT_UNTRUSTED", pins=False)
            # wrong role (cross-predicate)
            if cp:
                d = os.path.join(self.tmp("role"), "log")
                os.makedirs(os.path.join(d, "statements"))
                shutil.copyfile(target["env"], os.path.join(d, "statements", "000000.dsse.json"))
                self.negative("wrong-role:release-as-checkpoint", "release statement presented as a checkpoint", "checkpoint",
                              ["--log-dir", d, "--policy", cp["policy"], "--signature-only"], "E_STATEMENT")
                self.negative("wrong-role:checkpoint-as-release", "checkpoint statement presented as a release", "release",
                              ["--envelope", os.path.join(cp["dir"], "statements", "000000.dsse.json"), "--release",
                               target["tag"], "--signature-only"], "E_STATEMENT")
            if led:
                self.negative("wrong-role:ledger-as-release", "ledger presented as a release statement", "release",
                              ["--envelope", led["env"], "--release", target["tag"], "--signature-only"], "E_STATEMENT")
            for pp in self.papers:
                self.negative("wrong-role:paper-as-release", "paper statement %s presented as a release statement" % pp["id"], "release",
                              ["--envelope", pp["env"], "--release", target["tag"], "--signature-only"], "E_STATEMENT")
                self.negative("wrong-role:release-as-paper", "release statement presented as a paper statement", "paper",
                              ["--envelope", target["env"], "--signature-only"], "E_STATEMENT")
            if not (cp or led):
                self.na("wrong-role", "cross-predicate", "needs a checkpoint or ledger next to the release")
            # expired delegation via clock override; a ROOT seal keeps the payload valid after expiry by design (PQR-2 7.2),
            # so with a seal present the negative is run with the seal withheld and the sealed case is checked as a positive
            dd = [d for d in tj.get("delegations", []) if d.get("keyset_id") == ks and "not_after" in d]
            if dd:
                at = utc(parse_utc(dd[0]["not_after"]) + datetime.timedelta(days=1))
                seals = [f for f, st in self.trust_items() if st.get("_type") == "urn:alphamorph:trust:seal:v1" and st.get("keyset_id") == ks]
                if seals:
                    res = self.both("release", self.rel_args(target) + ["--at", at, "--allow-stale-revocations"])
                    outs = [r[1] for r in res.values()]
                    ok = all(o and o.get("code") == "OK" and o.get("detail") == "sealed" and o.get("status") in
                             ("ARTIFACT_VERIFIED", "SIGNATURE_ONLY", "STALE_REVOCATION_DATA") for o in outs)
                    self.row("sealed-after-expiry", "positive", "clock past not_after, ROOT seal present: still valid (sealed)", res,
                             "OK sealed", "PASS" if ok else "FAIL")
                    self.negative("expired-delegation", "clock override --at %s (past delegation not_after), ROOT seal withheld" % at, "release",
                                  self.rel_args(target) + ["--at", at, "--allow-stale-revocations"], "E_DELEGATION_EXPIRED",
                                  trust=self.trust_copy("no-seal", drop=seals))
                else:
                    self.negative("expired-delegation", "clock override --at %s (past delegation not_after)" % at, "release",
                                  self.rel_args(target) + ["--at", at, "--allow-stale-revocations"], "E_DELEGATION_EXPIRED")
                nu = (tj.get("revocation") or {}).get("next_update")
                if nu:
                    at2 = utc(parse_utc(nu) + datetime.timedelta(days=1))
                    self.negative("stale-revocation", "clock past revocation next_update, no opt-in", "release",
                                  self.rel_args(target) + ["--at", at2], "E_REVOCATION_STALE")
            else:
                self.na("expired-delegation", "clock override", "delegation not found in `trust` output")
            # trust-state rollback: remember the newest revocation list, then withhold it
            revs = {}
            for f, st in self.trust_items():
                if st.get("_type") == "urn:alphamorph:trust:revocations:v1":
                    revs.setdefault(st.get("serial"), []).append(f)
            if len(revs) >= 2:
                top = max(revs)
                res_ok = True
                for impl, _ in self.impls:
                    st = os.path.join(self.tmp("state-" + impl), "state.json")
                    r1 = self.run(impl, "release", self.rel_args(target) + ["--state", st])
                    res_ok = res_ok and r1[1] is not None and r1[1]["status"] != "FAIL"
                    setattr(self, "_state_" + impl, st)
                tc = self.trust_copy("rev-rollback", drop=revs[top])
                res = {impl: self.run(impl, "release", self.rel_args(target) + ["--state", getattr(self, "_state_" + impl)],
                                      trust=tc) for impl, _ in self.impls}
                codes = {r[1].get("code") for r in res.values() if r[1]}
                ok = res_ok and codes == {"E_REVOCATION_ROLLBACK"} and all(r[0] == 1 for r in res.values())
                self.row("trust-rollback", "negative", "state learned revocation serial %s; restart with it withheld" % top, res,
                         "FAIL E_REVOCATION_ROLLBACK", "PASS" if ok else "FAIL")
            else:
                self.na("trust-rollback", "revocation-list rollback against a state file",
                        "only one revocation serial published; covered by vectors (anti-rollback cases)")
            allrevs = sum(revs.values(), [])
            self.negative("revocations-withheld", "every revocation list withheld", "release", self.rel_args(target),
                          "E_REVOCATION_MISSING", trust=self.trust_copy("no-rev", drop=allrevs))
            # replayed old release statement (latest mode)
            idx = tag_index(target["tag"])
            self.negative("replayed-old-release:min-index", "--latest with --min-release-index r%d" % (idx + 1), "release",
                          ["--envelope", target["env"], "--latest", "--min-release-index", str(idx + 1)] +
                          (["--tarball", target["tarball"]] if target["tarball"] else ["--signature-only"]), "E_RELEASE_ROLLBACK")
            older = [r for r in rels if tag_index(r["tag"]) < idx]      # a point release shares its major's index
            if older:
                old = older[-1]
                res, ok = {}, True
                for impl, _ in self.impls:
                    st = os.path.join(self.tmp("latest-" + impl), "state.json")
                    r1 = self.run(impl, "release", ["--envelope", target["env"], "--latest", "--signature-only", "--state", st])
                    r2 = self.run(impl, "release", ["--envelope", old["env"], "--latest", "--signature-only", "--state", st])
                    ok = ok and r1[1] is not None and r1[1]["status"] == "SIGNATURE_ONLY"
                    res[impl] = r2
                codes = {r[1].get("code") for r in res.values() if r[1]}
                ok = ok and codes == {"E_RELEASE_ROLLBACK"} and all(r[0] == 1 for r in res.values())
                self.row("replayed-old-release", "negative", "--latest saw %s, then %s replayed" % (target["tag"], old["tag"]), res,
                         "FAIL E_RELEASE_ROLLBACK", "PASS" if ok else "FAIL")
            else:
                self.na("replayed-old-release", "state high-water replay", "one release statement published; min-index variant ran")
            others = [r for r in rels if r is not target]
            self.negative("archival-mismatch", "release statement checked as a different tag", "release",
                          ["--envelope", target["env"], "--release", others[0]["tag"] if others else "r%d" % (idx + 1),
                           "--signature-only"], "E_RELEASE_MISMATCH")
            if target["tarball"]:
                d = self.tmp("tarball")
                tb = os.path.join(d, os.path.basename(target["tarball"]))
                with open(target["tarball"], "rb") as f:
                    b = bytearray(f.read())
                b[len(b) // 2] ^= 0x01
                with open(tb, "wb") as f:
                    f.write(b)
                self.negative("tarball-byte-flip", "release tarball byte flipped", "release",
                              ["--envelope", target["env"], "--release", target["tag"], "--tarball", tb], "E_SUBJECT_MISMATCH")
            # TRUST file self-inconsistency
            d = self.tmp("trustfile")
            rj = self.load(os.path.join(self.trust, "ROOT.json"))
            fp = rj.get("fingerprint", "")
            rj["fingerprint"] = fp[:-1] + ("0" if fp[-1:] != "0" else "1")
            with open(os.path.join(d, "ROOT.json"), "w") as f:
                json.dump(rj, f)
            self.negative("trust-file-tampered", "TRUST file fingerprint does not match its key", "release",
                          ["--trust-file", os.path.join(d, "ROOT.json")] + self.rel_args(target), "E_ROOT_UNTRUSTED", pins=False)
        if led:
            for ch, p in led["ls"]:
                d = self.tmp("ls")
                with open(p) as f:
                    lines = f.read().splitlines()
                for i, ln in enumerate(lines):
                    if "\trefs/tags/" in ln and re.match(r"[0-9a-f]{40}\s", ln):
                        lines[i] = ("0" if ln[0] != "0" else "1") + ln[1:]
                        break
                q = os.path.join(d, os.path.basename(p))
                with open(q, "w") as f:
                    f.write("\n".join(lines) + "\n")
                self.negative("ledger-identifier-mismatch:" + ch, "published identifier changed (%s ls-remote)" % ch, "ledger",
                              ["--envelope", led["env"], "--ls-remote", "%s=%s" % (ch, q)], "E_IDENTIFIER_MISMATCH")
            if os.path.isdir(led["tarballs"]) and os.listdir(led["tarballs"]):
                d = self.tmp("ltb")
                f0 = sorted(os.listdir(led["tarballs"]))[0]
                with open(os.path.join(led["tarballs"], f0), "rb") as f:
                    b = bytearray(f.read())
                b[len(b) // 2] ^= 0x01
                with open(os.path.join(d, f0), "wb") as f:
                    f.write(b)
                self.negative("ledger-tarball-byte-flip", "ledger tarball %s byte flipped" % f0, "ledger",
                              ["--envelope", led["env"], "--tarball", os.path.join(d, f0)], "E_SUBJECT_MISMATCH")
        for pp in self.papers:
            if pp["files"]:
                d = self.tmp("paper-" + pp["id"])
                f0 = pp["files"][0]
                with open(f0, "rb") as f:
                    b = bytearray(f.read())
                b[len(b) // 2] ^= 0x01
                q = os.path.join(d, os.path.basename(f0))
                with open(q, "wb") as f:
                    f.write(b)
                self.negative("paper-file-byte-flip:" + pp["id"], "paper file %s byte flipped (same name)" % os.path.basename(f0), "paper",
                              self.paper_args(pp, files=[q]), "E_SUBJECT_MISMATCH")
                q2 = os.path.join(d, "not-a-published-file.bin")
                shutil.copyfile(f0, q2)
                self.negative("paper-file-not-a-subject:" + pp["id"], "a file that is not a subject of the paper statement", "paper",
                              self.paper_args(pp, files=[q2]), "E_SUBJECT_MISMATCH")
        if cp:
            n = cp["n"]
            self.negative("checkpoint-min-statements", "fewer statements than an earlier observation (--min-statements %d)" % (n + 1),
                          "checkpoint", self.cp_args(cp) + ["--min-statements", str(n + 1)], "E_LOG_ROLLBACK")
            if n >= 3:
                d = os.path.join(self.tmp("drop"), "log")
                shutil.copytree(cp["dir"], d)
                sd = os.path.join(d, "statements")
                os.remove(os.path.join(sd, "%06d.dsse.json" % (n - 2)))
                os.rename(os.path.join(sd, "%06d.dsse.json" % (n - 1)), os.path.join(sd, "%06d.dsse.json" % (n - 2)))
                self.negative("checkpoint-statement-dropped", "a signed statement removed from the log", "checkpoint",
                              self.cp_args(cp, log_dir=d, openings=[]), "E_LOG_INVALID")
            pd = os.path.join(cp["dir"], "proofs")
            growth = [f for f in sorted(os.listdir(pd)) if any(v.get("consistency") for v in self.load(os.path.join(pd, f)).values())] \
                if os.path.isdir(pd) else []
            if growth:
                d = os.path.join(self.tmp("noproof"), "log")
                shutil.copytree(cp["dir"], d)
                os.remove(os.path.join(d, "proofs", growth[-1]))
                self.negative("checkpoint-proof-withheld", "consistency proof %s withheld" % growth[-1], "checkpoint",
                              self.cp_args(cp, log_dir=d, openings=[]), "E_LOG_UNVERIFIED_CONSISTENCY")
            if cp["openings"]:
                o = self.load(cp["openings"][0])
                if o.get("proof"):
                    h = o["proof"][0]
                    o["proof"][0] = h[:-1] + ("0" if h[-1] != "0" else "1")
                    p = os.path.join(self.tmp("opening"), "opening.json")
                    with open(p, "w") as f:
                        json.dump(o, f)
                    self.negative("checkpoint-opening-tampered", "inclusion proof of a leaf opening altered", "checkpoint",
                                  self.cp_args(cp, openings=[p]), "E_OPENING_INVALID")
        # ---- signer-side negatives prepared with keys (fixtures only)
        adv_ids = set()
        if a.adversarial:
            doc = self.load(os.path.join(a.adversarial, "cases.json"))

            def rp(x):
                return os.path.join(self.pub, x[len("@published/"):]) if x.startswith("@published/") else os.path.join(a.adversarial, x)
            for c in doc["cases"]:
                args = ["--envelope", rp(c["envelope"])] + [rp(x) if x.startswith("@") or x.endswith(".json") else x for x in c["args"]]
                self.negative(c["id"], c["description"] + " [signed with disposable keys]", c["cmd"], args, c["expected"],
                              trust=rp(c["trust"]))
                adv_ids.add(c["id"])
        if "revoked-key" not in adv_ids:
            self.na("revoked-key", "revoked key set", "needs a root-signed revocation of a published key set; covered by "
                    "conformance vectors (E_REVOKED cases) and by the fixture self-test")
        if "wrong-role-signer" not in adv_ids:
            self.na("wrong-role-signer", "operational key set signs a release (E_SCOPE)", "needs signer keys; covered by vectors")

    # ------------------------------------------------------------ report
    def report(self):
        w = [max(len(str(r[k])) for r in self.rows + [{"id": "id", "expected": "expected", "py": "python", "go": "go",
                                                        "result": "result"}]) for k in ("id", "expected", "py", "go", "result")]
        w = [min(x, 46) for x in w]
        lines = ["%-*s  %-*s  %-*s  %-*s  %s" % (w[0], "id", w[1], "expected", w[2], "python", w[3], "go", "result")]
        lines.append("-" * (sum(w) + 12))
        for r in self.rows:
            lines.append("%-*s  %-*s  %-*s  %-*s  %s%s" % (w[0], r["id"][:46], w[1], r["expected"][:46], w[2], r["py"][:46],
                                                         w[3], r["go"][:46], r["result"], ("  # " + r["note"]) if r["note"] else ""))
        fails = [r for r in self.rows if r["result"] == "FAIL"]
        na = [r for r in self.rows if r["result"] == "N/A"]
        req_na = [r for r in na if r["id"].split(":")[0] in REQUIRED]
        neg = [r for r in self.rows if r["kind"] == "negative" and r["result"] == "PASS"]
        pos = [r for r in self.rows if r["kind"] == "positive" and r["result"] == "PASS"]
        covered = {r["id"].split(":")[0] for r in self.rows if r["result"] == "PASS"}
        missing = [x for x in REQUIRED if x not in covered]
        lines.append("")
        lines.append("rows %d: positive PASS %d, negative PASS (rejected as required) %d, FAIL %d, N/A %d" % (
            len(self.rows), len(pos), len(neg), len(fails), len(na)))
        lines.append("required negative classes exercised: %d/%d%s" % (len(REQUIRED) - len(missing), len(REQUIRED),
                                                                      (" (missing: %s)" % ", ".join(missing)) if missing else ""))
        ok = not fails and (not self.a.require_all or not missing)
        lines.append("ACCEPTANCE: %s" % ("PASS" if ok else "FAIL"))
        text = "\n".join(lines)
        print(text)
        if self.a.report:
            with open(self.a.report, "w") as f:
                f.write(text + "\n")
        return 0 if ok else 1


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--root-keyid", required=True)
    ap.add_argument("--recovery-keyid", action="append", default=[])
    ap.add_argument("--recovery-threshold", type=int, default=1)
    ap.add_argument("--published", required=True)
    ap.add_argument("--adversarial")
    ap.add_argument("--python", required=True)
    ap.add_argument("--go", required=True)
    ap.add_argument("--at")
    ap.add_argument("--require-all", action="store_true")
    ap.add_argument("--report")
    ap.add_argument("--workdir-parent", default=os.environ.get("TMPDIR", tempfile.gettempdir()))
    a = ap.parse_args(argv)
    if not a.at:
        a.at = utc(datetime.datetime.now(datetime.timezone.utc))
    work = tempfile.mkdtemp(prefix="amv-acceptance-", dir=a.workdir_parent)
    try:
        acc = Acceptance(a, work)
        acc.go()
        return acc.report()
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
