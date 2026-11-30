"""Quick design-key smoke probe (not a registered result)."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cb1 import tasks as T, reference as REF, baselines as B, engine_policy as EP, evalr as EV  # noqa: E402
from cf2 import agent as AG  # noqa: E402

keys = ["design-smoke:%d" % i for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 20)]
scen = T.SCENARIOS + T.CONTROL_SCENARIOS
pols = {
    "abstain": REF.Abstain, "always_enter": REF.AlwaysEnter, "random": REF.RandomAction, "oracle": REF.Oracle,
    "reference": REF.Reference, "ref_no_memory": REF.RefNoMemory, "ref_static": REF.RefStatic,
    "ref_all_specs": REF.RefAllSpecs, "ref_esc_blind_mem": REF.RefEscalateBlindToMemory,
    "A_fixed_all": B.FixedAll, "B_cheap_only": B.CheapOnly, "C_cascade_default": lambda: B.Cascade(),
    "C_cache_default": lambda: B.Cascade(dict(B.C_DEFAULT, cache_on=1), cache=True),
    "D_engine_default": lambda: EP.EnginePolicy(AG.default_agent_genome()),
}
out = {}
for name, mk in pols.items():
    t0 = time.time()
    res = EV.evaluate(mk, keys, scen)
    ns = EV.normalised(res, T.SCENARIOS)
    de = EV.describe(res, scen)
    out[name] = {"norm": {k: (round(v, 3) if v is not None else None) for k, v in ns.items()},
                 "NULL_meanR": de["NULL"]["mean_R"], "sec": round(time.time() - t0, 2),
                 "desc": {s: {k: (round(v, 2) if isinstance(v, float) else v) for k, v in de[s].items()} for s in scen}}
    print(name, out[name]["norm"], "NULL", out[name]["NULL_meanR"], out[name]["sec"], "s")
json.dump(out, open(os.path.join(HERE, "smoke.json"), "w"), indent=1, sort_keys=True)
