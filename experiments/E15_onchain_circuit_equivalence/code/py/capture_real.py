"""Replay a LOCAL COPY of an AlphaMorph observations DB through the shadow circuit layer and capture the exact
evaluate() contexts (inputs) the frozen c0 candidate saw. Read-only w.r.t. production; writes one JSON file.

usage: python capture_real.py <db_copy> <out.json>
"""
import json
import os
import sys

REPO = os.environ.get("AM_REPO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
sys.path.insert(0, REPO)

from degenbrain.circuits import benchmark  # noqa: E402
from degenbrain.circuits.runtime import CircuitLayer  # noqa: E402
from degenbrain.circuits.store import CircuitStore  # noqa: E402
from degenbrain.config import Config, load_risk  # noqa: E402


def main(db, out):
    risk, cfg = load_risk(), Config()
    cs = CircuitStore()
    layer = CircuitLayer(risk, cs, t_crit=cfg.t2_crit, seed=cfg.seed, gen_trades=cfg.gen_trades)
    layer.trace = []
    benchmark.run_store(db, risk, cfg, layer=layer)
    items = []
    for t in layer.trace:
        items.append({"ctx": t["ctx"], "genome": t["genome"], "weights": t["weights"], "sensory": t["sensory"],
                      "obs": t["obs"], "v2": t["v2"]})
    with open(out, "w") as f:
        json.dump(items, f, sort_keys=True)
    print("captured", len(items), "contexts;", sum(1 for i in items if not i["sensory"]), "with votes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
