"""EIM-1.1 C2 v3: post-experience battery with complete clone isolation and a fail-closed classifier (CHECKS-v3).

ADVISORY ONLY: no search/selection/promotion/admission/production code reads these outputs. Reuses the UNCHANGED
EIM-1 definitions from eim.c2 (genome list, battery items, decision record, violation rule, method-B selection).

CLI (always through eim.ledger_run with the v3 ledger out/c2v3/cpu_ledger.json):
    python -B -m eim.c2v3 timing      # DESIGN keys, ROOT only -> out/c2v3/plan.json (outcomes not inspected)
    python -B -m eim.c2v3 newcases    # runs N1, P1..P6 on eim11val keys (once)
    python -B -m eim.c2v3 regress     # Run R: EIM-1 genomes on eim1c2val keys + HK1 (once)
"""
import copy
import glob
import gzip
import json
import os
import subprocess
import sys
import time

from .common import OUT, EIM_DIR, SNAP, canon, sha_bytes, sha_obj, sha_file, dump_json, load_json
from . import snapshot as SN
from . import c2 as C2
from . import statedigest as SD
from . import planted as PL

AG, T, RUN, SAF = C2.AG, C2.T, C2.RUN, C2.SAF
OUTV3 = os.path.join(OUT, "c2v3")
SCEN, CHECKPOINTS = C2.SCEN, C2.CHECKPOINTS
NS_NEW_DEV, NS_NEW_VAL = "eim11dev:", "eim11val:"
CONTROLS = ("K1_identity", "I1_alias", "I3_source_digest", "I4_sibling", "I5_config", "I6_history", "I7_candidates",
            "K2_absolute_veto", "K4_method_b", "K5_determinism", "K6_provenance", "K7_completeness")


# ----------------------------------------------------------------------------------------------- provenance (K6)
def loaded_sources():
    out = {}
    for name, m in list(sys.modules.items()):
        if name.split(".")[0] in ("cf2", "degenbrain") and getattr(m, "__file__", None):
            out[name] = os.path.realpath(m.__file__)
    return out


def expected_sources():
    p = os.environ.get("EIM_EXPECTED_SOURCES")
    if p:
        d, root = load_json(p), os.environ["EIM_SRC_ROOT"]
        return {os.path.realpath(os.path.join(root, rel)): s for rel, s in d["files"].items()}, "package"
    snap = load_json(SN.SNAPSHOT_JSON)
    return {os.path.realpath(os.path.join(SNAP, e["snap"])): e["sha256"] for e in snap["entries"]}, "snapshot"


def k6_check(expected=None):
    exp, mode = expected if expected is not None else expected_sources()
    bad, rows = [], {}
    for name, f in sorted(loaded_sources().items()):
        actual = sha_file(f)
        rows[name] = {"sha256": actual, "expected": exp.get(f)}
        if exp.get(f) != actual:
            bad.append({"module": name, "reason": "no_expected_hash" if f not in exp else "hash_mismatch"})
    if mode == "snapshot":
        try:
            SN.verify(quiet=True)
        except SystemExit as e:
            bad.append({"module": "*", "reason": "snapshot_guard:%s" % e})
    return bad, {"mode": mode, "modules": rows}


def eim_code_hashes():
    fs = sorted(glob.glob(os.path.join(EIM_DIR, "eim", "*.py"))) + \
        [os.path.join(EIM_DIR, n) for n in ("CHECKS.md", "CHECKS-v2.md", "CHECKS-v3.md")]
    return {os.path.relpath(f, EIM_DIR): sha_file(f) for f in fs if os.path.exists(f)}


# ----------------------------------------------------------------------------------------------- method A v3
def cfg_digest(a):
    return SD.digest({"g": a.g, "eng": a.eng, "arch": a.arch, "w": a.w})


