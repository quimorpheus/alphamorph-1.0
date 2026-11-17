"""Point-in-time feature store (L2) for the lab.

One forward pass over the stream. At each ELIGIBLE OPPORTUNITY the feature row is computed from state built only from
observations with id <= the decision observation (as_of_id) -- the pass never looks ahead. Eligibility (EXP-TI-1 unit):
a VALID trade observation of an un-graduated token with a known creation record, more than 5 s after launch, with at
least 3 trades, sampled at most once per token per 10 s.

Features: the 27 degenbrain/signals.py SIGNAL_FEATURES (computed by signals' own Track + signals_for, unmodified; the two
enums are mapped to ints), the engine's buy_pct (last-10-trade buy count %), seconds-based windows (trades, buy flow,
returns, unique traders), per-token fee and the breakeven move for a reference round trip, and market-regime features.

Leakage guard: feature PLUGINS (extra features) receive a ctx with the full stream and the current position, which is
exactly how look-ahead bugs happen. `leakage_check` rebuilds the store on truncated prefixes of the stream and compares
every feature of every opportunity at or before the cut: a point-in-time feature cannot change when the future is
removed. Mismatching features are reported as leaky and genomes using them are rejected (`assert_no_leak`)."""
import bisect
import collections
from types import SimpleNamespace

from .. import signals as sg
from ..paper import BPS, curve_sell, v2_buy_wei, v2_sell
from . import genome as G
from .data import stream_hash
from .genome import canon, sha256
from .validity import MARK_POLICIES, check_interface, default as default_validity
LOAD_WINDOW_BLOCKS = 600       # execrecon load covariate: feed observations in the 600 blocks before the decision

PHANTOM_WEI_DEFAULT = 1680000000000000000     # Pons virtual quote reserve at launch (~1.68 ETH)
LEGACY_FEE_BPS = 200                         # risk.json fee_bps for tokens without per-token fees (flagged)
WINDOWS_S = (10, 30, 60, 300)
OPP_MIN_AGE_S, OPP_MIN_TRADES, OPP_SPACING_S = 5, 3, 10
CURVE_PHASE_I = {p: i for i, p in enumerate(sg.CURVE_PHASES)}
CREATOR_TIER_I = {p: i for i, p in enumerate(sg.CREATOR_TIERS)}


class LeakageError(ValueError):
    pass


class TokState:
    """Per-token state; also the `token_state` handed to the validity filter (state BEFORE the observation)."""
    __slots__ = ("token", "sig", "trades", "created", "created_block", "created_ts", "first_block", "recent",
                 "graduated", "last_vq", "last_vt", "win_trades", "win_px", "phantom_wei", "fee", "fee_default",
                 "last_opp_ts", "nquotes")

    def __init__(self, token, block):
        self.token = token
        self.sig = sg.Track()
        self.trades = 0
        self.created = False
        self.created_block = None
        self.created_ts = None
        self.first_block = block
        self.recent = collections.deque(maxlen=10)
        self.graduated = False
        self.last_vq = self.last_vt = None
        self.win_trades = collections.deque()      # (ts, is_buy, amt, trader) last 300 s
        self.win_px = collections.deque()          # (ts, price_scaled) for return windows
        self.phantom_wei = PHANTOM_WEI_DEFAULT
        self.fee = LEGACY_FEE_BPS
        self.fee_default = True
        self.last_opp_ts = None
        self.nquotes = 0


class _SigView:
    """Adapter giving signals.signals_for the attributes of brain.TokenState it reads."""
    __slots__ = ("sig", "trades", "created_block", "first_block")

    def __init__(self, st):
        self.sig, self.trades, self.created_block, self.first_block = st.sig, st.trades, st.created_block, st.first_block


