"""ACRA-2 power pilot + economic-information adequacy (NON-REGISTERED; design-pilot* keys only).
Pre-declared: research/design/ACRA-2/PILOT-DECLARATION.md (committed before any pilot number existed).

  python research/acra2/tools/pilot.py search    OUT [--workers N]   6 arms x R=3 runs x 2 regimes, full CFG
  python research/acra2/tools/pilot.py confirm   OUT [--workers N]   champions on design-pilot-confirm keys
  python research/acra2/tools/pilot.py adequacy  OUT [--workers N]   reference ablations on the declared cells
  python research/acra2/tools/pilot.py use       OUT [--workers N]   HARD brain champions on the HARD shift cells
  python research/acra2/tools/pilot.py analyze   OUT                 -> OUT/analysis.json (pure, from the files)
Run under cpu_budget_guard + cb2.supervisor."""
import argparse
import glob
import json
import math
import os
import pickle
import random
import statistics
import sys
import time
from multiprocessing import Pool

sys.path[:0] = ["experiments/E13_economic_perception_exploratory/acra2", "."]
from cb2 import evalr as EV          # noqa: E402
from cb2 import ref_ablate as RA     # noqa: E402
from cb2 import reference as REF     # noqa: E402
from cb2 import search as S          # noqa: E402
from cb2 import supervisor as SV     # noqa: E402
from cb2 import tasks as T           # noqa: E402

NS = "design-pilot"
ARMS = ("E1", "E3", "E2", "D_BLIND", "C2", "C4")
PERCEIVING = ("E1", "E3", "E2")
RUNS = 3
REGIMES = ("HARD", "CARRY")
CONFIRM_UNITS = {"HARD": 96, "CARRY": 16}
ADEQ_UNITS = {"HARD": 48, "CARRY": 8}
CONTRASTS = (("H2a", "E2", "E1"), ("H2b", "E2", "E3"))
DELTA_MIN, DELTA_EQ, TAU = 0.03, 0.02, 0.03
FAMILY, ALPHA, POWER = 6, 0.05, 0.80
N_STUDY, N_MAX = 12, 24
BOOT, SEED = 2000, 20261129

SHIFTS = {      # HARD only; design values declared in PILOT-DECLARATION.md section 3
    "S1_price_x2": dict(price_factor=(2, 1)),
    "S2_inversion": dict(price_override={"timing": 16, "awareness": 80}),
    "S3_timing_shock": dict(price_shock={"spec": "timing", "factor": 3, "t_lo": 10, "t_hi": 30}),
    "S4_timing_outage": dict(outage={"spec": "timing", "t_lo": 16, "t_hi": 32}),
    "S5_awareness_intermittent": dict(intermittent={"awareness": 0.3}),
    "S6_budget_x0.5": dict(budget_factor=(1, 2)),
    "S7_budget_x1.5": dict(budget_factor=(3, 2)),
}


def cells():
    """[(cell_name, regime, params_of or None)]: base HARD, base CARRY, HARD shifts."""
    out = [("BASE", "HARD", None), ("BASE", "CARRY", None)]
    for name, h in sorted(SHIFTS.items()):
        out.append((name, "HARD", (lambda hh: (lambda s: T.shifted(T.BASE_PARAMS[s], **hh)))(h)))
    return out


def keys_for(kind, regime, n):
    ks = ["%s-%s-%s-%d" % (NS, kind, regime.lower(), i) for i in range(n)]
    EV.check_design_keys(ks)
    return ks


# ------------------------------------------------------------------ jobs
def _search_job(args):
    arm, run, regime, outdir = args
    c0, t0 = time.process_time(), time.time()
    out = S.run_arm(arm, run, regime, S.CFG, NS)
    out.update(cpu_s=round(time.process_time() - c0, 2), wall_s=round(time.time() - t0, 2))
    SV.write_atomic(os.path.join(outdir, "search", "%s_%s_r%d.json" % (regime, arm, run)), out)
    return arm, regime, run, out["cpu_s"]


