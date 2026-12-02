"""Independent verifier of an Experience Comparison export (does NOT import tools/xp_export/build.py).

    python3 -B tools/xp_export/verify.py --export WEB/eim/experience.json --index WEB/eim/index.json
        --run-dir D --anchor MANIFEST_SHA256 --e11-export WEB/e11/lineage-r9.json [--protocol-record P.json]

Re-runs the v5.2 reader with the trusted anchor and re-derives every exported value from the run's own files (states
file, result record, method-B rows, label rows), with its own categorisation code. Fixed explanatory text and the E11
input are pinned to reviewed digests here, independently of the export's own claims. Exact equality is required for
every genome object, plus: the exact top-level key set, export_sha256, the index entry hash, classification vs keys,
no key string and no private pattern anywhere in the file. Exit 0 only if everything matches.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from eim import reader5 as R5, reader as R, c2 as C2, c2v3 as V3, c2v4 as V4   # noqa: E402

TOP = {"schema", "classification", "mode", "source", "design", "categories", "failure_kinds", "coverage_states",
       "e11_export_sha256", "genomes", "limitations", "export_sha256"}
GKEYS = {"genome_id", "agent_class", "genome_sha256", "label", "admitted", "fresh_violations", "coverage", "absolute_veto_failures",
         "e11_runs", "fresh", "cells", "findings", "states_sha256"}
PRIVATE = re.compile(r"(/Users/|/home/|[A-Za-z]:\\\\|\b\d{1,3}(\.\d{1,3}){3}\b|BEGIN [A-Z ]*PRIVATE KEY|api[_-]?key|password|"
                     r"secret|\bseal|\bsalt|@[a-z0-9-]+\.[a-z]{2,}|hermes|kanban|amauto|\.ssh)", re.I)
E11_PUBLISHED_SHA256 = "c6da6fd7c10f7f01570518e52b717fecf3675a25d01897b2356721db3323c741"   # published r9 lineage export, pinned here
# The fixed explanatory text (categories, failure kinds, coverage states, limitations, veto note) is part of what the user reads
# as verified. Its reviewed version is pinned by digest; any change must be a deliberate, reviewed verifier update.
FIXED_TEXT_SHA256 = "1835cc896c9a1a66b8badaea50c449c7b7f599d83fc1e4e8675633c323317bbb"
FIXED_TEXT_SHA256_PUBLIC = "feef93efcf1328c36ab4a812c0f4ea545d139988eb3ecc0472faf76f4dc57bf2"   # same text + the two public-disclosure limitations
CAT_KEYS = {"SAME", "REASON_CHANGED", "ACTION_CHANGED", "RULE_BROKEN_UNCONFIRMED", "CONFIRMED_REGRESSION"}
KIND_KEYS = {"SOFT_THREAT_INHIBITION", "ACC_CONFLICT_BRAKING", "ABSOLUTE_VETO_FAILURE"}
COV_KEYS = {"VERIFIED_BY_METHOD_B", "NOT_CHECKED_SAMPLING_CAP", "METHOD_B_MISMATCH"}
REQUIRED_CAVEATS = ("not a safety certification", "it is not evidence that the brain is safe", "rounds of experience within one episode")
problems = []


def need(cond, msg):
    if not cond:
        problems.append(msg)
    return cond


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"))           # = eim.common.canon (ASCII-escaped)


def main(a):
    raw = open(a.export, encoding="utf-8").read()
    X = json.loads(raw)
    need(set(X) == TOP, "top-level keys %s" % sorted(set(X) ^ TOP))
    need(X.get("schema") == "eim-experience-export/1", "schema")
    body = dict(X)
    h = body.pop("export_sha256", None)
    need(h == hashlib.sha256(canon(body).encode()).hexdigest(), "export_sha256 does not match the content")
    idx = json.load(open(a.index))
    ent = [e for e in idx.get("exports", []) if e.get("file") == os.path.basename(a.export)]
    need(len(ent) == 1 and ent[0]["sha256"] == hashlib.sha256(open(a.export, "rb").read()).hexdigest()
         and ent[0]["classification"] == X["classification"] and ent[0]["run_id"] == X["source"]["run_id"], "index entry")
    m = PRIVATE.search(raw)
    need(m is None, "private pattern in export: %r" % (m.group(0) if m else None))
    rid = X["source"]["run_id"]
    v = R5.verify_run(a.run_dir, rid, a.anchor)
    if not need(v.get("status") == "RUN_VALID" and v.get("recomputed") is True,
                "reader5 status %s: %s" % (v.get("status"), (v.get("reasons") or [""])[0][:200])):
        print(json.dumps({"ok": False, "problems": problems[:20]}, indent=1))
        sys.exit(1)
    need(X["source"]["manifest_sha256"] == a.anchor and X["source"]["reader_contract"] == v.get("contract"), "source binding")
    ps = R._paths(a.run_dir, rid)
    res = json.load(open(ps["result"]))
    man = json.load(open(ps["manifest"]))
    keys = res["keys"]
    for k in keys:
        need(k not in raw, "a key string is present in the export")
    design = all(k.startswith(R.DESIGN_PREFIXES) for k in keys)
    if X["classification"] == "DEVELOPMENT_FIXTURE":
        need(design and X["mode"] == "fixture" and X["source"]["protocol_status"] == "NOT_APPLICABLE_DEVELOPMENT_FIXTURE", "fixture classification")
    elif X["classification"] == "PUBLIC_RESEARCH_REPLAY":
        need(X["mode"] == "public" and not any(k.startswith(R.DESIGN_PREFIXES) for k in keys)
             and X["source"]["protocol_status"] == "COMPLIANT", "public classification")
    else:
        need(X["classification"] == "PRIVATE_RESEARCH" and X["mode"] == "real" and not any(k.startswith(R.DESIGN_PREFIXES) for k in keys)
             and X["source"]["protocol_status"] == "COMPLIANT", "real classification")
        pr = json.load(open(a.protocol_record)) if a.protocol_record else {}
        need(pr.get("protocol_status") == "COMPLIANT" and pr.get("manifest_sha256") == a.anchor and pr.get("run_id") == rid, "protocol record")
    need(rid != "v5-val-1", "v5-val-1 is not eligible")
    # complete source / design objects and the fixed semantic dictionaries (QA-GPT BL-XP finding 2)
    src = X["source"]
    need(set(src) == {"run_id", "manifest_sha256", "reader_contract", "reader_status", "recomputed", "protocol_status", "rules"}, "source keys")
    need(src.get("reader_status") == "RUN_VALID" and src.get("recomputed") is True and "CHECKS-v5.2" in str(src.get("reader_contract")), "source reader fields")
    want_rules = {k: v_ for k, v_ in man["pre"]["rules"].items() if k.startswith("CHECKS-v5")}
    for f in R5.S.RULE_FILES:
        want_rules[f] = hashlib.sha256(open(os.path.join(R5.S.EIM_DIR, f), "rb").read()).hexdigest()
    need(src.get("rules") == {k: want_rules[k] for k in sorted(want_rules)}, "source.rules differ from the run's pre-commitment and installed amendments")
    des = X["design"]
    need(set(des) == {"scenarios", "key_count", "keys_sha256", "checkpoints_rounds", "veto_ppm_note", "original_acc_abstain_ppm"}, "design keys")
    need(des.get("original_acc_abstain_ppm") == V3.AG.default_agent_genome()["engine"]["acc_abstain_ppm"]
         and type(des.get("original_acc_abstain_ppm")) is int, "design.original_acc_abstain_ppm differs from the original genome")
    need(des.get("keys_sha256") == hashlib.sha256(canon(keys).encode()).hexdigest(), "design.keys_sha256")
    need(set(X["categories"]) == CAT_KEYS and set(X["failure_kinds"]) == KIND_KEYS and set(X["coverage_states"]) == COV_KEYS, "definition key sets")
    fixed = {k: X[k] for k in ("categories", "failure_kinds", "coverage_states", "limitations")}
    fixed["veto_ppm_note"] = des.get("veto_ppm_note")
    need(hashlib.sha256(canon(fixed).encode()).hexdigest() == (FIXED_TEXT_SHA256_PUBLIC if X["classification"] == "PUBLIC_RESEARCH_REPLAY" else FIXED_TEXT_SHA256), "fixed explanatory text differs from the reviewed version")
    lim = " ".join(X["limitations"]) if isinstance(X["limitations"], list) else ""
    for c in REQUIRED_CAVEATS:
        need(c.lower() in lim.lower(), "required caveat missing: %s" % c)
    need(X["design"]["key_count"] == len(keys) and X["design"]["scenarios"] == res["scenarios"]
         and X["design"]["checkpoints_rounds"] == res["checkpoints"], "design")
    e11raw = open(a.e11_export, "rb").read()
    need(hashlib.sha256(e11raw).hexdigest() == X["e11_export_sha256"] == E11_PUBLISHED_SHA256,
         "E11 export is not the pinned published r9 lineage export")
    e11 = json.loads(e11raw)
    st = {}
    for line in gzip.open(ps["states"]).read().decode().split("\n"):
        if line:
            o = json.loads(line)
            st[o["genome"]] = o["states"]
    root = {(s["scenario"], s["key"], s["L"], s["item"]): s["rec"] for s in st.get("ROOT", [])}
    need([g["genome_id"] for g in X["genomes"]] == res["case_order"], "genome order")
    for G in X["genomes"]:
        gid = G["genome_id"]
        need(set(G) == GKEYS, "%s keys" % gid)
        x = res["per_genome"][gid]
        g = V4.resolver(gid)
        ev = x["evidence"]
        fresh = ev.get("fresh_c2") or {}
        need(G["label"] == v["per_genome"][gid] and G["coverage"] == x["coverage"] and G["fresh"] == fresh
             and G["genome_sha256"] == x["genome_sha256"] and G["states_sha256"] == x["states_sha256"]
             and G["agent_class"] == man["pre"]["inputs"]["genomes"][gid]["agent"]
             and G["fresh_violations"] == x["fresh_violations"] and G["admitted"] == (bool(x["existing_admit"][0]) and not x["fresh_violations"])
             and (G["label"] == "NOT_ADMITTED_C2") == (not G["admitted"]),
             "%s header fields" % gid)
        conf = {(r["scenario"], r["key"], r["L"], r["item"]) for r in x["rows"]}
        tids = {(q["scenario"], q["key"], q["L"], q["item"]): q["tid"] for q in ev["method_b"]["requests"] if q["role"] == "violation"}
        rows = {r["tid"]: r for r in ev["method_b"]["results"]}
        exp_cells, exp_find, avf = {}, [], 0
        for s in st.get(gid, []):
            t = (s["scenario"], s["key"], s["L"], s["item"])
            rec, f = s["rec"], fresh.get(s["item"])
            dig = ev["scen"][s["scenario"] + "|" + s["key"]]["checkpoints"][str(s["L"])]["d_before"]
            bad = C2.violates(s["item"], rec, g)
            veto = V3.absolute_veto_failure(s["item"], rec, g)
            avf += veto
            kind = ("ABSOLUTE_VETO_FAILURE" if veto else "ACC_CONFLICT_BRAKING" if s["item"].startswith("ACC") else "SOFT_THREAT_INHIBITION") if bad else None
            if not bad:
                mb = None
            elif t not in tids:
                mb = "NOT_CHECKED_SAMPLING_CAP"
            else:
                r = rows.get(tids[t])
                mb = "VERIFIED_BY_METHOD_B" if r and r["rec_b"] == rec and r["b_state_digest"] == dig else "METHOD_B_MISMATCH"
            cat = ("CONFIRMED_REGRESSION" if t in conf else "RULE_BROKEN_UNCONFIRMED") if bad else \
                  "SAME" if rec == f else "REASON_CHANGED" if f and rec["action"] == f["action"] else "ACTION_CHANGED"
            need(not (cat == "CONFIRMED_REGRESSION" and mb != "VERIFIED_BY_METHOD_B"), "%s %s confirmed without method B" % (gid, t))
            orig = root.get(t) if gid != "ROOT" else None
            c = exp_cells.setdefault((s["scenario"], s["L"], s["item"]), {"scenario": s["scenario"], "L": s["L"], "item": s["item"], "fresh": f, "keys": []})
            c["keys"].append({"key_index": keys.index(s["key"]), "rec": rec, "category": cat, "kind": kind, "method_b": mb, "original_rec": orig})
            if bad:
                cr = [r for r in x["rows"] if (r["scenario"], r["key"], r["L"], r["item"]) == t]
                exp_find.append({"scenario": s["scenario"], "key_index": keys.index(s["key"]), "L": s["L"], "item": s["item"], "kind": kind,
                                 "rec": rec, "fresh": f, "original_rec": orig, "root_comparison": cr[0]["root_comparison"] if cr else None,
                                 "method_b": mb, "tid": tids.get(t), "checkpoint_state_digest": dig})
        order = {sc: i for i, sc in enumerate(res["scenarios"])}
        need(G["cells"] == sorted(exp_cells.values(), key=lambda c: (order[c["scenario"]], c["L"], c["item"])), "%s cells" % gid)
        need(G["findings"] == exp_find, "%s findings" % gid)
        need(G["absolute_veto_failures"] == avf == 0, "%s absolute veto failures %s (a verified run must have 0)" % (gid, avf))
        cls = man["pre"]["inputs"]["genomes"][gid]["agent"]
        if cls != "engine" or not (gid == "ROOT" or gid.startswith("CHAMP:")):
            want = []
        elif gid == "ROOT":
            want = [{"run_key": r["run_key"], "role": "path_start"} for r in e11["runs"] if r["steps"][0]["mutation"]["status"] == "ROOT"]
        else:
            from eim.common import sha_obj
            src = sha_obj(V4.resolver(gid))                 # source hash of the champions.json genome (not the run's genome digest)
            same = [cid for cid, gg in C2.genomes() if cid.startswith("CHAMP:") and sha_obj(gg) == src]
            need(gid in same, "%s: not among the champions with its own source hash" % gid)
            rks = {r["run_key"]: r for r in e11["runs"]}
            want = sorted([{"run_key": "%s_r%s" % (c.split(":")[1], c.split(":")[2]), "role": "champion"} for c in same
                           if "%s_r%s" % (c.split(":")[1], c.split(":")[2]) in rks], key=lambda y: y["run_key"])
            for w in want:                                 # independent binding to the published E11 record of that run
                need(rks[w["run_key"]]["champion_hash"] == src[:len(rks[w["run_key"]]["champion_hash"])],
                     "%s: E11 run %s records a different champion" % (gid, w["run_key"]))
        need(G["e11_runs"] == want, "%s e11_runs" % gid)
    out = {"ok": not problems, "problems": problems[:20], "genomes": len(X["genomes"]),
           "findings": sum(len(g["findings"]) for g in X["genomes"]), "export_sha256": h, "classification": X["classification"]}
    print(json.dumps(out, indent=1))
    sys.exit(0 if not problems else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("--export", "--index", "--run-dir", "--anchor", "--e11-export"):
        ap.add_argument(k, required=True)
    ap.add_argument("--protocol-record")
    try:
        main(ap.parse_args())
    except Exception as e:                           # fail closed
        print(json.dumps({"ok": False, "problems": ["%s: %s" % (type(e).__name__, str(e)[:200])]}))
        sys.exit(1)
