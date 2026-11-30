"""ACRA-2 design-key engineering probes (NON-REGISTERED; design keys only; no held-out set exists).
  python research/acra2/tools/probes.py OUT.json
P1 environment gates per scenario and regime (abstain = 0, reference sum > 0, oracle >= reference, trivial low).
P2 NULL control: mean return per unit of every non-searched arm on NULL (EV(enter) < 0) with a 95% interval.
P3 root gates: (a) non-saturation of every economic input node over the extreme phi corners; (b) distinguishability:
   each phi feature changed between two registered-range values changes at least one readout value by >= MIN_DIFF.
P4 controller-cost sensitivity (ctrl_cu 1 / 2 / 4) for the non-searched arms (descriptive).
P5 headroom: non-searched arms on the design SELECT-size key set (HARD 48 episodes, CARRY 8 blocks per scenario)."""
import json
import math
import sys
import time

sys.path[:0] = ["experiments/E13_economic_perception_exploratory/acra2", "."]
from cb2 import brain as BR          # noqa: E402
from cb2 import env as ENV           # noqa: E402
from cb2 import evalr as EV          # noqa: E402
from cb2 import reference as REF     # noqa: E402
from cb2 import search as S          # noqa: E402
from cb2 import step as ST           # noqa: E402
from cb2 import tasks as T           # noqa: E402

MIN_DIFF = 1_000


