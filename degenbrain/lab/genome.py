"""Strategy genome: a COMPLETE strategy (entry predicate, exit policy, holding horizon, sizing, regime filter).

Strict schema "lab.genome.v1" (all keys required after `normalize`, unknown keys rejected, every number bounded int):

  entry:  {"mode": "all" | "score",
           "conds": [{"f": feature, "op": ">=" | "<=", "x": int, "null": "pass" | "fail", "w": int}],   # <= MAX_CONDS
           "min_score": int,                 # score mode: enter iff sum(w of satisfied conds) >= min_score
           "max_entries_per_token": int}     # 0 = unlimited (per evaluated window, chronological)
  exit:   {"tp_bps": int|null, "sl_bps": int|null, "trail_bps": int|null,
           "time_s": int,                    # mandatory time stop (seconds from entry fill): bounded holding horizon
           "flow_rev": null | {"window_s": int, "max_buy_bps": int, "min_trades": int},
           "grad": "unquoted_last" | "zero"} # graduation policy (curve quotes stop at graduation)
  size:   {"mode": "fixed", "notional_wei": int}
        | {"mode": "depth", "frac_bps": int, "impact_bps": int, "min_wei": int, "max_wei": int}
  regime: {"conds": [cond, ...]}             # all-of over market-regime features; [] = no filter
  meta:   free dict (name/origin) -- NOT part of the hash

TP / SL / trailing thresholds use the paper engine's basis: mark = chain-exact sell proceeds net of the exit fee,
cost = paid notional + entry gas; pnl_bps = (mark - cost) * 10000 // cost (brain.py _exits semantics).
Hash = sha256 of the canonical JSON (sorted keys, no whitespace) of the genome without `meta`.
"""
import copy
import hashlib
import json

SCHEMA = "lab.genome.v1"
MAX_CONDS = 16
MAX_REGIME_CONDS = 4
OPS = (">=", "<=")
GRAD_POLICIES = ("unquoted_last", "zero")
WEI = 10 ** 18

# feature -> (lo, hi) bounds for thresholds (all features are ints in the units of their name)
FEATURES = {
    # degenbrain/signals.py SIGNAL_FEATURES (enums mapped to ints)
    "trades": (0, 10 ** 6), "age_blocks": (0, 10 ** 8), "trades_per_100b": (0, 10 ** 4), "trade_accel": (-10 ** 4, 10 ** 4),
    "buy_flow_short_bps": (0, 10000), "buy_flow_long_bps": (0, 10000), "median_trade_bps": (0, 10000),
    "max_trade_bps": (0, 10000), "unique_traders": (0, 128), "repeat_trader_bps": (0, 10000), "whale_bps": (0, 10000),
    "sniper_bps": (0, 10000), "grad_progress_bps": (0, 10000), "impact_small_bps": (0, 10000),
    "impact_large_bps": (0, 10000), "price_chg_20_bps": (-10000, 100000), "price_chg_100_bps": (-10000, 100000),
    "drawdown_bps": (0, 10000), "price_vs_launch_bps": (-10000, 100000), "curve_phase_i": (0, 3),
    "creator_prior_launches": (0, 100), "creator_prior_grads": (0, 100), "creator_prior_win_bps": (0, 10000),
    "creator_self_buy_bps": (0, 10000), "first_buyers_conc_bps": (0, 10000), "creator_tier_i": (0, 3),
    "fee_bps_total": (0, 3000),
    # lab additions (seconds-based windows; the engine's buy_pct)
    "buy_pct": (0, 100), "age_s": (0, 10 ** 8), "since_first_blocks": (0, 10 ** 8),
    "trades_10s": (0, 10 ** 5), "trades_30s": (0, 10 ** 5), "trades_60s": (0, 10 ** 5), "trades_300s": (0, 10 ** 5),
    "buy_flow_30s_bps": (0, 10000), "buy_flow_60s_bps": (0, 10000), "buy_flow_300s_bps": (0, 10000),
    "ret_10s_bps": (-10000, 10 ** 6), "ret_30s_bps": (-10000, 10 ** 6), "ret_60s_bps": (-10000, 10 ** 6),
    "ret_300s_bps": (-10000, 10 ** 6), "uniq_traders_60s": (0, 10 ** 4),
    "fee_bps": (0, 3000), "breakeven_bps": (0, 10 ** 6),
}
REGIME_FEATURES = {
    "mkt_trades_300s": (0, 10 ** 6), "mkt_tokens_active_300s": (0, 10 ** 5), "mkt_new_tokens_3600s": (0, 10 ** 5),
    "hour_utc": (0, 23),
}
EXIT_BOUNDS = {"tp_bps": (50, 100000), "sl_bps": (50, 10000), "trail_bps": (50, 10000), "time_s": (1, 86400)}
FLOW_BOUNDS = {"window_s": (2, 3600), "max_buy_bps": (0, 10000), "min_trades": (1, 100)}
SIZE_BOUNDS = {"notional_wei": (10 ** 13, 10 ** 19), "frac_bps": (1, 10000), "impact_bps": (10, 5000),
               "min_wei": (10 ** 13, 10 ** 19), "max_wei": (10 ** 13, 10 ** 19)}
