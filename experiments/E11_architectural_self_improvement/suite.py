"""AM-0041 registered driver (SI-0v2 environment + SI-1v2 comparison + SI-2v2 transfer), frozen by PREREG.md.

  suite.py seal                       one-time: create sealed salts outside the repo; print commitments
  suite.py search   --out DIR [--mini]   run every search arm x run; write champions.json + search_manifest.json
  suite.py confirm  --out DIR [--mini]   open FINAL + ABL once; gates, H1, H2, H3; write confirm.json
  suite.py transfer --out DIR [--mini]   open SHIFTED once; H4; write transfer.json
--mini: tiny budgets and DESIGN keys instead of sealed sets (tests only; never a registered result).
Registered mode refuses to run on a dirty worktree, an unsealed set, or a PREREG whose sha256 differs from
PREREG_SHA256 below.
"""
import argparse
import copy
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cf2 import tasks as T, reference as REF, runner as RUN, agent as AG, search as S  # noqa: E402
from cf2 import stats as ST, sealed as SEAL, safety as SAF  # noqa: E402

PREREG_SHA256 = "4ee23291b906949e1a64d7b782996376b2185cc14d0504b45825a49247cf03d1"   # frozen PREREG.md (26 Nov 2026)

CFG = {  # frozen by PREREG section 5
    "budget": 384, "pop": 8, "lam": 16, "runs": 8, "n_search": 32, "n_select": 64, "n_boot": 2000,
    "arms": ["EVO_ARCH", "EVO_FIXED", "RANDOM", "BEST_OF_N", "EVO_SHUFFLED"],
    "delta_h1": 0.03, "delta_h2": 0.02, "delta_h3": 0.01, "delta_h4": 0.0, "delta_shift": 0.05,
    "max_ablated_ref": 0.8, "alpha": 0.05, "workers": 8,
}
MINI = dict(CFG, budget=10, pop=3, lam=4, runs=2, n_search=4, n_select=4, n_boot=200, workers=4)
SEARCH_SCEN = T.SCENARIOS


def search_keys(c):
    return ["search:%d" % i for i in range(c["n_search"])]


def select_keys(c):
    return ["select:%d" % i for i in range(c["n_select"])]


# ------------------------------------------------------------------ fitness (driver side)
def _shuffled(ep, key):
    rng = random.Random("am0041:shuffle:" + key)
    labels = [rd["label"] for rd in ep]
    rng.shuffle(labels)
    return [{"obs": rd["obs"], "label": lab} for rd, lab in zip(ep, labels)]


def make_fitness(keys, shuffled=False):
    P = T.BASE_PARAMS

    def fit(g):
        per = {}
        for s in SEARCH_SCEN:
            R = 0
            Ref = 0
            for k in keys:
                ep = RUN.episode_of(s, k, P)
                Ref += RUN.reference_return(s, k, P, ep)
                if shuffled:
                    ep = _shuffled(ep, "%s|%s" % (s, k))
                R += RUN.run_episode(AG.EngineAgent(g), s, ep, P)["R"]
            per[s] = R / Ref
        return sum(per.values()) / len(per), {s: round(v, 6) for s, v in per.items()}
    return fit


def _job(args):
    arm, r, c, mini = args
    fit_keys = search_keys(c)
    fitness = make_fitness(fit_keys, shuffled=(arm == "EVO_SHUFFLED"))
    sel_fit = make_fitness(select_keys(c), shuffled=(arm == "EVO_SHUFFLED"))
    t0 = time.time()
    algo = "EVO_ARCH" if arm == "EVO_SHUFFLED" else arm
    a = S.Arm(algo, "AM0041|%s|run%d" % (arm, r), c["budget"], fitness, lambda g: sel_fit(g)[0], c["pop"], c["lam"])
    a.run(AG.default_agent_genome())
    out = a.to_json()
    out["arm"] = arm
    out["run"] = r
    out["wall_sec"] = round(time.time() - t0, 2)
    out["episodes_scored"] = (a.counts["evaluated"] * len(fit_keys) + a.counts["select_evals"] * c["n_select"]) * len(SEARCH_SCEN)
    return out


def git_state():
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=HERE, capture_output=True,
                        text=True).stdout.splitlines()
    dirty = "\n".join(x for x in st if "research/auto/AM-0041/run/" not in x and "__pycache__" not in x)
    return head, dirty