def ci(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return [round(m, 1), round(m - 1.96 * sd / math.sqrt(n), 1), round(m + 1.96 * sd / math.sqrt(n), 1)]


def p1():
    out = {}
    for regime, n in (("HARD", 24), ("CARRY", 4)):
        keys = ["design-probe-env-%d" % i for i in range(n)]
        for s in T.SCENARIOS:
            row = {}
            for nm, mk in (("abstain", REF.Abstain), ("always_enter", REF.AlwaysEnter), ("random", REF.RandomAction),
                           ("oracle", REF.Oracle), ("reference", REF.Reference)):
                row[nm] = sum(EV.run_unit(mk, s, k, regime)["R"] for k in keys)
            ref = row["reference"]
            row["gates"] = {"abstain_zero": row["abstain"] == 0, "ref_positive": ref > 0,
                            "oracle_ge_ref": row["oracle"] >= ref,
                            "trivial_low": max(row["always_enter"], row["random"]) < 0.25 * ref}
            out["%s/%s" % (regime, s)] = row
    return out


def p2():
    out = {}
    for regime, n in (("HARD", 40), ("CARRY", 6)):
        keys = ["design-probe-null-%d" % i for i in range(n)]
        for arm in S.FIXED + (("D0_LEGACY",) if regime == "HARD" else ()):
            rs = [EV.run_unit(S.policy_maker(arm), "NULL", k, regime)["R"] for k in keys]
            out["%s/%s" % (regime, arm)] = {"mean_R_ci95": ci(rs), "ok_ub_le_0_or_lb_le_0": ci(rs)[1] <= 0}
    return out


class _Probe(BR.BrainPolicy):
    pass


def p3():
    g = BR.root_genome(True)
    corners = {"low": {f: 0 for f in ENV.PHI}, "high": {f: ENV.PPM for f in ENV.PHI}}
    pol = _Probe(g)
    sat = {}
    for nm, phi in corners.items():
        x = pol._inputs(phi)
        sat[nm] = {"cerebellum_input": x["cerebellum"], "dopamine_input": x["dopamine"],
                   "amygdala_input": x["amygdala"],
                   "cerebellum_after_engine_gain_max": x["cerebellum"] // 8 * 8 + 100 * 300 * 8}
    nonsat = all(v["cerebellum_after_engine_gain_max"] < ENV.PPM and v["dopamine_input"] < ENV.PPM
                 for v in sat.values())
    # distinguishability on real design states
    ep = EV.episode_of("TRIAGE", "design-probe-dist")
    base_phi = {"bp": 0, "px_awareness": 125_000, "px_timing": 125_000, "px_risk": 125_000, "px_mem": 125_000,
                "av_awareness": ENV.PPM, "av_timing": ENV.PPM, "av_risk": ENV.PPM, "tl": 500_000, "blk": 0}
    alt = {"bp": 600_000, "px_awareness": 250_000, "px_timing": 250_000, "px_risk": 250_000, "px_mem": 250_000,
           "av_awareness": 400_000, "av_timing": 400_000, "av_risk": 400_000, "tl": 100_000, "blk": 600_000}

    def readouts(phi, rd):
        p = _Probe(g)
        p.start_block("TRIAGE")
        p.store = ST.SharedMemory()
        st = ST.RoundState(rd["obs"], 1)
        st.phi = dict(phi)
        st.votes = {"risk": rd["hidden"]["votes"]["risk"]}
        p.decide(st)
        out = p.last_out
        f = p.features(st, out, BR.EMPTY_MEM)
        return {gate: sum(x["sign"] * x["w"] * f[x["s"]] // ENV.PPM for x in r["src"])
                for gate, r in g["readouts"].items()}
    dist = {}
    for feat in ENV.PHI:
        best = 0
        for rd in ep["rounds"][:12]:
            a = readouts(base_phi, rd)
            b = readouts(dict(base_phi, **{feat: alt[feat]}), rd)
            best = max(best, max(abs(a[k] - b[k]) for k in a))
        dist[feat] = {"max_readout_diff": best, "pass": best >= MIN_DIFF}
    return {"saturation": sat, "non_saturation_pass": nonsat, "distinguishability": dist,
            "distinguishability_pass": all(v["pass"] for v in dist.values()), "min_diff": MIN_DIFF}


def p45():
    sens, head = {}, {}
    keys = {"HARD": ["design-probe-sel-%d" % i for i in range(48)],
            "CARRY": ["design-probe-sel-%d" % i for i in range(8)]}
    for regime in ("HARD", "CARRY"):
        for arm in S.FIXED + (("D0_LEGACY",) if regime == "HARD" else ()):
            c0 = time.process_time()
            res = EV.evaluate(S.policy_maker(arm), keys[regime], regime)
            ns, d = EV.normalised(res), EV.describe(res)
            head["%s/%s" % (regime, arm)] = {"norm": {k: (round(v, 4) if v is not None else None)
                                                      for k, v in ns.items()},
                                             "per_scen": {s: {k: (round(v, 2) if isinstance(v, float) else v)
                                                              for k, v in d[s].items()} for s in d},
                                             "cpu_s": round(time.process_time() - c0, 2)}
    k6 = ["design-probe-ctrl-%d" % i for i in range(12)]
    for cu in (1, 2, 4):
        def po(s, cu=cu):
            return dict(T.BASE_PARAMS[s], ctrl_cu=cu)
        for arm in S.FIXED:
            res = EV.evaluate(S.policy_maker(arm), k6, "HARD", params_of=po)
            sens["ctrl%d/%s" % (cu, arm)] = round(EV.normalised(res)["primary"], 4)
    return head, sens


if __name__ == "__main__":
    t0 = time.process_time()
    out = {"label": "NON-REGISTERED DESIGN-KEY ENGINEERING PROBES", "P1_env": p1(), "P2_null": p2(), "P3_root": p3()}
    out["P5_headroom"], out["P4_ctrl_sensitivity"] = p45()
    out["cpu_s"] = round(time.process_time() - t0, 1)
    with open(sys.argv[1], "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print(json.dumps({"cpu_s": out["cpu_s"], "P3_nonsat": out["P3_root"]["non_saturation_pass"],
                      "P3_dist": out["P3_root"]["distinguishability_pass"],
                      "P1_gates": {k: v["gates"] for k, v in out["P1_env"].items()}}, indent=0))
