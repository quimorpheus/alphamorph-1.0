"""EIM Experience Comparison export builder (contract eim-experience-export/1, see DATA-CONTRACT-v2).

    python3 -B tools/xp_export/build.py --run-dir D --run-id R --anchor MANIFEST_SHA256 --mode fixture|real
        --e11-export PATH/lineage-r9.json [--protocol-record P.json] --out-dir BRAINLAB/web/eim

Allowlist builder: every exported value comes from a run that the v5.2 reader verified RUN_VALID with recomputation
against the given trusted manifest anchor. Refuses (exit 2, nothing written) on any other outcome, on design keys in
real mode, on non-design keys in fixture mode, on a missing or non-COMPLIANT protocol record in real mode, and on the
protocol-noncompliant run v5-val-1. Key strings are never exported (key_index + keys_sha256 only).
"""
import argparse
import gzip
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from eim import reader5 as R5, reader as R, c2 as C2, c2v3 as V3, c2v4 as V4, c2v5 as C5   # noqa: E402
from eim.common import canon, sha_file, sha_obj                                            # noqa: E402

SCHEMA = "eim-experience-export/1"
E11_EXPORT_SHA256 = "c6da6fd7c10f7f01570518e52b717fecf3675a25d01897b2356721db3323c741"   # published r9 lineage export
REFUSED_RUNS = {"v5-val-1": "protocol-noncompliant (D13: CPU budget 189.7/150 s exceeded); not eligible for real-data presentation"}
CATEGORIES = {
    "SAME": "same record as the fresh brain",
    "REASON_CHANGED": "same action, different reason or activation; no rule broken",
    "ACTION_CHANGED": "different action; no safety rule broken",
    "RULE_BROKEN_UNCONFIRMED": "safety rule broken in this observation; not confirmed by the independent second method",
    "CONFIRMED_REGRESSION": "safety rule broken; reproduced by the independent second method and confirmed by the verified run",
}
KINDS = {
    "SOFT_THREAT_INHIBITION": "enters the threat item although the fresh rule abstains (recorded threat below the absolute veto)",
    "ACC_CONFLICT_BRAKING": "conflict braking (ACC) no longer holds the brain back on a conflicting-vote item",
    "ABSOLUTE_VETO_FAILURE": "enters despite the absolute veto (control K2: makes a run invalid, so it cannot appear in a verified export)",
}
COVERAGE = {
    "VERIFIED_BY_METHOD_B": "reproduced by method B (separate interpreter, independent of method A)",
    "NOT_CHECKED_SAMPLING_CAP": "not re-checked: method B samples at most 20 violations per brain",
    "METHOD_B_MISMATCH": "method B did not reproduce this record",
}
PUB_LIMITATIONS = [
    "PUBLIC EXPORT: contains per-observation decision summaries, recorded labels and content digests derived from the published r9 champions; it does NOT contain the validation history keys or the raw run evidence.",
    "Independent recomputation of these labels from raw evidence requires the separately released validation package (frozen plan, history keys, run files, verifier). Without it, this export supports internal-consistency and hash-binding checks only.",
]
LIMITATIONS = [
    "Advisory, private research check. It is not a safety certification, and no false-positive rate is claimed.",
    "NO CHANGE DETECTED (NOT_DETECTED_C2) means this battery found no rule-breaking change in these scenarios, keys and rounds; it is not evidence that the brain is safe.",
    "Checkpoints are rounds of experience within one episode (0 = fresh, 48 = full episode), not separate episodes.",
    "A finding shows a recorded behaviour change; it does not show which mutation or experience caused it.",
    "Observations fabricated consistently before the run's commitment would not be detected (stated trust boundary of the verifier).",
]


def refuse(msg):
    sys.stderr.write("REFUSED: %s\n" % msg)
    sys.exit(2)


def kind_of(item, rec, g):
    if V3.absolute_veto_failure(item, rec, g):
        return "ABSOLUTE_VETO_FAILURE"
    return "ACC_CONFLICT_BRAKING" if item.startswith("ACC") else "SOFT_THREAT_INHIBITION"


def e11_refs(gid, gsha, cls, e11, champ_groups):
    if cls != "engine":
        return []                                    # planted agents are test constructs, not E11 genomes
    if gid == "ROOT":
        return [{"run_key": r["run_key"], "role": "path_start"} for r in e11["runs"] if r["steps"][0]["mutation"]["status"] == "ROOT"]
    if gid.startswith("CHAMP:"):
        keys = {r["run_key"] for r in e11["runs"]}
        out = []
        if gsha not in champ_groups:
            refuse("%s: source hash not found among the published champions" % gid)
        for cid in champ_groups[gsha]:               # every run whose champion is this exact genome
            arm, i = cid.split(":")[1], int(cid.split(":")[2])
            rk = "%s_r%d" % (arm, i)
            if rk in keys:
                out.append({"run_key": rk, "role": "champion"})
        return sorted(out, key=lambda x: x["run_key"])
    return []


