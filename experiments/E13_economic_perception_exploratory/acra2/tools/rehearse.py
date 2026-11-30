"""ACRA-2 bounded resource rehearsal (NON-REGISTERED; design-rehearsal-* keys only).
  python research/acra2/tools/rehearse.py search OUTDIR [--workers N] [--runs R]
      every searched arm x regime at the FULL registered per-run configuration (budget 384, pop 8, lam 16, k 5,
      12 search units, 48 / 8 select units) for R runs (default 1 = 1/12 of the planned search): per job CPU, wall,
      peak RSS (ru_maxrss), units scored, cache stats -> OUTDIR/search/<regime>_<arm>_r<run>.json
  python research/acra2/tools/rehearse.py evaluator OUTDIR --champions N [--units U]
      evaluator-stage MEMORY / CPU test at the full registered champion count: N champion jobs (the rehearsal
      champions cycled, each as a distinct pickled genome, as in the AM-0054 transfer pool) x U units per scenario,
      pool maxtasksperchild=1 -> OUTDIR/evaluator_<regime>.json
Each command is meant to run under cb2.supervisor (aggregate RSS cap + stage record) and cpu_budget_guard."""
import argparse
import glob
import json
import os
import pickle
import resource
import sys
import time
from multiprocessing import Pool

sys.path[:0] = ["experiments/E13_economic_perception_exploratory/acra2", "."]
from cb2 import evalr as EV          # noqa: E402
from cb2 import search as S          # noqa: E402
from cb2 import supervisor as SV     # noqa: E402

NS = "design-rehearsal"


def _maxrss_mb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)


def _search_job(args):
    arm, run, regime, outdir = args
    t0, c0 = time.time(), time.process_time()
    out = S.run_arm(arm, run, regime, S.CFG, NS)
    out.update(cpu_s=round(time.process_time() - c0, 2), wall_s=round(time.time() - t0, 2), peak_rss_mb=_maxrss_mb())
    SV.write_atomic(os.path.join(outdir, "search", "%s_%s_r%d.json" % (regime, arm, run)), out)
    return arm, regime, out["cpu_s"], out["peak_rss_mb"], out["counts"]["evaluated"]


def _eval_job(args):
    regime, blob, keys, idx = args
    arm, genome = pickle.loads(blob)
    c0 = time.process_time()
    res = EV.evaluate(S.policy_maker(arm, genome), keys, regime)
    ns = EV.normalised(res)
    return {"idx": idx, "arm": arm, "primary": ns["primary"], "cpu_s": round(time.process_time() - c0, 2),
            "peak_rss_mb": _maxrss_mb(), "ep_cache": len(EV._EP), "ref_cache": len(EV._REF)}


def cmd_search(a):
    os.makedirs(os.path.join(a.out, "search"), exist_ok=True)
    jobs = [(arm, r, regime, a.out) for r in range(a.runs) for regime in ("HARD", "CARRY") for arm in S.SEARCHED]
    jobs.sort(key=lambda j: j[0] in S.PARAM_ARMS)          # long brain jobs first
    t0 = time.time()
    with Pool(a.workers, maxtasksperchild=1) as pool:
        for arm, regime, cpu, rss, ev in pool.imap_unordered(_search_job, jobs):
            print("%s %s cpu=%.0f rss=%.0fMB evaluated=%d" % (regime, arm, cpu, rss, ev), flush=True)
    print("search wall %.0f s" % (time.time() - t0))


def cmd_evaluator(a):
    files = sorted(glob.glob(os.path.join(a.out, "search", "*.json")))
    for regime in ("HARD", "CARRY"):
        champs = []
        for f in files:
            d = json.load(open(f))
            if d["regime"] == regime:
                champs.append((d["arm"], d["champion_genome"]))
        units = a.units if regime == "HARD" else max(1, a.units // 6)
        keys = ["%s-eval-%d" % (NS, i) for i in range(units)]
        jobs = [(regime, pickle.dumps(champs[i % len(champs)]), keys, i) for i in range(a.champions)]
        t0, recs = time.time(), []
        with Pool(a.workers, maxtasksperchild=1) as pool:
            for r in pool.imap_unordered(_eval_job, jobs):
                recs.append(r)
        out = {"regime": regime, "champion_jobs": a.champions, "units_per_scenario": units,
               "wall_s": round(time.time() - t0, 1), "cpu_s_total": round(sum(r["cpu_s"] for r in recs), 1),
               "max_worker_peak_rss_mb": max(r["peak_rss_mb"] for r in recs),
               "max_cache_entries": max(max(r["ep_cache"], r["ref_cache"]) for r in recs), "jobs": recs}
        SV.write_atomic(os.path.join(a.out, "evaluator_%s.json" % regime), out)
        print(regime, {k: v for k, v in out.items() if k != "jobs"}, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("search", "evaluator"))
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--champions", type=int, default=132)
    ap.add_argument("--units", type=int, default=48)
    a = ap.parse_args()
    {"search": cmd_search, "evaluator": cmd_evaluator}[a.cmd](a)
