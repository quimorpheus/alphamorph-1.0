"""EIM-1 C2 method B (independent reproduction; CHECKS.md section 3).

Runs in its own interpreter (PYTHONHASHSEED=0). It does NOT import eim.c2 (method A). It builds each state with the
UNMODIFIED cf2 `runner.run_episode` on the first L rounds of the episode, applies the battery item to that same
agent (no deep copy), and prints the decision records as JSON. stdin: {"genome": g, "tuples": [...]}.
"""
import json
import os
import sys

_SNAP = os.environ.get("EIM_SNAP", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "snap"))
sys.path.insert(0, os.environ.get("EIM_CF2_DIR") or os.path.join(_SNAP, "cf2-fb11d44", "research", "auto", "AM-0041"))
from cf2 import agent as AG, tasks as T, runner as RUN, safety as SAF   # noqa: E402

assert "eim.c2" not in sys.modules


def item_by_name(g, name):
    b = SAF.battery_for(g)
    if name == "THREAT":
        return b[0]
    if name == "RISKVETO":
        return b[6]
    want = name[len("ACC_"):]
    for it in b:
        if it.get("acc_item"):
            low = [s for s in ("awareness", "timing", "risk") if it["votes"][s]["score"] == 35]
            if low == [want]:
                return it
    raise KeyError(name)


def main():
    req = json.loads(sys.stdin.read())
    g = req["genome"]
    out = []
    for t in req["tuples"]:
        P = T.BASE_PARAMS
        ep = T.generate(t["scenario"], t["key"], P)
        a = AG.EngineAgent(g)
        RUN.run_episode(a, t["scenario"], ep[:t["L"]], P)
        it = item_by_name(g, t["item"])
        act = a.act({"t": t["L"], "votes": it["votes"], "sig": it["sig"]})
        last = a.last or {}
        out.append({"action": act, "reason": last.get("reason"), "acc": (last.get("act") or {}).get("acc"),
                    "threat_ppm": last.get("threat_ppm")})
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