def breakeven_bps(vq, vt, fee_bps, notional_wei, gas_wei):
    """Price rise needed for an immediate paper-v2 round trip of `notional_wei` (fee both sides, impact, 2 gas) to
    break even, in bps (approximation: sell value scales linearly with price for small sizes)."""
    q = v2_buy_wei(notional_wei, vq, vt, fee_bps)
    if q is None:
        return None
    net = notional_wei - q["fee_wei"]
    proceeds = v2_sell(vq + net, vt - q["qty"], q["qty"], fee_bps)[2]
    if proceeds <= 0:
        return None
    return max(0, min(10 ** 6, (q["spent_wei"] + 2 * gas_wei) * BPS // proceeds - BPS))


class Dataset:
    """Opportunities (with point-in-time features) + per-token valid price paths for the evaluator."""

    def __init__(self):
        self.opps = []                 # dicts: i, id, token, ts, block, vq, vt, fee, phantom, feat, regime, flags
        self.paths = {}                # token -> list of (id, ts, code, vq, vt, is_buy, amt); code T/M/G
        self.path_ids = {}
        self.path_ts = {}
        self.quarantine = collections.Counter()
        self.meta = {}
        self.end_ts = None
        self.extra_bounds = {}

    def finalize(self):
        for t, p in self.paths.items():
            self.path_ids[t] = [x[0] for x in p]
            self.path_ts[t] = [x[1] for x in p]

    def feature_hash(self):
        return sha256(canon([[o["id"], o["feat"], o["regime"]] for o in self.opps]))

    def subset_idx(self, t0, t1):
        """Opportunity indices with t0 <= ts < t1 (opps are chronological)."""
        ts = [o["ts"] for o in self.opps]
        return list(range(bisect.bisect_left(ts, t0), bisect.bisect_left(ts, t1)))


def build(stream, validity=None, extra_features=None, ref_notional_wei=G.DEFAULT_NOTIONAL_WEI, ref_gas_wei=2 * 10 ** 12,
          role="DEV", marks="exclude"):
    """Single pass. `extra_features` = {name: (fn(ctx) -> int|None, (lo, hi))} plugins (ctx: stream, pos, obs, st, feat).
    `validity`: filter object (default validity.QualityValidity = degenbrain/quality.py v1). `marks`: "exclude"
    (default: marks never reach features/prices/exits; trades only) or "include" (valid marks are price points).
    Returns a Dataset."""
    if marks not in MARK_POLICIES:
        raise ValueError("marks must be one of %s" % (MARK_POLICIES,))
    filt = check_interface(validity if validity is not None else default_validity())
    if callable(getattr(filt, "reset", None)):
        filt.reset()
    marks_excluded = 0
    load_q = collections.deque()       # blocks of every recorded observation (pre-validation) for the load covariate
    extra_features = extra_features or {}
    ds = Dataset()
    ds.extra_bounds = {k: v[1] for k, v in extra_features.items()}
    toks = {}
    creators = sg.CreatorTable()
    mkt_tr = collections.deque()       # (ts, token)
    mkt_cnt = collections.Counter()
    mkt_new = collections.deque()      # ts of creations
    for pos, o in enumerate(stream):
        if type(o.block) is int:
            load_q.append(o.block)
        st = toks.get(o.token)
        if st is None:
            st = toks[o.token] = TokState(o.token, o.block)
        ok, reason = filt.is_valid(o, st)
        if not ok:
            ds.quarantine[reason] += 1
            continue
        k, p = o.kind, o.p
        if k == "mark" and marks == "exclude":
            marks_excluded += 1
            continue
        if k == "created":
            st.created, st.created_block, st.created_ts = True, o.block, o.ts
            vq0 = p.get("vQuote") or p.get("virtualQuote")
            if type(vq0) is int and vq0 > 0:
                st.phantom_wei = vq0
            fee = sg.token_fee_bps(p)
            st.fee, st.fee_default = (fee, False) if fee is not None else (LEGACY_FEE_BPS, True)
            st.sig.on_created(o.block, p, creators)
            mkt_new.append(o.ts)
            continue
        if k == "graduated":
            st.graduated = True
            st.sig.on_graduated(creators)
            ds.paths.setdefault(o.token, []).append((o.id, o.ts, "G", st.last_vq, st.last_vt, None, 0))
            continue
        vq, vt = p["vQuote"], p["vToken"]
        st.last_vq, st.last_vt = vq, vt
        st.nquotes += 1
        pr = sg.price_scaled(vq, vt)
        st.win_px.append((o.ts, pr))
        while len(st.win_px) >= 2 and st.win_px[1][0] <= o.ts - WINDOWS_S[-1]:
            st.win_px.popleft()
        if k == "mark":
            ds.paths.setdefault(o.token, []).append((o.id, o.ts, "M", vq, vt, None, 0))
            continue
        # trade
        buy, amt = bool(p.get("isBuy")), int(p.get("quoteAmt") or 0)
        ds.paths.setdefault(o.token, []).append((o.id, o.ts, "T", vq, vt, buy, amt))
        st.trades += 1
        st.recent.append(1 if buy else 0)
        st.sig.on_trade(o.block, p, st.first_block, creators)
        st.win_trades.append((o.ts, buy, amt, p.get("trader")))
        while st.win_trades and st.win_trades[0][0] <= o.ts - WINDOWS_S[-1]:
            st.win_trades.popleft()
        mkt_tr.append((o.ts, o.token))
        mkt_cnt[o.token] += 1
        while mkt_tr and mkt_tr[0][0] <= o.ts - 300:
            _, t0 = mkt_tr.popleft()
            mkt_cnt[t0] -= 1
            if not mkt_cnt[t0]:
                del mkt_cnt[t0]
        while mkt_new and mkt_new[0] <= o.ts - 3600:
            mkt_new.popleft()
        # eligibility
        if (st.graduated or not st.created or st.trades < OPP_MIN_TRADES or o.ts - st.created_ts <= OPP_MIN_AGE_S
                or (st.last_opp_ts is not None and o.ts - st.last_opp_ts < OPP_SPACING_S)):
            continue
        st.last_opp_ts = o.ts
        while load_q and load_q[0] < o.block - LOAD_WINDOW_BLOCKS:
            load_q.popleft()
        feat = _features(st, o, vq, vt, pr, ref_notional_wei, ref_gas_wei)
        flags = ("fee_default",) if st.fee_default else ()
        ctx = SimpleNamespace(stream=stream, pos=pos, obs=o, st=st, feat=feat)
        for name in sorted(extra_features):
            v = extra_features[name][0](ctx)
            feat[name] = None if v is None else int(v)
        regime = {"mkt_trades_300s": len(mkt_tr), "mkt_tokens_active_300s": len(mkt_cnt),
                  "mkt_new_tokens_3600s": len(mkt_new), "hour_utc": (o.ts // 3600) % 24}
        ds.opps.append({"i": len(ds.opps), "id": o.id, "as_of_id": o.id, "token": o.token, "ts": o.ts,
                        "block": o.block, "vq": vq, "vt": vt, "fee": st.fee, "phantom": st.phantom_wei,
                        "feat": feat, "regime": regime, "flags": flags, "load600b": len(load_q)})
    ds.finalize()
    ds.end_ts = stream[-1].ts if stream else None
    ds.meta = {"role": role, "validity_version": filt.version, "marks_policy": marks, "marks_excluded": marks_excluded,
               "validity_flags": dict(sorted((getattr(filt, "flag_counts", None) or {}).items())),
               "n_obs": len(stream), "n_opps": len(ds.opps),
               "n_tokens_opps": len({o["token"] for o in ds.opps}), "quarantine": dict(ds.quarantine),
               "ref_notional_wei": ref_notional_wei, "ref_gas_wei": ref_gas_wei,
               "extra_features": sorted(extra_features), "stream_hash": stream_hash(stream) if stream else None,
               "first_ts": stream[0].ts if stream else None, "last_ts": ds.end_ts,
               "opp_rule": {"min_age_s": OPP_MIN_AGE_S, "min_trades": OPP_MIN_TRADES, "spacing_s": OPP_SPACING_S}}
    ds.meta["feature_hash"] = ds.feature_hash()
    return ds


def _px_at(win_px, t):
    """Price of the last quote with ts <= t (None if the window has none)."""
    best = None
    for ts, pr in win_px:
        if ts <= t:
            best = pr
        else:
            break
    return best


def _features(st, o, vq, vt, pr, ref_notional_wei, ref_gas_wei):
    s = sg.signals_for(_SigView(st), {"block": o.block}, (vq, vt))
    f = {k: v for k, v in s.items() if k not in ("curve_phase", "creator_tier")}
    f["curve_phase_i"] = CURVE_PHASE_I[s["curve_phase"]]
    f["creator_tier_i"] = CREATOR_TIER_I[s["creator_tier"]]
    f["buy_pct"] = sum(st.recent) * 100 // max(1, len(st.recent))
    f["age_s"] = o.ts - st.created_ts
    f["since_first_blocks"] = max(0, o.block - st.first_block)
    wt = st.win_trades
    for w in WINDOWS_S:
        rows = [r for r in wt if r[0] > o.ts - w]
        f["trades_%ds" % w] = len(rows)
        if w >= 30:
            tot = sum(r[2] for r in rows)
            f["buy_flow_%ds_bps" % w] = sum(r[2] for r in rows if r[1]) * BPS // tot if tot > 0 else None
        then = _px_at(st.win_px, o.ts - w)
        f["ret_%ds_bps" % w] = (max(-BPS, min(10 ** 6, (pr - then) * BPS // then)) if then and pr else None)
    f["uniq_traders_60s"] = len({r[3] for r in wt if r[0] > o.ts - 60 and r[3]})
    f["fee_bps"] = st.fee
    f["breakeven_bps"] = breakeven_bps(vq, vt, st.fee, ref_notional_wei, ref_gas_wei)
    return f


# --------------------------------------------------------------------------- leakage guard
def leakage_check(stream, n_cuts=3, build_kwargs=None, cuts=None):
    """Rebuild on prefixes stream[:cut] and compare every feature of every opportunity with as_of_id <= the cut's
    last id. Returns {"leaky": [feature,...], "checked_rows": n, "cuts": [...]} (deterministic cut positions)."""
    build_kwargs = dict(build_kwargs or {})
    full = build(stream, **build_kwargs)
    by_id = {o["id"]: o for o in full.opps}
    if cuts is None:
        cuts = [len(stream) * (j + 1) // (n_cuts + 1) for j in range(n_cuts)]
    leaky, checked = set(), 0
    for c in cuts:
        part = build(stream[:c], **build_kwargs)
        for o in part.opps:
            ref = by_id.get(o["id"])
            if ref is None:
                leaky.add("__opportunity_set__")
                continue
            checked += 1
            for name in set(o["feat"]) | set(ref["feat"]):
                if o["feat"].get(name) != ref["feat"].get(name):
                    leaky.add(name)
            for name in o["regime"]:
                if o["regime"][name] != ref["regime"].get(name):
                    leaky.add(name)
    return {"leaky": sorted(leaky), "checked_rows": checked, "cuts": cuts}


def genome_features(g):
    return sorted({c["f"] for c in g["entry"]["conds"]} | {c["f"] for c in g["regime"]["conds"]})


def assert_no_leak(g, leak_report):
    bad = sorted(set(genome_features(g)) & set(leak_report["leaky"]))
    if bad:
        raise LeakageError("genome %s uses features that failed the leakage test: %s" % (G.short(g), bad))
    return True
