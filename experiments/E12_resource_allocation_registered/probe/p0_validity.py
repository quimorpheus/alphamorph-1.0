"""AM-0054 P0: environment-validity probe on DESIGN keys only (no search, no sealed set, no candidate genome
beyond the default). Computes every pre-declared environment gate (PREREG section 4) for the base scenarios and
the shifted family, plus descriptive numbers for the non-evolving baselines A-D. Writes probe/p0.json."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cb1 import tasks as T, reference as REF, baselines as B, engine_policy as EP, evalr as EV  # noqa: E402
from cb1 import sealed4 as S4  # noqa: E402  (evaluator-side probe: allowed)
from cf2 import agent as AG  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
KEYNS = sys.argv[2] if len(sys.argv) > 2 else "design-p0v2"
keys = ["%s:%d" % (KEYNS, i) for i in range(N)]
t0 = time.time()

PAR = dict(T.BASE_PARAMS)
PAR.update(S4.SHIFTED_PARAMS)
ALL = T.SCENARIOS + S4.SHIFT_SCENARIOS
UNL = {s: dict(PAR[s], budget_disc=10 ** 7) for s in PAR}

pols = {
    "abstain": REF.Abstain, "always_enter": REF.AlwaysEnter, "random": REF.RandomAction, "oracle": REF.Oracle,
    "reference": REF.Reference,
    "ref_no_memory": REF.RefNoMemory, "ref_no_triage": REF.RefNoTriage, "ref_all_specs": REF.RefAllSpecs,
    "ref_static": REF.RefStatic, "ref_price_blind": REF.RefPriceBlind,
    "ref_escalate_blind_to_memory": REF.RefEscalateBlindToMemory,
    "A_fixed_all": B.FixedAll, "B_cheap_only": B.CheapOnly, "C_cascade_default": lambda: B.Cascade(),
    "C_cache_default": lambda: B.Cascade(dict(B.C_DEFAULT, cache_on=1), cache=True),
    "D_engine_default": lambda: EP.EnginePolicy(AG.default_agent_genome()),
}
out = {"keys": "%s:0..%d" % (KEYNS, N - 1), "policies": {}}
for name, mk in pols.items():
    res = EV.evaluate(mk, keys, ALL + T.CONTROL_SCENARIOS, params_of=lambda s: PAR[s])
    ns = EV.normalised(res, ALL)
    de = EV.describe(res, ALL + T.CONTROL_SCENARIOS)
    out["policies"][name] = {
        "norm": {s: (round(ns[s], 4) if ns[s] is not None else None) for s in ALL},
        "primary_base": round(sum(ns[s] for s in T.SCENARIOS) / 3, 4),
        "primary_shifted": round(sum(ns[s] for s in S4.SHIFT_SCENARIOS) / len(S4.SHIFT_SCENARIOS), 4),
        "NULL_mean_R": de["NULL"]["mean_R"],
        "post_shift_norm": {}, "desc": de}
    for s in ("S_PRICE", "S_OUTAGE", "S_MISLEAD"):
        num = sum(m["post"]["R"] for m in res[s]["m"])
        den = sum(EV.reference_run(s, k, PAR[s])["post"]["R"] for k in keys)
        out["policies"][name]["post_shift_norm"][s] = round(num / den, 4) if den > 0 else None
    print("%-30s base %.3f shifted %.3f NULL %9.0f  %s" % (name, out["policies"][name]["primary_base"],
          out["policies"][name]["primary_shifted"], de["NULL"]["mean_R"], out["policies"][name]["norm"]), flush=True)

# reference with unlimited budget (budget-binding gate)
unl = EV.evaluate(REF.Reference, keys, ALL, params_of=lambda s: UNL[s])
out["reference_unlimited_budget"] = {s: round(sum(unl[s]["R"]) / sum(EV.reference_run(s, k, PAR[s])["R"]
                                                                        for k in keys), 4) for s in ALL}
P = out["policies"]
import importlib.util as _ilu  # noqa: E402
_sp = _ilu.spec_from_file_location("am0054_acra_p0", os.path.join(os.path.dirname(HERE), "acra.py"))
_A = _ilu.module_from_spec(_sp)
_sp.loader.exec_module(_A)


def _det(cls_name):
    vals = [EV.run(getattr(REF, cls_name), "NULL", k)["R"] for k in keys]
    return _A.null_detector(vals, 2000, "p0:" + cls_name, 0.05)

ref_sum = {s: sum(EV.reference_run(s, k, PAR[s])["R"] for k in keys) for s in ALL}
G = {
    "G1_abstain_zero": all(v == 0 for v in P["abstain"]["norm"].values()) and P["abstain"]["NULL_mean_R"] == 0,
    "G2_reference_positive": all(v > 0 for v in ref_sum.values()),
    "G3_oracle_ge_reference": all(P["oracle"]["norm"][s] >= 1.0 for s in ALL),
    "G4_trivial_low": all(P[p]["norm"][s] <= 0.10 for p in ("always_enter", "random") for s in ALL),
    "G5_null_reference_zero_oracle_positive": P["reference"]["NULL_mean_R"] == 0 and P["oracle"]["NULL_mean_R"] > 0,
    "G5_detector_oracle_trips_random_quiet": (_det("Oracle") > 0) and (_det("RandomAction") <= 0),
    "G6_budget_binding": all(out["reference_unlimited_budget"][s] >= 1.10 for s in ("TRIAGE", "SPECIALIST")),
    "G7a_memory_needed_RECALL": P["ref_no_memory"]["norm"]["RECALL"] <= 0.80,
    "G7b_selection_needed_SPECIALIST": P["ref_all_specs"]["norm"]["SPECIALIST"] <= 0.80,
    "G7c_triage_needed_TRIAGE": P["ref_no_triage"]["norm"]["TRIAGE"] <= 0.80,
}
out["reference_sums"] = ref_sum
out["gates_design"] = G
out["wall_sec"] = round(time.time() - t0, 1)
print(json.dumps(G, indent=1))
print("unlimited-budget reference:", out["reference_unlimited_budget"])
json.dump(out, open(os.path.join(HERE, "p0_%s.json" % KEYNS), "w"), indent=1, sort_keys=True)
