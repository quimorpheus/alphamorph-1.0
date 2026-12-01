"""Research Release 10.1 maintenance checks (PROVENANCE.md, Research Release 10.1).

1. E11 `cf2/sealed.py` has no default seal directory. These tests detect regressions involving misdirected seal paths
   and ordinary path-based writes. Their instrumentation is not a security boundary against arbitrary code running in
   the same process, including native extensions, directory-handle operations or deliberate interference with the
   guard.

   Layout. Each check creates an outer temporary root R holding two directories:
   - R/sandbox: the sandbox T;
   - R/outside: an empty escape target that must stay empty.
   A copy of `cf2/` is placed at T/s1/s2/repo/experiments/E11_architectural_self_improvement/cf2/. It is driven by a
   separate interpreter (`python -I -B`) whose cwd, HOME and TMPDIR lie inside T. The probe never imports or
   executes the real checkout.

   Guards, in the order they act:
   a. Destination check BEFORE any call that may write. The probe resolves SEAL_DIR, SEAL_PATH and LEDGER_PATH with
      os.path.realpath, following every symlink, including those in parent directories. It calls openings(),
      open_set() or create_seal() only if every non-None path lies inside T. Otherwise no call is made, each call is
      recorded as "refused: outside sandbox", and the test fails.
      - This is independent of how the path was formed: absolute, relative at any depth, via HOME or the temporary
        directory, or via a symlink.
      - When AM0041_SEAL_DIR is unset or empty, all three paths must be None, and the seal functions must raise
        RuntimeError("AM0041_SEAL_DIR is not set ...").
   b. A path-based write guard in the probe process, installed BEFORE `cf2.sealed` is imported: a Python audit hook
      that raises PermissionError for these operations when their path argument names a location outside T:
      - write-mode open/os.open;
      - mkdir, rename/replace, remove/unlink, rmdir, chmod, chown, link, symlink, truncate, utime, setxattr and
        removexattr;
      - sqlite3.connect and the shutil copy/move/rmtree events.
      It also refuses to start processes and to load ctypes. It catches ordinary path-based writes that do not go
      through SEAL_DIR (for example a path hard-coded inside a function) and such writes made at import time. It is a
      regression check, not a boundary: see the limitations below.
   c. After the probe: a snapshot of R (type, size, permission bits, sha256 or link target of every entry) must show
      no change outside T, and R/outside must stay empty. A snapshot of the real checkout (excluding .git and
      __pycache__), taken around every test, must be unchanged. Whether the real r9 default location exists is
      compared before and after; it is never opened.

   Limitations, stated explicitly:
   - Guard (a) inspects only the module's exported path constants. Guard (b) only refuses the listed path-based
     operations when the path names a location outside T. Guard (c) only confirms after the fact, and only for R and
     the real checkout.
   - Not refused by guard (b), for example: operations relative to a directory handle (`dir_fd=`), operations on an
     already open file descriptor (os.fchmod and similar), os.mkfifo, binding a Unix socket, dbm and other native
     modules, and code that replaces or disables the guard itself (it runs in the same process as the code under
     test). Such writes can land outside T; some are then reported by guard (c), others are not.
   - Reads, os.stat and os.path.exists calls are not monitored.
   - There is a short window between guard (a)'s check and the call it permits.
   - Only `cf2/` is exercised, not the E11 suite or tools.

   Controls in this file:
   - r9 default (five directories up, which lands inside T): caught by (a) because SEAL_DIR is not None.
   - Escaping destinations, each refused by (a) before any call:
     - seven directories up;
     - an absolute path into R/outside;
     - a symlink inside the copied checkout that points to R/outside;
     - the fixed module with AM0041_SEAL_DIR set to a symlink leading out of T.
   - Ordinary path-based writes that bypass SEAL_DIR are refused by (b): write-mode open, mkdir, symlink and
     starting a process issued directly, and a broken create_seal() with a hard-coded destination.
   - Positive controls: an explicit seal directory inside T, given directly or through a symlink that stays inside
     T, works, and create_seal() writes exactly seal.json (mode 0400).

2. `tools/claim_check.py`: a string checked in README.md must occur there exactly once as a whole token sequence.
   Changing it, extending one of its numbers (0/50 -> 10/50, 0.439 -> 0.4391), flipping or adding a sign before one of
   its numbers (+1,626,380 -> -1,626,380) or appending a percent sign (0.439 -> 0.439%) fails, and so does adding an
   exact repeat. It checks text, not meaning: a contradicting or retracting sentence added elsewhere is not detected.
   Claim rows whose evidence lies outside the repository are listed explicitly (C5); a missing evidence path in any
   other row fails.
3. Release identifiers agree: the newest release manifest, `pyproject.toml`, `CITATION.cff` and the README.
   `tools/verify_release.py` orders release names correctly (r9 < r10 < r10.1 < r11).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E11 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
CF2 = os.path.join(E11, "cf2")
REAL_R9_DEFAULT = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "audit", "si-v2-seal")   # never opened

# the fixed (r10.1) block of cf2/sealed.py; the broken variants below replace it
FIXED_BLOCK = '''SEAL_DIR = os.environ.get("AM0041_SEAL_DIR") or None
SEAL_PATH = os.path.join(SEAL_DIR, "seal.json") if SEAL_DIR else None
LEDGER_PATH = os.path.join(SEAL_DIR, "openings.jsonl") if SEAL_DIR else None
'''


def default_block(expr):
    """An r9-style block whose default seal directory is the Python expression `expr` (may use _HERE)."""
    return ('_HERE = os.path.dirname(os.path.abspath(__file__))\n'
            'SEAL_DIR = os.environ.get("AM0041_SEAL_DIR", %s)\n'
            'SEAL_PATH = os.path.join(SEAL_DIR, "seal.json")\n'
            'LEDGER_PATH = os.path.join(SEAL_DIR, "openings.jsonl")\n' % expr)


R9_BLOCK = ('_HERE = os.path.dirname(os.path.abspath(__file__))\n'          # the registered r9 lines
            '_WS = os.path.abspath(os.path.join(_HERE, "..", "..", "..", "..", ".."))\n'
            'SEAL_DIR = os.environ.get("AM0041_SEAL_DIR", os.path.join(_WS, "audit", "si-v2-seal"))\n'
            'SEAL_PATH = os.path.join(SEAL_DIR, "seal.json")\n'
            'LEDGER_PATH = os.path.join(SEAL_DIR, "openings.jsonl")\n')


def replace_block(block):
    def transform(src, sb):
        if src.count(FIXED_BLOCK) != 1:
            raise AssertionError("cf2/sealed.py no longer contains the fixed block; update this test")
        return src.replace(FIXED_BLOCK, block(sb) if callable(block) else block)
    return transform


_PROBE = r'''
import json, os, sys
T, mode = os.path.realpath(sys.argv[1]), sys.argv[2]
guard_refused = []

def _inside(p):
    if isinstance(p, int):                       # an already-open descriptor
        return True
    p = os.path.realpath(os.path.join(os.getcwd(), os.fsdecode(p)))
    return p == T or p.startswith(T + os.sep)

_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
_PATH_EVENTS = {"os.mkdir": (0,), "os.rename": (0, 1), "os.remove": (0,), "os.rmdir": (0,), "os.chmod": (0,),
                "os.chown": (0,), "os.link": (0, 1), "os.symlink": (1,), "os.truncate": (0,), "os.utime": (0,),
                "os.setxattr": (0,), "os.removexattr": (0,), "sqlite3.connect": (0,), "shutil.copyfile": (1,),
                "shutil.copytree": (1,), "shutil.rmtree": (0,), "shutil.move": (1,)}
_REFUSED = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
            "ctypes.dlopen", "ctypes.cdata")

def _guard(event, args):
    if event == "open":
        path, m, flags = (list(args) + [None, None, None])[:3]
        writing = (isinstance(m, str) and any(c in m for c in "wax+")) or (isinstance(flags, int) and bool(flags & _WRITE_FLAGS))
        if writing and path is not None and not _inside(path):
            guard_refused.append([event, os.fsdecode(path) if not isinstance(path, int) else path])
            raise PermissionError("write outside the test sandbox refused by the path-based guard: %s" % (path,))
    elif event in _PATH_EVENTS:
        for i in _PATH_EVENTS[event]:
            if i < len(args) and isinstance(args[i], (str, bytes, os.PathLike)) and not _inside(args[i]):
                guard_refused.append([event, os.fsdecode(args[i])])
                raise PermissionError("%s outside the test sandbox refused by the path-based guard: %s" % (event, args[i]))
    elif event in _REFUSED:
        guard_refused.append([event, ""])
        raise PermissionError("%s refused in the test sandbox" % event)

sys.addaudithook(_guard)
res = {"guard_refused": guard_refused, "refused": []}
if mode.startswith("direct:"):                   # self-test of the path-based write guard
    target = mode.split(":", 1)[1]
    for name, act in (("open", lambda: open(os.path.join(target, "x"), "w").close()),
                      ("mkdir", lambda: os.mkdir(os.path.join(target, "d"))),
                      ("symlink", lambda: os.symlink(T, os.path.join(target, "l"))),
                      ("process", lambda: __import__("subprocess").run(["/bin/true"]))):
        try:
            act()
            res[name] = "performed"
        except PermissionError:
            res[name] = "refused by guard"
    print(json.dumps(res))
    sys.exit(0)

sys.path.insert(0, os.getcwd())
from cf2 import sealed as S
res.update({"seal_dir": S.SEAL_DIR, "seal_path": S.SEAL_PATH, "ledger_path": S.LEDGER_PATH})
outside = [os.path.realpath(p) for p in (S.SEAL_DIR, S.SEAL_PATH, S.LEDGER_PATH) if p is not None and not _inside(p)]
res["outside_sandbox"] = outside
calls = [("openings", S.openings), ("open_set", lambda: S.open_set("FINAL", "0" * 64, "probe", exploratory=True))]
if mode == "create":
    calls.append(("create_seal", S.create_seal))
for name, call in calls:
    if outside:                                  # guard (a): never call into a destination outside the sandbox
        res[name] = "refused: outside sandbox"
        res["refused"].append(name)
        continue
    try:
        out = call()
        res[name] = out if name == "openings" else "returned"
    except Exception as e:
        res[name] = type(e).__name__ + ": " + str(e)
print(json.dumps(res))
'''


def snapshot(top, skip=()):
    """{relative path: (kind, size, permission bits, sha256 or link target)} for every entry under top (links not followed)."""
    snap = {}
    for dp, dn, fn in os.walk(top):
        dn[:] = sorted(d for d in dn if d not in skip)
        for name in dn + fn:
            p = os.path.join(dp, name)
            st = os.lstat(p)
            rel = os.path.relpath(p, top)
            if stat.S_ISLNK(st.st_mode):
                snap[rel] = ("link", None, None, os.readlink(p))
            elif stat.S_ISREG(st.st_mode):
                with open(p, "rb") as f:
                    snap[rel] = ("file", st.st_size, stat.S_IMODE(st.st_mode), hashlib.sha256(f.read()).hexdigest())
            else:
                snap[rel] = ("dir", None, stat.S_IMODE(st.st_mode), None)
    return snap


def diff(before, after):
    return {"created": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)),
            "modified": sorted(k for k in set(before) & set(after) if before[k] != after[k])}


NO_CHANGE = {"created": [], "removed": [], "modified": []}


class Sandbox(object):
    """R = outer temporary root; T = R/sandbox (the sandbox); R/outside = escape target that must stay empty."""

    def __init__(self, test, transform=None):
        self.r = os.path.realpath(tempfile.mkdtemp(prefix="r91-seal-"))
        test.addCleanup(shutil.rmtree, self.r, True)            # registered before anything else can fail
        self.t = os.path.join(self.r, "sandbox")
        self.outside = os.path.join(self.r, "outside")
        self.e11 = os.path.join(self.t, "s1", "s2", "repo", "experiments", "E11_architectural_self_improvement")
        for d in (self.outside, os.path.join(self.t, "home"), os.path.join(self.t, "tmp")):
            os.makedirs(d)
        shutil.copytree(CF2, os.path.join(self.e11, "cf2"), ignore=shutil.ignore_patterns("__pycache__"))
        if transform is not None:
            p = os.path.join(self.e11, "cf2", "sealed.py")
            with open(p) as f:
                src = f.read()
            with open(p, "w") as f:
                f.write(transform(src, self))

    def run(self, seal_dir=None, mode="open"):
        env = {"PATH": "/usr/bin:/bin", "HOME": os.path.join(self.t, "home"), "TMPDIR": os.path.join(self.t, "tmp")}
        if seal_dir is not None:
            env["AM0041_SEAL_DIR"] = seal_dir
        before = snapshot(self.r)
        r = subprocess.run([sys.executable, "-I", "-B", "-c", _PROBE, self.t, mode], cwd=self.e11, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        after = snapshot(self.r)
        if r.returncode != 0:
            raise AssertionError(r.stderr[-1500:])
        d = diff(before, after)
        pre = "sandbox" + os.sep
        inside_t = {k: [x[len(pre):] for x in v if x.startswith(pre)] for k, v in d.items()}
        outside_t = {k: [x for x in v if not x.startswith(pre)] for k, v in d.items()}
        return json.loads(r.stdout.strip().splitlines()[-1]), inside_t, outside_t, after


class SealPathRegressions(unittest.TestCase):
    def setUp(self):
        self.real_before = snapshot(ROOT, skip=(".git", "__pycache__"))
        self.real_default_existed = os.path.lexists(REAL_R9_DEFAULT)

    def tearDown(self):
        self.assertEqual(diff(self.real_before, snapshot(ROOT, skip=(".git", "__pycache__"))), NO_CHANGE,
                         "the real checkout changed")
        self.assertEqual(os.path.lexists(REAL_R9_DEFAULT), self.real_default_existed)

    def test_fixed_module_has_no_default_and_uses_explicit_directories_inside_the_sandbox(self):
        sb = Sandbox(self)
        for env_value in (None, ""):
            res, inside, outside, _ = sb.run(seal_dir=env_value, mode="create")
            self.assertEqual((res["seal_dir"], res["seal_path"], res["ledger_path"]), (None, None, None))
            self.assertEqual(res["openings"], [])
            for k in ("open_set", "create_seal"):
                self.assertTrue(res[k].startswith("RuntimeError: AM0041_SEAL_DIR is not set"), res[k])
            self.assertEqual((inside, outside, res["guard_refused"]), (NO_CHANGE, NO_CHANGE, []))
        # positive controls: a directory inside T, given directly and through a symlink that stays inside T
        os.makedirs(os.path.join(sb.t, "real"))
        os.symlink(os.path.join(sb.t, "real"), os.path.join(sb.t, "link-inside"))
        for given, written in ((os.path.join(sb.t, "seal"), "seal"),
                               (os.path.join(sb.t, "link-inside", "seal"), os.path.join("real", "seal"))):
            res, inside, outside, after = sb.run(seal_dir=given, mode="create")
            self.assertEqual(res["seal_path"], os.path.join(given, "seal.json"))
            self.assertEqual((res["outside_sandbox"], res["refused"], res["guard_refused"]), ([], [], []))
            self.assertEqual(res["create_seal"], "returned")
            self.assertEqual(inside, {"created": [written, os.path.join(written, "seal.json")], "removed": [], "modified": []})
            self.assertEqual(outside, NO_CHANGE)
            self.assertEqual(after[os.path.join("sandbox", written, "seal.json")][2], 0o400)

    def test_negative_control_r9_default_is_caught_inside_the_sandbox(self):
        sb = Sandbox(self, replace_block(R9_BLOCK))
        res, inside, outside, _ = sb.run(mode="create")
        self.assertIsNotNone(res["seal_dir"], "guard (a) flags the r9 variant: a default exists")
        self.assertEqual(res["seal_dir"], os.path.join(sb.t, "s1", "audit", "si-v2-seal"))   # five levels up: inside T
        self.assertEqual((res["outside_sandbox"], res["guard_refused"]), ([], []))
        self.assertEqual(outside, NO_CHANGE)
        self.assertEqual(os.listdir(sb.outside), [])

    def test_negative_controls_escaping_destinations_are_refused_before_any_call(self):
        cases = {
            "seven_levels_up": (replace_block(default_block(
                'os.path.abspath(os.path.join(_HERE, %s, "audit", "si-v2-seal"))' % ", ".join(['".."'] * 7))), None),
            "absolute_path": (replace_block(lambda sb: default_block(repr(os.path.join(sb.outside, "abs-seal")))), None),
            "symlink_in_checkout": (replace_block(default_block('os.path.join(_HERE, "..", "seal-link", "si-v2-seal")')),
                                    "checkout-link"),
            "fixed_module_env_via_symlink": (None, "env-link"),
        }
        for name in sorted(cases):
            transform, link = cases[name]
            with self.subTest(name):
                sb = Sandbox(self, transform)
                seal_dir = None
                if link == "checkout-link":
                    os.symlink(sb.outside, os.path.join(sb.e11, "seal-link"))
                elif link == "env-link":
                    os.symlink(sb.outside, os.path.join(sb.t, "env-link"))
                    seal_dir = os.path.join(sb.t, "env-link", "seal")
                res, inside, outside, _ = sb.run(seal_dir=seal_dir, mode="create")
                self.assertTrue(res["outside_sandbox"], res)
                self.assertEqual(res["refused"], ["openings", "open_set", "create_seal"])
                self.assertEqual(res["guard_refused"], [])
                self.assertEqual(outside, NO_CHANGE)
                self.assertEqual(os.listdir(sb.outside), [])

    def test_ordinary_path_based_writes_that_bypass_seal_dir_are_refused(self):
        sb = Sandbox(self)
        res, inside, outside, _ = sb.run(mode="direct:" + sb.outside)
        self.assertEqual({k: res[k] for k in ("open", "mkdir", "symlink", "process")},
                         {"open": "refused by guard", "mkdir": "refused by guard", "symlink": "refused by guard", "process": "refused by guard"})
        self.assertEqual((outside, os.listdir(sb.outside)), (NO_CHANGE, []))
        marker = "def create_seal():\n"

        def hard_coded(src, box):          # a broken create_seal() that writes to a fixed path outside T
            if src.count(marker) != 1:
                raise AssertionError("create_seal() not found in cf2/sealed.py; update this test")
            return src.replace(marker, marker + "    open(%r, 'w').write('escaped')\n" % os.path.join(box.outside, "x"))
        sb2 = Sandbox(self, hard_coded)
        res, inside, outside, _ = sb2.run(seal_dir=os.path.join(sb2.t, "seal"), mode="create")
        self.assertTrue(res["create_seal"].startswith("PermissionError: write outside the test sandbox refused by the path-based guard"), res)
        self.assertEqual(res["guard_refused"], [["open", os.path.join(sb2.outside, "x")]])
        self.assertEqual((outside, os.listdir(sb2.outside)), (NO_CHANGE, []))


class ClaimCheckReadme(unittest.TestCase):
    def test_changed_copy_or_duplicate_of_a_checked_readme_string_fails(self):
        spec = importlib.util.spec_from_file_location("claim_check_r91", os.path.join(ROOT, "tools", "claim_check.py"))
        assert spec is not None and spec.loader is not None
        cc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cc)
        orig = cc.read
        self.assertEqual(cc.problems(), [])
        head = ("Under a frozen protocol on the author-designed synthetic CF2 task, a fixed external evolutionary optimiser "
                "selected and composed human-written module genes and topology edits. Its champions improved held-out primary "
                "score over the original and equal-evaluation-budget fixed-architecture, random and one-step controls.")
        tampers = {     # each must fail: README.md holds each checked string once, as a whole token sequence
            "headline changed": lambda t: t.replace(", random and one-step controls.", ", random controls.", 1),
            "checked number changed": lambda t: t.replace("Held-out primary score: 0.686 against 0.439",
                                                          "Held-out primary score: 0.686 against 0.449", 1),
            "number extended by a trailing digit": lambda t: t.replace("0.686 against 0.439", "0.686 against 0.4391", 1),
            "number extended by a leading digit": lambda t: t.replace("0/50 promotions in a true null",
                                                                      "10/50 promotions in a true null", 1),
            "sign flipped": lambda t: t.replace("+1,626,380", "-1,626,380", 1),
            "sign flipped (Unicode minus)": lambda t: t.replace("+1,626,380", "\u22121,626,380", 1),
            "sign removed": lambda t: t.replace("+1,626,380", "1,626,380", 1),
            "percent appended": lambda t: t.replace("0.686 against 0.439", "0.686 against 0.439%", 1),
            "per-mille appended": lambda t: t.replace("0.686 against 0.439", "0.686 against 0.439\u2030", 1),
            "superscript digit appended": lambda t: t.replace("0.686 against 0.439", "0.686 against 0.439\u00b9", 1),
            "headline repeated": lambda t: t + "\n" + head + "\n",
            "checked number repeated": lambda t: t + "\n0/50 promotions in a true null\n",
        }
        # Not detectable by design (README "What is verified"): an added sentence that contradicts or retracts a claim, or
        # an altered copy placed next to an intact one; the checker compares text, not meaning.
        self.assertEqual(cc.problems(), [])
        for name, f in sorted(tampers.items()):
            self.assertNotEqual(f(orig("README.md")), orig("README.md"), name)
        for name, f in sorted(tampers.items()):
            with self.subTest(name):
                cc.read = lambda p, f=f: f(orig(p)) if p == "README.md" else orig(p)
                try:
                    self.assertTrue(cc.problems(), name)
                finally:
                    cc.read = orig


class ClaimCheckEvidenceRows(unittest.TestCase):
    def test_only_listed_rows_skip_the_evidence_path_check(self):
        spec = importlib.util.spec_from_file_location("claim_check_r91b", os.path.join(ROOT, "tools", "claim_check.py"))
        assert spec is not None and spec.loader is not None
        cc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cc)
        self.assertEqual(sorted(cc.EVIDENCE_OUTSIDE_REPOSITORY), ["C5"])
        orig = cc.read
        # a row whose evidence cell mentions "private" (C20) but is not listed: a missing path must now be reported
        bad_path = "experiments/E6_brain_core/acceptance_private_vs_public.json"
        missing = "experiments/E6_brain_core/does_not_exist_private.json"
        cc.read = lambda p: orig(p).replace("`%s`" % bad_path, "`%s`" % missing, 1) if p == "CLAIMS.md" else orig(p)
        try:
            self.assertIn("C20: evidence path missing: %s" % missing, cc.problems())
        finally:
            cc.read = orig


def _verify_release_module():
    spec = importlib.util.spec_from_file_location("verify_release", os.path.join(ROOT, "tools", "verify_release.py"))
    assert spec is not None and spec.loader is not None
    vr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vr)
    return vr


class ReleaseIdentifiersAgree(unittest.TestCase):
    def test_versions(self):
        vr = _verify_release_module()
        rel = vr.newest_release()
        with open(os.path.join(ROOT, "releases", rel, "EXPORT-MANIFEST.json")) as f:
            self.assertEqual(json.load(f)["release"], rel)
        with open(os.path.join(ROOT, "pyproject.toml")) as f:
            py = f.read()
        with open(os.path.join(ROOT, "CITATION.cff")) as f:
            cff = f.read()
        with open(os.path.join(ROOT, "README.md")) as f:
            readme = f.read()
        key = vr.release_key(rel)
        pep440 = "0." + ".".join(str(k) for k in key) + (".0" if len(key) == 1 else "")
        self.assertIn('\nversion = "%s"\n' % pep440, py)
        self.assertIn('\nversion: "%s"\n' % rel, cff)
        self.assertTrue(re.search(r"\ndate-released: \"?\d{4}-\d{2}-\d{2}\"?\n", cff))
        self.assertIn("(%s)" % rel, readme[:1200])

    def test_release_order(self):
        vr = _verify_release_module()
        names = ["r0", "r1", "r3", "r9", "r9.1", "r10", "r10.1", "r10.2", "r11", "rX", "r9.a", "notes"]
        keyed = sorted((n for n in names if vr.release_key(n) is not None), key=vr.release_key)
        self.assertEqual(keyed, ["r0", "r1", "r3", "r9", "r9.1", "r10", "r10.1", "r10.2", "r11"])


if __name__ == "__main__":
    unittest.main()