def _eval_job(args):
    tag, arm, run, regime, blob, keys, cell = args
    genome = pickle.loads(blob)
    c0 = time.process_time()
    po = params_of(cell) if cell is not None else None
    res = EV.evaluate(S.policy_maker(arm, genome), keys, regime, params_of=po)
    rec = {"tag": tag, "arm": arm, "run": run, "regime": regime, "cell": cell or "BASE",
           "R": {s: res[s]["R"] for s in EV.SCEN}, "Ref": {s: res[s]["Ref"] for s in EV.SCEN},
           "success": {s: [m["success"] for m in res[s]["m"]] for s in EV.SCEN},
           "wrong": {s: [m["wrong"] for m in res[s]["m"]] for s in EV.SCEN},
           "spent": {s: [m["spent"] for m in res[s]["m"]] for s in EV.SCEN},
           "primary": EV.normalised(res)["primary"], "cpu_s": round(time.process_time() - c0, 2)}
    EV.clear_caches()
    return rec


def params_of(cell):
    """params_of callable for a cell name (None = base parameters)."""
    for name, _, po in cells():
        if name == cell:
            return po
    raise KeyError(cell)


def _ref_job(args):
    cell, regime, abl, keys = args
    po = params_of(cell)
    cls = REF.Reference if abl == "REF" else RA.ABLATIONS[abl]
    c0 = time.process_time()
    out = {}
    for s in EV.SCEN:
        p = po(s) if po else None
        out[s] = [EV.run_unit(cls, s, k, regime, p)["R"] for k in keys]
    EV.clear_caches()
    return {"cell": cell, "regime": regime, "abl": abl, "R": out, "cpu_s": round(time.process_time() - c0, 2)}


def _champions(outdir, arms=ARMS):
    ch = []
    for f in sorted(glob.glob(os.path.join(outdir, "search", "*.json"))):
        d = json.load(open(f))
        if d["arm"] in arms:
            ch.append((d["arm"], d["run"], d["regime"], d["champion_genome"]))
    return ch


def _pool(workers, fn, jobs):
    with Pool(workers, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(fn, jobs):
            yield r


def cmd_search(a):
    os.makedirs(os.path.join(a.out, "search"), exist_ok=True)
    jobs = [(arm, r, reg, a.out) for r in range(RUNS) for reg in REGIMES for arm in ARMS
            if not os.path.exists(os.path.join(a.out, "search", "%s_%s_r%d.json" % (reg, arm, r)))]
    jobs.sort(key=lambda j: j[0] in S.PARAM_ARMS)
    for r in _pool(a.workers, _search_job, jobs):
        print("search", r, flush=True)


def cmd_confirm(a):
    jobs = [("confirm", arm, run, reg, pickle.dumps(g), keys_for("confirm", reg, CONFIRM_UNITS[reg]), None)
            for arm, run, reg, g in _champions(a.out)]
    recs = list(_pool(a.workers, _eval_job, jobs))
    SV.write_atomic(os.path.join(a.out, "confirm.json"), recs)
    print("confirm", len(recs), round(sum(r["cpu_s"] for r in recs)), flush=True)


def cmd_adequacy(a):
    jobs = []
    for cell, regime, _ in cells():
        ks = keys_for("adeq-" + cell.lower(), regime, ADEQ_UNITS[regime])
        for abl in ("REF",) + tuple(RA.ABLATIONS):
            jobs.append((cell, regime, abl, ks))
    recs = list(_pool(a.workers, _ref_job, jobs))
    SV.write_atomic(os.path.join(a.out, "adequacy.json"), recs)
    print("adequacy", len(recs), round(sum(r["cpu_s"] for r in recs)), flush=True)


def cmd_use(a):
    jobs = []
    for arm, run, reg, g in _champions(a.out, PERCEIVING + ("D_BLIND",)):
        for cell, regime, _ in cells():
            if regime == reg and cell != "BASE":
                jobs.append(("use", arm, run, reg, pickle.dumps(g), keys_for("adeq-" + cell.lower(), reg,
                                                                              ADEQ_UNITS[reg]), cell))
            elif regime == reg and cell == "BASE":
                jobs.append(("use", arm, run, reg, pickle.dumps(g), keys_for("adeq-base", reg, ADEQ_UNITS[reg]),
                             None))
    recs = list(_pool(a.workers, _eval_job, jobs))
    SV.write_atomic(os.path.join(a.out, "use.json"), recs)
    print("use", len(recs), round(sum(r["cpu_s"] for r in recs)), flush=True)


# ------------------------------------------------------------------ pure analysis (tested)
def chi2_lower_quantile(q, df):
    """q-quantile of chi-square(df) by bisection on the regularised lower incomplete gamma (series)."""
    def cdf(x):
        a, s, term, k = df / 2.0, 0.0, 1.0 / (df / 2.0), 0
        while k < 10_000:
            s += term
            k += 1
            term *= (x / 2.0) / (a + k)
            if term < 1e-15 * s:
                break
        return math.exp(-x / 2.0 + a * math.log(x / 2.0) - math.lgamma(a + 1.0)) * s * a
    lo, hi = 1e-12, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if cdf(mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def var_ucb(scores, conf=0.80):
    """One-sided `conf` upper confidence bound of a variance from len(scores) observations."""
    df = len(scores) - 1
    return df * statistics.variance(scores) / chi2_lower_quantile(1 - conf, df)


def runs_needed(var_sum, delta=DELTA_MIN, alpha=ALPHA / FAMILY, power=POWER):
    z = statistics.NormalDist().inv_cdf(1 - alpha) + statistics.NormalDist().inv_cdf(power)
    return math.ceil(z * z * var_sum / (delta * delta))


def mde(var_sum, n, alpha=ALPHA / FAMILY, power=POWER):
    z = statistics.NormalDist().inv_cdf(1 - alpha) + statistics.NormalDist().inv_cdf(power)
    return z * math.sqrt(var_sum / n)


def feasibility(n):
    return "FEASIBLE" if n <= N_STUDY else ("FEASIBLE_ONLY_WITH_BUDGET_INCREASE" if n <= N_MAX else "NOT_FEASIBLE")


def _boot_ratio(num_lists, den_lists, rng):
    """bootstrap over keys (same resampled indices for paired lists): returns sorted ratio draws."""
    n = len(num_lists[0])
    draws = []
    for _ in range(BOOT):
        idx = [rng.randrange(n) for _ in range(n)]
        num = sum(sum(L[i] for i in idx) for L in num_lists)
        den = sum(sum(L[i] for i in idx) for L in den_lists)
        draws.append(num / den if den > 0 else float("nan"))
    return sorted(d for d in draws if d == d)


def _ci(draws):
    return (draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws)) - 1])


