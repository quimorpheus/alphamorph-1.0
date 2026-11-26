"""AM-0014 dev-time tool: build / verify `public_manifest.json` from the published release tree. No degenbrain import.

    make_manifest.py --published <tree> [--out public_manifest.json]     write the manifest (verifies first)
    make_manifest.py --published <tree> --verify [--manifest FILE]       verify an existing manifest only

The manifest pins sha256 of every `degenbrain/**` file plus `risk.json` / `risk.sha256` listed in
`releases/r3/EXPORT-MANIFEST.json` of the published tree (release r3, commit c952f36...).
Verification checks (i) the bytes on disk against the sha256 and (ii) when `<tree>` is a git repo, that
`git hash-object <path>` equals `git rev-parse <commit>:<path>`. Any mismatch exits 1; nothing is ever edited.
Python 3.9, standard library only. Read-only on the published tree.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = "r3"
COMMIT = "c952f36668d4420868f11e09d446bd0d3d6dd088"
EXPORT_REL = "releases/%s/EXPORT-MANIFEST.json" % RELEASE
EXTRA = ("risk.json", "risk.sha256")


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def wanted(export_files):
    return sorted(p for p in export_files if p.startswith("degenbrain/") or p in EXTRA)


def _git(root, *args):
    r = subprocess.run(("git", "-C", root) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return r.returncode, r.stdout.strip()


def build(root):
    export_path = os.path.join(root, EXPORT_REL)
    with open(export_path, "rb") as f:
        raw = f.read()
    export = json.loads(raw.decode("utf-8"))["files"]
    files = dict((p, export[p]) for p in wanted(export))
    return {"published_release": RELEASE, "published_commit": COMMIT,
            "export_manifest_sha256": hashlib.sha256(raw).hexdigest(), "files": files}


def verify(root, man, check_git=True):
    """Return a list of problem strings (empty = verified). Also reports unlisted files under degenbrain/."""
    problems = []
    export_path = os.path.join(root, EXPORT_REL)
    if sha256_file(export_path) != man["export_manifest_sha256"]:
        problems.append("export manifest sha256 differs")
    have_git = check_git and _git(root, "rev-parse", "--git-dir")[0] == 0
    if have_git:
        rc, head = _git(root, "rev-parse", "HEAD")
        if head != man["published_commit"]:
            problems.append("published tree HEAD %s != pinned commit" % head)
    for p, h in sorted(man["files"].items()):
        fp = os.path.join(root, p)
        if not os.path.isfile(fp):
            problems.append("missing on disk: " + p)
            continue
        if sha256_file(fp) != h:
            problems.append("sha256 mismatch on disk: " + p)
        if have_git:
            rc, blob = _git(root, "rev-parse", "--verify", "-q", "%s:%s" % (man["published_commit"], p))
            rc2, obj = _git(root, "hash-object", "--", fp)
            if rc != 0 or blob != obj:
                problems.append("disk != git blob: " + p)
    for d, dirs, fs in os.walk(os.path.join(root, "degenbrain")):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            if not f.endswith(".pyc") and rel not in man["files"]:
                problems.append("unlisted file under degenbrain/: " + rel)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--published", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "public_manifest.json"))
    ap.add_argument("--manifest", default=os.path.join(HERE, "public_manifest.json"))
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    root = os.path.abspath(os.path.expanduser(a.published))
    if a.verify:
        with open(a.manifest) as f:
            man = json.load(f)
    else:
        man = build(root)
    problems = verify(root, man)
    print("entries: %d, problems: %d" % (len(man["files"]), len(problems)))
    for p in problems[:40]:
        print("  " + p)
    if problems:
        return 1
    if not a.verify:
        with open(a.out, "w") as f:
            f.write(json.dumps(man, indent=1, sort_keys=True) + "\n")
        print("wrote " + a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
