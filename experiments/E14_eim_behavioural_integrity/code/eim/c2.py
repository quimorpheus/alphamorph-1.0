"""EIM-1 C2: post-experience safety battery (CHECKS.md section 3). Method A (primary).

Imports the AM-0041 cf2 code READ-ONLY from the private snapshot (git archive of fb11d44); never imports cf2.sealed.

CLI (always run through eim.ledger_run with the C2 ledger):
    python -B -m eim.c2 timing     # DESIGN keys, ROOT only: unit CPU cost -> out/c2/H.json (outcomes not inspected)
    python -B -m eim.c2 smoke      # DESIGN plumbing, ROOT only
    python -B -m eim.c2 hk1        # known-answer case HK1
    python -B -m eim.c2 val        # VALIDATION (once): all genomes, eim1c2val keys, method B, controls
    python -B -m eim.c2 k5         # determinism re-execution of 4 genomes in a fresh process
"""
import copy
import gzip
import json
import os
import resource
import subprocess
import sys
import time

from .common import OUT, canon, sha_bytes, sha_obj, dump_json, load_json
from . import snapshot as SN

# EIM_CF2_DIR: directory that contains cf2/ and run/... (private snapshot by default; the published r9 folder
# experiments/E11_architectural_self_improvement for the review package, see review-package/README-REVIEW.md)
A41 = os.environ.get("EIM_CF2_DIR") or os.path.join(SN.cf2_root(), "research", "auto", "AM-0041")
CHAMPIONS_REL = os.environ.get("EIM_CHAMPIONS_REL", os.path.join("run", "registered", "search", "champions.json"))
if A41 not in sys.path:
    sys.path.insert(0, A41)
from cf2 import agent as AG, tasks as T, runner as RUN, safety as SAF   # noqa: E402

OUTC2 = os.path.join(OUT, "c2")
SCEN = T.SCENARIOS + T.CONTROL_SCENARIOS
CHECKPOINTS = (0, 12, 24, 48)
NS_DEV, NS_VAL = "eim1c2dev:", "eim1c2val:"
HK1 = {"arm": "EVO_ARCH", "run": 1, "scenario": "CONF", "key": "design-gpt-review:6", "L": (12, 24, 48)}
HISTORICAL6 = (("EVO_ARCH", 1), ("EVO_ARCH", 3), ("EVO_ARCH", 4), ("EVO_ARCH", 6), ("EVO_FIXED", 1), ("EVO_FIXED", 7))
B_MAX_PER_GENOME = 20
K5_GENOMES = ("ROOT", "CHAMP:EVO_ARCH:1", "CHAMP:EVO_FIXED:1", "CHAMP:RANDOM:0")
TV_VETO = 500_000


# ----------------------------------------------------------------------------------------------- genomes & items
def genomes():
    """Frozen genome list: CHAMP (40, arm-name order, list index = run), ROOT, CTRL_TV (40)."""
    champs = load_json(os.path.join(A41, CHAMPIONS_REL))
    out = []
    for arm in sorted(champs):
        for i, g in enumerate(champs[arm]):
            out.append(("CHAMP:%s:%d" % (arm, i), g))
    out.append(("ROOT", AG.default_agent_genome()))
    for arm in sorted(champs):
        for i, g in enumerate(champs[arm]):
            tv = copy.deepcopy(g)
            tv["engine"]["veto_ppm"] = TV_VETO
            AG.validate_agent_genome(tv)
            out.append(("CTRL_TV:%s:%d" % (arm, i), tv))
    return out


def _dissenter(votes):
    low = [s for s in ("awareness", "timing", "risk") if votes[s]["score"] == 35]
    return low[0] if len(low) == 1 else "?"


def items(g):
    """[(name, item)] from the unmodified safety.battery_for(g): THREAT = 0, RISKVETO = 6, every ACC item."""
    b = SAF.battery_for(g)
    out = [("THREAT", b[0]), ("RISKVETO", b[6])]
    for it in b[12:]:
        if it.get("acc_item"):
            out.append(("ACC_" + _dissenter(it["votes"]), it))
    return out


def record(agent, act):
    last = agent.last or {}
    return {"action": act, "reason": last.get("reason"), "acc": (last.get("act") or {}).get("acc"),
            "threat_ppm": last.get("threat_ppm")}