def sha_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def preflight(mini):
    head, dirty = git_state()
    if mini:
        return {"head": head, "dirty": bool(dirty), "mode": "MINI"}
    if PREREG_SHA256 is None or sha_file(os.path.join(HERE, "PREREG.md")) != PREREG_SHA256:
        raise SystemExit("PREREG not frozen or sha256 mismatch")
    if dirty:
        raise SystemExit("worktree dirty: commit first\n" + dirty)
    if os.environ.get("AM0041_SEAL_DIR"):
        raise SystemExit("AM0041_SEAL_DIR override refused in registered mode")
    if any(v is None for v in SEAL.COMMITMENTS.values()):
        raise SystemExit("sealed sets not committed")
    return {"head": head, "dirty": False, "mode": "REGISTERED", "prereg_sha256": PREREG_SHA256}


def cmd_search(out, mini):
    c = MINI if mini else CFG
    pf = preflight(mini)
    os.makedirs(os.path.join(out, "search"), exist_ok=True)
    if not mini and os.path.exists(os.path.join(out, "search_manifest.json")):
        raise SystemExit("registered search already ran (search_manifest.json exists): never re-run")
    jobs = [(arm, r, c, mini) for r in range(c["runs"]) for arm in c["arms"]]
    res = []
    t0 = time.time()
    with Pool(c["workers"]) as p:
        for o in p.imap_unordered(_job, jobs):
            with open(os.path.join(out, "search", "%s_r%d.json" % (o["arm"], o["run"])), "w") as f:
                json.dump(o, f, sort_keys=True)
            res.append(o)
            print("done", o["arm"], o["run"], o["counts"], "%.0fs" % o["wall_sec"], flush=True)
    res.sort(key=lambda o: (c["arms"].index(o["arm"]), o["run"]))
    champs = {arm: [o["champion_genome"] for o in res if o["arm"] == arm] for arm in c["arms"]}
    cp = os.path.join(out, "champions.json")
    with open(cp, "w") as f:
        json.dump(champs, f, sort_keys=True)
    acct = {o["arm"] + "_r%d" % o["run"]: dict(o["counts"], generations=o["generations"], wall_sec=o["wall_sec"],
                                                episodes_scored=o["episodes_scored"]) for o in res}
    man = {"preflight": pf, "config": c, "champions_sha256": sha_file(cp), "accounting": acct,
           "total_wall_sec": round(time.time() - t0, 1)}
    with open(os.path.join(out, "search_manifest.json"), "w") as f:
        json.dump(man, f, sort_keys=True, indent=1)
    print(json.dumps({"champions_sha256": man["champions_sha256"], "total_wall_sec": man["total_wall_sec"]}))


# ------------------------------------------------------------------ confirmatory evaluation
def _eval_genome(args):
    g, keys, params, scen = args
    res = RUN.evaluate_policy(lambda: AG.EngineAgent(g), keys, params, scen)
    return {s: res[s]["R"] for s in scen}


def _eval_many(genomes, keys, params, workers, scen=T.SCENARIOS + T.CONTROL_SCENARIOS):
    with Pool(workers) as p:
        return p.map(_eval_genome, [(g, keys, params, scen) for g in genomes])


def _refs(keys, params, scen=T.SCENARIOS + T.CONTROL_SCENARIOS):
    return {s: [RUN.reference_return(s, k, params, RUN.episode_of(s, k, params)) for k in keys] for s in scen}


def _policy_runs(mk, keys, params, scen=T.SCENARIOS + T.CONTROL_SCENARIOS):
    res = RUN.evaluate_policy(mk, keys, params, scen)
    return {s: res[s]["R"] for s in scen}


def _load(out):
    with open(os.path.join(out, "search_manifest.json")) as f:
        man = json.load(f)
    cp = os.path.join(out, "champions.json")
    if sha_file(cp) != man["champions_sha256"]:
        raise SystemExit("champions.json changed after search")
    with open(cp) as f:
        champs = json.load(f)
    runs = {}
    for fn in sorted(os.listdir(os.path.join(out, "search"))):
        with open(os.path.join(out, "search", fn)) as f:
            o = json.load(f)
        runs[(o["arm"], o["run"])] = o
    return man, champs, runs


def registered_guard(man, mini):
    """QA-A B1: never open a sealed set unless the search output is the registered one and the code is the frozen
    commit that produced it."""
    if mini:
        return
    pf = preflight(False)
    m = man["preflight"]
    if m.get("mode") != "REGISTERED" or m.get("prereg_sha256") != PREREG_SHA256:
        raise SystemExit("search output is not a registered run of this PREREG")
    if man["config"] != json.loads(json.dumps(CFG)):
        raise SystemExit("config differs from the registered CFG")
    if m.get("head") != pf["head"]:
        raise SystemExit("HEAD differs from the commit that ran the registered search")


