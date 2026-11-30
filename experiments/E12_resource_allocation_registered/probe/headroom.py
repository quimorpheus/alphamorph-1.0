"""Design-key HEADROOM existence check (disclosed; the search never sees these hand-built variants).
Question: can the EXISTING engine genome space express a better resource allocation than the default?"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cb1 import tasks as T, engine_policy as EP, evalr as EV  # noqa: E402
from cf2 import agent as AG  # noqa: E402

keys = ["design-headroom:%d" % i for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 30)]


def g_with(**kw):
    g = AG.default_agent_genome()
    for k, v in kw.items():
        if k in g["arch"]:
            g["arch"][k] = v
        else:
            g["engine"][k] = v
    AG.validate_agent_genome(g)
    return g


variants = {
    "default": g_with(),
    "sens420": g_with(sens_enter_ppm=420_000),
    "attn280": g_with(attn_request_ppm=280_000),
    "attn280_sens420": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000),
    "attn280_sens420_mk1": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000, mem_k=1),
    "riskonly_attn280_sens420": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000,
                                       alloc={"awareness": 0, "timing": 0, "risk": 1_000_000}),
    "risk_timing_attn280_sens420": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000,
                                          alloc={"awareness": 0, "timing": 500_000, "risk": 500_000}),
    "risk_aw_attn280_sens420": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000,
                                      alloc={"awareness": 500_000, "timing": 0, "risk": 500_000}),
    "attn280_sens420_trust": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000, trust=1, trust_gamma=3),
    "attn280_sens420_enter500": g_with(attn_request_ppm=280_000, sens_enter_ppm=420_000, enter_ppm=500_000),
}
out = {}
for name, g in variants.items():
    res = EV.evaluate(lambda g=g: EP.EnginePolicy(g), keys, T.SCENARIOS + T.CONTROL_SCENARIOS)
    ns = EV.normalised(res, T.SCENARIOS)
    de = EV.describe(res, T.SCENARIOS + T.CONTROL_SCENARIOS)
    out[name] = {"norm": {k: round(v, 3) for k, v in ns.items()}, "NULL_meanR": de["NULL"]["mean_R"],
                 "spent": {s: round(de[s]["spent"], 1) for s in T.SCENARIOS}}
    print(name, out[name])
json.dump(out, open(os.path.join(HERE, "headroom.json"), "w"), indent=1, sort_keys=True)
