"""Signals: the per-token, on-chain-derived feature set the brain's regions and the AI market projection read.

Everything here is a pure, deterministic function of the stored observation stream (payloads of created / trade /
graduated observations). No network, no clock, no randomness: replaying the same stored observations yields the same
signals. A feature that cannot be computed (missing payload field, too little history) is None and every rule
treats None as "pass" (unknown never blocks and never helps). All numbers are bounded ints; the only strings are the
two small enums. See docs/SIGNALS.md for exact definitions and units."""
from collections import deque

BPS = 10000
HIST = 128                 # trades remembered per token (price/size windows)
TRADER_CAP = 128           # distinct traders tracked per token (first-come; later new traders are ignored)
CREATOR_CAP = 5000         # distinct creators in the table (oldest evicted first, deterministic)
SNIPE_BLOCKS = 5           # a buy within this many blocks of the reference block is a "sniper" buy
FIRST_BUYS = 5             # first-buyer concentration looks at the first N buys
SHORT_N, LONG_N = 10, 50   # buy-flow windows (trades)
SIZE_N = 20                # trade-size window (trades)
CHG_SHORT, CHG_LONG = 20, 100          # price-change windows (trades back)
VEL_BLOCKS = 100           # velocity window
ACCEL_HALF = 50            # acceleration compares two 50-block halves
SMALL_ORDER_WEI, LARGE_ORDER_WEI = 10 ** 16, 10 ** 17    # 0.01 / 0.1 quote units for depth impact
P_SCALE = 10 ** 18

SIGNAL_FEATURES = (
    # basic
    "trades", "age_blocks",
    # flow
    "trades_per_100b", "trade_accel", "buy_flow_short_bps", "buy_flow_long_bps", "median_trade_bps",
    "max_trade_bps", "unique_traders", "repeat_trader_bps", "whale_bps", "sniper_bps",
    # curve
    "grad_progress_bps", "impact_small_bps", "impact_large_bps", "price_chg_20_bps", "price_chg_100_bps",
    "drawdown_bps", "price_vs_launch_bps", "curve_phase",
    # provenance
    "creator_prior_launches", "creator_prior_grads", "creator_prior_win_bps", "creator_self_buy_bps",
    "first_buyers_conc_bps", "creator_tier",
    # fees (Pons V2 per-token: feeBps + creatorTaxBps from the stored 'created' payload; None when unknown)
    "fee_bps_total",
)
MAX_TOKEN_FEE_BPS = 3000    # feeBps + creatorTaxBps above this is treated as unreadable garbage (-> legacy flat fee)
CURVE_PHASES = ("unknown", "early", "mid", "late")
CREATOR_TIERS = ("unknown", "new", "serial", "proven")