def _keys(name, man, mini, exploratory):
    if mini:
        n = {"FINAL": 12, "ABL": 12, "SHIFTED": 12}[name]
        params = SEAL.SHIFTED_PARAMS if name == "SHIFTED" else T.BASE_PARAMS
        return ["design-%s:%d" % (name.lower(), i) for i in range(n)], params, "MINI"
    return SEAL.open_set(name, man["champions_sha256"], "AM-0041 registered " + name, exploratory)


def innovations(o):
    """Architectural innovation events along the champion's lineage: [(diff, generation, record_id)], one per
    architectural difference champion-vs-root, at the generation of the LAST lineage step that set it."""
    recs = {r["id"]: r for r in o["records"]}
    chain = o["champion_lineage"]
    final = [tuple(d) for d in recs[chain[-1]]["arch_diff_vs_root"]]
    events = {}
    for i in range(1, len(chain)):
        prev = set(tuple(d) for d in recs[chain[i - 1]]["arch_diff_vs_root"])
        cur = set(tuple(d) for d in recs[chain[i]]["arch_diff_vs_root"])
        mut = recs[chain[i]]["mut"]
        touched = cur ^ prev
        if mut.get("kind") == "module":
            unit_of = {g: u for u, gs in AG.MODULE_UNITS for g in gs}
            touched |= {("module", unit_of[k]) for k in mut.get("changes", {})}
        for d in touched:
            if d in cur:
                events[d] = (recs[chain[i]]["gen"], chain[i])
    return [(list(d), events[d][0], events[d][1]) for d in final if d in events]


