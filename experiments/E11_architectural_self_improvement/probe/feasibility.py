"""AM-0041 design probe P1: solvability / sanity of CF2 with reference, trivial and engine policies.
Uses DESIGN seeds only ('design:<i>'), a namespace disjoint from every registered split. Not a registered result.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
AM41 = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, AM41)

from cf2 import tasks as T, reference as REF, runner as RUN, agent as AG  # noqa: E402

N = int(os.environ.get("N", "60"))
KEYS = ["design:%d" % i for i in range(N)]


def main():
    pols = {
        "abstain_all": REF.Abstain, "always_enter": REF.AlwaysEnter,
        "random_action": lambda: REF.RandomAction("design"), "reference": REF.Reference,
        "oracle_label_aware": REF.Oracle,
        "default_engine": lambda: AG.EngineAgent(AG.default_agent_genome()),
    }
    rep = {}
    for name, mk in pols.items():
        t0 = time.time()
        res = RUN.evaluate_policy(mk, KEYS)
        rep[name] = RUN.summary(res)
        rep[name]["sec"] = round(time.time() - t0, 2)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