def token_fee_bps(p):
    """Per-token total fee in bps (feeBps + creatorTaxBps) from a 'created' payload, or None if either is missing or
    not a sane int. Pure; shared by the paper engine and signals so both read the same number."""
    f, t = p.get("feeBps"), p.get("creatorTaxBps")
    if type(f) is not int or type(t) is not int or f < 0 or t < 0 or f + t > MAX_TOKEN_FEE_BPS:
        return None
    return f + t


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def cdiv(a, b):
    return -(-a // b)


def price_scaled(vq, vt):
    """Spot price as an integer: quote wei per 1e18-scaled token wei (vq * 1e18 // vt). 0 if undefined."""
    return vq * P_SCALE // vt if vt > 0 and vq > 0 else 0


def impact_bps(vq, vt, quote_in):
    """Price impact in bps (clamped 0..10000) of a fee-free constant-product buy of `quote_in` wei."""
    if vq <= 0 or vt <= 0 or quote_in <= 0:
        return None
    out = vt - cdiv(vq * vt, vq + quote_in)
    rest = vt - out
    if rest <= 0:
        return BPS
    return _clamp((vq + quote_in) * vt * BPS // (vq * rest) - BPS, 0, BPS)


def median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if s else None      # upper median: deterministic for even n


def graduation_progress_bps(vq_now, vq_init, threshold):
    """realRaised / graduationThreshold in bps (0..10000). realRaised = vQuote_now - vQuote_at_creation."""
    if not threshold or threshold <= 0 or vq_init is None or vq_init <= 0 or vq_now is None:
        return None
    return _clamp((vq_now - vq_init) * BPS // threshold, 0, BPS)


def exit_signals(cost, value, entry_block, block, peak_value):
    """EXIT region helper (pure): unrealized return in bps (>= -10000), blocks held, drawdown from the position's
    peak value in bps (0..10000). `peak_value` is the highest mark seen so far (caller tracks it)."""
    if cost <= 0:
        return {"unrealized_bps": None, "held_blocks": max(0, block - entry_block), "drawdown_bps": None}
    peak = max(peak_value or 0, value)
    return {"unrealized_bps": max(-BPS, (value - cost) * BPS // cost),
            "held_blocks": max(0, block - entry_block),
            "drawdown_bps": _clamp((peak - value) * BPS // peak, 0, BPS) if peak > 0 else 0}


class CreatorTable:
    """creator -> [launches, graduations, wins]. Rebuilt identically by replay (derived from observations only)."""

    def __init__(self):
        self.t = {}

    def prior(self, creator):
        r = self.t.get(creator)
        return (r[0], r[1], r[2]) if r else (0, 0, 0)

    def _row(self, creator):
        r = self.t.get(creator)
        if r is None:
            if len(self.t) >= CREATOR_CAP:
                del self.t[next(iter(self.t))]
            r = self.t[creator] = [0, 0, 0]
        return r

    def launch(self, creator):
        self._row(creator)[0] += 1

    def graduated(self, creator):
        self._row(creator)[1] += 1

    def win(self, creator):
        self._row(creator)[2] += 1


class Track:
    """Per-token accumulators. Updated from every trade/created/graduated observation (dormant regions or not)."""
    __slots__ = ("hist", "traders", "buyers", "buy_total", "sniper_buy", "first_buys", "creator", "ref_block",
                 "init_vq", "init_price", "peak_price", "threshold", "prior", "won", "grad_counted", "fee_total")

    def __init__(self):
        self.hist = deque(maxlen=HIST)       # (block, is_buy, quote_amt, vq, vt)
        self.traders = {}                    # trader -> trade count
        self.buyers = {}                     # trader -> buy notional
        self.buy_total = 0
        self.sniper_buy = 0
        self.first_buys = []                 # [(trader, quote_amt)] first FIRST_BUYS buys
        self.creator = None
        self.ref_block = None
        self.init_vq = None
        self.init_price = 0
        self.peak_price = 0
        self.threshold = None
        self.prior = None                    # (launches, grads, wins) of the creator BEFORE this launch
        self.won = False
        self.grad_counted = False
        self.fee_total = None

    def on_created(self, block, p, creators):
        self.ref_block = block
        cr = p.get("creator")
        self.creator = cr.lower() if isinstance(cr, str) else None
        vq = p.get("vQuote") or p.get("virtualQuote")
        self.init_vq = vq if isinstance(vq, int) and vq > 0 else None
        vt = p.get("vToken")
        if self.init_vq and isinstance(vt, int) and vt > 0:
            self.init_price = self.peak_price = price_scaled(self.init_vq, vt)
        th = p.get("graduationThreshold")
        self.threshold = th if isinstance(th, int) and th > 0 else None
        self.fee_total = token_fee_bps(p)
        if self.creator:
            self.prior = creators.prior(self.creator)
            creators.launch(self.creator)

    def on_trade(self, block, p, first_block, creators):
        try:
            buy, amt = bool(p["isBuy"]), int(p.get("quoteAmt") or 0)
            vq, vt = int(p["vQuote"]), int(p["vToken"])
        except (KeyError, TypeError, ValueError):
            return
        if self.ref_block is None:
            self.ref_block = first_block
        if self.init_vq is None and vq > 0:
            self.init_vq = vq                # no creation record: first seen reserves are the baseline
        pr = price_scaled(vq, vt)
        if self.init_price == 0 and pr > 0:
            self.init_price = pr
        if pr > self.peak_price:
            self.peak_price = pr
        self.hist.append((block, buy, amt, vq, vt))
        tr = p.get("trader")
        if isinstance(tr, str) and tr:
            if tr in self.traders or len(self.traders) < TRADER_CAP:
                self.traders[tr] = self.traders.get(tr, 0) + 1
            if buy:
                if tr in self.buyers or len(self.buyers) < TRADER_CAP:
                    self.buyers[tr] = self.buyers.get(tr, 0) + amt
                if len(self.first_buys) < FIRST_BUYS:
                    self.first_buys.append((tr, amt))
        if buy:
            self.buy_total += amt
            if block - self.ref_block <= SNIPE_BLOCKS:
                self.sniper_buy += amt
        if (not self.won and self.creator and self.init_price > 0 and self.peak_price >= 2 * self.init_price):
            self.won = True
            creators.win(self.creator)

    def on_graduated(self, creators):
        if self.creator and not self.grad_counted:
            self.grad_counted = True
            creators.graduated(self.creator)


def ingest(engine, ts_, obs):
    """Single hook called by Engine.process for every observation (created / trade / graduated)."""
    kind, p = obs["kind"], obs["payload"]
    if kind == "created":
        ts_.sig.on_created(obs["block"], p, engine.creators)
    elif kind == "trade":
        ts_.sig.on_trade(obs["block"], p, ts_.first_block, engine.creators)
    elif kind == "graduated":
        ts_.sig.on_graduated(engine.creators)


# ----------------------------------------------------------------------------- feature functions (pure)
def buy_flow_bps(hist, n):
    """Buy share of notional over the last n trades, bps (None if no volume)."""
    rows = list(hist)[-n:]
    tot = sum(r[2] for r in rows)
    if tot <= 0:
        return None
    return sum(r[2] for r in rows if r[1]) * BPS // tot


def velocity(hist, block):
    """(trades in the last 100 blocks, acceleration = last-50-block trades minus the prior-50-block trades)."""
    last = sum(1 for r in hist if block - r[0] < ACCEL_HALF)
    prev = sum(1 for r in hist if ACCEL_HALF <= block - r[0] < VEL_BLOCKS)
    return last + prev, last - prev


def trade_size_bps(hist, vq_now):
    """(median, max) of the last 20 trades' quote notional relative to current quote reserves, bps clamped 0..10000."""
    sizes = [r[2] for r in list(hist)[-SIZE_N:]]
    if not sizes or vq_now <= 0:
        return None, None
    return (_clamp((median(sizes) or 0) * BPS // vq_now, 0, BPS), _clamp(max(sizes) * BPS // vq_now, 0, BPS))


def price_change_bps(hist, n):
    """Price change vs. n trades ago, bps clamped to [-10000, 100000]. None without n+1 trades of history."""
    if len(hist) < n + 1:
        return None
    then, now = price_scaled(hist[-n - 1][3], hist[-n - 1][4]), price_scaled(hist[-1][3], hist[-1][4])
    if then <= 0 or now <= 0:
        return None
    return _clamp((now - then) * BPS // then, -BPS, 10 * BPS)


def curve_phase(progress):
    return "unknown" if progress is None else "early" if progress < 2500 else "mid" if progress < 7500 else "late"


def creator_tier(prior):
    if prior is None:
        return "unknown"
    n, grads, wins = prior
    return "new" if n == 0 else "proven" if (grads + wins) * 2 >= n and n >= 2 else "serial" if n >= 3 else "new"


def signals_for(ts_, obs, reserves, engine=None):
    """All SIGNAL_FEATURES for one token at one observation. ints / None / two small enums; never free text.
    `reserves` is (vQuote, vToken) or None."""
    tr = ts_.sig
    block = obs["block"]
    age_ref = ts_.created_block if ts_.created_block is not None else ts_.first_block
    out = dict.fromkeys(SIGNAL_FEATURES)
    out["trades"] = ts_.trades
    out["age_blocks"] = max(0, block - age_ref)
    h = tr.hist
    if h:
        out["buy_flow_short_bps"] = buy_flow_bps(h, SHORT_N)
        out["buy_flow_long_bps"] = buy_flow_bps(h, LONG_N)
        out["trades_per_100b"], out["trade_accel"] = velocity(h, block)
        out["price_chg_20_bps"] = price_change_bps(h, CHG_SHORT)
        out["price_chg_100_bps"] = price_change_bps(h, CHG_LONG)
    if tr.traders:
        out["unique_traders"] = len(tr.traders)
        out["repeat_trader_bps"] = sum(1 for c in tr.traders.values() if c >= 2) * BPS // len(tr.traders)
    if tr.buy_total > 0:
        out["whale_bps"] = max(tr.buyers.values()) * BPS // tr.buy_total if tr.buyers else None
        out["sniper_bps"] = tr.sniper_buy * BPS // tr.buy_total
        if tr.creator:
            out["creator_self_buy_bps"] = tr.buyers.get(tr.creator, 0) * BPS // tr.buy_total
    if len(tr.first_buys) >= 3:
        per = {}
        for t, a in tr.first_buys:
            per[t] = per.get(t, 0) + a
        tot = sum(per.values())
        out["first_buyers_conc_bps"] = max(per.values()) * BPS // tot if tot > 0 else None
    if reserves:
        vq, vt = reserves
        if h:
            out["median_trade_bps"], out["max_trade_bps"] = trade_size_bps(h, vq)
        out["impact_small_bps"] = impact_bps(vq, vt, SMALL_ORDER_WEI)
        out["impact_large_bps"] = impact_bps(vq, vt, LARGE_ORDER_WEI)
        pr = price_scaled(vq, vt)
        if tr.peak_price > 0 and pr > 0:
            out["drawdown_bps"] = _clamp((tr.peak_price - pr) * BPS // tr.peak_price, 0, BPS)
        if tr.init_price > 0 and pr > 0:
            out["price_vs_launch_bps"] = _clamp((pr - tr.init_price) * BPS // tr.init_price, -BPS, 10 * BPS)
        out["grad_progress_bps"] = graduation_progress_bps(vq, tr.init_vq, tr.threshold)
    out["curve_phase"] = curve_phase(out["grad_progress_bps"])
    if tr.prior is not None:
        out["creator_prior_launches"], out["creator_prior_grads"] = min(tr.prior[0], 100), min(tr.prior[1], 100)
        if tr.prior[0] > 0:
            out["creator_prior_win_bps"] = _clamp(tr.prior[2] * BPS // tr.prior[0], 0, BPS)
    out["creator_tier"] = creator_tier(tr.prior)
    out["fee_bps_total"] = tr.fee_total
    return out


# ----------------------------------------------------------------------------- region gates (pure)
def _le(v, cap):
    return v is None or v <= cap


def _ge(v, floor):
    return v is None or v >= floor


def region_ok(region, params, sg):
    """True if the token passes this NEW region's entry filter given signals `sg`. Unknown (None) always passes.
    Every region's neutral parameters pass everything."""
    if region == "flow":
        return (_ge(sg["unique_traders"], params["min_unique_traders"])
                and _le(sg["whale_bps"], params["max_whale_bps"])
                and _ge(sg["trades_per_100b"], params["min_velocity"])
                and _le(sg["sniper_bps"], params["max_sniper_bps"]))
    if region == "curve":
        g = sg["grad_progress_bps"]
        return (_ge(g, params["grad_min_bps"]) and _le(g, params["grad_max_bps"])
                and _le(sg["impact_small_bps"], params["max_impact_bps"])
                and _le(sg["drawdown_bps"], params["max_drawdown_bps"])
                and _ge(sg["price_chg_20_bps"], params["min_chg_bps"]))
    if region == "provenance":
        return (_ge(sg["creator_prior_win_bps"], params["min_creator_win_bps"])
                and _le(sg["creator_prior_launches"], params["max_prior_launches"])
                and _le(sg["creator_self_buy_bps"], params["max_creator_self_buy_bps"])
                and _le(sg["first_buyers_conc_bps"], params["max_first_conc_bps"]))
    return True
