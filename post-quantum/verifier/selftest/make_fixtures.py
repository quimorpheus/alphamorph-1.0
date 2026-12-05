#!/usr/bin/env python3
"""DISPOSABLE acceptance fixtures for alphamorph-verify (self-test only; nothing produced here is ever trusted).

    make_fixtures.py OUT [--ledger-template F] [--ls-remote F] [--tarball F ...] [--keydir-parent DIR]

Generates, with keys that exist only for the duration of this process:
  * a TEST root and a TEST recovery key (SLH-DSA-SHA2-256s, OpenSSL CLI, private files in a 0700 scratch directory);
  * a TEST release key set and a TEST operational key set (Ed25519 + ML-DSA-65, pyca/cryptography, in memory only);
and writes, in the layout that acceptance.sh expects (VERIFY.md section 6):
  OUT/published/trust/                ROOT.json, REL + OPS delegations, revocation lists serial 1 and 2
  OUT/published/releases/<tag>/       release statements r900 and r901 (synthetic TEST trees and tarballs)
  OUT/published/ledger/               the R0-R11 ledger template filled with the TEST key set and signed (if a template is given),
                                      real published tarballs whose sha256 matches, real `git ls-remote` output
  OUT/published/checkpoints/          3 signed PQR-4 checkpoint statements over synthetic logs, proofs, policy, 2 leaf openings
  OUT/adversarial/                    signer-side negatives that need the TEST root or TEST keys (revoked key set, operational
                                      key set signing a release, pre-signed root revocation), cases.json
  OUT/PINS.txt                        TEST root and recovery keyids
At exit the private-key directory is deleted and its absence is printed. Every output is public material.
"""
import argparse
import base64
import datetime
import gzip
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))
import evoprov as E      # noqa: E402
import pqr_verify as V   # noqa: E402

OPENSSL = V.OPENSSL
UTC = datetime.timezone.utc


def b64e(b):
    return base64.b64encode(b).decode()


class PycaKey:
    def __init__(self, alg):
        from cryptography.hazmat.primitives import serialization as s
        from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
        self.alg = alg
        self._k = {V.CLASSICAL: ed25519.Ed25519PrivateKey, V.PQ: mldsa.MLDSA65PrivateKey}[alg].generate()
        self.spki = self._k.public_key().public_bytes(s.Encoding.DER, s.PublicFormat.SubjectPublicKeyInfo)
        self.keyid = V.keyid(self.spki)

    def sign(self, m):
        return self._k.sign(m)


class SlhKey:
    """SLH-DSA-SHA2-256s via the OpenSSL CLI; the private key file lives only in the 0700 key directory."""

    def __init__(self, keydir):
        self.alg, self.dir = V.HASHROOT, keydir
        fd, self.path = tempfile.mkstemp(dir=keydir, suffix=".key")
        os.close(fd)
        subprocess.run([OPENSSL, "genpkey", "-algorithm", "SLH-DSA-SHA2-256s", "-out", self.path], check=True, capture_output=True)
        os.chmod(self.path, 0o600)
        self.spki = subprocess.run([OPENSSL, "pkey", "-in", self.path, "-pubout", "-outform", "DER"], check=True,
                                   capture_output=True).stdout
        self.keyid = V.keyid(self.spki)

    def sign(self, m):
        with tempfile.TemporaryDirectory(dir=self.dir) as d:
            mp, sp = os.path.join(d, "m"), os.path.join(d, "s")
            with open(mp, "wb") as f:
                f.write(m)
            subprocess.run([OPENSSL, "pkeyutl", "-sign", "-rawin", "-inkey", self.path, "-in", mp, "-out", sp], check=True,
                           capture_output=True)
            with open(sp, "rb") as f:
                return f.read()


def envelope(payload, pt, signers):
    m = V.pae(pt, payload)
    return {"payload": b64e(payload), "payloadType": pt, "signatures": [{"keyid": k.keyid, "sig": b64e(k.sign(m))} for k in signers]}


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, sort_keys=True, indent=1)
        f.write("\n")


