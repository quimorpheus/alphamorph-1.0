"""Codec between AlphaMorph circuit contexts (engine.evaluate inputs) and the flat int256[] the Solidity port takes,
plus Python reference outputs in the same flat layout. Uses the REAL repository code as the oracle."""
import os
import sys

REPO = os.environ.get("AM_REPO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
sys.path.insert(0, REPO)

from degenbrain.circuits import engine as eng  # noqa: E402
from degenbrain.circuits.model import NODES, PPM, SPECIALISTS, ekey  # noqa: E402

SIGS = ("grad_progress_bps", "price_chg_20_bps", "trades_per_100b", "creator_self_buy_bps", "first_buyers_conc_bps",
        "whale_bps", "sniper_bps", "age_blocks", "creator_prior_launches", "creator_prior_win_bps",
        "buy_flow_short_bps", "impact_small_bps")
TIERS = {None: 0, "proven": 1, "serial": 2, "new": 3, "unknown": 4}
REGIMES = {"any": 0, "hot_up": 1, "hot_down": 2, "cold_up": 3, "cold_down": 4}
NODE_IX = {n: i for i, n in enumerate(NODES)}
GKEYS = ("top_k", "iters", "leak_ppm", "carry_ppm", None, None, None, "enter_ppm", "go_margin_ppm", "go_floor_ppm",
         "veto_ppm", "acc_abstain_ppm", "nogo_bias_ppm", "default_size_pct", "attn_request_ppm", "req_floor_ppm",
         "sens_enter_ppm", "sens_blend_ppm", None)
REASONS = {"go": 0, "risk_veto": 1, "threat_veto": 2, "acc_conflict": 3, "sensory_only": 4,
           "sensory_only:no_attention": 5, "sensory_only:no_plan": 6, "sensory_only:nogo": 7, "no_plan": 8,
           "nogo": 9, "off_regime": 11}
INFER = {"present": 0, "missing": 1, "not_requested": 2}
CH_IX = {c: i + 1 for i, c in enumerate(eng.CHANNELS)}
COMP = ("sniper", "whale", "tax", "snipe", "full", "self_buy", "first_conc", "history")
# output slots compared (o[9], o[10] only meaningful with votes)
CMP = list(range(0, 9)) + list(range(11, 44))


def encode(genome, weights, ctx):
    sig = ctx["sig"]
    x = [0] * 32
    mask = 0
    for i, s in enumerate(SIGS):
        v = sig.get(s)
        if v is not None:
            x[i] = int(v)
            mask |= 1 << i
    x[12] = mask
    x[13] = TIERS.get(sig.get("creator_tier"), 0)
    votes = ctx.get("votes") or {}
    vm = 0
    for r, sp in enumerate(SPECIALISTS):
        v = votes.get(sp)
        if isinstance(v, dict):
            vm |= 1 << r
            x[15 + r] = int(v["score"])
    x[14] = vm
    rv = votes.get("risk") if isinstance(votes.get("risk"), dict) else {}
    x[18] = 1 if rv.get("veto") else 0
    x[19] = int(rv.get("size_pct", 0) or 0) if rv else 0
    tax = ctx.get("tax_bps")
    x[20] = int(tax) if tax is not None else 0
    mem = ctx.get("mem", {}) or {}
    n = mem.get("n", 0)
    x[21] = n
    x[22] = mem.get("mean_ret_ppm", 0)
    x[23] = mem.get("k", n)
    x[24] = mem.get("neff_ppm", n * PPM)
    x[25] = ctx.get("friction_ppm", 0)
    x[26] = ctx.get("da_ppm", 0)
    prev = ctx.get("prev_act") or {}
    x[27] = prev.get("basal_ganglia_go", 0)
    x[28] = prev.get("basal_ganglia_nogo", 0)
    x[29] = ctx.get("vote_thr", 55)
    x[30] = 1 if ctx.get("queried") else 0
    g = []
    for i, k in enumerate(GKEYS):
        if k is not None:
            g.append(int(genome[k]))
        elif i in (4, 5, 6):
            g.append(int(genome["alloc"][SPECIALISTS[i - 4]]))
        else:
            g.append(REGIMES[genome["regime"]])
    x += g
    x.append(len(genome["edges"]))
    for e in genome["edges"]:
        w = weights.get(ekey(e["src"], e["dst"]), e["w"])
        x += [NODE_IX[e["src"]], NODE_IX[e["dst"]], int(w), int(e["sign"]), int(e["decay"])]
    return x


def reference(genome, weights, ctx):
    """Flat outputs from the REAL engine.evaluate + runtime off-regime gate."""
    out = eng.evaluate(genome, weights, ctx)
    o = [0] * 48
    o[0] = 1 if out["action"] == "enter" else 0
    o[1] = REASONS[out["reason"]]
    o[2], o[3], o[4] = out["go_ppm"], out["nogo_ppm"], out["threat_ppm"]
    o[5], o[6], o[7] = out["attention_ppm"], out["plan_ppm"], out["sens_ppm"]
    hv = out["combined_ppm"] is not None
    o[8] = 1 if hv else 0
    o[9] = out["combined_ppm"] if hv else 0
    o[10] = out["spread_ppm"] if hv else 0
    o[11] = out["size_pct"]
    o[12] = out["iters"]
    o[13] = 1 if out["converged"] else 0
    o[14] = out["polarity"]
    o[15] = INFER[out["inference"]]
    o[16] = out["strength_ppm"]
    for i, c in enumerate(out["gate"]):
        o[17 + i] = CH_IX[c]
    for i, n in enumerate(NODES):
        o[22 + i] = out["act"][n]
    for i, c in enumerate(COMP):
        o[31 + i] = out["components"][c]
    regime = eng.regime_of(ctx["sig"])
    o[39] = REGIMES[regime]
    off = genome["regime"] != "any" and genome["regime"] != regime
    o[40] = 0 if off else o[0]
    o[41] = 11 if off else o[1]
    h_act, _ = eng.hippo_drive(ctx.get("mem", {}))
    o[42] = h_act
    o[43] = max(0, min(PPM, (ctx.get("friction_ppm", 0) + 100 * eng._b(ctx["sig"].get("impact_small_bps"))) * 8))
    return o
