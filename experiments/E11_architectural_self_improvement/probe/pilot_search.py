"""AM-0041 design probe P3: pilot of the four search arms on DESIGN seeds (small budget) to measure cost and
check the machinery end to end. Not a registered result; numbers are disclosed in PREREG as design-stage facts."""
import json, os, sys, time
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
from cf2 import runner as RUN, agent as AG, search as S  # noqa

B = int(os.environ.get("B", "48"))
FIT = ["design-fit:%d" % i for i in range(int(os.environ.get("NF", "16")))]
SEL = ["design-sel:%d" % i for i in range(32)]
EVAL = ["design:%d" % i for i in range(60)]

def fitness(g):
    res = RUN.evaluate_policy(lambda: AG.EngineAgent(g), FIT, scenarios=("SENS", "MEM", "CONF", "SHIFT"))
    ns = RUN.normalised(res)
    return ns["primary"], {k: round(v, 4) for k, v in ns.items() if k != "primary"}

def select(g):
    res = RUN.evaluate_policy(lambda: AG.EngineAgent(g), SEL, scenarios=("SENS", "MEM", "CONF", "SHIFT"))
    return RUN.normalised(res)["primary"]

def job(arg):
    arm, r = arg
    t0 = time.time()
    a = S.Arm(arm, "pilot%d" % r, B, fitness, select).run(AG.default_agent_genome())
    g = a.genomes[a.champion]
    ev = RUN.summary(RUN.evaluate_policy(lambda: AG.EngineAgent(g), EVAL))
    return {"arm": arm, "run": r, "sec": round(time.time() - t0, 1), "counts": a.counts, "gens": a.generations,
            "champ_fit": round(a.records[a.champion]["fitness"], 4), "champ_design_eval": ev,
            "champ_arch_diff": a.records[a.champion]["arch_diff_vs_root"], "lineage_len": len(a.lineage(a.champion))}

if __name__ == "__main__":
    jobs = [(arm, r) for r in range(int(os.environ.get("R", "1"))) for arm in ("EVO_ARCH", "EVO_FIXED", "RANDOM", "BEST_OF_N")]
    with Pool(min(8, len(jobs))) as p:
        for out in p.imap_unordered(job, jobs):
            print(json.dumps(out), flush=True)
