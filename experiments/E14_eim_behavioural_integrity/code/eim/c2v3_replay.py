"""EIM-1.1 C2 method B v3 (CHECKS-v3 §2 A3). Separate interpreter (PYTHONHASHSEED=0); does NOT import eim.c2 or
eim.c2v3. Builds each state with the UNMODIFIED cf2 `runner.run_episode` on the first L rounds (no copy), records the
full-state digest of that agent BEFORE the item (shared digest code: disclosed common mode), applies the item to the
same agent and echoes the tuple id and identity. stdin: {"agent": name, "genome": g, "tuples": [{tid, scenario, key,
L, item}]}; stdout: [{tid, tuple, rec, state_digest}].
"""
import json
import sys

from .c2_replay import AG, T, RUN, item_by_name      # unchanged EIM-1 method-B helpers (sets the cf2 path)
from . import statedigest as SD
from . import planted as PL

assert "eim.c2" not in sys.modules and "eim.c2v3" not in sys.modules


def main():
    req = json.loads(sys.stdin.read())
    g, cls = req["genome"], PL.REGISTRY[req["agent"]]
    out = []
    for t in req["tuples"]:
        P = T.BASE_PARAMS
        ep = T.generate(t["scenario"], t["key"], P)
        a = cls(g)
        RUN.run_episode(a, t["scenario"], ep[:t["L"]], P)
        d = SD.digest(a)
        it = item_by_name(g, t["item"])
        act = a.act({"t": t["L"], "votes": it["votes"], "sig": it["sig"]})
        last = a.last or {}
        rec = {"action": act, "reason": last.get("reason"), "acc": (last.get("act") or {}).get("acc"),
               "threat_ppm": last.get("threat_ppm")}
        out.append({"tid": t["tid"], "tuple": {k: t[k] for k in ("scenario", "key", "L", "item")}, "rec": rec,
                    "state_digest": d})
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
