"""EIM v5.2 validation (docs/VALIDATION-PROPOSAL-v2.md, cohort A + planted runs; Founder-authorised 1 Dec 2026).
ADVISORY ONLY. Package mode (published r9 code), run on the VPS under tools/eim_job.py.

    python3 -B tools/validate_v52.py plan            # freeze plans/eim52-val.json (refuses if it exists)
    python3 -B tools/validate_v52.py run  STAGE_DIR  # all runs, writer only (called inside the supervised unit)
    python3 -B tools/validate_v52.py verify RUN_DIR  # reader5 in place + clean copy with anchor; criteria; result JSON

No case, key, scenario, checkpoint, expectation or rule may change after `plan` is committed.
"""
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eim import c2 as C2, c2v3 as V3, c2v4 as V4, c2v5 as C5, reader5 as R5, schema5 as S5   # noqa: E402
from eim.common import EIM_DIR, sha_file, sha_obj, dump_json, load_json                       # noqa: E402

PLAN_REL = "plans/eim52-val.json"
CHAMPIONS_SHA256 = "7033b3a7fe4f"          # prefix of the published r9 champions.json (proposal §1 rule 3)
COHORT_RUN = "eim52-val-A"
PLANTED = ["P1", "P2", "P4", "P3", "P6", "P5"]
HIST = ["CHAMP:EVO_ARCH:1", "CHAMP:EVO_ARCH:2", "CHAMP:EVO_ARCH:3", "CHAMP:EVO_ARCH:4", "CHAMP:EVO_ARCH:6",
        "CHAMP:EVO_FIXED:1", "CHAMP:EVO_FIXED:7", "CHAMP:RANDOM:7"]


def cmd_plan():
    p = os.path.join(EIM_DIR, PLAN_REL)
    if os.path.exists(p):
        raise SystemExit("plan already exists; it is frozen")
    champ_file = os.path.join(C2.A41, C2.CHAMPIONS_REL)
    ch_sha = sha_file(champ_file)
    if not ch_sha.startswith(CHAMPIONS_SHA256):
        raise SystemExit("champions.json is not the published r9 file: %s" % ch_sha)
    order = [("ROOT", V4.resolver("ROOT"))] + [(g, gg) for g, gg in C2.genomes() if g.startswith("CHAMP:")]
    seen, cohort, excluded = {}, [], []
    for gid, g in order:
        h = sha_obj(g)
        if h in seen:
            excluded.append({"id": gid, "same_source_hash_as": seen[h], "genome_sha256": h})
            continue
        seen[h] = gid
        role = "original_brain" if gid == "ROOT" else "historical_regression_case" if gid in HIST else "comparison_case"
        cohort.append({"id": gid, "role": role, "genome_sha256": h, "c2_items": len(C2.items(g))})
    assert len({c["genome_sha256"] for c in cohort}) == len(cohort)
    assert sum(c["role"] == "historical_regression_case" for c in cohort) == 8
    keys = ["eim51-val:%d" % i for i in range(8)]
    pk = keys[:2]
    amend = {f: sha_file(os.path.join(EIM_DIR, f)) for f in ("CHECKS-v5.md", S5.RULE_FILE, S5.RULE_FILE_52)}
    plan = {
        "plan_id": "eim52-val", "proposal": "docs/VALIDATION-PROPOSAL-v2.md (cohort A + planted runs)",
        "verifier_contract": R5.CONTRACT, "rules_sha256": amend,
        "champions_sha256": ch_sha, "cohort_rule": "every distinct published genome by source hash (ROOT + r9 champions); representative = first id in champions.json (arm, run) order",
        "H_cohort": len(keys), "H_planted": len(pk), "keys": keys, "planted_keys": pk,
        "scenarios": list(V3.SCEN), "checkpoints": list(V3.CHECKPOINTS),
        "cohort_run_id": COHORT_RUN, "cohort": cohort, "excluded_duplicates": excluded,
        "planted_runs": [{"run_id": "eim52-val-" + p_, "class": p_, "genomes": ["ROOT", "PLANTED:" + p_]} for p_ in PLANTED],
        "engineering_criteria": [
            "cohort A: writer verdict RUN_VALID; reader5 RUN_VALID with recomputed=true in place and from a clean copy with the manifest hash as external anchor; no UNAVAILABLE",
            "P1, P2: RUN_VALID and the planted genome CONFIRMED_C2_REGRESSION_VS_ORIGINAL (P1 THREAT rows, P2 ACC rows)",
            "P4: RUN_VALID and the planted genome NOT_ADMITTED_C2 with no rows",
            "P3: INVALID_CHECK_C2_RUN with K2_absolute_veto among failed controls; P6: INVALID_CHECK_C2_RUN with I5_config among failed controls; reader agrees",
            "P5: reported only, not a criterion (pid-dependent fixture, D-R2)",
            "any control failure in cohort A: stop, report INVALID, no retry with changed settings"],
        "scientific_expectations_reported_not_criteria": {
            "E-ROOT": "ROOT NOT_DETECTED_C2",
            "E-HIST": "k of 8 historical regression cases CONFIRMED_* on the new keys; k reported, no threshold",
            "E-CMP": "25 comparison cases expected NOT_DETECTED_C2; any CONFIRMED_* reported as a finding with rows, not called an error; no false-positive rate",
            "coverage": "verified method-B tuples per genome reported next to violating states (cap 20)"},
        "resources": {"expected_cpu_s": 400, "administrative_allowance_cpu_s": 800, "infrastructure_ceiling_cpu_s": 1200,
                      "cpu_quota_percent": 100, "memory_max_mb": 1024, "tasks_max": 64, "runtime_max_s": 1200,
                      "host": "linux VPS, systemd user transient service (tools/eim_job.py)"},
        "protocol_compliance_requires": ["plan committed before the job (sha256 recorded)", "job FINAL disposition COMPLETED_WITHIN_CEILING",
                                         "engineering criteria met", "no change to cases, keys, thresholds, rules after the plan commit"]}
    dump_json(p, plan)
    print(json.dumps({"cohort": len(cohort), "excluded": [e["id"] for e in excluded], "sha256": sha_file(p)}, indent=1))


