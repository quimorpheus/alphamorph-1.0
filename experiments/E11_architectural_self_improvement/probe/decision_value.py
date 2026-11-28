"""AM-0041 design probe P4 (QA-B B2): decision value of each scenario's key capacity. For every scenario, the
reference with that capacity removed (cf2.reference.ABLATIONS) must score clearly below the full reference.
DESIGN keys only."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
from cf2 import tasks as T, reference as REF, runner as RUN  # noqa: E402

N = int(os.environ.get("N", "200"))
KEYS = ["design:%d" % i for i in range(N)]
out = {}
for s, mode in REF.ABLATIONS.items():
    res = RUN.evaluate_policy(lambda m=mode: REF.Ablated(m), KEYS, scenarios=(s,))
    out[s] = {"ablation": mode, "normalised": round(sum(res[s]["R"]) / sum(res[s]["Ref"]), 4)}
print(json.dumps(out, indent=1))