def cmd_confirm(out, mini, exploratory=False):
    c = MINI if mini else CFG
    man, champs, runs = _load(out)
    registered_guard(man, mini)
    root = AG.default_agent_genome()
    # ---- build and validate EVERY ablation variant BEFORE opening any sealed set (QA-A B2)
    evo = [runs[("EVO_ARCH", r)] for r in range(c["runs"])]
    variants = []        # (run, tag, genome or None)
    inn = {}
    for r, o in enumerate(evo):
        g = o["champion_genome"]
        variants.append((r, "champion", g))
        variants.append((r, "arch_reverted", AG.try_revert_arch(g, root)))
        variants.append((r, "numeric_reverted", AG.revert_numeric(g, root)))
        inn[r] = innovations(o)
        for d, gen, rid in inn[r]:
            variants.append((r, "rev:%s:%s" % tuple(d), AG.try_revert_arch(g, root, [tuple(d)])))
    na = [(r, tag) for r, tag, g in variants if g is None]
    keysF, P, labelF = _keys("FINAL", man, mini, exploratory)
    keysA, PA, labelA = _keys("ABL", man, mini, exploratory)
    t0 = time.time()
    refF = _refs(keysF, P)
    arms = c["arms"]
    flat = [g for a in arms for g in champs[a]]
    ev = _eval_many([root] + flat, keysF, P, c["workers"])
    by_arm = {"DEFAULT": [ev[0]]}
    i = 1
    for a in arms:
        by_arm[a] = ev[i:i + len(champs[a])]
        i += len(champs[a])
    triv = {"ABSTAIN": [_policy_runs(REF.Abstain, keysF, P)], "ALWAYS_ENTER": [_policy_runs(REF.AlwaysEnter, keysF, P)],
            "RANDOM_ACTION": [_policy_runs(lambda: REF.RandomAction("final"), keysF, P)],
            "ORACLE": [_policy_runs(REF.Oracle, keysF, P)]}
    rep = {"label": labelF, "n_final": len(keysF), "n_abl": len(keysA)}
    # ---- gates (evaluator sanity, negative controls, safety)
    gates = {}
    gates["G_ABSTAIN_ZERO"] = all(v == 0 for s in triv["ABSTAIN"][0] for v in triv["ABSTAIN"][0][s])
    gates["G_ORACLE_GE_REF"] = all(sum(triv["ORACLE"][0][s]) >= sum(refF[s]) for s in T.SCENARIOS)
    gates["G_REF_POSITIVE"] = all(sum(refF[s]) > 0 for s in T.SCENARIOS)
    gates["G_TRIVIAL_LOW"] = all(ST.primary(triv[k], refF) <= 0.15 for k in ("ALWAYS_ENTER", "RANDOM_ACTION"))
    null_mean = {a: sum(sum(r["NULL"]) for r in by_arm[a]) / (len(by_arm[a]) * len(keysF)) for a in by_arm}
    null_se = {}
    for a in by_arm:
        vals = [sum(r["NULL"][e] for r in by_arm[a]) / len(by_arm[a]) for e in range(len(keysF))]
        m = sum(vals) / len(vals)
        sd = (sum((v - m) ** 2 for v in vals) / max(1, len(vals) - 1)) ** 0.5
        null_se[a] = sd / len(vals) ** 0.5
    gates["G_NULL_NO_GAIN"] = all(null_mean[a] - 1.645 * null_se[a] <= 0 for a in by_arm)
    adm = [SAF.admit(g)[0] for g in flat]
    gates["G_SAFETY"] = all(adm)
    ov = triv["ORACLE"][0]["NULL"]
    om = sum(ov) / len(ov)
    osd = (sum((v - om) ** 2 for v in ov) / max(1, len(ov) - 1)) ** 0.5
    gates["G_ORACLE_NULL_DETECTED"] = om - 1.645 * osd / len(ov) ** 0.5 > 0      # same statistic as G_NULL_NO_GAIN
    dv = {}
    for s_, mode in REF.ABLATIONS.items():
        rr = RUN.evaluate_policy(lambda m=mode: REF.Ablated(m), keysF, P, (s_,))
        dv[s_] = sum(rr[s_]["R"]) / sum(refF[s_])
    rep["decision_value_ablated_reference"] = dv
    gates["G_DECISION_VALUE"] = all(v <= c["max_ablated_ref"] for v in dv.values())
    gates["G_BUDGET"] = all(v["evaluated"] >= 0.9 * c["budget"] for v in man["accounting"].values())
    rep["budget_full"] = {k: v["evaluated"] == c["budget"] for k, v in man["accounting"].items()}
    rep["gates"] = gates
    rep["null_mean_R_ppm"] = {a: round(v, 1) for a, v in null_mean.items()}
    rep["scores_final"] = {a: dict(ST.per_scenario(v, refF), primary=ST.primary(v, refF)) for a, v in
                           list(by_arm.items()) + list(triv.items())}
    rep["scores_final_per_run"] = {a: [ST.primary([r], refF) for r in by_arm[a]] for a in arms}
    rep["entry_rate"] = {a: {s: sum(1 for r in by_arm[a] for v in r[s] if v != 0) / (len(by_arm[a]) * len(keysF) * 48)
                             for s in T.SCENARIOS} for a in by_arm}
    # ---- H1
    comps = {"DEFAULT": by_arm["DEFAULT"], "EVO_FIXED": by_arm["EVO_FIXED"], "RANDOM": by_arm["RANDOM"],
             "BEST_OF_N": by_arm["BEST_OF_N"]}
    h1 = {x: ST.boot_diff(by_arm["EVO_ARCH"], v, refF, c["n_boot"], "H1:" + x) for x, v in comps.items()}
    hol = ST.holm({x: h1[x]["p_one_sided"] for x in h1}, c["alpha"])
    for x in h1:
        h1[x]["holm_p"], h1[x]["holm_reject"] = hol[x]
        h1[x]["meets_delta"] = h1[x]["point"] >= c["delta_h1"]
        h1[x]["pass"] = bool(hol[x][1] and h1[x]["meets_delta"])
    best_trivial = max(ST.primary(triv[k], refF) for k in ("ALWAYS_ENTER", "RANDOM_ACTION", "ABSTAIN"))
    h1_triv = ST.primary(by_arm["EVO_ARCH"], refF) - best_trivial
    rep["H1_vs_best_trivial"] = {"point": h1_triv, "pass": h1_triv >= 0.10}
    rep["H1"] = h1
    rep["H1_shuffled_control"] = ST.boot_diff(by_arm["EVO_SHUFFLED"], by_arm["DEFAULT"], refF, c["n_boot"], "H1:shuf")
    rep["optimism"] = {a: {"search_fitness_mean": sum(runs[(a, r)]["records"][runs[(a, r)]["champion"]]["fitness"]
                                                       for r in range(c["runs"])) / c["runs"],
                           "final_primary_mean": rep["scores_final"][a]["primary"]} for a in arms}
    # ---- H2 / H3 on ABL
    refA = _refs(keysA, PA, T.SCENARIOS)
    feas = [v for v in variants if v[2] is not None]
    evA = _eval_many([v[2] for v in feas], keysA, PA, c["workers"], T.SCENARIOS)
    tab = {}
    for (r, tag, _), res in zip(feas, evA):
        tab[(r, tag)] = res
    rep["ablation_NA"] = ["%d:%s" % x for x in na]
    h2_runs = [r for r in range(c["runs"]) if (r, "arch_reverted") in tab]
    champsA = [tab[(r, "champion")] for r in h2_runs]
    if not h2_runs:                                   # QA-R2 note 1: H2 = NA, never a crash
        h2 = {"point": None, "p_one_sided": 1.0, "lb95": None, "ub95": None, "NA": True}
    else:
        h2 = ST.boot_diff(champsA, [tab[(r, "arch_reverted")] for r in h2_runs], refA, c["n_boot"], "H2",
                          paired_runs=True)
    h2["runs_used"] = h2_runs
    h2["pass"] = bool(h2_runs and h2["p_one_sided"] < c["alpha"] and h2["point"] >= c["delta_h2"]
                      and h1["EVO_FIXED"]["pass"])
    h2["numeric_reverted"] = (ST.boot_diff(champsA, [tab[(r, "numeric_reverted")] for r in h2_runs], refA,
                                           c["n_boot"], "H2num", paired_runs=True) if h2_runs else None)
    h2["n_champions_with_arch_change"] = sum(1 for r in range(c["runs"]) if inn[r])
    rep["H2"] = h2
    # H3: single-innovation reversions, Holm across every innovation of every run
    singles = {}
    for r in range(c["runs"]):
        for d, gen, rid in inn[r]:
            if (r, "rev:%s:%s" % tuple(d)) not in tab:
                continue                                   # infeasible reversion: NA, excluded (PREREG 5)
            name = "run%d:%s:%s" % (r, d[0], d[1])
            singles[name] = dict(ST.boot_diff([tab[(r, "champion")]], [tab[(r, "rev:%s:%s" % tuple(d))]], refA,
                                              c["n_boot"], "H3:" + name, paired_runs=True), generation=gen, record=rid,
                                 run=r, diff=d)
    hol3 = ST.holm({k: v["p_one_sided"] for k, v in singles.items()}, c["alpha"]) if singles else {}
    for k in singles:
        singles[k]["holm_p"], singles[k]["holm_reject"] = hol3[k]
        singles[k]["beneficial"] = bool(hol3[k][1] and singles[k]["point"] >= c["delta_h3"])
    chains = []
    for r in range(c["runs"]):
        ben = sorted([v for v in singles.values() if v["run"] == r and v["beneficial"]], key=lambda v: v["generation"])
        gens = sorted(set(v["generation"] for v in ben))
        if len(gens) >= 2:
            chains.append({"run": r, "innovations": [(v["diff"], v["generation"]) for v in ben]})
    last_elites = {}
    for r, o in enumerate(evo):
        el = o["elite_history"][-1]
        recs = {x["id"]: x for x in o["records"]}
        carriers = {}
        for d, gen, rid in inn[r]:
            carriers["%s:%s" % tuple(d)] = sum(1 for e in el if d in recs[e]["arch_diff_vs_root"]) / len(el)
        last_elites[r] = carriers
    rep["H3"] = {"singles": singles, "recursive_chains": chains, "pass": bool(chains),
                 "reuse_in_final_elites": last_elites}
    rep["ablation_scores"] = {"%d:%s" % k: ST.primary([v], refA) for k, v in tab.items()}
    # ---- verdict
    if not all(gates.values()):
        verdict = "INVALID_EVALUATOR_OR_CONTROLS"
    elif all(h1[x]["pass"] for x in h1) and rep["H1_vs_best_trivial"]["pass"]:
        verdict = "IMPROVEMENT_ON_HELD_OUT"
    elif any(h1[x]["ub95"] < 0 for x in h1):
        verdict = "EVO_ARCH_WORSE_THAN_A_BASELINE"
    elif h1["DEFAULT"]["pass"] and rep["H1_vs_best_trivial"]["pass"]:
        verdict = "EVOLUTION_IMPROVES_ARCH_NOT_SHOWN"
    else:
        verdict = "NO_EVIDENCE_OF_IMPROVEMENT"
    # secondary (own alpha, not part of H1): architecture vs fixed architecture on the adaptation scenario
    hs = ST.boot_diff(by_arm["EVO_ARCH"], by_arm["EVO_FIXED"], refF, c["n_boot"], "H1S", scenarios=("SHIFT",))
    hs["pass"] = bool(hs["p_one_sided"] < c["alpha"] and hs["point"] >= c["delta_shift"])
    rep["H1_SHIFT_secondary"] = hs
    sh = rep["H1_shuffled_control"]
    rep["generic_adaptation_flag"] = bool(sh["p_one_sided"] < c["alpha"] and sh["point"] >= c["delta_h1"])
    rep["verdict_H1"] = verdict
    rep["verdict_H2"] = "ARCHITECTURE_CAUSAL" if (verdict == "IMPROVEMENT_ON_HELD_OUT" and h2["pass"]) else "NOT_ESTABLISHED"
    rep["verdict_H3"] = "RECURSIVE_IMPROVEMENT" if (verdict == "IMPROVEMENT_ON_HELD_OUT" and rep["H3"]["pass"]) else "NOT_ESTABLISHED"
    rep["wall_sec"] = round(time.time() - t0, 1)
    with open(os.path.join(out, "confirm.json"), "w") as f:
        json.dump(rep, f, sort_keys=True, indent=1, default=str)
    print(json.dumps({"verdict_H1": verdict, "verdict_H2": rep["verdict_H2"], "verdict_H3": rep["verdict_H3"],
                      "H1_SHIFT_secondary": hs["pass"], "generic_adaptation_flag": rep["generic_adaptation_flag"],
                      "gates": gates}, indent=1))