W_BOUNDS = (-100, 100)
SCORE_BOUNDS = (-800, 800)
TOKEN_CAP_BOUNDS = (0, 1000)
DEFAULT_NOTIONAL_WEI = 10 ** 15            # 0.001 ETH: the EXP-TI-1 declared fixed notional
SECONDS_PER_BLOCK = 0.105


class GenomeError(ValueError):
    pass


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256(s):
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


def _is_int(v):
    return type(v) is int


def _int_in(v, lo, hi, what):
    if not _is_int(v) or not lo <= v <= hi:
        raise GenomeError("%s must be an int in [%s, %s], got %r" % (what, lo, hi, v))


def _keys(d, required, what, optional=()):
    if not isinstance(d, dict):
        raise GenomeError("%s must be an object" % what)
    extra = set(d) - set(required) - set(optional)
    missing = set(required) - set(d)
    if extra:
        raise GenomeError("%s: unknown keys %s" % (what, sorted(extra)))
    if missing:
        raise GenomeError("%s: missing keys %s" % (what, sorted(missing)))


def _cond(c, feats, what):
    _keys(c, ("f", "op", "x", "null", "w"), what)
    if c["f"] not in feats:
        raise GenomeError("%s: unknown feature %r" % (what, c["f"]))
    if c["op"] not in OPS:
        raise GenomeError("%s: op must be one of %s" % (what, OPS))
    lo, hi = feats[c["f"]]
    _int_in(c["x"], lo, hi, what + ".x")
    if c["null"] not in ("pass", "fail"):
        raise GenomeError("%s: null must be pass|fail" % what)
    _int_in(c["w"], W_BOUNDS[0], W_BOUNDS[1], what + ".w")


def validate(g, extra_features=None):
    """Strict validation of a normalized genome. Returns g. `extra_features` = {name: (lo, hi)} registered by a
    FeatureEngine plugin (e.g. a canary); genomes may only reference features that exist in the registry."""
    feats = dict(FEATURES)
    if extra_features:
        feats.update(extra_features)
    _keys(g, ("schema", "entry", "exit", "size", "regime"), "genome", optional=("meta",))
    if g["schema"] != SCHEMA:
        raise GenomeError("schema must be %r" % SCHEMA)
    e = g["entry"]
    _keys(e, ("mode", "conds", "min_score", "max_entries_per_token"), "entry")
    if e["mode"] not in ("all", "score"):
        raise GenomeError("entry.mode must be all|score")
    if not isinstance(e["conds"], list) or len(e["conds"]) > MAX_CONDS:
        raise GenomeError("entry.conds must be a list of <= %d" % MAX_CONDS)
    for i, c in enumerate(e["conds"]):
        _cond(c, feats, "entry.conds[%d]" % i)
    _int_in(e["min_score"], SCORE_BOUNDS[0], SCORE_BOUNDS[1], "entry.min_score")
    _int_in(e["max_entries_per_token"], TOKEN_CAP_BOUNDS[0], TOKEN_CAP_BOUNDS[1], "entry.max_entries_per_token")
    x = g["exit"]
    _keys(x, ("tp_bps", "sl_bps", "trail_bps", "time_s", "flow_rev", "grad"), "exit")
    for k in ("tp_bps", "sl_bps", "trail_bps"):
        if x[k] is not None:
            _int_in(x[k], EXIT_BOUNDS[k][0], EXIT_BOUNDS[k][1], "exit." + k)
    _int_in(x["time_s"], EXIT_BOUNDS["time_s"][0], EXIT_BOUNDS["time_s"][1], "exit.time_s")
    if x["flow_rev"] is not None:
        _keys(x["flow_rev"], tuple(FLOW_BOUNDS), "exit.flow_rev")
        for k, (lo, hi) in FLOW_BOUNDS.items():
            _int_in(x["flow_rev"][k], lo, hi, "exit.flow_rev." + k)
    if x["grad"] not in GRAD_POLICIES:
        raise GenomeError("exit.grad must be one of %s" % (GRAD_POLICIES,))
    s = g["size"]
    if not isinstance(s, dict) or s.get("mode") not in ("fixed", "depth"):
        raise GenomeError("size.mode must be fixed|depth")
    if s["mode"] == "fixed":
        _keys(s, ("mode", "notional_wei"), "size")
        _int_in(s["notional_wei"], *SIZE_BOUNDS["notional_wei"], what="size.notional_wei")
    else:
        _keys(s, ("mode", "frac_bps", "impact_bps", "min_wei", "max_wei"), "size")
        for k in ("frac_bps", "impact_bps", "min_wei", "max_wei"):
            _int_in(s[k], SIZE_BOUNDS[k][0], SIZE_BOUNDS[k][1], "size." + k)
        if s["min_wei"] > s["max_wei"]:
            raise GenomeError("size.min_wei > size.max_wei")
    r = g["regime"]
    _keys(r, ("conds",), "regime")
    if not isinstance(r["conds"], list) or len(r["conds"]) > MAX_REGIME_CONDS:
        raise GenomeError("regime.conds must be a list of <= %d" % MAX_REGIME_CONDS)
    for i, c in enumerate(r["conds"]):
        _cond(c, REGIME_FEATURES, "regime.conds[%d]" % i)
    if "meta" in g and not isinstance(g["meta"], dict):
        raise GenomeError("meta must be an object")
    try:
        canon(g)
    except (TypeError, ValueError) as ex:
        raise GenomeError("not JSON-serialisable: %s" % ex)
    return g


