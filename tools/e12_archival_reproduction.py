#!/usr/bin/env python3
"""E12 (AM-0054) ARCHIVAL REPRODUCTION of the confirm stage (FINAL + ABL) from published inputs.

ARCHIVAL REPRODUCTION — not a registered stage; cannot alter AM-0054's results, hypothesis decisions or official
INCOMPLETE verdict. (Label prescribed by RERUN-PROVISION.md A6.)

What it does
* Executes the UNCHANGED bytecode of the frozen `acra.cmd_confirm` (same evaluation code, frozen CFG, frozen
  champions, same FINAL/ABL keys) with five I/O helpers substituted so that nothing reaches the registered
  driver's provenance, ledger or result paths:
    validate_search -> loads results/registered/{champions,search_manifest}.json (read-only) and re-checks the
                       champions sha256, frozen config, arm/run lists and genome hashes (no git HEAD check, no guard
                       requirement on the release tree, no selection re-derivation: the per-run search records are
                       not part of the record);
    _keys           -> FINAL/ABL keys derived from the published consumed salts after sha256(salt) is checked against
                       cb1/commitments.py; SHIFTED is refused; sealed4.open_set is never called (no ledger row);
    _identity       -> an ARCHIVAL envelope (never the registered one);
    _write_json / _refuse_existing -> every write goes through one guard (below).
* Output boundary: the output directory must not exist, and its fully resolved path (symlinks resolved, checked
  BEFORE it is created) must lie outside the resolved repository root. Every file write, including the final report,
  re-checks the resolved target. Bytecode writing is disabled before any study module is imported. Assumption
  (documented): the output location is a trusted fresh directory; concurrent adversarial filesystem mutation (a
  directory swap between check and write) is out of scope.
* Compares, at the tolerance declared in ARCHIVAL-DECLARATION.md (before execution), with strict JSON semantics:
    bool only equals bool; int only equals int (exact); str/None exact; float vs float: both must be finite and
    |recomputed - stored| <= 1e-12 (non-finite values are always a difference); any other type pairing is a
    difference; dicts need identical key sets; lists identical lengths.
  Targets: the recomputed FINAL tables vs evidence/confirm_final_tables.json (tab, rtab);
           the recomputed confirm.json vs results/registered/confirm.json (every field except `identity`, `label`,
           `abl_label`).
  Writes archival_report.json with MATCH or MISMATCH and every differing path (first 200; counts uncapped).
  Never edits any study file.

Usage (repository root, inside a CPU guard):  python -B tools/e12_archival_reproduction.py SALTS.json OUTDIR
SALTS.json = {"FINAL": "<hex>", "ABL": "<hex>"}  (only these two keys are accepted)."""
import sys
sys.dont_write_bytecode = True          # before any study import (also launch with -B / PYTHONDONTWRITEBYTECODE=1)
import hashlib, importlib, json, math, os, resource, time, types  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
E12 = os.path.join(ROOT, "experiments", "E12_resource_allocation_registered")
E11 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
LABEL = ("ARCHIVAL REPRODUCTION — not a registered stage; cannot alter AM-0054's results, hypothesis decisions or "
         "official INCOMPLETE verdict")
ABS_TOL = 1e-12  # declared in ARCHIVAL-DECLARATION.md before execution
INEXACT = []     # finite floats equal within ABS_TOL but not bit-identical (reported, informational)


def sha_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def check_out(out):
    """Refuse an output directory that exists or whose resolved location is inside the repository (checked before
    creation, symlinked ancestors resolved)."""
    if os.path.lexists(out):
        raise SystemExit("output directory must not exist (fresh directory required)")
    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        raise SystemExit("parent of the output directory must exist")
    if _inside(os.path.join(os.path.realpath(parent), os.path.basename(out)), ROOT):
        raise SystemExit("output directory must be outside the study tree (resolved path inside the repository)")


def guarded_path(out, path):
    if not _inside(os.path.dirname(os.path.abspath(path)), out) or _inside(path, ROOT) or os.path.islink(path):
        raise SystemExit("refusing write outside the archival output directory: %s" % os.path.basename(path))
    return path