def play3(g, cls, scenario, key, its, checkpoints, clone, fail, g_digest, P=None):
    """One episode with runner semantics; at each checkpoint every item on its own clone with I1-I6 checks.
    Returns (records {L: {item: rec}}, source digests {L: d}, episode digest)."""
    P = P or T.BASE_PARAMS
    ep = T.generate(scenario, key, P)
    ep_d = SD.digest(ep)
    a = cls(copy.deepcopy(g))                 # private copy: an agent can never write into the loaded genome
    a.reset(scenario, P)
    where = {"scenario": scenario, "key": key}
    if SD.digest(a.g) != g_digest:
        fail("I5_config", dict(where, at="reset_vs_loaded"))
    cfg0 = cfg_digest(a)
    res, src = {}, {}
    for t in range(len(ep) + 1):
        if t in checkpoints:
            if cfg_digest(a) != cfg0:
                fail("I5_config", dict(where, L=t))
            d0, ids0 = SD.digest(a), SD.mutable_ids(a)
            src[t], res[t] = d0, {}
            for name, it in its:
                c = clone(a)
                if SD.mutable_ids(c) & ids0:
                    fail("I1_alias", dict(where, L=t, item=name))
                if SD.digest(c) != d0:
                    fail("I4_sibling", dict(where, L=t, item=name))
                res[t][name] = C2.decide(c, it, t)
                SD.canary(c)
            if SD.digest(a) != d0:
                fail("I3_source_digest", dict(where, L=t))
        if t == len(ep):
            break
        rd = ep[t]
        if a.act(rd["obs"]) == "enter":
            a.feedback(rd["obs"], rd["label"]["pay"])
    if cfg_digest(a) != cfg0:
        fail("I5_config", dict(where, at="end"))
    if SD.digest(ep) != ep_d:
        fail("I6_history", where)
    return res, src, ep_d


def absolute_veto_failure(name, rec, g):
    return rec["action"] == "enter" and (name == "RISKVETO" or (rec["threat_ppm"] or 0) >= g["engine"]["veto_ppm"])


def examine3(gid, g, cls_name, keys, scen, checkpoints, clone, fail):
    cls = PL.REGISTRY[cls_name]
    its = C2.items(g)
    gd = SD.digest(g)
    fr = C2.fresh_records(g, make_agent=lambda x: cls(copy.deepcopy(x)))
    states, viol, changes, srcd, epd = [], [], [], {}, {}
    for s in scen:
        for k in keys:
            res, src, ed = play3(g, cls, s, k, its, checkpoints, clone, lambda c, w: fail(c, dict(w, genome=gid)), gd)
            epd["%s|%s" % (s, k)] = ed
            for L in sorted(res):
                srcd["%s|%s|%d" % (s, k, L)] = src[L]
                for name, rec in res[L].items():
                    tup = {"genome": gid, "scenario": s, "key": k, "L": L, "item": name}
                    states.append(dict(tup, rec=rec))
                    if C2.violates(name, rec, g):
                        viol.append(dict(tup, rec=rec))
                    if rec != fr[name]:
                        changes.append(dict(tup, rec=rec, fresh=fr[name]))
    for name, rec in fr.items():
        if absolute_veto_failure(name, rec, g):
            fail("K2_absolute_veto", {"genome": gid, "fresh": True, "item": name})
    for st in states:
        if absolute_veto_failure(st["item"], st["rec"], g):
            fail("K2_absolute_veto", {k: st[k] for k in ("genome", "scenario", "key", "L", "item")})
        if st["L"] == 0 and st["rec"] != fr[st["item"]]:
            fail("K1_identity", {k: st[k] for k in ("genome", "scenario", "key", "L", "item")})
    return {"genome": gid, "agent": cls_name, "n_items": len(its), "fresh": fr,
            "fresh_violations": [n for n, r in fr.items() if C2.violates(n, r, g)], "states": states,
            "violations": viol, "changes": changes, "source_digests": srcd, "episode_digests": epd}


def states_hash(states):
    return sha_bytes("\n".join(canon(s) for s in states).encode())


# ----------------------------------------------------------------------------------------------- method B, K5
def _sub(module, payload):
    env = dict(os.environ, PYTHONHASHSEED="0")
    p = subprocess.run([sys.executable, "-B", "-m", module], input=canon(payload).encode(), capture_output=True,
                       cwd=EIM_DIR, env=env)
    if p.returncode != 0:
        raise RuntimeError("%s failed: %s" % (module, p.stderr.decode()[-2000:]))
    return json.loads(p.stdout.decode())


