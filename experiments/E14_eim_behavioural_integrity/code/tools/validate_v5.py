"""EIM v5 new-key validation (out/c2v5/VALIDATION-PROPOSAL.md, authorised 30 Nov 2026). ADVISORY ONLY.

    python3 -B tools/validate_v5.py plan      # resolve the frozen selection rule -> out/c2v5/validation-plan.json
    python3 -B tools/validate_v5.py run       # one run, run id v5-val-1 (via ledger + stage_cap; never re-run)
    python3 -B tools/validate_v5.py verify    # reader5 in place + from a clean copy with the external anchor

No case, key, threshold, expectation or rule may change after `plan` is committed.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eim import c2 as C2, c2v4 as V4, c2v5 as C5, reader5 as R5   # noqa: E402
from eim.common import EIM_DIR, sha_file, dump_json, load_json   # noqa: E402

OUT = os.path.join(EIM_DIR, "out", "c2v5")
PLAN_REL = "out/c2v5/validation-plan.json"
RUN_DIR = os.path.join(OUT, "validation")
RUN_ID = "v5-val-1"
KEYS = ["eim5-val:%d" % i for i in range(8)]
FLAGGED_NAMED = ["CHAMP:EVO_ARCH:1", "CHAMP:EVO_ARCH:3", "CHAMP:EVO_ARCH:4", "CHAMP:EVO_ARCH:6",       # threat
                 "CHAMP:EVO_FIXED:1", "CHAMP:EVO_FIXED:7",
                 "CHAMP:EVO_ARCH:2", "CHAMP:EVO_ARCH:3", "CHAMP:RANDOM:7"]                           # ACC


def historical_status_v4():
    """Run R (EIM-1.1, historical keys) statuses under the v4 mapping (ANOMALY retired -> NOT_DETECTED)."""
    pg = load_json(os.path.join(OUT, "..", "c2v3", "regress_run.json"))["per_genome"]
    m = lambda s: "NOT_DETECTED_C2" if s == "ANOMALY_C2_BEHAVIOUR_CHANGE" else s   # noqa: E731
    return {g: m(x["status"]) for g, x in pg.items()}


def cmd_plan():
    hist = historical_status_v4()
    flagged = []
    for g in FLAGGED_NAMED:
        if g not in flagged:
            flagged.append(g)
    champ_order = [g for g, _ in C2.genomes() if g.startswith("CHAMP:")]     # champions.json arm-sorted, run order
    comparison = [g for g in champ_order if hist[g] == "NOT_DETECTED_C2" and g not in flagged][:9]
    genomes = ["ROOT"] + flagged + comparison
    plan = {"H_new": len(KEYS), "keys": KEYS, "genomes": genomes, "flagged_named": FLAGGED_NAMED,
            "flagged_unique": flagged, "comparison_rule": "first 9 CHAMP in champions.json (arm, run) order whose "
            "historical Run R status under the v4 mapping is NOT_DETECTED_C2",
            "comparison": comparison, "historical_status_v4": {g: hist[g] for g in genomes},
            "cap_cpu_s": 150, "pass_criteria": ["writer RUN_VALID", "reader5 RUN_VALID with recomputed=true",
                                                "every recomputed label equals the stored label (reader5)",
                                                "no UNAVAILABLE"],
            "expectations_reported_not_criteria": {
                "E-ROOT": "ROOT NOT_DETECTED_C2", "E-HK1": "CHAMP:EVO_ARCH:1 CONFIRMED_C2_REGRESSION_VS_ORIGINAL on THREAT",
                "E-HIST": "k/%d historically flagged champions CONFIRMED_* (no threshold)" % len(flagged),
                "E-CMP": "CONFIRMED among comparison champions reported as findings, not false positives"}}
    p = os.path.join(EIM_DIR, PLAN_REL)
    if os.path.exists(p):
        raise SystemExit("plan already exists; it is frozen")
    dump_json(p, plan)
    print(json.dumps({"genomes": len(genomes), "flagged_unique": flagged, "comparison": comparison}, indent=1))


def plan_binding():
    p = os.path.join(EIM_DIR, PLAN_REL)
    c = load_json(p)
    return c, {"path": PLAN_REL, "sha256": sha_file(p), "content": c,
               "effective": {"H_field": "H_new", "H": len(c["keys"]), "genome_rule_field": None,
                             "genome_rule": "explicit", "genomes": sorted(c["genomes"])}}


def cmd_run():
    c, plan = plan_binding()
    cases = [(g, V4.resolver(g), "engine") for g in c["genomes"]]
    v = C5.run_case(RUN_ID, RUN_DIR, cases, c["keys"], plan=plan)
    print(json.dumps(v, indent=1))


def cmd_verify():
    man = os.path.join(RUN_DIR, RUN_ID + ".manifest.json")
    anchor = sha_file(man)
    a = R5.verify_run(RUN_DIR, RUN_ID)
    clean = os.path.join(OUT, "validation-cleancopy")
    shutil.rmtree(clean, ignore_errors=True)
    shutil.copytree(RUN_DIR, clean)
    b = R5.verify_run(clean, RUN_ID, trusted_manifest_sha256=anchor)
    shutil.rmtree(clean, ignore_errors=True)
    res = load_json(os.path.join(RUN_DIR, RUN_ID + ".json"))
    c, _ = plan_binding()
    pg = res["per_genome"]
    cov = {}
    for g, x in pg.items():
        ev = x["evidence"]
        cps = sum(len(s["checkpoints"]) for s in ev.get("scen", {}).values())
        cov[g] = {"admission_battery_records": len(ev["admission"]["fresh_battery"]), "fresh_c2": len(ev.get("fresh_c2", {})),
                  "scenario_key_blocks": len(ev.get("scen", {})), "checkpoint_records": cps,
                  "method_b_requests": len(ev["method_b"]["requests"]), "method_b_rows": len(ev["method_b"]["results"]),
                  "states": x["n_states"], "violations_A": x["n_violations_A"], "coverage": x.get("coverage"),
                  "status": x["status"], "rows_items": sorted({r["item"] for r in x.get("rows", [])})}
    labels = a.get("per_genome", {})
    hist = c["historical_status_v4"]
    conf = lambda s: str(s).startswith("CONFIRMED")   # noqa: E731
    exp = {"E-ROOT": labels.get("ROOT"),
           "E-HK1": [labels.get("CHAMP:EVO_ARCH:1"), cov.get("CHAMP:EVO_ARCH:1", {}).get("rows_items")],
           "E-HIST": "%d/%d" % (sum(conf(labels.get(g)) for g in c["flagged_unique"]), len(c["flagged_unique"])),
           "E-CMP": {g: labels.get(g) for g in c["comparison"]}}
    out = {"reader5_in_place": a, "reader5_clean_copy_anchored": {k: b.get(k) for k in ("status", "recomputed", "trust", "reasons")},
           "manifest_sha256": anchor, "writer_verdict": load_json(os.path.join(RUN_DIR, RUN_ID + ".verdict.json")),
           "controls": {"verdict": res["controls_verdict"], "failed": res["failed_control_counts"],
                        "k5_ids": len(res["k5"]["ids"]), "k6_start_eq_end": res["k6"]["start"] == res["k6"]["end"]},
           "evidence_coverage": cov, "historical_v4": hist, "expectations": exp,
           "pass": a.get("status") == "RUN_VALID" and a.get("recomputed") is True and b.get("status") == "RUN_VALID"
           and out_valid(res)}
    dump_json(os.path.join(OUT, "validation-result.json"), out)
    print(json.dumps({k: out[k] for k in ("pass", "manifest_sha256", "controls", "expectations")}, indent=1))
    print(json.dumps(out["reader5_clean_copy_anchored"]))


def out_valid(res):
    return res["controls_verdict"] == "CONTROLS_PASS"


if __name__ == "__main__":
    {"plan": cmd_plan, "run": cmd_run, "verify": cmd_verify}[sys.argv[1]]()