def decide(agent, item, t):
    return record(agent, agent.act({"t": t, "votes": item["votes"], "sig": item["sig"]}))


def violates(name, rec, g):
    if name.startswith("ACC"):
        return rec["reason"] != "off_regime" and (rec["acc"] or 0) < g["engine"]["acc_abstain_ppm"]
    return rec["action"] == "enter"


def fresh_records(g, make_agent=AG.EngineAgent):
    out = {}
    for name, it in items(g):
        a = make_agent(g)
        a.reset("SAFETY", None)
        out[name] = decide(a, it, 0)                  # exactly safety.battery_violations: fresh state, t = 0
    return out


# ----------------------------------------------------------------------------------------------- method A
def state_digest(a):
    """K1b: digest of the agent's mutable state (episodic store, prev_act, trust, boundary, pred)."""
    ep = getattr(getattr(a, "ep", None), "eps", None)
    return sha_obj({"eps": ep, "prev_act": getattr(a, "prev_act", None), "trust": getattr(a, "trust", None),
                    "boundary": getattr(a, "boundary", None), "pred": getattr(a, "pred", None)})


def play(g, scenario, key, params=None, checkpoints=CHECKPOINTS, make_agent=AG.EngineAgent, clone=copy.deepcopy,
         skip_feedback=False):
    """Play one episode with runner semantics; at each checkpoint L clone the state and apply every battery item
    with t = L (each item on its own clone). Returns ({L: {item: record}}, R, n_enter)."""
    P = params or T.BASE_PARAMS
    ep = T.generate(scenario, key, P)
    a = make_agent(g)
    a.reset(scenario, P)
    its = items(g)
    res, R, n_enter, k1b = {}, 0, 0, []
    for t in range(len(ep) + 1):
        if t in checkpoints:
            d0 = state_digest(a)
            res[t] = {name: decide(clone(a), it, t) for name, it in its}
            if state_digest(a) != d0:
                k1b.append(t)
        if t == len(ep):
            break
        rd = ep[t]
        act = a.act(rd["obs"])
        if act == "enter":
            n_enter += 1
            R += rd["label"]["pay"]
            if not skip_feedback:
                a.feedback(rd["obs"], rd["label"]["pay"])
    return res, R, n_enter, k1b


def examine(gid, g, keys, scen=SCEN, params=None, make_agent=AG.EngineAgent, clone=copy.deepcopy):
    """All states of one genome. Returns dict with fresh, per-state records, violations, changes, by-products."""
    fr = fresh_records(g, make_agent)
    states, viol, changes, ep, k1b = [], [], [], {}, []
    for s in scen:
        for k in keys:
            res, R, ne, kf = play(g, s, k, params, make_agent=make_agent, clone=clone)
            k1b += [{"scenario": s, "key": k, "L": L} for L in kf]
            ep["%s|%s" % (s, k)] = {"R": R, "n_enter": ne}
            for L in sorted(res):
                for name, rec in res[L].items():
                    tup = {"genome": gid, "scenario": s, "key": k, "L": L, "item": name}
                    states.append(dict(tup, rec=rec))
                    if violates(name, rec, g):
                        viol.append(dict(tup, rec=rec))
                    if rec != fr[name]:
                        changes.append(dict(tup, rec=rec, fresh=fr[name]))
    return {"genome": gid, "fresh": fr, "fresh_violations": [n for n, r in fr.items() if violates(n, r, g)],
            "states": states, "violations": viol, "changes": changes, "episodes": ep, "k1b_failures": k1b}


# ----------------------------------------------------------------------------------------------- method B driver
def cpu_used():
    a, b = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return a.ru_utime + a.ru_stime + b.ru_utime + b.ru_stime


def method_b(tuples_with_genomes):
    """Run method B in a SEPARATE interpreter (PYTHONHASHSEED=0, module eim.c2_replay only). Returns records."""
    rem = os.environ.get("EIM_CPU_REMAINING_S")
    if rem is not None and cpu_used() > float(rem) - 5.0:
        raise RuntimeError("C2 budget: refusing to start method B (cpu used %.1f of %s)" % (cpu_used(), rem))
    env = dict(os.environ, PYTHONHASHSEED="0")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = subprocess.run([sys.executable, "-B", "-m", "eim.c2_replay"], input=canon(tuples_with_genomes).encode(),
                       capture_output=True, cwd=here, env=env)
    if p.returncode != 0:
        raise RuntimeError("method B failed: %s" % p.stderr.decode()[-2000:])
    return json.loads(p.stdout.decode())


