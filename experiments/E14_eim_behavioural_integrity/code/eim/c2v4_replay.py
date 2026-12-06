"""EIM-1.2 C2 method B v4: v3 method B + S1 schema validation of the rebuilt agent before the item.
Separate interpreter (PYTHONHASHSEED=0); does not import eim.c2, eim.c2v3 or eim.c2v4."""
import json
import sys

from .c2_replay import T, RUN, item_by_name
from . import statedigest as SD
from . import planted as PL
from . import stateschema as SS

assert not any(m in sys.modules for m in ("eim.c2", "eim.c2v3", "eim.c2v4"))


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
        sp = SS.validate(a)
        it = item_by_name(g, t["item"])
        act = a.act({"t": t["L"], "votes": it["votes"], "sig": it["sig"]})
        last = a.last or {}
        rec = {"action": act, "reason": last.get("reason"), "acc": (last.get("act") or {}).get("acc"),
               "threat_ppm": last.get("threat_ppm")}
        out.append({"tid": t["tid"], "tuple": {k: t[k] for k in ("scenario", "key", "L", "item")}, "rec": rec,
                    "state_digest": d, "schema_problems": sp[:5]})
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