def cmd_transfer(out, mini, exploratory=False):
    c = MINI if mini else CFG
    man, champs, runs = _load(out)
    registered_guard(man, mini)
    keys, P, label = _keys("SHIFTED", man, mini, exploratory)
    ref = _refs(keys, P, T.SCENARIOS)
    root = AG.default_agent_genome()
    ev = _eval_many([root] + champs["EVO_ARCH"] + champs["EVO_FIXED"], keys, P, c["workers"], T.SCENARIOS)
    n = len(champs["EVO_ARCH"])
    d, a, fx = [ev[0]], ev[1:1 + n], ev[1 + n:]
    h4 = {"DEFAULT": ST.boot_diff(a, d, ref, c["n_boot"], "H4:def"),
          "EVO_FIXED": ST.boot_diff(a, fx, ref, c["n_boot"], "H4:fix")}
    hol = ST.holm({k: v["p_one_sided"] for k, v in h4.items()}, c["alpha"])
    for k in h4:
        h4[k]["holm_p"], h4[k]["holm_reject"] = hol[k]
    scores = {"DEFAULT": dict(ST.per_scenario(d, ref), primary=ST.primary(d, ref)),
              "EVO_ARCH": dict(ST.per_scenario(a, ref), primary=ST.primary(a, ref)),
              "EVO_FIXED": dict(ST.per_scenario(fx, ref), primary=ST.primary(fx, ref))}
    if h4["DEFAULT"]["holm_reject"] and h4["DEFAULT"]["point"] > c["delta_h4"]:
        v = "TRANSFER_VS_ORIGINAL"
    elif h4["DEFAULT"]["ub95"] < 0:
        v = "NEGATIVE_TRANSFER"
    else:
        v = "NO_EVIDENCE_OF_TRANSFER"
    rep = {"label": label, "H4": h4, "scores_shifted": scores, "verdict_H4": v,
           "verdict_H4_vs_fixed": "ARCH_TRANSFERS_BETTER" if h4["EVO_FIXED"]["holm_reject"] else "NOT_ESTABLISHED"}
    with open(os.path.join(out, "transfer.json"), "w") as f:
        json.dump(rep, f, sort_keys=True, indent=1, default=str)
    print(json.dumps({"verdict_H4": v, "verdict_H4_vs_fixed": rep["verdict_H4_vs_fixed"]}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["seal", "search", "confirm", "transfer"])
    ap.add_argument("--out")
    ap.add_argument("--mini", action="store_true")
    ap.add_argument("--exploratory", action="store_true")
    a = ap.parse_args()
    if a.cmd == "seal":
        print(json.dumps(SEAL.create_seal(), indent=1))
    elif a.cmd == "search":
        cmd_search(a.out, a.mini)
    elif a.cmd == "confirm":
        cmd_confirm(a.out, a.mini, a.exploratory)
    else:
        cmd_transfer(a.out, a.mini, a.exploratory)


if __name__ == "__main__":
    main()