def analyze(confirm, adequacy, use, seed=SEED):
    out = {"declaration": "PILOT-DECLARATION.md", "power": {}, "adequacy": {}, "use": {}}
    # ---- power
    sc = {}
    for r in confirm:
        sc.setdefault((r["regime"], r["arm"]), {})[r["run"]] = r["primary"]
    out["arm_scores"] = {"%s/%s" % k: [v[i] for i in sorted(v)] for k, v in sorted(sc.items())}
    for reg in REGIMES:
        for name, A, B in CONTRASTS:
            a, b = [sc[(reg, A)][i] for i in sorted(sc[(reg, A)])], [sc[(reg, B)][i] for i in sorted(sc[(reg, B)])]
            vp = statistics.variance(a) + statistics.variance(b)
            vu = var_ucb(a) + var_ucb(b)
            n_u, n_p = runs_needed(vu), runs_needed(vp)
            out["power"]["%s/%s" % (reg, name)] = {
                "diff_mean": statistics.mean(a) - statistics.mean(b),
                "diff_se_R3": math.sqrt(vp / RUNS), "sd": {A: statistics.stdev(a), B: statistics.stdev(b)},
                "var_sum_point": vp, "var_sum_ucb80": vu, "n_runs_needed_ucb80": n_u, "n_runs_needed_point": n_p,
                "mde_at_12_ucb80": mde(vu, N_STUDY), "mde_at_12_point": mde(vp, N_STUDY),
                "feasibility": feasibility(n_u)}
    worst = max(v["n_runs_needed_ucb80"] for v in out["power"].values())
    out["power_decision"] = {"worst_n_ucb80": worst, "feasibility": feasibility(worst)}
    # ---- adequacy (reference ablations). DECLARED cells are scenario-level: (cell, regime, scenario)
    # (PILOT-DECLARATION.md section 3: base HARD and CARRY x 3 scenarios; 7 HARD shifts x 3 scenarios = 27 cells).
    # Deviation D-P1 (found by review P1): the first analysis pooled scenarios into 9 cells (analysis.json, kept
    # for disclosure); decisions use the declared scenario-level cells below.
    rng = random.Random(seed)
    by = {(r["cell"], r["regime"], r["abl"]): r["R"] for r in adequacy}
    cls_cells = {}
    for cell, regime, _ in cells():
        ref = by[(cell, regime, "REF")]
        for s in EV.SCEN:
            d = {}
            for abl in RA.ABLATIONS:
                bl = by[(cell, regime, abl)]
                diff = [[ref[s][i] - bl[s][i] for i in range(len(ref[s]))]]
                draws = _boot_ratio(diff, [ref[s]], rng)
                den = sum(ref[s])
                d[abl] = {"evi": (sum(diff[0]) / den) if den > 0 else None, "ci95": _ci(draws) if draws else None}
            out["adequacy"]["%s/%s/%s" % (cell, regime, s)] = d
            cls_cells["%s/%s/%s" % (cell, regime, s)] = d["ECON"]["ci95"]
    base = [c for c in cls_cells if c.startswith("BASE/")]
    shift = [c for c in cls_cells if not c.startswith("BASE/")]
    relevant_cells = [c for c in cls_cells if cls_cells[c] and cls_cells[c][0] > TAU]
    if any(cls_cells[c] and cls_cells[c][0] > TAU for c in base) or \
            sum(1 for c in shift if cls_cells[c] and cls_cells[c][0] > TAU) >= 2:
        env_cls = "RELEVANT"
    elif all(cls_cells[c] and cls_cells[c][1] < TAU for c in cls_cells):
        env_cls = "LOW_VALUE"
    else:
        env_cls = "UNDETERMINED"
    out["adequacy_decision"] = {"environment": env_cls, "relevant_cells": relevant_cells, "n_cells": len(cls_cells)}
    # ---- brain use; G = mean(perceiving) - D_BLIND, paired by run, normalised to REF on the cell's keys
    ub = {(r["cell"], r["regime"], r["arm"], r["run"]): r for r in use}
    use_cells = {}
    for cell, regime, _ in cells():
        recs = {(a, i): ub.get((cell, regime, a, i)) for a in PERCEIVING + ("D_BLIND",) for i in range(RUNS)}
        if any(v is None for v in recs.values()):
            continue
        refs = recs[("E1", 0)]["Ref"]
        for s in EV.SCEN:
            nk = len(refs[s])

            def g_of(runs, idx, s=s):
                den = sum(refs[s][i] for i in idx)
                if den <= 0:
                    return float("nan")
                tot = 0.0
                for i in runs:
                    perc = sum(sum(recs[(a, i)]["R"][s][k] for k in idx) for a in PERCEIVING) / len(PERCEIVING)
                    blind = sum(recs[("D_BLIND", i)]["R"][s][k] for k in idx)
                    tot += (perc - blind) / den
                return tot / len(runs)
            pt = g_of(list(range(RUNS)), list(range(nk)))
            draws = []
            for _ in range(BOOT):
                v = g_of([rng.randrange(RUNS) for _ in range(RUNS)], [rng.randrange(nk) for _ in range(nk)])
                if v == v:
                    draws.append(v)
            draws.sort()
            use_cells["%s/%s/%s" % (cell, regime, s)] = {"G": pt, "ci95": _ci(draws) if draws else None}
    out["use"] = use_cells
    if env_cls == "RELEVANT":
        rel = [c for c in relevant_cells if c in use_cells and use_cells[c]["ci95"]]
        if rel and all(use_cells[c]["ci95"][1] < TAU for c in rel):
            u = "FAILS_TO_USE"
        elif any(use_cells[c]["ci95"][0] > 0 for c in rel):
            u = "USES"
        else:
            u = "UNDETERMINED"
    else:
        u = "NOT_INTERPRETED (environment not RELEVANT)"
    out["use_decision"] = u
    return out


def cmd_analyze(a):
    args = [json.load(open(os.path.join(a.out, f))) for f in ("confirm.json", "adequacy.json", "use.json")]
    res = analyze(*args)
    # Monte Carlo sensitivity only (decision = declared seed): environment class under 4 other bootstrap seeds
    res["mc_sensitivity"] = {str(sd): analyze(*args, seed=sd)["adequacy_decision"] for sd in (1, 2, 3, 4)}
    SV.write_atomic(os.path.join(a.out, a.name), res)
    print(json.dumps({k: res[k] for k in ("power_decision", "adequacy_decision", "use_decision")}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("search", "confirm", "adequacy", "use", "analyze"))
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--name", default="analysis-declared.json")
    a = ap.parse_args()
    {"search": cmd_search, "confirm": cmd_confirm, "adequacy": cmd_adequacy, "use": cmd_use,
     "analyze": cmd_analyze}[a.cmd](a)