def cond(f, op, x, null="pass", w=1):
    return {"f": f, "op": op, "x": int(x), "null": null, "w": int(w)}


def make(conds=(), mode="all", min_score=0, max_entries_per_token=0, tp_bps=None, sl_bps=None, trail_bps=None,
         time_s=21, flow_rev=None, grad="unquoted_last", size=None, regime=(), meta=None, extra_features=None):
    """Builder that fills every key and validates."""
    g = {"schema": SCHEMA,
         "entry": {"mode": mode, "conds": [dict(c) for c in conds], "min_score": int(min_score),
                   "max_entries_per_token": int(max_entries_per_token)},
         "exit": {"tp_bps": tp_bps, "sl_bps": sl_bps, "trail_bps": trail_bps, "time_s": int(time_s),
                  "flow_rev": dict(flow_rev) if flow_rev else None, "grad": grad},
         "size": dict(size) if size else {"mode": "fixed", "notional_wei": DEFAULT_NOTIONAL_WEI},
         "regime": {"conds": [dict(c) for c in regime]}}
    if meta:
        g["meta"] = dict(meta)
    return validate(g, extra_features)


def strip_meta(g):
    return {k: v for k, v in g.items() if k != "meta"}


def genome_hash(g):
    return sha256(canon(strip_meta(g)))


def short(g):
    return genome_hash(g)[:16]


def name(g):
    return (g.get("meta") or {}).get("name") or short(g)


def loads(text, extra_features=None):
    return validate(json.loads(text), extra_features)


def dumps(g):
    return canon(g)


def exit_key(g):
    """Hash of the parts that determine a trade's outcome once entered (exit + size): outcome cache key."""
    return sha256(canon({"exit": g["exit"], "size": g["size"]}))


def entry_key(g):
    return sha256(canon({"entry": g["entry"], "regime": g["regime"]}))


def horizon_s(g):
    return g["exit"]["time_s"]


def species(g):
    """Speciation by holding horizon (seconds)."""
    t = g["exit"]["time_s"]
    return "scalp<=60s" if t <= 60 else "short<=10m" if t <= 600 else "long>10m"


def blocks_to_s(blocks):
    return max(1, int(round(blocks * SECONDS_PER_BLOCK)))


# --------------------------------------------------------------------------- reference genomes (baselines)
MODEL_EXIT = {"tp_bps": 600, "sl_bps": 400, "trail_bps": None, "time_s": blocks_to_s(200), "flow_rev": None,
              "grad": "unquoted_last"}          # brain.py:576-579 hard-coded model exit, 200 blocks ~ 21 s


def model_exit_genome(conds=(), name_="model_exit", size=None):
    return make(conds=conds, size=size, meta={"name": name_, "origin": "brain.py model exit 600/400/200blk"},
                **{k: v for k, v in MODEL_EXIT.items()})