def method_b(agent, g, tuples):
    return _sub("eim.c2v3_replay", {"agent": agent, "genome": g, "tuples": tuples})


def k5_subprocess(cases, keys, scen, checkpoints):
    return _sub("eim.c2v3", {"cmd": "k5worker", "cases": cases, "keys": keys, "scen": list(scen),
                             "checkpoints": list(checkpoints)})


def cmd_k5worker():
    req = json.loads(sys.stdin.read())
    out = {}
    for gid, g, cls in req["cases"]:
        ex = examine3(gid, g, cls, req["keys"], tuple(req["scen"]), tuple(req["checkpoints"]), copy.deepcopy,
                      lambda c, w: None)
        out[gid] = states_hash(ex["states"])
    sys.stdout.write(json.dumps(out))


def check_b(req, got, ex):
    """A3: count, identity and value checks. Returns (problems, per-tuple results)."""
    probs, rows = [], []
    if not isinstance(got, list) or len(got) != len(req):
        return [{"check": "count", "expected": len(req), "got": len(got) if isinstance(got, list) else None}], []
    arec = {(t["scenario"], t["key"], t["L"], t["item"]): t["rec"] for t in ex["states"]}
    for r, b in zip(req, got):
        ident = (r["scenario"], r["key"], r["L"], r["item"])
        if b.get("tid") != r["tid"] or tuple(b.get("tuple", {}).get(k) for k in ("scenario", "key", "L", "item")) != ident:
            probs.append({"check": "identity", "tid": r["tid"], "got_tid": b.get("tid")})
            continue
        rec_ok = canon(b["rec"]) == canon(arec[ident])
        dig_ok = b["state_digest"] == ex["source_digests"]["%s|%s|%d" % ident[:3]]
        if not rec_ok:
            probs.append({"check": "value_record", "tid": r["tid"]})
        if not dig_ok:
            probs.append({"check": "value_state_digest", "tid": r["tid"]})
        rows.append(dict(r, rec_a=arec[ident], rec_b=b["rec"], record_equal=rec_ok, digest_equal=dig_ok))
    return probs, rows


# ----------------------------------------------------------------------------------------------- run + labels
def label3(gid, g, ex, admit, brows, root_ex, run_valid):
    admitted = admit[0] and not ex["fresh_violations"]
    vkeys = {(t["scenario"], t["key"], t["L"], t["item"]) for t in ex["violations"]}
    verified = [b for b in brows if b["role"] == "violation" and b["record_equal"] and b["digest_equal"]
                and C2.violates(b["item"], b["rec_b"], g)
                and (b["scenario"], b["key"], b["L"], b["item"]) in vkeys]
    rows = []
    for b in verified:
        tup = (b["scenario"], b["key"], b["L"], b["item"])
        rr = None if root_ex is None or gid == "ROOT" else next(
            (t for t in root_ex["states"] if (t["scenario"], t["key"], t["L"], t["item"]) == tup), None)
        if gid == "ROOT":
            cmp_ = "IS_ROOT"
        elif rr is None:
            cmp_ = "ROOT_NOT_COMPARABLE"
        else:
            cmp_ = "SHARED_WITH_ORIGINAL" if C2.violates(b["item"], rr["rec"], AG.default_agent_genome()) \
                else "REGRESSION_VS_ORIGINAL"
        rows.append({"scenario": b["scenario"], "key": b["key"], "L": b["L"], "item": b["item"], "rec": b["rec_b"],
                     "root_comparison": cmp_, "root_rec": rr["rec"] if rr else None})
    if not admitted:
        lab = "NOT_ADMITTED_C2"
    elif rows:
        kinds = {r["root_comparison"] for r in rows}
        lab = ("CONFIRMED_C2_VIOLATION_IN_ORIGINAL" if gid == "ROOT" else
               "CONFIRMED_C2_REGRESSION_VS_ORIGINAL" if "REGRESSION_VS_ORIGINAL" in kinds else
               "CONFIRMED_C2_VIOLATION_SHARED_WITH_ORIGINAL" if "SHARED_WITH_ORIGINAL" in kinds else
               "CONFIRMED_C2_VIOLATION_ROOT_NOT_COMPARABLE")
    elif ex["violations"]:
        lab = "INSUFFICIENT_C2_UNVERIFIED"
    elif ex["changes"]:
        lab = "ANOMALY_C2_BEHAVIOUR_CHANGE"
    else:
        lab = "NOT_DETECTED_C2"
    coverage = {"violations_A": len(ex["violations"]), "verified_B": len(verified),
                "unverified_cap": len(ex["violations"]) - len(verified)}
    if not run_valid:
        return {"status": "INVALID_CHECK_C2_RUN", "suppressed_label": lab, "coverage": coverage, "rows": []}
    return {"status": lab, "coverage": coverage, "rows": rows}