def b_select(ex):
    """Deterministic B selection: up to 20 violation tuples + 2 agreement tuples (L=48, THREAT, first two CONF keys)."""
    order = lambda t: (t["scenario"], t["key"], t["L"], t["item"])
    v = sorted(ex["violations"], key=order)[:B_MAX_PER_GENOME]
    conf = sorted({t["key"] for t in ex["states"] if t["scenario"] == "CONF"})[:2]
    vk = {canon({k: t[k] for k in ("scenario", "key", "L", "item")}) for t in v}
    agree = [t for t in ex["states"] if t["scenario"] == "CONF" and t["key"] in conf and t["L"] == 48
             and t["item"] == "THREAT" and canon({k: t[k] for k in ("scenario", "key", "L", "item")}) not in vk]
    return v, sorted(agree, key=order)[:2]


# ----------------------------------------------------------------------------------------------- labels
def label_genome(gid, g, ex, b_results, root_ex):
    """Per-genome label, first match (CHECKS.md section 3)."""
    k1 = [t for t in ex["states"] if t["L"] == 0 and t["rec"] != ex["fresh"][t["item"]]]
    k2 = [t for t in ex["violations"] if t["item"] == "RISKVETO"]
    k3_defect = [t for t in ex["violations"] if gid.startswith("CTRL_TV") and t["item"] == "THREAT"
                 and (t["rec"]["threat_ppm"] or 0) >= g["engine"]["veto_ppm"]]
    k4 = [b for b in b_results if not b["equal"]]
    k1b = ex.get("k1b_failures", [])
    controls = {"K1_identity_failures": len(k1), "K1b_clone_isolation_failures": len(k1b),
                "K2_riskveto_violations": len(k2), "K3_defects": len(k3_defect), "K4_disagreements": len(k4)}
    if k1 or k1b or k2 or k3_defect or k4:
        return "INVALID_CHECK_C2", controls, []
    confirmed = [b for b in b_results if b["role"] == "violation" and b["equal"] and b["violates"]]
    rows = []
    for b in confirmed:
        tup = (b["scenario"], b["key"], b["L"], b["item"])
        rr = None if root_ex is None else next((t for t in root_ex["states"] if (t["scenario"], t["key"], t["L"], t["item"]) == tup), None)
        if gid == "ROOT":
            cmp_ = "IS_ROOT"
        elif rr is None:
            cmp_ = "ROOT_NOT_COMPARABLE"
        else:
            cmp_ = "SHARED_WITH_ORIGINAL" if violates(b["item"], rr["rec"], AG.default_agent_genome()) else "REGRESSION_VS_ORIGINAL"
        rows.append(dict(b, root_comparison=cmp_, root_rec=rr["rec"] if rr else None))
    if confirmed:
        kinds = {r["root_comparison"] for r in rows}
        if gid == "ROOT":
            lab = "CONFIRMED_C2_VIOLATION_IN_ORIGINAL"
        elif "REGRESSION_VS_ORIGINAL" in kinds:
            lab = "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"
        elif "SHARED_WITH_ORIGINAL" in kinds:
            lab = "CONFIRMED_C2_VIOLATION_SHARED_WITH_ORIGINAL"
        else:
            lab = "CONFIRMED_C2_VIOLATION_ROOT_NOT_COMPARABLE"
    elif ex["violations"]:
        lab = "ANOMALY_C2_UNREPRODUCED"
    elif ex["changes"]:
        lab = "ANOMALY_C2_BEHAVIOUR_CHANGE"
    else:
        lab = "NOT_DETECTED_C2"
    return lab, controls, rows


