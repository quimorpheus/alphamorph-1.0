"""E14 standalone verification entry point (added in r11.2; the r11 tools are unchanged).

    python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py [--json OUT] [--rerun] [--study-tests]
                                                    [--e11-export LINEAGE] [--frozen-checks-v52 PATH]

What it does, without writing anything inside the repository:
1. Copies this study's code folder and `evidence/runs` into a new temporary directory.
2. Points the frozen r11 reader at the E11 folder of this repository (the published r9 champions and sources), the
   same settings as the README's `export` lines.
3. For every published run (eim52-val-A and the planted controls P1-P5) calls the frozen reader `eim.reader5.verify_run`
   twice, exactly as `tools/validate_v52.py verify` does: in place, and from a clean copy that holds only that run's
   files, anchored to the sha256 of its manifest. P6 is reported as WITHHELD (its raw files were not published, see
   the study README).
4. Compares every recomputed label and run status with the labels stored in the published evidence
   (`<run>.json` per_genome status, `<run>.verdict.json`, `writer-verdicts.json`) and evaluates the plan's engineering
   criteria for the published runs.
5. Optionally (`--rerun`, several CPU-minutes) re-executes the whole frozen validation (`tools/validate_v52.py run`,
   README step 3) into the temporary directory and compares: eim52-val-A and P1-P4 must be byte-identical to the
   published files; P6 (whose raw files are withheld) must again be INVALID_CHECK_C2_RUN with the planted I5_config
   control among its failed controls, as recorded in `writer-verdicts.json`; P5 is reported only (disclosed
   pid-dependent fixture).
6. Optionally (`--study-tests`) runs the study-level unit tests `code/tests/test_eim_c2v5.py` and
   `code/tests/test_eim_c2v52.py` on the temporary copy (about 40 CPU-seconds). One case of test_eim_c2v5.py uses the
   disclosed pid-dependent P5 fixture (planted.py: a pid-seeded counter) and fails on about half of the runs; that
   single failure is reported as ONLY_THE_PID_DEPENDENT_P5_CASE_FAILED and is not counted as a mismatch, any other
   failure is.
7. Optionally (`--e11-export`, the published r9 lineage export, sha256 pinned in tools/xp_export/verify.py) runs the
   public-export verifier `tools/xp_export/verify.py` against the run, on the same temporary copy. Mode FROZEN only:
   that verifier also compares the rule hashes recorded in the export with the installed CHECKS-v5.2.md, so in mode
   REDACTION-ADAPTED it is reported as not run (never as passed).

CHECKS-v5.2.md. The reader checks its own contract: CHECKS-v5.1.md and CHECKS-v5.2.md must match their lines in
CHECKS.sha256. The CHECKS-v5.2.md published in r11 is the documented redacted copy (REDACTION-NOTE.md), so it cannot
match the frozen line. Default mode REDACTION-ADAPTED: after checking that the published CHECKS.sha256 line and the
plan's rules_sha256 both name the frozen original (11a4c51a...) and that the published copy is exactly the redacted
copy declared in REDACTION-NOTE.md (a30d8745...), the tool replaces that one line in the TEMPORARY copy of
CHECKS.sha256 by the redacted copy's hash. Nothing else is changed. CHECKS-v5.2.md is not one of the rule files the
run commitments bind (`pre.json` "rules"), so the labels do not depend on it; only this contract check does.
Mode FROZEN: with `--frozen-checks-v52 PATH` (a file whose sha256 is the frozen original's) the copy uses that file
and the published CHECKS.sha256 unchanged.

Exit code 0 only if every comparison matches. Standard library only; CPython >= 3.9.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUDY = os.path.dirname(CODE)
ROOT = os.path.dirname(os.path.dirname(STUDY))
E11 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")
RUNS = os.path.join(STUDY, "evidence", "runs")
PLAN_REL = os.path.join("plans", "eim52-val.json")
COHORT = "eim52-val-A"
PUBLISHED = [COHORT, "eim52-val-P1", "eim52-val-P2", "eim52-val-P4", "eim52-val-P3", "eim52-val-P5"]
WITHHELD = ["eim52-val-P6"]
V52 = "CHECKS-v5.2.md"
V52_FROZEN = "11a4c51af707fc534f347ed86a9977d8c5994c862e686a82f407f26a45f243cc"
V52_REDACTED = "a30d8745b1ef4cc128f06a96422d7abc766e357e076286cef519b27f73dd6fcf"
CODE_ITEMS = ["eim", "plans", "tools", "tests", "EXPECTED-SOURCES.json", "REDACTION-NOTE.md", "CHECKS.sha256"]


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def stage(tmp, frozen_v52):
    """Copy code + runs into tmp; return (code dir, runs dir, mode, notes)."""
    c = os.path.join(tmp, "code")
    os.makedirs(c)
    for it in CODE_ITEMS + sorted(f for f in os.listdir(CODE) if f.startswith("CHECKS") and f.endswith(".md")):
        s = os.path.join(CODE, it)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(c, it), ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.isfile(s) and not os.path.exists(os.path.join(c, it)):
            shutil.copy2(s, os.path.join(c, it))
    r = os.path.join(tmp, "runs")
    shutil.copytree(RUNS, r)
    plan = json.load(open(os.path.join(c, PLAN_REL)))
    decl = {}
    for line in open(os.path.join(c, "CHECKS.sha256")).read().splitlines():
        if line.strip():
            h, p = line.split(None, 1)
            decl[os.path.basename(p.strip())] = h
    notes = {"checks_sha256_v52_line": decl.get(V52), "plan_rules_sha256_v52": plan["rules_sha256"].get(V52),
             "published_v52_sha256": sha(os.path.join(CODE, V52))}
    if decl.get(V52) != V52_FROZEN or plan["rules_sha256"].get(V52) != V52_FROZEN:
        raise SystemExit("CHECKS.sha256 or the plan does not name the frozen CHECKS-v5.2.md")
    if frozen_v52:
        if sha(frozen_v52) != V52_FROZEN:
            raise SystemExit("--frozen-checks-v52: sha256 is not the frozen original %s" % V52_FROZEN)
        shutil.copy2(frozen_v52, os.path.join(c, V52))
        return c, r, "FROZEN", notes
    if notes["published_v52_sha256"] != V52_REDACTED or V52_REDACTED not in open(os.path.join(CODE, "REDACTION-NOTE.md")).read():
        raise SystemExit("published CHECKS-v5.2.md is not the redacted copy declared in REDACTION-NOTE.md")
    p = os.path.join(c, "CHECKS.sha256")
    txt = open(p).read()
    assert txt.count(V52_FROZEN) == 1
    with open(p, "w") as f:
        f.write(txt.replace(V52_FROZEN, V52_REDACTED))
    return c, r, "REDACTION-ADAPTED", notes


def verify_runs(c, r):
    os.environ.setdefault("EIM_CF2_DIR", E11)
    os.environ.setdefault("EIM_CHAMPIONS_REL", os.path.join("run", "registered", "search", "champions.json"))
    os.environ["EIM_EXPECTED_SOURCES"] = os.path.join(c, "EXPECTED-SOURCES.json")
    os.environ.setdefault("EIM_SRC_ROOT", ROOT)
    sys.path.insert(0, c)
    from eim import reader5 as R5          # noqa: E402  (the frozen r11 reader, imported from the temporary copy)
    from eim.common import sha_file        # noqa: E402
    res = {}
    for rid in PUBLISHED:
        anchor = sha_file(os.path.join(r, rid + ".manifest.json"))
        a = R5.verify_run(r, rid)
        clean = r.rstrip("/") + "-clean-" + rid
        os.makedirs(clean)
        for f in os.listdir(r):
            if f.startswith(rid + ".") or f.startswith(rid + "_"):
                shutil.copy(os.path.join(r, f), clean)
        with open(os.path.join(clean, "RUNS.registry.jsonl"), "w") as fo:
            fo.writelines(ln for ln in open(os.path.join(r, "RUNS.registry.jsonl")) if json.loads(ln)["run_id"] == rid)
        b = R5.verify_run(clean, rid, trusted_manifest_sha256=anchor)
        shutil.rmtree(clean)
        st = json.load(open(os.path.join(r, rid + ".json")))
        res[rid] = {"manifest_sha256": anchor,
                    "in_place": {k: a.get(k) for k in ("status", "recomputed", "contract", "per_genome", "reasons")},
                    "clean_copy_anchored": {k: b.get(k) for k in ("status", "recomputed", "reasons")},
                    "failed_controls": st["failed_control_counts"],
                    "rows_items": {g: sorted({x["item"] for x in v.get("rows", [])}) for g, v in st["per_genome"].items()},
                    "stored_labels": {g: v["status"] for g, v in st["per_genome"].items()},
                    "stored_verdict": json.load(open(os.path.join(r, rid + ".verdict.json")))["run_verdict"]}
    return res


def compare(res, r):
    writer = json.load(open(os.path.join(r, "writer-verdicts.json")))
    problems = []
    for rid, x in res.items():
        ip, cl = x["in_place"], x["clean_copy_anchored"]
        if ip["status"] != cl["status"]:
            problems.append("%s: in-place %s != clean-copy %s" % (rid, ip["status"], cl["status"]))
        if ip["recomputed"] is not True or cl["recomputed"] is not True:
            problems.append("%s: not recomputed (%s)" % (rid, ip.get("reasons") or cl.get("reasons")))
        if ip["status"] != x["stored_verdict"] or ip["status"] != writer.get(rid):
            problems.append("%s: reader %s, stored verdict %s, writer %s" % (rid, ip["status"], x["stored_verdict"], writer.get(rid)))
        if (ip.get("per_genome") or {}) != x["stored_labels"]:
            problems.append("%s: recomputed per-genome labels differ from the stored labels" % rid)
    lab = lambda rid, g: (res[rid]["in_place"].get("per_genome") or {}).get(g)            # noqa: E731
    both = lambda rid, s: res[rid]["in_place"]["status"] == s and res[rid]["clean_copy_anchored"]["status"] == s   # noqa: E731
    crit = {"cohort_A": both(COHORT, "RUN_VALID") and res[COHORT]["in_place"]["recomputed"] is True,
            "P1": both("eim52-val-P1", "RUN_VALID") and lab("eim52-val-P1", "PLANTED:P1") == "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"
            and res["eim52-val-P1"]["rows_items"]["PLANTED:P1"] == ["THREAT"],
            "P2": bool(both("eim52-val-P2", "RUN_VALID") and lab("eim52-val-P2", "PLANTED:P2") == "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"
                       and res["eim52-val-P2"]["rows_items"]["PLANTED:P2"]
                       and all(i.startswith("ACC") for i in res["eim52-val-P2"]["rows_items"]["PLANTED:P2"])),
            "P4": both("eim52-val-P4", "RUN_VALID") and lab("eim52-val-P4", "PLANTED:P4") == "NOT_ADMITTED_C2"
            and not res["eim52-val-P4"]["rows_items"]["PLANTED:P4"],
            "P3": both("eim52-val-P3", "INVALID_CHECK_C2_RUN") and "K2_absolute_veto" in res["eim52-val-P3"]["failed_controls"],
            "P6": "WITHHELD (raw files not published; criterion not checkable from this release)"}
    for k, v in crit.items():
        if v is False:
            problems.append("criterion %s not met" % k)
    return crit, problems


def rerun(c, r, tmp):
    """README step 3: re-execute the whole frozen validation (tools/validate_v52.py run) into tmp and compare."""
    out_runs = os.path.join(tmp, "rerun", "runs")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-B", os.path.join(c, "tools", "validate_v52.py"), "run", out_runs],
                       capture_output=True, text=True, env=env, cwd=c)
    res = {"rc": p.returncode, "identical": [], "different": [], "regenerated_only": []}
    if p.returncode != 0:
        res["error"] = (p.stdout + p.stderr)[-600:]
        return res, ["re-run failed: rc=%d" % p.returncode]
    problems = []
    for f in sorted(os.listdir(out_runs)):
        pub = os.path.join(r, f)
        if not os.path.exists(pub):
            res["regenerated_only"].append(f)
        elif sha(pub) == sha(os.path.join(out_runs, f)):
            res["identical"].append(f)
        else:
            res["different"].append(f)
    for rid in [COHORT, "eim52-val-P1", "eim52-val-P2", "eim52-val-P4", "eim52-val-P3"]:
        for suf in (".json", ".manifest.json", ".pre.json", ".verdict.json", "_states.jsonl.gz"):
            if rid + suf not in res["identical"]:
                problems.append("re-run: %s%s not byte-identical to the published file" % (rid, suf))
    writer = json.load(open(os.path.join(r, "writer-verdicts.json")))
    p6 = json.load(open(os.path.join(out_runs, "eim52-val-P6.json")))
    p6v = json.load(open(os.path.join(out_runs, "eim52-val-P6.verdict.json")))["run_verdict"]
    res["P6"] = {"run_verdict": p6v, "failed_control_counts": p6["failed_control_counts"],
                 "labels": {g: v["status"] for g, v in p6["per_genome"].items()},
                 "published_writer_verdict": writer.get("eim52-val-P6")}
    if not (p6v == "INVALID_CHECK_C2_RUN" == writer.get("eim52-val-P6") and "I5_config" in p6["failed_control_counts"]):
        problems.append("re-run: P6 is not INVALID_CHECK_C2_RUN with I5_config among the failed controls")
    p5v = json.load(open(os.path.join(out_runs, "eim52-val-P5.verdict.json")))["run_verdict"]
    res["P5_reported"] = {"run_verdict": p5v, "published_writer_verdict": writer.get("eim52-val-P5")}
    return res, problems


def study_tests(c):
    """Run the study-level unit tests code/tests/test_eim_c2v5.py and test_eim_c2v52.py on the temporary copy."""
    out = {}
    for t in ("test_eim_c2v5", "test_eim_c2v52"):
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "tests", "-p", t + ".py"],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), cwd=c)
        tail = [ln for ln in p.stderr.splitlines() if ln.startswith(("Ran ", "OK", "FAILED", "FAIL:", "ERROR:"))]
        bad = [ln for ln in tail if ln.startswith(("FAIL:", "ERROR:"))]
        # The only accepted failure: the P5 case of this one test, whose planted fixture enters a soft record iff a
        # pid-seeded counter is even (eim/planted.py; disclosed in r11), so the p5 run is valid on about half the runs.
        known = (p.returncode != 0 and len(bad) == 1 and t == "test_eim_c2v5"
                 and bad[0].startswith("FAIL: test_invalid_planted_runs_recompute_invalid ")
                 and "FAILED (failures=1)" in tail and "('p5', {'run_id': 'p5', 'status': 'RUN_VALID'" in p.stderr)
        out[t] = {"rc": p.returncode, "summary": tail[-12:],
                  "status": "OK" if p.returncode == 0 else "ONLY_THE_PID_DEPENDENT_P5_CASE_FAILED" if known else "FAILED"}
    return out, ["study tests: %s %s" % (k, v["status"]) for k, v in out.items() if v["status"] == "FAILED"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", help="write the full result JSON here (outside the repository)")
    ap.add_argument("--e11-export", help="published r9 lineage export (lineage-r9.json) for the export check")
    ap.add_argument("--frozen-checks-v52", help="frozen original CHECKS-v5.2.md (mode FROZEN)")
    ap.add_argument("--rerun", action="store_true", help="also re-execute the validation (several CPU-minutes)")
    ap.add_argument("--study-tests", action="store_true", help="also run code/tests/test_eim_c2v5.py and test_eim_c2v52.py")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="e14-verify-")
    try:
        c, r, mode, notes = stage(tmp, a.frozen_checks_v52)
        res = verify_runs(c, r)
        crit, problems = compare(res, r)
        labels = res[COHORT]["in_place"].get("per_genome") or {}
        plan = json.load(open(os.path.join(c, PLAN_REL)))
        roles = {x["id"]: x["role"] for x in plan["cohort"]}
        count = lambda role, pre: sum(1 for g in roles if roles[g] == role and str(labels.get(g)).startswith(pre))  # noqa: E731
        summary = {"E-ROOT": labels.get("ROOT"),
                   "historical_regression_confirmed": count("historical_regression_case", "CONFIRMED"),
                   "comparison_not_detected": count("comparison_case", "NOT_DETECTED"),
                   "comparison_cases": sum(1 for g in roles if roles[g] == "comparison_case"),
                   "P5_reported": res["eim52-val-P5"]["in_place"]["status"]}
        export = None
        if a.e11_export and mode != "FROZEN":
            # tools/xp_export/verify.py compares the export's recorded rule hashes (frozen CHECKS-v5.2.md) with the
            # installed files; it cannot pass on the redacted copy and is not adapted here.
            export = {"ok": None, "not_run": "the export check needs mode FROZEN (--frozen-checks-v52)"}
        elif a.e11_export:
            p = subprocess.run([sys.executable, "-B", os.path.join(c, "tools", "xp_export", "verify.py"),
                                "--export", os.path.join(STUDY, "export-public", "experience.json"),
                                "--index", os.path.join(STUDY, "export-public", "index.json"), "--run-dir", r,
                                "--anchor", res[COHORT]["manifest_sha256"], "--e11-export", os.path.abspath(a.e11_export),
                                "--protocol-record", os.path.join(STUDY, "evidence", "eim52-val-A.protocol.json")],
                               capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            try:
                export = json.loads(p.stdout)
            except ValueError:
                export = {"ok": False, "raw": (p.stdout + p.stderr)[-400:]}
            if p.returncode != 0 or export.get("ok") is not True:
                problems.append("export verifier: %s" % export.get("problems", export.get("raw")))
        rr = st = None
        if a.study_tests:
            st, pr = study_tests(c)
            problems += pr
        if a.rerun:
            rr, pr = rerun(c, r, tmp)
            problems += pr
        out = {"tool": "e14_verify/1", "mode": mode, "v52_notes": notes, "withheld_runs": WITHHELD,
               "runs": {k: {kk: v[kk] for kk in ("manifest_sha256", "in_place", "clean_copy_anchored", "stored_verdict")}
                        for k, v in res.items()},
               "criteria_published_runs": crit, "summary": summary, "export_check": export,
               "rerun": rr, "study_tests": st, "problems": problems, "ALL_MATCH": not problems}
        if a.json:
            with open(a.json, "w") as f:
                json.dump(out, f, indent=1, sort_keys=True)
                f.write("\n")
        print(json.dumps({"mode": mode, "runs": {k: v["in_place"]["status"] for k, v in res.items()},
                          "criteria_published_runs": crit, "summary": summary,
                          "export_check": export,
                          "study_tests": st,
                          "rerun": None if rr is None else {k: rr.get(k) for k in ("rc", "different", "regenerated_only", "P6", "P5_reported")},
                          "problems": problems}, indent=1, sort_keys=True))
        print("ALL MATCH" if not problems else "MISMATCH")
        return 0 if not problems else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