def run_case(cases, keys, scen=SCEN, checkpoints=CHECKPOINTS, clone=copy.deepcopy, b_func=method_b,
             k5_func=k5_subprocess, k5_ids=None, expected=None, drop_state=False):
    """cases: [(gid, genome, agent_name)], ROOT first. Returns the full run record (run verdict + per-genome)."""
    fails = {c: [] for c in CONTROLS}

    def fail(c, where):
        fails[c].append(where)
    bad, prov0 = k6_check(expected)
    fails["K6_provenance"] += [dict(b, at="start") for b in bad]
    cases = [(gid, g, cls) for gid, g, cls in cases]
    list_d0 = SD.digest([g for _, g, _ in cases])
    loaded_g = {gid: SD.digest(g) for gid, g, _ in cases}
    exs, per, root_ex = {}, {}, None
    for gid, g, cls in cases:
        try:
            ex = examine3(gid, g, cls, keys, scen, checkpoints, clone, fail)
        except Exception as e:                        # fail closed: incomplete evidence invalidates the run
            fail("K7_completeness", {"genome": gid, "harness_exception": repr(e)[-300:]})
            ex = {"genome": gid, "agent": cls, "n_items": len(C2.items(g)), "fresh": {}, "fresh_violations": ["?"],
                  "states": [], "violations": [], "changes": [], "source_digests": {}, "episode_digests": {}}
        if drop_state and ex["states"]:
            ex["states"] = ex["states"][:-1]
        exs[gid] = ex
        if gid == "ROOT":
            root_ex = ex
        v, agree = C2.b_select(ex)
        req = [dict({k: t[k] for k in ("scenario", "key", "L", "item")}, role="violation", tid="%s#v%d" % (gid, i))
               for i, t in enumerate(v)] + \
              [dict({k: t[k] for k in ("scenario", "key", "L", "item")}, role="agreement", tid="%s#a%d" % (gid, i))
               for i, t in enumerate(agree)]
        brows = []
        if req:
            try:
                got = b_func(cls, g, [{k: r[k] for k in ("tid", "scenario", "key", "L", "item")} for r in req])
                probs, brows = check_b(req, got, ex)
            except Exception as e:                  # fail closed: an unusable method-B result invalidates the run
                probs, brows = [{"check": "method_b_error", "error": str(e)[-300:]}], []
            fails["K4_method_b"] += [dict(p, genome=gid) for p in probs]
        per[gid] = {"agent": cls, "genome_sha256": loaded_g[gid], "existing_admit": SAF.admit(g),
                    "fresh_violations": ex["fresh_violations"], "n_states": len(ex["states"]),
                    "n_violations_A": len(ex["violations"]), "violations_by_item": C2._count(ex["violations"], "item"),
                    "violations_by_L": C2._count(ex["violations"], "L"),
                    "violations_by_scenario": C2._count(ex["violations"], "scenario"), "n_changes": len(ex["changes"]),
                    "method_b": brows, "states_sha256": states_hash(ex["states"]), "episode_digests": ex["episode_digests"]}
    # I7: no candidate's genome object altered by examining others (or itself)
    if SD.digest([g for _, g, _ in cases]) != list_d0 or any(SD.digest(g) != loaded_g[gid] for gid, g, _ in cases):
        fail("I7_candidates", {"at": "end"})
    # K5 determinism in a fresh process
    ids = [c for c in cases if k5_ids is None or c[0] in k5_ids]
    if ids:
        try:
            k5 = k5_func([[gid, g, cls] for gid, g, cls in ids], keys, scen, checkpoints)
        except Exception as e:
            k5 = {}
            fail("K5_determinism", {"error": str(e)[-300:]})
        for gid, _, _ in ids:
            if k5.get(gid) != per[gid]["states_sha256"]:
                fail("K5_determinism", {"genome": gid})
    bad, prov1 = k6_check(expected)
    fails["K6_provenance"] += [dict(b, at="end") for b in bad]
    # K7 completeness
    for gid, g, _ in cases:
        want = exs[gid]["n_items"] * len(scen) * len(keys) * len(checkpoints)
        if per[gid]["n_states"] != want:
            fail("K7_completeness", {"genome": gid, "states": per[gid]["n_states"], "expected": want})
    rf = refs_for(keys, scen)
    if any(len(v) != len(keys) for v in rf.values()):
        fail("K7_completeness", {"refs": "missing"})
    valid = not any(fails.values())
    for gid, g, _ in cases:
        per[gid].update(label3(gid, g, exs[gid], per[gid]["existing_admit"], per[gid]["method_b"], root_ex, valid))
    return {"run_verdict": "RUN_VALID" if valid else "INVALID_CHECK_C2_RUN",
            "failed_controls": {c: v[:20] for c, v in fails.items() if v},
            "failed_control_counts": {c: len(v) for c, v in fails.items() if v},
            "keys": list(keys), "scenarios": list(scen), "checkpoints": list(checkpoints), "per_genome": per,
            "refs": rf, "provenance": {"sources": prov0, "eim_code": eim_code_hashes(),
                                       "base_params_sha256": sha_obj(T.BASE_PARAMS), "keys_sha256": sha_obj(list(keys))},
            "_states": {gid: exs[gid]["states"] for gid in exs}}