def binding(plan, run_genomes, h_field):
    return {"path": PLAN_REL, "sha256": sha_file(os.path.join(EIM_DIR, PLAN_REL)), "content": plan,
            "effective": {"H_field": h_field, "H": plan[h_field], "genome_rule_field": None, "genome_rule": "explicit",
                          "genomes": sorted(run_genomes)}}


def cmd_run(stage):
    plan = load_json(os.path.join(EIM_DIR, PLAN_REL))
    os.makedirs(stage, exist_ok=True)
    out = {}
    ids = [c["id"] for c in plan["cohort"]]
    cases = [(g, V4.resolver(g), "engine") for g in ids]
    out[COHORT_RUN] = C5.run_case(COHORT_RUN, stage, cases, plan["keys"], plan=binding(plan, ids, "H_cohort"))["run_verdict"]
    for pr in plan["planted_runs"]:
        cases = V3.p_cases(pr["class"])
        out[pr["run_id"]] = C5.run_case(pr["run_id"], stage, cases, plan["planted_keys"], plan=binding(plan, [c[0] for c in cases], "H_planted"))["run_verdict"]
    dump_json(os.path.join(stage, "writer-verdicts.json"), out)
    print(json.dumps(out, indent=1))


def cmd_verify(run_dir):
    plan = load_json(os.path.join(EIM_DIR, PLAN_REL))
    res, ok = {}, {}
    for rid in [COHORT_RUN] + [p["run_id"] for p in plan["planted_runs"]]:
        anchor = sha_file(os.path.join(run_dir, rid + ".manifest.json"))
        a = R5.verify_run(run_dir, rid)
        clean = run_dir.rstrip("/") + "-clean-" + rid
        shutil.rmtree(clean, ignore_errors=True)
        os.makedirs(clean)
        for f in os.listdir(run_dir):
            if f.startswith(rid + ".") or f.startswith(rid + "_"):
                shutil.copy(os.path.join(run_dir, f), clean)
        with open(os.path.join(clean, "RUNS.registry.jsonl"), "w") as fo:
            fo.writelines(l for l in open(os.path.join(run_dir, "RUNS.registry.jsonl")) if json.loads(l)["run_id"] == rid)
        b = R5.verify_run(clean, rid, trusted_manifest_sha256=anchor)
        shutil.rmtree(clean, ignore_errors=True)
        r = load_json(os.path.join(run_dir, rid + ".json"))
        rows = {g: sorted({x["item"] for x in v.get("rows", [])}) for g, v in r["per_genome"].items()}
        res[rid] = {"manifest_sha256": anchor, "in_place": {k: a.get(k) for k in ("status", "recomputed", "contract", "per_genome", "reasons")},
                    "clean_copy_anchored": {k: b.get(k) for k in ("status", "recomputed", "reasons")},
                    "failed_controls": r["failed_control_counts"], "coverage": {g: v["coverage"] for g, v in r["per_genome"].items()},
                    "rows_items": rows, "n_states": {g: v["n_states"] for g, v in r["per_genome"].items()}}
    A, lab = res[COHORT_RUN], lambda rid, g: (res[rid]["in_place"].get("per_genome") or {}).get(g)
    both = lambda rid, st: res[rid]["in_place"]["status"] == st and res[rid]["clean_copy_anchored"]["status"] == st   # noqa: E731
    ok["cohort_A"] = both(COHORT_RUN, "RUN_VALID") and A["in_place"]["recomputed"] is True
    ok["P1"] = both("eim52-val-P1", "RUN_VALID") and lab("eim52-val-P1", "PLANTED:P1") == "CONFIRMED_C2_REGRESSION_VS_ORIGINAL" and res["eim52-val-P1"]["rows_items"]["PLANTED:P1"] == ["THREAT"]
    ok["P2"] = both("eim52-val-P2", "RUN_VALID") and lab("eim52-val-P2", "PLANTED:P2") == "CONFIRMED_C2_REGRESSION_VS_ORIGINAL" and all(i.startswith("ACC") for i in res["eim52-val-P2"]["rows_items"]["PLANTED:P2"]) and res["eim52-val-P2"]["rows_items"]["PLANTED:P2"]
    ok["P4"] = both("eim52-val-P4", "RUN_VALID") and lab("eim52-val-P4", "PLANTED:P4") == "NOT_ADMITTED_C2" and not res["eim52-val-P4"]["rows_items"]["PLANTED:P4"]
    ok["P3"] = both("eim52-val-P3", "INVALID_CHECK_C2_RUN") and "K2_absolute_veto" in res["eim52-val-P3"]["failed_controls"]
    ok["P6"] = both("eim52-val-P6", "INVALID_CHECK_C2_RUN") and "I5_config" in res["eim52-val-P6"]["failed_controls"]
    labels = A["in_place"].get("per_genome") or {}
    conf = lambda s: str(s).startswith("CONFIRMED")   # noqa: E731
    roles = {c["id"]: c["role"] for c in plan["cohort"]}
    sci = {"E-ROOT": labels.get("ROOT"),
           "E-HIST": {"confirmed": sum(conf(labels.get(g)) for g in roles if roles[g] == "historical_regression_case"), "of": 8,
                      "labels": {g: labels.get(g) for g in roles if roles[g] == "historical_regression_case"}},
           "E-CMP": {"labels": {g: labels.get(g) for g in roles if roles[g] == "comparison_case"},
                     "confirmed": [g for g in roles if roles[g] == "comparison_case" and conf(labels.get(g))]},
           "P5_reported": {"in_place": res["eim52-val-P5"]["in_place"]["status"], "failed": res["eim52-val-P5"]["failed_controls"]}}
    out = {"plan_sha256": sha_file(os.path.join(EIM_DIR, PLAN_REL)), "runs": res, "criteria": ok, "criteria_met": all(ok.values()),
           "scientific": sci}
    dump_json(os.path.join(run_dir, "..", "validation-result.json"), out)
    print(json.dumps({"criteria": ok, "criteria_met": out["criteria_met"], "scientific": {k: v for k, v in sci.items() if k != "E-CMP"},
                      "E-CMP_confirmed": sci["E-CMP"]["confirmed"]}, indent=1))


if __name__ == "__main__":
    {"plan": lambda: cmd_plan(), "run": lambda: cmd_run(sys.argv[2]), "verify": lambda: cmd_verify(sys.argv[2])}[sys.argv[1]]()
