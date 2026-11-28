#!/usr/bin/env python3
"""E11 (r9): exploratory re-computation of the held-out results from the published seal salts.

POST-REGISTRATION EXPLORATORY. Every number this tool produces is a re-computation, never a registered result: the one
registered opening of each sealed set is recorded in
experiments/E11_architectural_self_improvement/run/registered/seal_openings_ledger.jsonl and is not repeated.

usage: python3 tools/e11_heldout_recompute.py [--scratch EMPTY_DIR] [--workers N] [--full]
  default  checks the three salts against the pre-registered commitments, opens FINAL (exploratory) from a scratch copy
           of the salts, re-scores the original brain, the 40 registered champions and the four trivial policies on the
           200 FINAL episodes per scenario (the statements of suite.cmd_confirm that produce `scores_final` and
           `scores_final_per_run`) and compares every value with run/registered/search/confirm.json: it reports exact
           equality and the largest absolute difference per arm and per run, and passes when every difference is at
           most TOLERANCE = 1e-12 (last-bit floating-point summation differences between interpreters/platforms are
           about 1e-16).
  --full   additionally runs suite.cmd_confirm and suite.cmd_transfer (exploratory) on a scratch COPY of
           run/registered/search/, with suite.registered_guard replaced by a no-op (the guard needs the unredacted frozen
           PREREG.md and the git HEAD of the registered run commit, so a public checkout refuses by design; REPORT.md
           section 9), and compares every field of the new confirm.json / transfer.json except `label` and `wall_sec`
           (numbers within TOLERANCE, everything else exactly).
Writes only inside the scratch directory (seal.json copy, the exploratory openings.jsonl, out/). Exit 0 iff every
comparison holds (within TOLERANCE).
Cost: the registered confirmation (FINAL and ABL, every bootstrap) took 410.8 s of wall time with 8 worker processes on
the registered host (`wall_sec` in confirm.json); the default mode re-scores FINAL only (REPRODUCING.md).
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
E11 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
SALTS = os.path.join(E11, "seal-salts.json")
REG = os.path.join(E11, "run", "registered", "search")


def sha_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


TOLERANCE = 1e-12


def _norm(x):
    return json.loads(json.dumps(x, sort_keys=True, default=str))


def same(a, b):
    return _norm(a) == _norm(b)


def max_abs_diff(a, b):
    """Largest absolute difference between two JSON-like values of the same shape; inf if the shapes differ or any
    non-numeric value (string, boolean, null) differs."""
    a, b = _norm(a), _norm(b)
    if isinstance(a, dict) and isinstance(b, dict):
        return max([max_abs_diff(a[k], b[k]) for k in a] or [0.0]) if set(a) == set(b) else float("inf")
    if isinstance(a, list) and isinstance(b, list):
        return max([max_abs_diff(x, y) for x, y in zip(a, b)] or [0.0]) if len(a) == len(b) else float("inf")
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if num(a) and num(b):
        return abs(a - b)
    return 0.0 if a == b else float("inf")


def prepare(scratch):
    """Scratch layout: seal.json (copy of the published salts), out/ (copy of run/registered/search/). Returns out."""
    scratch = os.path.realpath(scratch)
    if os.path.commonpath([scratch, os.path.realpath(ROOT)]) == os.path.realpath(ROOT):
        raise SystemExit("refusing: the scratch directory must lie outside the repository")
    if os.listdir(scratch):
        raise SystemExit("refusing: the scratch directory must be empty")
    shutil.copyfile(SALTS, os.path.join(scratch, "seal.json"))
    out = os.path.join(scratch, "out")
    shutil.copytree(REG, out)
    return scratch, out


def commitments_ok(sealed_mod):
    with open(SALTS) as f:
        salts = json.load(f)
    return {k: sha_text(salts[k]) == sealed_mod.COMMITMENTS[k] for k in sealed_mod.COMMITMENTS}


def final_scores(suite, out, workers):
    """The statements of suite.cmd_confirm that produce scores_final / scores_final_per_run, on an exploratory opening."""
    from cf2 import agent as AG, reference as REF, sealed as SE, stats as ST
    man, champs, runs = suite._load(out)
    keysF, P, label = SE.open_set("FINAL", man["champions_sha256"], "r9 exploratory re-computation of FINAL scores",
                                  exploratory=True)
    assert label == "POST-REGISTRATION EXPLORATORY", label
    c = dict(suite.CFG, workers=workers)
    root = AG.default_agent_genome()
    refF = suite._refs(keysF, P)
    arms = c["arms"]
    flat = [g for a in arms for g in champs[a]]
    ev = suite._eval_many([root] + flat, keysF, P, c["workers"])
    by_arm = {"DEFAULT": [ev[0]]}
    i = 1
    for a in arms:
        by_arm[a] = ev[i:i + len(champs[a])]
        i += len(champs[a])
    triv = {"ABSTAIN": [suite._policy_runs(REF.Abstain, keysF, P)],
            "ALWAYS_ENTER": [suite._policy_runs(REF.AlwaysEnter, keysF, P)],
            "RANDOM_ACTION": [suite._policy_runs(lambda: REF.RandomAction("final"), keysF, P)],
            "ORACLE": [suite._policy_runs(REF.Oracle, keysF, P)]}
    scores = {a: dict(ST.per_scenario(v, refF), primary=ST.primary(v, refF)) for a, v in
              list(by_arm.items()) + list(triv.items())}
    per_run = {a: [ST.primary([r], refF) for r in by_arm[a]] for a in arms}
    return {"label": label, "n_final": len(keysF), "scores_final": scores, "scores_final_per_run": per_run}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scratch", help="an EMPTY directory outside the repository (default: a new temporary directory)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    scratch = a.scratch or tempfile.mkdtemp(prefix="e11-heldout-")
    os.makedirs(scratch, exist_ok=True)
    scratch, out = prepare(scratch)
    os.environ["AM0041_SEAL_DIR"] = scratch          # must be set before cf2.sealed is imported
    sys.path.insert(0, E11)
    sys.path.insert(0, ROOT)
    import suite
    from cf2 import sealed as SE
    # importing the study code puts the E10 folder (which has its own suite.py) on sys.path; worker processes started
    # with the spawn method (macOS default) inherit sys.path and must resolve `suite` to the E11 driver
    sys.path[:] = [E11] + [p for p in sys.path if os.path.realpath(p) != os.path.realpath(E11)]
    assert os.path.realpath(suite.__file__) == os.path.realpath(os.path.join(E11, "suite.py")), suite.__file__
    assert os.path.realpath(SE.SEAL_DIR) == scratch and os.path.realpath(SE.LEDGER_PATH).startswith(scratch + os.sep)
    with open(os.path.join(REG, "confirm.json")) as f:
        stored = json.load(f)
    res = {"exploratory": "POST-REGISTRATION EXPLORATORY (not a registered result)", "scratch": scratch}
    res["salt_commitments"] = commitments_ok(SE)
    t0 = time.time()
    fs = final_scores(suite, out, a.workers)
    res["final_wall_sec"] = round(time.time() - t0, 1)
    res["n_final"] = fs["n_final"]
    res["tolerance"] = TOLERANCE
    res["scores_final_exactly_equal"] = same(fs["scores_final"], stored["scores_final"])
    res["scores_final_per_run_exactly_equal"] = same(fs["scores_final_per_run"], stored["scores_final_per_run"])
    arms = sorted(set(fs["scores_final"]) | set(stored["scores_final"]))
    res["max_abs_diff_scores_final_per_arm"] = {k: max_abs_diff(fs["scores_final"].get(k), stored["scores_final"].get(k)) for k in arms}
    pr_new, pr_old = fs["scores_final_per_run"], stored["scores_final_per_run"]
    res["max_abs_diff_per_run"] = {k: ([abs(x - y) for x, y in zip(pr_new[k], pr_old[k])] if k in pr_new and k in pr_old
                                       and len(pr_new[k]) == len(pr_old[k]) else [float("inf")])
                                   for k in sorted(set(pr_new) | set(pr_old))}
    worst = max(list(res["max_abs_diff_scores_final_per_arm"].values()) + [x for v in res["max_abs_diff_per_run"].values() for x in v])
    res["max_abs_diff"] = worst
    res["scores_final_within_tolerance"] = worst <= TOLERANCE
    res["primary"] = {k: v["primary"] for k, v in sorted(fs["scores_final"].items())}
    if a.full:
        suite.registered_guard = lambda man, mini: None
        suite.CFG = dict(suite.CFG, workers=a.workers)
        with open(os.path.join(REG, "transfer.json")) as f:
            stored_t = json.load(f)
        t0 = time.time()
        suite.cmd_confirm(out, False, exploratory=True)
        suite.cmd_transfer(out, False, exploratory=True)
        res["full_wall_sec"] = round(time.time() - t0, 1)
        for name, ref in (("confirm.json", stored), ("transfer.json", stored_t)):
            with open(os.path.join(out, name)) as f:
                new = json.load(f)
            keys = sorted((set(new) | set(ref)) - {"label", "wall_sec"})
            d = {k: max_abs_diff(new.get(k), ref.get(k)) for k in keys}
            res[name] = {"label": new.get("label"), "fields": len(keys),
                         "exactly_equal_fields": sum(1 for k in keys if same(new.get(k), ref.get(k))),
                         "max_abs_diff": max(list(d.values()) or [0.0]),
                         "fields_beyond_tolerance": [k for k in keys if d[k] > TOLERANCE]}
    ok = (all(res["salt_commitments"].values()) and res["scores_final_within_tolerance"]
          and (not a.full or (res["confirm.json"]["fields_beyond_tolerance"] == [] and res["transfer.json"]["fields_beyond_tolerance"] == [])))
    exact = res["scores_final_exactly_equal"] and res["scores_final_per_run_exactly_equal"]
    if not ok:
        res["result"] = "DIFFERENCE BEYOND TOLERANCE"
    elif exact:
        res["result"] = "ALL EQUAL (exactly)"
    else:
        res["result"] = "ALL EQUAL WITHIN TOLERANCE %g (max |diff| %.3g)" % (TOLERANCE, worst)
    print(json.dumps(res, indent=1, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