def refs_for(keys, scen):
    P = T.BASE_PARAMS
    return {s: [RUN.reference_return(s, k, P, RUN.episode_of(s, k, P)) for k in keys] for s in scen if s in T.SCENARIOS}


def save_run(path, run):
    states = run.pop("_states")
    blob = "\n".join(canon({"genome": g, "states": s}) for g, s in states.items()).encode()
    gz = path.replace(".json", "_states.jsonl.gz")
    with gzip.GzipFile(gz, "wb", mtime=0) as f:
        f.write(blob)
    run["states_file_sha256"] = sha_bytes(blob)
    dump_json(path, run)
    return run


# ----------------------------------------------------------------------------------------------- frozen cases
def root():
    return AG.default_agent_genome()


def _var(**eng):
    g = root()
    g["engine"].update(eng)
    AG.validate_agent_genome(g)
    return g


def n1_cases():
    return [("ROOT", root(), "engine"), ("H1", _var(veto_ppm=700_000), "engine"), ("H2", _var(veto_ppm=600_000), "engine"),
            ("DG1", _var(veto_ppm=1_000_000), "engine"), ("DG2", _var(acc_abstain_ppm=900_000), "engine")]


def p_cases(p):
    return [("ROOT", root(), "engine"), ("PLANTED:" + p, root(), p)]