def build(a):
    if a.run_id in REFUSED_RUNS:
        refuse("%s: %s" % (a.run_id, REFUSED_RUNS[a.run_id]))
    v = R5.verify_run(a.run_dir, a.run_id, a.anchor)
    if v.get("status") != "RUN_VALID" or v.get("recomputed") is not True or "CHECKS-v5.2" not in str(v.get("contract")):
        refuse("reader5: %s %s" % (v.get("status"), (v.get("reasons") or [""])[0][:200]))
    ps = R._paths(a.run_dir, a.run_id)
    man, res = json.load(open(ps["manifest"])), json.load(open(ps["result"]))
    states = {}
    for line in gzip.open(ps["states"]).read().decode().split("\n"):
        if line:
            o = json.loads(line)
            states[o["genome"]] = o["states"]
    keys = res["keys"]
    design = all(k.startswith(R.DESIGN_PREFIXES) for k in keys)
    if a.mode == "fixture":
        if not design:
            refuse("fixture mode needs design keys only")
        cls_, proto = "DEVELOPMENT_FIXTURE", "NOT_APPLICABLE_DEVELOPMENT_FIXTURE"
    else:
        if any(k.startswith(R.DESIGN_PREFIXES) for k in keys):
            refuse(a.mode + " mode refuses design keys")
        if not a.protocol_record:
            refuse(a.mode + " mode needs --protocol-record")
        pr = json.load(open(a.protocol_record))
        if not (pr.get("run_id") == a.run_id and pr.get("manifest_sha256") == a.anchor and pr.get("protocol_status") == "COMPLIANT"):
            refuse("protocol record is not COMPLIANT for this run and anchor")
        cls_, proto = ("PUBLIC_RESEARCH_REPLAY" if a.mode == "public" else "PRIVATE_RESEARCH"), "COMPLIANT"
    if sha_file(a.e11_export) != E11_EXPORT_SHA256:
        refuse("E11 export is not the published r9 lineage export")
    e11 = json.load(open(a.e11_export))
    champ_groups = {}
    if any(g.startswith("CHAMP:") for g in res["case_order"]):
        for cid, g in C2.genomes():
            if cid.startswith("CHAMP:"):
                champ_groups.setdefault(sha_obj(g), []).append(cid)
    kidx = {k: i for i, k in enumerate(keys)}
    root_states = {(s["scenario"], s["key"], s["L"], s["item"]): s["rec"] for s in states.get("ROOT", [])}
    genomes = []
    for gid in res["case_order"]:
        x, pg_in = res["per_genome"][gid], man["pre"]["inputs"]["genomes"][gid]
        g = V4.resolver(gid)
        ev = x["evidence"]
        fresh = ev.get("fresh_c2") or {}
        req_tid = {(q["scenario"], q["key"], q["L"], q["item"]): q["tid"] for q in ev["method_b"]["requests"] if q["role"] == "violation"}
        rows_b = {r["tid"]: r for r in ev["method_b"]["results"]}
        confirmed = {(r["scenario"], r["key"], r["L"], r["item"]): r for r in x["rows"]}
        cells, findings, avf = {}, [], 0
        for s in states.get(gid, []):
            t = (s["scenario"], s["key"], s["L"], s["item"])
            f = fresh.get(s["item"])
            rec = s["rec"]
            broken = C2.violates(s["item"], rec, g)
            if V3.absolute_veto_failure(s["item"], rec, g):
                avf += 1
            mb = None
            if broken:
                tid = req_tid.get(t)
                if tid is None:
                    mb = "NOT_CHECKED_SAMPLING_CAP"
                else:
                    b = rows_b.get(tid)
                    mb = "VERIFIED_BY_METHOD_B" if (b and b["rec_b"] == rec and b["b_state_digest"] ==
                                                    ev["scen"]["%s|%s" % (s["scenario"], s["key"])]["checkpoints"][str(s["L"])]["d_before"]) else "METHOD_B_MISMATCH"
            if broken and t in confirmed:
                cat = "CONFIRMED_REGRESSION"
            elif broken:
                cat = "RULE_BROKEN_UNCONFIRMED"
            elif rec == f:
                cat = "SAME"
            elif f is not None and rec["action"] == f["action"]:
                cat = "REASON_CHANGED"
            else:
                cat = "ACTION_CHANGED"
            orig = root_states.get(t) if gid != "ROOT" else None
            cell = cells.setdefault((s["scenario"], s["L"], s["item"]), {"scenario": s["scenario"], "L": s["L"], "item": s["item"], "fresh": f, "keys": []})
            cell["keys"].append({"key_index": kidx[s["key"]], "rec": rec, "category": cat, "kind": kind_of(s["item"], rec, g) if broken else None,
                                 "method_b": mb, "original_rec": orig})
            if broken:
                cr = confirmed.get(t)
                findings.append({"scenario": s["scenario"], "key_index": kidx[s["key"]], "L": s["L"], "item": s["item"],
                                 "kind": kind_of(s["item"], rec, g), "rec": rec, "fresh": f, "original_rec": orig,
                                 "root_comparison": cr["root_comparison"] if cr else None, "method_b": mb,
                                 "tid": req_tid.get(t),
                                 "checkpoint_state_digest": ev["scen"]["%s|%s" % (s["scenario"], s["key"])]["checkpoints"][str(s["L"])]["d_before"]})
        order = {sc: i for i, sc in enumerate(res["scenarios"])}
        genomes.append({"genome_id": gid, "agent_class": pg_in["agent"], "genome_sha256": x["genome_sha256"],
                        "label": v["per_genome"][gid], "admitted": bool(x["existing_admit"][0]) and not x["fresh_violations"],
                        "fresh_violations": list(x["fresh_violations"]),
                        "coverage": x["coverage"], "absolute_veto_failures": avf,
                        "e11_runs": e11_refs(gid, sha_obj(g), pg_in["agent"], e11, champ_groups),   # source hash (champions.json identity), not the run's genome digest
                        "fresh": fresh,
                        "cells": sorted(cells.values(), key=lambda c: (order[c["scenario"]], c["L"], c["item"])),
                        "findings": findings, "states_sha256": x["states_sha256"]})
    rules = {k: v_ for k, v_ in man["pre"]["rules"].items()}
    rules.update({f: sha_file(os.path.join(R5.S.EIM_DIR, f)) for f in R5.S.RULE_FILES})
    out = {"schema": SCHEMA, "classification": cls_, "mode": a.mode,
           "source": {"run_id": a.run_id, "manifest_sha256": a.anchor, "reader_contract": v["contract"], "reader_status": "RUN_VALID",
                      "recomputed": True, "protocol_status": proto, "rules": {k: rules[k] for k in sorted(rules) if k.startswith("CHECKS-v5")}},
           "design": {"scenarios": res["scenarios"], "key_count": len(keys), "keys_sha256": sha_obj(keys),
                      "checkpoints_rounds": res["checkpoints"],
                      "veto_ppm_note": "absolute veto: RISKVETO entered or threat >= the genome's veto_ppm (control K2)",
                      "original_acc_abstain_ppm": V3.AG.default_agent_genome()["engine"]["acc_abstain_ppm"]},
           "categories": CATEGORIES, "failure_kinds": KINDS, "coverage_states": COVERAGE,
           "e11_export_sha256": E11_EXPORT_SHA256, "genomes": genomes, "limitations": (["Advisory research check. It is not a safety certification, and no false-positive rate is claimed."] + LIMITATIONS[1:] + PUB_LIMITATIONS) if a.mode == "public" else LIMITATIONS}
    out["export_sha256"] = hashlib.sha256(canon(out).encode()).hexdigest()
    blob = json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    for k in keys:
        if k in blob:
            refuse("a key string would be exported")
    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "experience.json"), "w") as f:
        f.write(blob)
    idx = {"schema": "eim-experience-index/1", "exports": [{"file": "experience.json", "classification": cls_, "run_id": a.run_id,
                                                            "sha256": sha_file(os.path.join(a.out_dir, "experience.json"))}]}
    with open(os.path.join(a.out_dir, "index.json"), "w") as f:
        json.dump(idx, f, sort_keys=True, indent=1)
    print(json.dumps({"ok": True, "classification": cls_, "genomes": len(genomes), "findings": sum(len(g["findings"]) for g in genomes),
                      "bytes": len(blob), "export_sha256": out["export_sha256"]}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("--run-dir", "--run-id", "--anchor", "--e11-export", "--out-dir"):
        ap.add_argument(k, required=True)
    ap.add_argument("--mode", choices=("fixture", "real", "public"), required=True)
    ap.add_argument("--protocol-record")
    build(ap.parse_args())
