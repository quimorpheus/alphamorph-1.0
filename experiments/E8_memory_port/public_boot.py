"""AM-0014 import guard: run the AM-0002 study on PUBLISHED code only (release r3, commit c952f36...).

Usage (first statements of the study, before any `degenbrain` import):

    import public_boot
    INFO = public_boot.boot()

`boot()`:
  1. verifies sha256 of every file pinned in `public_manifest.json` under the published root (66 files),
  2. refuses to continue when a `degenbrain` package from elsewhere is already imported,
  3. puts the published root first on `sys.path`,
  4. installs a meta-path finder that raises `NonPublicModuleError` for every `degenbrain.*` module that is not in
     the manifest or is in `FORBIDDEN` (modules that exist in the dev tree but not, or not identically, in the release).
`closure(info)` re-hashes the file of every loaded `degenbrain` module and reports anything outside the pinned set.

Standard library only, Python 3.9. Nothing is written; the published tree is read-only.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(HERE, "public_manifest.json")
ENV_ROOT = "AM0014_PUBLIC_ROOT"
FORBIDDEN = ("degenbrain.bench_replay", "degenbrain.circuits.benchmark", "degenbrain.brain", "degenbrain.bridge")
MIN_MODULES = 20
_MARK = "releases/r3/EXPORT-MANIFEST.json"
_FIXTURE = "degenbrain/braincore/fixture.py"


class BootError(Exception):
    """Manifest/bytes mismatch, root not found, or a foreign `degenbrain` is already imported."""


class NonPublicModuleError(ImportError):
    """An attempt to import a `degenbrain` module that is not part of the pinned published release."""


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _rel(fullname):
    return fullname.replace(".", "/")


def _in_manifest(fullname, files):
    r = _rel(fullname)
    return (r + ".py") in files or (r + "/__init__.py") in files


class _Finder(object):
    """Meta-path finder that only vetoes: allowed modules are left to the normal path finder (first on sys.path = root)."""

    def __init__(self, files):
        self.files = files

    def find_spec(self, fullname, path=None, target=None):
        if fullname != "degenbrain" and not fullname.startswith("degenbrain."):
            return None
        if fullname in FORBIDDEN or not _in_manifest(fullname, self.files):
            raise NonPublicModuleError(fullname)
        return None


class Info(object):
    def __init__(self, root, manifest, finder):
        self.root = root
        self.manifest = manifest
        self.finder = finder


_BOOTED = {}


def find_root():
    env = os.environ.get(ENV_ROOT)
    if env:
        root = os.path.abspath(os.path.expanduser(env))
        if not os.path.isfile(os.path.join(root, _FIXTURE)):
            raise BootError("%s=%s does not hold %s" % (ENV_ROOT, root, _FIXTURE))
        return root
    d = HERE
    while True:
        # a published tree holds the release export manifest; the dev tree does not (so a dev checkout is never taken as root)
        if os.path.isfile(os.path.join(d, _FIXTURE)) and os.path.isfile(os.path.join(d, _MARK)):
            return d
        up = os.path.dirname(d)
        if up == d:
            raise BootError("published root not found: set %s or run inside a published tree" % ENV_ROOT)
        d = up


def load_manifest(path=None):
    with open(path or MANIFEST_PATH) as f:
        man = json.load(f)
    if not man.get("files"):
        raise BootError("empty manifest")
    return man


def verify_files(root, manifest):
    """Return a sorted list of problems (missing file / sha256 mismatch). Empty = every pinned file is byte-identical."""
    bad = []
    for rel, h in sorted(manifest["files"].items()):
        fp = os.path.join(root, rel)
        if not os.path.isfile(fp):
            bad.append("missing: " + rel)
        elif _sha256(fp) != h:
            bad.append("sha256 mismatch: " + rel)
    exp = os.path.join(root, _MARK)
    if os.path.isfile(exp) and _sha256(exp) != manifest.get("export_manifest_sha256"):
        bad.append("sha256 mismatch: " + _MARK)
    return bad


def _under(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def boot(root=None, manifest=None):
    root = os.path.abspath(os.path.expanduser(root)) if root else find_root()
    man = manifest if isinstance(manifest, dict) else load_manifest(manifest)
    key = (os.path.realpath(root), json.dumps(man["files"], sort_keys=True))
    if key in _BOOTED:
        return _BOOTED[key]
    if _BOOTED:
        raise BootError("boot() already done with a different root/manifest in this interpreter")
    bad = verify_files(root, man)
    if bad:
        raise BootError("published tree does not match the pinned manifest (%d problems): %s" % (len(bad), "; ".join(bad[:10])))
    for name, mod in sorted(sys.modules.items()):
        if (name == "degenbrain" or name.startswith("degenbrain.")) and mod is not None:
            f = getattr(mod, "__file__", None)
            if f is None or not _under(f, root):
                raise BootError("run in a fresh interpreter: %s already imported from %s" % (name, f))
    sys.path.insert(0, root)
    finder = _Finder(dict(man["files"]))
    sys.meta_path.insert(0, finder)
    info = Info(root, man, finder)
    _BOOTED[key] = info
    return info


def closure(info):
    """Audit every loaded `degenbrain.*` module against the pinned manifest (re-hashes the files)."""
    files = info.manifest["files"]
    mods, outside, mismatch, forbidden = [], [], [], []
    for name, mod in sorted(sys.modules.items()):
        if name != "degenbrain" and not name.startswith("degenbrain."):
            continue
        if name in FORBIDDEN:
            forbidden.append(name)
        if mod is None:
            continue                      # a blocked/failed import leaves None; it ran no code
        f = getattr(mod, "__file__", None)
        if not f or not _under(f, info.root):
            outside.append(name)
            continue
        rel = os.path.relpath(os.path.realpath(f), os.path.realpath(info.root)).replace(os.sep, "/")
        if rel not in files or _sha256(f) != files[rel]:
            mismatch.append(rel)
        mods.append(rel)
    mods = sorted(set(mods))
    ok = len(mods) >= MIN_MODULES and not outside and not mismatch and not forbidden
    return {"n_modules": len(mods), "modules": mods, "outside_root": sorted(outside), "hash_mismatch": sorted(mismatch),
            "forbidden_loaded": sorted(forbidden), "ok": ok}


def port_block(info):
    c = closure(info)
    return {"published_release": info.manifest["published_release"], "published_commit": info.manifest["published_commit"],
            "export_manifest_sha256": info.manifest["export_manifest_sha256"],
            "closure": {"ok": c["ok"], "n_modules": c["n_modules"], "modules": c["modules"],
                        "outside_root": c["outside_root"], "hash_mismatch": c["hash_mismatch"],
                        "forbidden_loaded": c["forbidden_loaded"]}}