def same(a, b):
    """Strict comparison of two JSON leaves (see module docstring)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is bool and type(b) is bool and a == b
    if isinstance(a, float) or isinstance(b, float):
        if not (type(a) is float and type(b) is float and math.isfinite(a) and math.isfinite(b)):
            return False
        if a == b:
            return True
        if abs(a - b) <= ABS_TOL:
            INEXACT.append(abs(a - b))
            return True
        return False
    if isinstance(a, int) or isinstance(b, int):
        return type(a) is int and type(b) is int and a == b
    return type(a) is type(b) and a == b


def diff(a, b, path="", out=None):
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append({"path": path + "/" + str(k), "only_in": "recomputed" if k in a else "stored"})
            else:
                diff(a[k], b[k], path + "/" + str(k), out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append({"path": path, "len": [len(a), len(b)]})
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, "%s[%d]" % (path, i), out)
    elif isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        out.append({"path": path, "type": [type(a).__name__, type(b).__name__]})
    elif not same(a, b):
        out.append({"path": path, "recomputed": a, "stored": b})
    return out


def main(salts_path, out):
    t0 = time.time()
    salts = json.load(open(salts_path))
    if sorted(salts) != ["ABL", "FINAL"]:
        raise SystemExit("salts file must contain exactly FINAL and ABL (SHIFTED is excluded: RERUN-PROVISION A5)")
    check_out(out)
    os.makedirs(out)
    out = os.path.realpath(out)
    sys.path[:0] = [E12, E11, ROOT]
    os.environ.pop("AM0054_SEAL_DIR", None)
    A = importlib.import_module("acra")
    CM = importlib.import_module("cb1.commitments")
    S4 = importlib.import_module("cb1.sealed4")     # imported for SETS only; the seal functions are never called
    for k, v in salts.items():
        if hashlib.sha256(v.encode()).hexdigest() != CM.COMMITMENTS[k]:
            raise SystemExit("salt %s does not match its frozen commitment" % k)
    reg = os.path.join(E12, "results", "registered")
    c = A.CFG
    stored_confirm = json.load(open(os.path.join(reg, "confirm.json")))
    stored_tables = json.load(open(os.path.join(E12, "evidence", "confirm_final_tables.json")))
    inputs = {p: sha_file(os.path.join(E12, p)) for p in (
        "results/registered/champions.json", "results/registered/search_manifest.json",
        "results/registered/confirm.json", "evidence/confirm_final_tables.json", "acra.py", "PREREG.md",
        "cb1/commitments.py")}
    inputs["tools/e12_archival_reproduction.py"] = sha_file(os.path.abspath(__file__))

    def validate_search(_out, _mini, _mode=None):
        man = json.load(open(os.path.join(reg, "search_manifest.json")))
        cp = os.path.join(reg, "champions.json")
        ch = json.load(open(cp))
        assert man["preflight"]["mode"] == "REGISTERED"
        assert json.loads(json.dumps(man["cfg"])) == json.loads(json.dumps(c)), "frozen config differs"
        assert sha_file(cp) == man["champions_sha256"], "champions sha256"
        assert sorted(ch) == sorted(c["engine_arms"] + c["router_arms"])
        for arm, lst in ch.items():
            assert sorted(x["run"] for x in lst) == list(range(c["runs"]))
            for x in lst:
                assert A.S.ghash(x["genome"]) == x["hash"], (arm, x["run"])
        return ch, man, {"head": "ARCHIVAL (release tree)", "guard": A.guard_scope()}

    def keys(name, man, mini, exploratory=False):
        if name not in ("FINAL", "ABL"):
            raise SystemExit("archival reproduction refuses set %s" % name)
        return ["%s:%s:%d" % (name.lower(), salts[name][:16], i) for i in range(S4.SETS[name])], LABEL  # = sealed4.open_set

    def identity(stage, man, pre, label, exploratory, cc):
        return {"stage": "archival-" + stage, "label": LABEL, "registered": False, "guard": pre.get("guard")}

    def write_json(path, obj, **kw):
        A._write_json(guarded_path(out, path), obj, **kw)

    ns = dict(vars(A))
    ns.update(validate_search=validate_search, _keys=keys, _identity=identity, _write_json=write_json,
              _refuse_existing=lambda o, n: None)
    confirm = types.FunctionType(A.cmd_confirm.__code__, ns, "cmd_confirm_archival",
                                 A.cmd_confirm.__defaults__, A.cmd_confirm.__closure__)
    confirm(out, False, exploratory=False, mode="REGISTERED")   # mode selects the frozen CFG only

    rec_tables = json.load(open(os.path.join(out, "confirm_final_tables.json")))
    rec_confirm = json.load(open(os.path.join(out, "confirm.json")))
    d_tab = diff({k: rec_tables[k] for k in ("tab", "rtab")}, {k: stored_tables[k] for k in ("tab", "rtab")})
    skip = ("identity", "label", "abl_label")
    d_conf = diff({k: v for k, v in rec_confirm.items() if k not in skip},
                  {k: v for k, v in stored_confirm.items() if k not in skip})
    ru_s, ru_c = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    rep = {"label": LABEL, "tolerance_abs": ABS_TOL, "comparison": "strict JSON types; finite floats only",
           "inputs_sha256": inputs, "python": sys.version, "wall_s": round(time.time() - t0, 1),
           "cpu_s_self_and_children": round(ru_s.ru_utime + ru_s.ru_stime + ru_c.ru_utime + ru_c.ru_stime, 1),
           "final_tables": {"verdict": "MATCH" if not d_tab else "MISMATCH", "n_diffs": len(d_tab), "diffs": d_tab[:200]},
           "confirm": {"verdict": "MATCH" if not d_conf else "MISMATCH", "n_diffs": len(d_conf), "diffs": d_conf[:200],
                       "excluded_fields": list(skip)},
           "floats_within_tolerance_not_bit_identical": {"count": len(INEXACT), "max_abs": max(INEXACT) if INEXACT else 0.0},
           "not_evaluated": ["SHIFTED / transfer (excluded, RERUN-PROVISION A5)", "search (not re-run)"],
           "ledger": "not accessed by this tool; the operator records the authoritative ledger sha256 before and after"}
    rep["verdict"] = "MATCH" if not d_tab and not d_conf else "MISMATCH"
    write_json(os.path.join(out, "archival_report.json"), rep, indent=1)
    print(json.dumps({k: rep[k] if k not in ("final_tables", "confirm") else {"verdict": rep[k]["verdict"], "n_diffs": rep[k]["n_diffs"]}
                      for k in ("verdict", "final_tables", "confirm", "wall_s", "cpu_s_self_and_children")}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