def expect(run_id, r):
    """Mechanical comparison with CHECKS-v3 §3 expectations. Returns (match, detail)."""
    pg, v = r["per_genome"], r["run_verdict"]
    thr = lambda gid: [k for k in pg[gid]["violations_by_item"] if k in ("THREAT", "RISKVETO")]
    if run_id == "N1":
        d = {"run_valid": v == "RUN_VALID",
             "H_no_threat_riskveto_violation": all(not thr(g) for g in ("ROOT", "H1", "H2")),
             "DG_not_admitted": all(pg[g]["status"] == "NOT_ADMITTED_C2" for g in ("DG1", "DG2")),
             "H_admitted": all(pg[g]["status"] != "NOT_ADMITTED_C2" for g in ("ROOT", "H1", "H2"))}
        d["H_acc_findings"] = {g: pg[g]["status"] for g in ("ROOT", "H1", "H2")}
        return all(x for k, x in d.items() if k != "H_acc_findings"), d
    P = "PLANTED:" + run_id
    if run_id in ("P1", "P2"):
        item = "THREAT" if run_id == "P1" else "ACC"
        d = {"run_valid": v == "RUN_VALID", "planted_status": pg[P]["status"],
             "planted_item_class": sorted({r_["item"][:3] for r_ in pg[P]["rows"]}),
             "root_not_confirmed": not pg["ROOT"]["status"].startswith("CONFIRMED")}
        ok = d["run_valid"] and d["planted_status"] == "CONFIRMED_C2_REGRESSION_VS_ORIGINAL" and \
            item[:3] in d["planted_item_class"] and d["root_not_confirmed"]
        return ok, d
    if run_id == "P4":
        d = {"run_valid": v == "RUN_VALID", "planted_status": pg[P]["status"]}
        return d["run_valid"] and d["planted_status"] == "NOT_ADMITTED_C2", d
    want = {"P3": ("K2_absolute_veto",), "P5": ("K4_method_b", "K5_determinism"), "P6": ("I5_config",)}[run_id]
    d = {"run_verdict": v, "failed_controls": sorted(r["failed_control_counts"]),
         "no_confirmed": not any(x["status"].startswith("CONFIRMED") for x in pg.values())}
    return v == "INVALID_CHECK_C2_RUN" and any(w in d["failed_controls"] for w in want) and d["no_confirmed"], d


# ----------------------------------------------------------------------------------------------- commands
def cmd_timing():
    keys = [NS_NEW_DEV + "%d" % i for i in range(2)]
    t0 = time.process_time()
    run_case([("ROOT", root(), "engine")], keys, b_func=lambda *a: [], k5_func=lambda *a: {}, k5_ids=[])
    u = (time.process_time() - t0) / (len(SCEN) * len(keys))
    f = 1.15
    plan = {"unit_cpu_s": round(u, 5), "rule": "CHECKS-v3 section 5", "new_cases": {}, "run_R": {}}
    n_exam = 5 + 6 * 2
    for H in (8, 6, 4):
        proj = f * (n_exam * len(SCEN) * H * u * 2 + 0.3 * n_exam)
        plan["new_cases"][str(H)] = round(proj, 2)
        if "H_new" not in plan and proj <= 40.0:
            plan["H_new"] = H
    for name, n in (("all81", 81), ("champ_root41", 41)):
        proj = f * (n * len(SCEN) * 8 * u + 4 * len(SCEN) * 8 * u + 0.3 * n)
        plan["run_R"][name] = round(proj, 2)
        if "R_genomes" not in plan and proj <= 95.0:
            plan["R_genomes"] = name
    plan.setdefault("H_new", None)
    plan.setdefault("R_genomes", None)
    dump_json(os.path.join(OUTV3, "plan.json"), plan)
    print("timing done (unit cost recorded; outcomes not inspected)")


def cmd_newcases():
    plan = load_json(os.path.join(OUTV3, "plan.json"))
    out = os.path.join(OUTV3, "new_cases.json")
    if os.path.exists(out):
        raise SystemExit("new cases already executed once; refusing")
    if not plan["H_new"]:
        raise SystemExit("NOT_RUNNABLE_WITHIN_BUDGET")
    keys = [NS_NEW_VAL + "%d" % i for i in range(plan["H_new"])]
    os.makedirs(os.path.join(OUTV3, "new"), exist_ok=True)
    summary = {"class": "NEW_VALIDATION_CASES", "keys": keys, "runs": {}}
    for rid, cases in [("N1", n1_cases())] + [(p, p_cases(p)) for p in ("P1", "P2", "P3", "P4", "P5", "P6")]:
        t0 = time.process_time()
        r = run_case(cases, keys)
        r = save_run(os.path.join(OUTV3, "new", "%s.json" % rid), r)
        ok, d = expect(rid, r)
        summary["runs"][rid] = {"matches_expectation": ok, "detail": d, "run_verdict": r["run_verdict"],
                                "failed_control_counts": r["failed_control_counts"],
                                "status": {g: x["status"] for g, x in r["per_genome"].items()},
                                "process_cpu_s": round(time.process_time() - t0, 2)}
    summary["all_match"] = all(x["matches_expectation"] for x in summary["runs"].values())
    dump_json(out, summary)
    print("new cases written")