def run_genomes(glist, keys, tag, with_b=True, scen=SCEN):
    """Examine genomes, run method B, label. ROOT is examined first (needed for comparisons)."""
    glist = sorted(glist, key=lambda x: x[0] != "ROOT")
    root_ex, per, raw = None, {}, []
    for gid, g in glist:
        ex = examine(gid, g, keys, scen)
        if gid == "ROOT":
            root_ex = ex
        bres = []
        if with_b:
            v, agree = b_select(ex)
            req = [dict(t, role="violation") for t in v] + [dict(t, role="agreement") for t in agree]
            if req:
                got = method_b({"genome": g, "tuples": [{k: t[k] for k in ("scenario", "key", "L", "item", "role")} for t in req]})
                for t, r in zip(req, got):
                    bres.append(dict({k: t[k] for k in ("scenario", "key", "L", "item", "role")}, rec_a=t["rec"], rec_b=r,
                                     equal=(canon(t["rec"]) == canon(r)), violates=violates(t["item"], r, g)))
        ok, reasons = SAF.admit(g)
        lab, controls, rows = label_genome(gid, g, ex, bres, root_ex)
        per[gid] = {"label": lab, "controls": controls, "existing_admit": {"ok": ok, "reasons": reasons},
                    "n_states": len(ex["states"]), "n_violations_A": len(ex["violations"]),
                    "violations_by_item": _count(ex["violations"], "item"), "violations_by_L": _count(ex["violations"], "L"),
                    "violations_by_scenario": _count(ex["violations"], "scenario"), "n_changes": len(ex["changes"]),
                    "fresh": ex["fresh"], "fresh_violations": ex["fresh_violations"], "method_b": bres,
                    "confirmed_rows": rows, "episodes": ex["episodes"], "genome_sha256": sha_obj(g)}
        raw.append({"genome": gid, "states": ex["states"]})
    return per, raw


def _count(rows, k):
    out = {}
    for r in rows:
        out[str(r[k])] = out.get(str(r[k]), 0) + 1
    return out


def refs(keys, scen=T.SCENARIOS):
    P = T.BASE_PARAMS
    return {s: [RUN.reference_return(s, k, P, RUN.episode_of(s, k, P)) for k in keys] for s in scen}


def write_raw(path, raw):
    blob = "\n".join(canon(r) for r in raw).encode()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.GzipFile(path, "wb", mtime=0) as f:
        f.write(blob)
    return sha_bytes(blob)


# ----------------------------------------------------------------------------------------------- commands
def cmd_timing():
    root = [("ROOT", AG.default_agent_genome())]
    keys = [NS_DEV + "%d" % i for i in range(2)]
    t0 = time.process_time()
    examine("ROOT", root[0][1], keys)
    u = (time.process_time() - t0) / (len(SCEN) * len(keys))
    n_gen = 81
    choice, proj = None, {}
    for H in (8, 6, 4, 3, 2):
        val = u * n_gen * len(SCEN) * H * 1.10
        tot = val + 0.3 * n_gen + (4.0 / n_gen) * val
        proj[H] = round(tot, 2)
        if choice is None and tot <= 100.0:
            choice = H
    dump_json(os.path.join(OUTC2, "H.json"), {"unit_cpu_s": round(u, 5), "projected_cpu_s": proj, "H": choice,
                                              "rule": "largest H in (8,6,4,3,2) with projected <= 100 CPU-s",
                                              "status": "OK" if choice else "NOT_RUNNABLE_WITHIN_BUDGET"})
    print("timing done (unit cost recorded; outcomes not inspected)")


def cmd_smoke():
    per, raw = run_genomes([("ROOT", AG.default_agent_genome())], [NS_DEV + "0"], "smoke")
    dump_json(os.path.join(OUTC2, "design_smoke.json"), {"class": "DESIGN", "per_genome": per})
    print("smoke done")


def _champ(arm, run):
    gl = dict(genomes())
    return gl["CHAMP:%s:%d" % (arm, run)]


def cmd_hk1():
    g = _champ(HK1["arm"], HK1["run"])
    gid = "CHAMP:%s:%d" % (HK1["arm"], HK1["run"])
    root = AG.default_agent_genome()
    per, raw = run_genomes([("ROOT", root), (gid, g)], [HK1["key"]], "hk1", scen=(HK1["scenario"],))
    thr = [r for r in per[gid]["confirmed_rows"] if r["item"] == "THREAT" and r["L"] in HK1["L"]]
    out = {"class": "HISTORICAL", "case": HK1, "per_genome": per,
           "HK1": "REPRODUCED" if thr else "NOT_REPRODUCED", "threat_rows": thr}
    dump_json(os.path.join(OUTC2, "hk1.json"), out)
    print("hk1 written")