def frozen_rule_b1(size=None):
    """B1: trades>=6 & buy_pct>=60 (EXP-TI-1 frozen rule) with the current model exit."""
    return model_exit_genome([cond("trades", ">=", 6), cond("buy_pct", ">=", 60)], "B1_trades6_buy60_model_exit", size)


def always_enter(exit_=None, name_="always_enter", size=None):
    ex = dict(MODEL_EXIT if exit_ is None else exit_)
    return make(conds=[], size=size, meta={"name": name_}, **ex)


# region param -> (feature, op, neutral value or None).  A condition at its neutral value passes everything and is dropped.
_COMP_MAP = {
    "awareness": {"min_trades": ("trades", ">=", None), "min_buy_pct": ("buy_pct", ">=", 0),
                  "max_age_blocks": ("age_blocks", "<=", None)},
    "timing": {"delay_blocks": ("since_first_blocks", ">=", 0)},
    "risk": {"conviction_min": ("buy_pct", ">=", 0)},
    "flow": {"min_unique_traders": ("unique_traders", ">=", 0), "max_whale_bps": ("whale_bps", "<=", 10000),
             "min_velocity": ("trades_per_100b", ">=", 0), "max_sniper_bps": ("sniper_bps", "<=", 10000)},
    "curve": {"grad_min_bps": ("grad_progress_bps", ">=", 0), "grad_max_bps": ("grad_progress_bps", "<=", 10000),
              "max_impact_bps": ("impact_small_bps", "<=", 10000), "max_drawdown_bps": ("drawdown_bps", "<=", 10000),
              "min_chg_bps": ("price_chg_20_bps", ">=", -10000)},
    "provenance": {"min_creator_win_bps": ("creator_prior_win_bps", ">=", 0),
                   "max_prior_launches": ("creator_prior_launches", "<=", 100),
                   "max_creator_self_buy_bps": ("creator_self_buy_bps", "<=", 10000),
                   "max_first_conc_bps": ("first_buyers_conc_bps", "<=", 10000)},
}
ENGINE_DEPTH_ORDER_BPS, ENGINE_DEPTH_IMPACT_BPS, ENGINE_MIN_ORDER_WEI = 100, 500, 100 * 10 ** 12   # risk.json


def composition_genome(params, name_=None, sizing="fixed", notional_wei=DEFAULT_NOTIONAL_WEI):
    """A deterministic brain composition (dict region -> params, 3 or 6 regions) as a genome.
    Entry: awareness (trades, buy_pct, age) + timing delay + risk conviction + flow/curve/provenance gates where an
    unknown (None) signal passes (signals.region_ok semantics). Exit: the timing seed's TP/SL/max-hold (blocks -> s).
    One entry per token (brain Book.attempted). sizing='engine' reproduces the depth cap (1% of the 5%-impact sell
    depth x size_pct, min order 100 micro); 'fixed' uses the declared EXP-TI-1 notional."""
    conds = {}
    for region, pmap in _COMP_MAP.items():
        for k, v in (params.get(region) or {}).items():
            if k not in pmap:
                continue
            f, op, neutral = pmap[k]
            if neutral is not None and v == neutral:
                continue
            key = (f, op)
            if key in conds:       # merge (both are lower bounds or both upper bounds): keep the tighter one
                v = max(v, conds[key]) if op == ">=" else min(v, conds[key])
            conds[key] = v
    cl = [cond(f, op, v, null=("fail" if f in ("trades", "buy_pct", "age_blocks", "since_first_blocks") else "pass"))
          for (f, op), v in sorted(conds.items())]
    ti = params["timing"]
    if sizing == "engine":
        size = {"mode": "depth", "frac_bps": ENGINE_DEPTH_ORDER_BPS * params["risk"]["size_pct"] // 100,
                "impact_bps": ENGINE_DEPTH_IMPACT_BPS, "min_wei": ENGINE_MIN_ORDER_WEI, "max_wei": 10 ** 19}
    else:
        size = {"mode": "fixed", "notional_wei": notional_wei}
    return make(conds=cl, max_entries_per_token=1, tp_bps=ti["take_profit_bps"], sl_bps=ti["stop_bps"],
                time_s=blocks_to_s(ti["max_hold_blocks"]), size=size,
                meta={"name": name_ or "composition", "origin": "brain.SEEDS composition", "sizing": sizing})


def deepcopy(g):
    return copy.deepcopy(g)