def utc(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def delegation(root, serial, role, keys, nb, na):
    return {"_type": V.T_DELEGATION, "root_keyid": root.keyid, "serial": serial, "issued_at": utc(nb), "role": role,
            "keyset_id": V.keyset_id([k.keyid for k in keys]),
            "keys": [{"alg": k.alg, "keyid": k.keyid, "spki": b64e(k.spki)} for k in keys],
            "scope": {"payload_types": [V.PT_INTOTO], "predicate_types": sorted(V.ROLE_CEILING[role])},
            "not_before": utc(nb), "not_after": utc(na)}


def revocations(root, serial, ia, nu, entries=()):
    return {"_type": V.T_REVOCATIONS, "root_keyid": root.keyid, "serial": serial, "issued_at": utc(ia), "next_update": utc(nu),
            "entries": list(entries)}


def subject(name, data):
    return {"name": name, "digest": {"sha256": hashlib.sha256(data).hexdigest(), "sha3_512": hashlib.sha3_512(data).hexdigest()}}


def make_release_tree(base, tag):
    """Synthetic TEST release tree + deterministic tarball (git-archive-like prefix alphamorph-research/)."""
    root = os.path.join(base, "tree")
    files = {"README.md": ("TEST FIXTURE release %s. Synthetic content, not an AlphaMorph release.\n" % tag).encode(),
             "data/results.json": json.dumps({"tag": tag, "fixture": True, "values": [1, 2, 3]}, sort_keys=True).encode()}
    for rel, b in files.items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        with open(os.path.join(root, rel), "wb") as f:
            f.write(b)
    listing = {rel: hashlib.sha256(b).hexdigest() for rel, b in files.items()}
    tree = hashlib.sha256("".join("%s %s\n" % (k, listing[k]) for k in sorted(listing)).encode()).hexdigest()
    man = json.dumps({"tag": tag, "status": "TEST FIXTURE", "files": listing, "tree_sha256": tree}, sort_keys=True, indent=1).encode()
    mrel = "releases/%s/EXPORT-MANIFEST.json" % tag
    os.makedirs(os.path.dirname(os.path.join(root, mrel)), exist_ok=True)
    with open(os.path.join(root, mrel), "wb") as f:
        f.write(man)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for rel in sorted(list(files) + [mrel]):
            b = man if rel == mrel else files[rel]
            ti = tarfile.TarInfo("alphamorph-research/" + rel)
            ti.size, ti.mtime, ti.mode, ti.uname, ti.gname = len(b), 0, 0o644, "root", "root"
            tf.addfile(ti, io.BytesIO(b))
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", mtime=0) as g:
        g.write(raw.getvalue())
    tb = gz.getvalue()
    with open(os.path.join(base, "alphamorph-research-%s.tar.gz" % tag), "wb") as f:
        f.write(tb)
    return tree, man, tb


def release_statement(tag, keyset, date, tree, man, tb, commit):
    tname = "alphamorph-research-%s.tar.gz" % tag
    mpath = "releases/%s/EXPORT-MANIFEST.json" % tag
    return {"_type": V.STATEMENT_V1, "subject": [subject(tname, tb), subject(mpath, man)], "predicateType": V.PRED_RELEASE,
            "predicate": {"attestor": {"keyset_id": keyset}, "attestation_date": date, "scope_of_assurance": V.SCOPE_SENTENCE,
                          "release": {"tag": tag, "commit": commit, "tree_sha256": tree, "manifest_path": mpath,
                                      "tarball": {"name": tname}}}}


def make_rows(n, seed, start=None):
    rng = random.Random(seed)
    rows = [] if start is None else [dict(r) for r in start]
    prev = rows[-1]["hash"] if rows else E.GENESIS_PREV
    for seq in range(len(rows), len(rows) + n):
        entry = {"seq": seq, "type": rng.choice(("decision", "fill", "birth", "generation")), "label": "SYNTHETIC_TEST",
                 "ts": 1_700_000_000 + seq, "body": {"x": rng.randrange(10 ** 6)}}
        c = E.canon(entry)
        h = E.sha_hex(prev + c)
        rows.append({"seq": seq, "prev": prev, "hash": h, "body": c})
        prev = h
    return rows


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--ledger-template")
    ap.add_argument("--ls-remote")
    ap.add_argument("--tarball", action="append", default=[])
    ap.add_argument("--keydir-parent", default=os.environ.get("TMPDIR", tempfile.gettempdir()))
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    pub, adv = os.path.join(out, "published"), os.path.join(out, "adversarial")
    os.makedirs(pub)
    os.makedirs(adv)
    keydir = tempfile.mkdtemp(prefix="amv-disposable-keys-", dir=a.keydir_parent)
    os.chmod(keydir, 0o700)
    try:
        now = datetime.datetime.now(UTC).replace(microsecond=0)
        today = now.strftime("%Y-%m-%d")
        root, recovery = SlhKey(keydir), SlhKey(keydir)
        rel = [PycaKey(V.CLASSICAL), PycaKey(V.PQ)]
        ops = [PycaKey(V.CLASSICAL), PycaKey(V.PQ)]
        rel_ks, ops_ks = V.keyset_id([k.keyid for k in rel]), V.keyset_id([k.keyid for k in ops])
        trust = os.path.join(pub, "trust")
        write_json(os.path.join(trust, "ROOT.json"), {
            "alg": V.HASHROOT, "spki": b64e(root.spki), "keyid": root.keyid, "fingerprint": V.fingerprint(root.spki),
            "label": "AMR-ROOT-TEST-DISPOSABLE", "created": today, "created_is_a_claim": True,
            "ceremony_record_sha256": "0" * 64, "supersedes": None, "recovery_threshold": 1,
            "recovery": [{"alg": V.HASHROOT, "spki": b64e(recovery.spki), "keyid": recovery.keyid,
                          "fingerprint": V.fingerprint(recovery.spki)}]})

        def tenv(stmt, *signers):
            return envelope(V.canon(stmt), V.PT_TRUST, signers or (root,))
        d = datetime.timedelta(days=1)
        write_json(os.path.join(trust, "delegation-rel-1.dsse.json"), tenv(delegation(root, 1, "release", rel, now - d, now + 729 * d)))
        write_json(os.path.join(trust, "delegation-ops-2.dsse.json"), tenv(delegation(root, 2, "operational", ops, now - d, now + 99 * d)))
        write_json(os.path.join(trust, "revocations-1.dsse.json"), tenv(revocations(root, 1, now - 2 * d, now + 110 * d)))
        write_json(os.path.join(trust, "revocations-2.dsse.json"), tenv(revocations(root, 2, now - d, now + 115 * d)))
        # ---- releases r900 (older) and r901 (latest): synthetic TEST content
        made = {}
        for i, tag in enumerate(("r900", "r901")):
            base = os.path.join(pub, "releases", tag)
            os.makedirs(base)
            tree, man, tb = make_release_tree(base, tag)
            made[tag] = (tree, man, tb)
            st = release_statement(tag, rel_ks, today, tree, man, tb, hashlib.sha1(tag.encode()).hexdigest())
            write_json(os.path.join(base, "%s.release.intoto.dsse.json" % tag), envelope(V.canon(st), V.PT_INTOTO, rel))
        # ---- ledger: the real unsigned template, filled with the TEST key set and today's date (TEST signature)
        if a.ledger_template:
            with open(a.ledger_template, "rb") as f:
                st = json.loads(f.read())
            st["predicate"]["attestor"]["keyset_id"] = rel_ks
            st["predicate"]["attestation_date"] = today
            lpay = V.canon(st)
            ld = os.path.join(pub, "ledger")
            write_json(os.path.join(ld, "TEST-r0-r11.ledger.intoto.dsse.json"), envelope(lpay, V.PT_INTOTO, rel))
            subs = {s["name"]: s["digest"]["sha256"] for s in st["subject"]}
            for t in a.tarball:
                with open(t, "rb") as f:
                    b = f.read()
                m = re.fullmatch(r"alphamorph-research-(r[0-9]+(?:\.[0-9]+)?)\.tar\.gz", os.path.basename(t))
                if m and subs.get("%s/%s" % (m.group(1), os.path.basename(t))) == hashlib.sha256(b).hexdigest():
                    os.makedirs(os.path.join(ld, "tarballs"), exist_ok=True)
                    shutil.copyfile(t, os.path.join(ld, "tarballs", os.path.basename(t)))
            if a.ls_remote:
                with open(a.ls_remote) as f:          # first block (one node) of the recorded anonymous ls-remote
                    lines, blocks = [], 0
                    for ln in f:
                        if ln.startswith("== "):
                            blocks += 1
                            if blocks > 1:
                                break
                            continue
                        if not ln.startswith("#"):
                            lines.append(ln)
                with open(os.path.join(ld, "ls-remote-git.txt"), "w") as f:
                    f.writelines(lines)
        else:                                  # synthetic TEST ledger over the fixture releases
            ld = os.path.join(pub, "ledger")
            subs, rl, ls = [], [], []
            for tag, (tree, man, tb) in sorted(made.items()):
                tname, mpath = "alphamorph-research-%s.tar.gz" % tag, "releases/%s/EXPORT-MANIFEST.json" % tag
                subs += [subject("%s/%s" % (tag, tname), tb), subject("%s/%s" % (tag, mpath), man)]
                tago, com = hashlib.sha1(b"tag-" + tag.encode()).hexdigest(), hashlib.sha1(b"commit-" + tag.encode()).hexdigest()
                rl.append({"tag": tag, "git": {"tag_object": tago, "commit": com, "tag_kind": "annotated, unsigned"},
                           "tree_sha256": tree, "manifest": {"path": mpath, "sha256": hashlib.sha256(man).hexdigest()},
                           "tarball": {"name": tname, "sha256": hashlib.sha256(tb).hexdigest(), "bytes": len(tb)},
                           "signed_at_original_publication": False})
                ls += ["%s\trefs/tags/%s\n" % (tago, tag), "%s\trefs/tags/%s^{}\n" % (com, tag)]
                os.makedirs(os.path.join(ld, "tarballs"), exist_ok=True)
                shutil.copyfile(os.path.join(pub, "releases", tag, tname), os.path.join(ld, "tarballs", tname))
            st = {"_type": V.STATEMENT_V1, "subject": subs, "predicateType": V.PRED_LEDGER, "predicate": {
                "attestor": {"keyset_id": rel_ks}, "attestation_date": today, "scope_of_assurance": V.SCOPE_SENTENCE,
                "retrospective": {"kind": "retrospective-release-ledger", "originally_signed": False, "notice": V.LEDGER_NOTICE,
                                  "preservation": "TEST FIXTURE: synthetic releases r900/r901; nothing real is attested."},
                "releases": rl}}
            write_json(os.path.join(ld, "TEST-synthetic.ledger.intoto.dsse.json"), envelope(V.canon(st), V.PT_INTOTO, rel))
            with open(os.path.join(ld, "ls-remote-git.txt"), "w") as f:
                f.writelines(ls)
        # ---- checkpoints: 3 statements over synthetic logs, signed by the TEST operational key set
        origin = "alphamorph.si/evoprov/test-fixture"
        logs = {"engine_ledger#1": ("engine_ledger", "salted", "chain"), "releases#1": ("releases", "public", "rowlog")}
        att = E.Attestor(origin, logs, k_salt=os.urandom(32), software={"attestor": "make_fixtures.py (TEST)"},
                         keyset_id=ops_ks, attestation_date=today)
        integ = E.IntegrityReport(True, True, True, "0" * 64, 0)
        cd = os.path.join(pub, "checkpoints")
        eng, rels = [], []
        for i, (ne, nr) in enumerate(((6, 2), (5, 1), (9, 0))):
            eng = make_rows(ne, seed=100 + i, start=eng)
            rels = rels + [(10 + len(rels) * 3 + j, hashlib.sha256(b"release-%d" % (len(rels) + j)).hexdigest()) for j in range(nr)]
            payload, proofs = att.attest(20000 + i, {"integrity": integ, "logs": {"engine_ledger#1": eng, "releases#1": rels}})
            write_json(os.path.join(cd, "statements", "%06d.dsse.json" % i), envelope(payload, V.PT_INTOTO, ops))
            write_json(os.path.join(cd, "proofs", "%06d.json" % i), proofs)
        write_json(os.path.join(cd, "policy.json"), {"origin": origin, "keyset_ids": [ops_ks], "families": {
            "engine_ledger": {"mode": "salted", "kind": "chain"}, "releases": {"mode": "public", "kind": "rowlog"}}})
        o1 = att.disclose("engine_ledger#1", 7, eng[7]["hash"])
        o1["row"] = {"prev": eng[7]["prev"], "body": eng[7]["body"]}
        sid, rsha = rels[1]
        o2 = att.disclose("releases#1", 1, E.rowlog_entry_hash(sid, rsha))
        o2["row"] = {"source_id": sid, "row_sha": rsha}
        write_json(os.path.join(cd, "openings", "engine_ledger-7.json"), o1)
        write_json(os.path.join(cd, "openings", "releases-1.json"), o2)
        # ---- adversarial (signer-side negatives; need the TEST root or TEST keys)
        cases = []

        def trust_variant(name, extra):
            dst = os.path.join(adv, name)
            shutil.copytree(trust, dst)
            for fn, env in extra.items():
                write_json(os.path.join(dst, fn), env)
            return os.path.relpath(dst, adv)
        rv = trust_variant("trust-revoked", {"revocations-3.dsse.json": tenv(revocations(
            root, 3, now - datetime.timedelta(hours=1), now + 100 * d,
            [{"keyset_id": rel_ks, "reason": "compromise", "revoked_at": utc(now - datetime.timedelta(hours=2))}]))})
        cases.append({"id": "revoked-key", "description": "release key set revoked (compromise) by a newer root-signed list",
                      "cmd": "release", "trust": rv, "envelope": "@published/releases/r901/r901.release.intoto.dsse.json",
                      "args": ["--release", "r901", "--tarball", "@published/releases/r901/alphamorph-research-r901.tar.gz"],
                      "expected": "E_REVOKED"})
        rr = trust_variant("trust-root-revoked", {"root-revocation-presigned.dsse.json": tenv(
            {"_type": V.T_ROOT_REVOCATION, "revoked_root_keyid": root.keyid, "reason": "compromise", "issued_at": utc(now)})})
        cases.append({"id": "root-revoked", "description": "pre-signed root revocation presented (deny-pin)",
                      "cmd": "release", "trust": rr, "envelope": "@published/releases/r901/r901.release.intoto.dsse.json",
                      "args": ["--release", "r901", "--signature-only"], "expected": "E_ROOT_REVOKED"})
        base = os.path.join(pub, "releases", "r901")
        with open(os.path.join(base, "alphamorph-research-r901.tar.gz"), "rb") as f:
            tb = f.read()
        with open(os.path.join(base, "tree", "releases", "r901", "EXPORT-MANIFEST.json"), "rb") as f:
            man = f.read()
        st = release_statement("r901", ops_ks, today, json.loads(man)["tree_sha256"], man, tb, hashlib.sha1(b"r901").hexdigest())
        write_json(os.path.join(adv, "ops-signed-release.dsse.json"), envelope(V.canon(st), V.PT_INTOTO, ops))
        cases.append({"id": "wrong-role-signer", "description": "operational (checkpoint) key set signs a release statement",
                      "cmd": "release", "trust": "@published/trust", "envelope": "ops-signed-release.dsse.json",
                      "args": ["--release", "r901", "--tarball", "@published/releases/r901/alphamorph-research-r901.tar.gz"],
                      "expected": "E_SCOPE"})
        write_json(os.path.join(adv, "cases.json"), {"cases": cases, "note": "TEST fixtures signed with disposable keys"})
        with open(os.path.join(out, "PINS.txt"), "w") as f:
            f.write("TEST-ONLY disposable pins (keys deleted after generation)\nroot_keyid %s\nrecovery_keyid %s\n"
                    "rel_keyset_id %s\nops_keyset_id %s\n" % (root.keyid, recovery.keyid, rel_ks, ops_ks))
        print("fixtures written to %s" % out)
        print("root_keyid %s\nrecovery_keyid %s" % (root.keyid, recovery.keyid))
    finally:
        shutil.rmtree(keydir, ignore_errors=True)
        print("disposable private-key directory %s removed: %s" % (keydir, not os.path.exists(keydir)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