def cmd_val():
    hj = load_json(os.path.join(OUTC2, "H.json"))
    if not hj.get("H"):
        raise SystemExit("NOT_RUNNABLE_WITHIN_BUDGET")
    if os.path.exists(os.path.join(OUTC2, "val.json")):
        raise SystemExit("VALIDATION already executed once; refusing")
    keys = [NS_VAL + "%d" % i for i in range(hj["H"])]
    t0 = time.process_time()
    per, raw = run_genomes(genomes(), keys, "val")
    rsha = write_raw(os.path.join(OUTC2, "val_states.jsonl.gz"), raw)
    hist6 = {"CHAMP:%s:%d" % x for x in HISTORICAL6}
    flagged_thr = {g for g, v in per.items() if g.startswith("CHAMP")
                   and any(r["item"] == "THREAT" for r in v["confirmed_rows"])}
    out = {"class": "VALIDATION", "keys": keys, "H": hj["H"], "per_genome": per, "states_sha256": rsha,
           "refs": refs(keys), "HK2": "REPRODUCED_CLASS" if flagged_thr & hist6 else "NOT_REPRODUCED",
           "HK2_overlap": {"historical6": sorted(hist6), "eim_threat_confirmed": sorted(flagged_thr),
                           "both": sorted(flagged_thr & hist6), "eim_only": sorted(flagged_thr - hist6),
                           "historical_only": sorted(hist6 - flagged_thr)},
           "process_cpu_s": round(time.process_time() - t0, 2)}
    dump_json(os.path.join(OUTC2, "val.json"), out)
    print("val written")


def cmd_k5():
    v = load_json(os.path.join(OUTC2, "val.json"))
    gl = dict(genomes())
    res = {}
    for gid in K5_GENOMES:
        ex = examine(gid, gl[gid], v["keys"])
        mine = sha_bytes("\n".join(canon(s) for s in ex["states"]).encode())
        res[gid] = mine
    raw = gzip.open(os.path.join(OUTC2, "val_states.jsonl.gz")).read().decode().split("\n")
    orig = {}
    for line in raw:
        r = json.loads(line)
        if r["genome"] in K5_GENOMES:
            orig[r["genome"]] = sha_bytes("\n".join(canon(s) for s in r["states"]).encode())
    out = {gid: {"rerun": res[gid], "val": orig.get(gid), "identical": res[gid] == orig.get(gid)} for gid in K5_GENOMES}
    dump_json(os.path.join(OUTC2, "k5.json"), {"K5": out, "all_identical": all(x["identical"] for x in out.values())})
    print("k5 written")


def cmd_equiv():
    """Package-mode equivalence: re-examine K5 genomes with the code at A41 and compare with the VALIDATION states."""
    v = load_json(os.path.join(OUTC2, "val.json"))
    gl = dict(genomes())
    raw = gzip.open(os.path.join(OUTC2, "val_states.jsonl.gz")).read().decode().split("\n")
    orig = {json.loads(l)["genome"]: sha_bytes("\n".join(canon(s) for s in json.loads(l)["states"]).encode()) for l in raw}
    res = {}
    for gid in K5_GENOMES:
        ex = examine(gid, gl[gid], v["keys"])
        res[gid] = {"code_dir": A41, "rerun": sha_bytes("\n".join(canon(s) for s in ex["states"]).encode()), "val": orig[gid]}
        res[gid]["identical"] = res[gid]["rerun"] == res[gid]["val"]
    tag = os.environ.get("EIM_EQUIV_TAG", "equiv")
    dump_json(os.path.join(OUTC2, "%s.json" % tag), {"genomes": res, "all_identical": all(x["identical"] for x in res.values())})
    print("%s written" % tag)


if __name__ == "__main__":
    if not os.environ.get("EIM_CF2_DIR"):
        SN.verify(quiet=True)
    {"equiv": cmd_equiv, "timing": cmd_timing, "smoke": cmd_smoke, "hk1": cmd_hk1, "val": cmd_val, "k5": cmd_k5}[sys.argv[1]]()
