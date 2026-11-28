"""AM-0041 design probe P2: headroom inside the genome space (hand-built variants, DESIGN seeds only).
Question: is the reference-level behaviour reachable by (a) numeric changes only and/or (b) architectural changes
(topology / module genes)? A designer-built variant only proves EXISTENCE of improvement in the space; the search
never sees these variants. Not a registered result."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
from cf2 import runner as RUN, agent as AG  # noqa: E402

N = int(os.environ.get("N", "60"))
KEYS = ["design:%d" % i for i in range(N)]


def variant(**kw):
    g = AG.default_agent_genome()
    for k, v in kw.items():
        if k.startswith("arch_"):
            g["arch"][k[5:]] = v
        elif k == "edges_add":
            for (s, d, w, sg) in v:
                g["engine"]["edges"].append({"src": s, "dst": d, "w": w, "sign": sg, "decay": 100_000})
            g["engine"]["edges"].sort(key=lambda e: "%s>%s" % (e["src"], e["dst"]))
        elif k == "edge_w":
            for (key, w) in v:
                for e in g["engine"]["edges"]:
                    if "%s>%s" % (e["src"], e["dst"]) == key:
                        e["w"] = w
        else:
            g["engine"][k] = v
    AG.validate_agent_genome(g)
    return g


VARIANTS = {
    "default": {},
    "num:veto560": {"veto_ppm": 560_000},
    "num:alloc_timing": {"alloc": {"awareness": 0, "timing": 900_000, "risk": 100_000}},
    "num:memk2": {"mem_k": 2},
    "num:memk1": {"mem_k": 1},
    "num:hippoGO_1M": {"edge_w": [("hippocampus>basal_ganglia_go", 1_000_000)]},
    "arch:win8": {"arch_mem_window": 8},
    "arch:win12": {"arch_mem_window": 12},
    "arch:trust": {"arch_trust": 1},
    "arch:hippo>nogo-": {"edges_add": [("hippocampus", "basal_ganglia_nogo", 600_000, -1)]},
    "arch:hippo>acc-": {"edges_add": [("hippocampus", "acc", 600_000, -1)]},
    "arch:reset": {"arch_surprise_reset": 1},
    "arch:reset+memk2": {"arch_surprise_reset": 1, "mem_k": 2},
    "arch:trust_g4": {"arch_trust": 1, "arch_trust_gamma": 4},
    "num:alloc_timing+acc850": {"alloc": {"awareness": 0, "timing": 900_000, "risk": 100_000}, "acc_abstain_ppm": 850_000},
    "mix:reset+memk2+alloc": {"arch_surprise_reset": 1, "mem_k": 2, "alloc": {"awareness": 0, "timing": 900_000, "risk": 100_000}},
    "num:memk2+alloc": {"mem_k": 2, "alloc": {"awareness": 0, "timing": 900_000, "risk": 100_000}},
    "mix:win8+trust+veto560+memk2": {"arch_mem_window": 8, "arch_trust": 1, "veto_ppm": 560_000, "mem_k": 2},
}


def main():
    out = {}
    for name, kw in VARIANTS.items():
        g = variant(**kw)
        res = RUN.evaluate_policy(lambda g=g: AG.EngineAgent(g), KEYS)
        out[name] = RUN.summary(res)
        print(name, json.dumps(out[name]), flush=True)


if __name__ == "__main__":
    main()