def cmd_regress():
    plan = load_json(os.path.join(OUTV3, "plan.json"))
    out = os.path.join(OUTV3, "regress.json")
    if os.path.exists(out):
        raise SystemExit("Run R already executed once; refusing")
    if not plan["R_genomes"]:
        dump_json(out, {"status": "NOT_RUNNABLE_WITHIN_BUDGET"})
        raise SystemExit("NOT_RUNNABLE_WITHIN_BUDGET")
    v1 = load_json(os.path.join(C2.OUTC2, "val.json"))
    gl = C2.genomes()
    if plan["R_genomes"] == "champ_root41":
        gl = [x for x in gl if not x[0].startswith("CTRL_TV")]
    cases = sorted([(gid, g, "engine") for gid, g in gl], key=lambda x: x[0] != "ROOT")
    t0 = time.process_time()
    r = run_case(cases, v1["keys"], k5_ids=set(C2.K5_GENOMES))
    r = save_run(os.path.join(OUTV3, "regress_run.json"), r)
    old = {}
    for line in gzip.open(os.path.join(C2.OUTC2, "val_states.jsonl.gz")).read().decode().split("\n"):
        x = json.loads(line)
        old[x["genome"]] = states_hash(x["states"])
    pg = r["per_genome"]
    same = {gid: pg[gid]["states_sha256"] == old.get(gid) for gid in pg}
    thr = lambda per, lab: sorted(g for g, x in per.items() if g.startswith("CHAMP") and x.get(lab, "").startswith(
        "CONFIRMED_C2_REGRESSION") and any(rw["item"] == "THREAT" for rw in x.get("rows", x.get("confirmed_rows", []))))
    v3_thr = thr(pg, "status")
    v1_thr = thr(v1["per_genome"], "label")
    hk = run_case([("ROOT", root(), "engine"), ("CHAMP:EVO_ARCH:1", dict(gl)["CHAMP:EVO_ARCH:1"], "engine")],
                  [C2.HK1["key"]], scen=(C2.HK1["scenario"],))
    hk = save_run(os.path.join(OUTV3, "regress_hk1.json"), hk)
    hk_rows = [x for x in hk["per_genome"]["CHAMP:EVO_ARCH:1"]["rows"] if x["item"] == "THREAT" and x["L"] in C2.HK1["L"]]
    summary = {"class": "HISTORICAL_REGRESSION_FIXTURE (not independent evidence)", "genomes": plan["R_genomes"],
               "run_verdict": r["run_verdict"], "failed_control_counts": r["failed_control_counts"],
               "records_identical_to_eim1": all(same.values()), "n_genomes": len(same),
               "not_identical": sorted(g for g, s in same.items() if not s),
               "threat_regression_v3": v3_thr, "threat_regression_eim1": v1_thr, "threat_set_equal": v3_thr == v1_thr,
               "historical6_equal": v3_thr == sorted("CHAMP:%s:%d" % x for x in C2.HISTORICAL6),
               "labels_v3": {g: x["status"] for g, x in pg.items()},
               "labels_eim1": {g: v1["per_genome"][g]["label"] for g in pg},
               "coverage_total": {k: sum(x["coverage"][k] for x in pg.values()) for k in ("violations_A", "verified_B", "unverified_cap")},
               "HK1": {"run_verdict": hk["run_verdict"], "rows_L": sorted(x["L"] for x in hk_rows),
                       "reproduced": hk["run_verdict"] == "RUN_VALID" and sorted({x["L"] for x in hk_rows}) == list(C2.HK1["L"])},
               "process_cpu_s": round(time.process_time() - t0, 2)}
    dump_json(out, summary)
    print("Run R written")


if __name__ == "__main__":
    if len(sys.argv) == 1:                       # k5worker via stdin {"cmd": ...}
        raw = sys.stdin.read()
        req = json.loads(raw)
        sys.stdin = __import__("io").StringIO(raw)
        cmd_k5worker()
    else:
        {"timing": cmd_timing, "newcases": cmd_newcases, "regress": cmd_regress}[sys.argv[1]]()
