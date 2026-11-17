#!/usr/bin/env python3
"""Verify this checkout against its release manifest, and (optionally) the manifest's signature. stdlib + the system `ssh-keygen` for signatures.

    python tools/verify_release.py                                   # file hashes and tree hash vs releases/r0/EXPORT-MANIFEST.json
    python tools/verify_release.py --allowed-signers FILE --sig FILE [--identity NAME] [--namespace NS]   # plus: signature of the manifest

Trust: the signature proves the manifest was made by the holder of the key listed in `allowed_signers`. Obtain that public key from at least two
independent channels, never from the same place as the code (see RELEASE-KEYS.md). Exit 0 only if everything verifies.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MAN = os.path.join(ROOT, "releases", "r0", "EXPORT-MANIFEST.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--allowed-signers")
    ap.add_argument("--sig")
    ap.add_argument("--identity", default="alphamorph-release")
    ap.add_argument("--namespace", default="alphamorph-release")
    a = ap.parse_args()
    with open(MAN, "rb") as f:
        raw = f.read()
    man = json.loads(raw.decode())
    bad = []
    on_disk = set()
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = sorted(d for d in dn if d not in (".git", "__pycache__", "scratch"))
        for f in sorted(fn):
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel != "releases/r0/EXPORT-MANIFEST.json" and not rel.endswith((".pyc", ".sig")):
                on_disk.add(rel)
    for rel, h in man["files"].items():
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            bad.append("missing: " + rel)
            continue
        with open(p, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != h:
                bad.append("hash differs: " + rel)
    bad += ["not in manifest: " + r for r in sorted(on_disk - set(man["files"]))]
    tree = hashlib.sha256("".join("%s %s\n" % (k, man["files"][k]) for k in sorted(man["files"])).encode()).hexdigest()
    if tree != man["tree_sha256"]:
        bad.append("tree hash does not match the manifest's own file list")
    print("files in manifest: %d | problems: %d | tree sha256: %s" % (len(man["files"]), len(bad), tree))
    for b in bad[:20]:
        print("  " + b)
    sig_ok = None
    if a.allowed_signers and a.sig:
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", a.allowed_signers, "-I", a.identity, "-n", a.namespace, "-s", a.sig], input=raw, capture_output=True)
        sig_ok = r.returncode == 0
        print("signature: %s %s" % ("VALID" if sig_ok else "INVALID", (r.stdout + r.stderr).decode().strip()[:120]))
    elif a.allowed_signers or a.sig:
        print("signature check needs both --allowed-signers and --sig")
        return 2
    else:
        print("signature: not checked (no --allowed-signers/--sig); hashes only prove consistency with the manifest, not who made it")
    return 0 if not bad and sig_ok in (None, True) else 1


if __name__ == "__main__":
    sys.exit(main())
