"""Offline execution-cost model for Pons V2 curve trades (P1 "execution truth"). PURE: no I/O except `load_params`, no clock,
no randomness except an explicitly seeded `random.Random`. Nothing in the engine imports this module; it changes no behaviour.

What it models (all integers in wei unless stated; 1 micro = 1e12 wei):
  * chain-exact Pons V2 curve maths (fee + creator tax OFF the buy input, OFF the sell output, separate floors) -- the same
    integer order as `paper.v2_buy_wei` / `paper.v2_sell` / `pons.buy_tokens_out`; verified 0-wei against 1,817 real
    CurveBuy/CurveSell events (docs/EXEC-RECON.md);
  * the paper simulator v1 (frozen legacy maths, micro-floored) and v2, so a real trip can be compared with paper at equal size;
  * exact reserve replay from a token's CurveBuy/CurveSell event stream (initial reserves 1.68e18 / 1e27);
  * a calibrated gas model (gas units per tx kind x effective gas price, plus the per-trip approve);
  * an empirical latency model (decision -> landed block) as an inverse ECDF with deterministic draws;
  * `cost_roundtrip`: the realistic round-trip of a decision given a reserves path, size, fees, latency draws and the gas model.

Parameters live in docs/execmodel-params.json (written by degenbrain/execrecon.py, with provenance)."""
import bisect
import json
import random

BPS = 10000
WEI_MICRO = 10 ** 12
Q0 = 1680000000000000000           # initial getReserves() quote (phantom = 2/5 of the 4.2 ETH threshold)
T0 = 10 ** 27                      # initial token reserve (total supply)


# ----------------------------------------------------------------------------- chain maths (Pons V2, verified)
def chain_buy(x, q, t, fee_bps, tax_bps=0):
    """Buy with `x` wei. Returns dict(qty, fee_wei, tax_wei, net_wei). Fees are separate floors off the input."""
    fee, tax = x * fee_bps // BPS, x * tax_bps // BPS
    net = x - fee - tax
    qty = net * t // (q + net) if net > 0 and q + net > 0 else 0
    return {"qty": qty, "fee_wei": fee, "tax_wei": tax, "net_wei": net}


def chain_sell(qty, q, t, fee_bps, tax_bps=0):
    """Sell `qty` tokens. Returns dict(gross_wei, fee_wei, tax_wei, out_wei). Fees are separate floors off the output."""
    gross = qty * q // (t + qty) if t + qty > 0 else 0
    fee, tax = gross * fee_bps // BPS, gross * tax_bps // BPS
    return {"gross_wei": gross, "fee_wei": fee, "tax_wei": tax, "out_wei": gross - fee - tax}


def apply_event(q, t, kind, w):
    """Reserves after one CurveBuy (w = quoteIn, tokensOut, fee, tax) or CurveSell (w = tokensIn, quoteOut, fee, tax)."""
    if kind == "buy":
        return q + w[0] - w[2] - w[3], t - w[1]
    return q - (w[1] + w[2] + w[3]), t + w[0]


def check_event(q, t, kind, w):
    """True iff the event's amounts follow exactly from the pre-event reserves (q, t)."""
    if kind == "buy":
        net = w[0] - w[2] - w[3]
        return net * t // (q + net) == w[1]
    return w[0] * q // (t + w[0]) == w[1] + w[2] + w[3]


def infer_bps(amount, fee_wei):
    """The integer bps r with amount*r//BPS == fee_wei (smallest such r), or None."""
    if amount <= 0:
        return None
    r = fee_wei * BPS // amount
    for c in (r, r + 1):
        if amount * c // BPS == fee_wei:
            return c
    return None


def mid_price(q, t):
    """Marginal price in wei of quote per 1e18 tokens."""
    return q * 10 ** 18 // t if t else 0


# ----------------------------------------------------------------------------- paper simulator maths at a given size
def _curve_buy_v1(vq, vt, net_wei):           # == paper.curve_buy (rounded against the trader)
    if vq + net_wei <= 0 or vt <= 0:
        return 0
    return vt - (-(-(vq * vt) // (vq + net_wei)))


def _curve_sell_v1(vq, vt, tokens):           # == paper.curve_sell
    if vt + tokens <= 0:
        return 0
    return vq - (-(-(vq * vt) // max(vt + tokens, 1)))


def paper_v1_buy(size_micro, q, t, rate_bps):
    """paper.Book.buy (v1): pay `size_micro`, net = size*BPS//(BPS+rate) micro enters the curve. -> (qty, fee_micro)."""
    net = size_micro * BPS // (BPS + rate_bps)
    return _curve_buy_v1(q, t, net * WEI_MICRO), size_micro - net


def paper_v1_sell(qty, q, t, rate_bps):
    """paper.Book.sell (v1): gross floored to micro, fee floored -> (gross_micro, fee_micro, proceeds_micro)."""
    gross = _curve_sell_v1(q, t, qty) // WEI_MICRO
    fee = gross * rate_bps // BPS
    return gross, fee, gross - fee


def paper_v2_buy(size_micro, q, t, rate_bps):
    """paper v2 buy (summed rate as one floor, as the engine passes it) -> (qty, pay_micro, fee_wei)."""
    r = chain_buy(size_micro * WEI_MICRO, q, t, rate_bps, 0)
    return r["qty"], size_micro, r["fee_wei"]


def paper_v2_sell(qty, q, t, rate_bps):
    """paper v2 sell -> (gross_wei, fee_wei, proceeds_wei) at full wei precision."""
    r = chain_sell(qty, q, t, rate_bps, 0)
    return r["gross_wei"], r["fee_wei"], r["out_wei"]


def paper_roundtrip(version, size_micro, entry_qt, exit_qt, rate_bps, gas_micro=10):
    """Paper P&L in wei of one round trip at `size_micro` (v1 or v2 maths, flat gas per fill). entry_qt/exit_qt=(q, t)."""
    if version == 1:
        qty, _ = paper_v1_buy(size_micro, entry_qt[0], entry_qt[1], rate_bps)
        _, _, proceeds = paper_v1_sell(qty, exit_qt[0], exit_qt[1], rate_bps)
        return (proceeds - size_micro - 2 * gas_micro) * WEI_MICRO, qty
    qty, pay, _ = paper_v2_buy(size_micro, entry_qt[0], entry_qt[1], rate_bps)
    _, _, proceeds_w = paper_v2_sell(qty, exit_qt[0], exit_qt[1], rate_bps)
    return proceeds_w - pay * WEI_MICRO - 2 * gas_micro * WEI_MICRO, qty


# ----------------------------------------------------------------------------- reserves path from events
class ReservePath:
    """Exact curve reserves through time, rebuilt from the token's full CurveBuy/CurveSell stream since launch.
    events: iterable of dict(b=block, li=logIndex, k='buy'|'sell', w=[4 ints]). Every event is checked against the maths."""

    def __init__(self, events, q0=Q0, t0=T0):
        evs = sorted(events, key=lambda e: (e["b"], e["li"]))
        self.keys, self.before, self.after, self.mismatch = [], [], [], 0
        q, t = q0, t0
        for e in evs:
            w = [int(x) for x in e["w"]]
            if not check_event(q, t, e["k"], w):
                self.mismatch += 1
            self.keys.append((e["b"], e["li"]))
            self.before.append((q, t))
            q, t = apply_event(q, t, e["k"], w)
            self.after.append((q, t))
        self.q0, self.t0 = q0, t0
        self.n = len(evs)

    def state_before(self, block, log_index):
        """Reserves immediately before log (block, log_index)."""
        i = bisect.bisect_left(self.keys, (block, log_index))
        return self.after[i - 1] if i else (self.q0, self.t0)

    def state_end_of(self, block):
        """Reserves after every event of `block` (= getReserves() at that block)."""
        i = bisect.bisect_right(self.keys, (block, 1 << 62))
        return self.after[i - 1] if i else (self.q0, self.t0)

    def events_between(self, b0, b1):
        """Number of curve events in blocks (b0, b1]."""
        return bisect.bisect_right(self.keys, (b1, 1 << 62)) - bisect.bisect_right(self.keys, (b0, 1 << 62))


# ----------------------------------------------------------------------------- gas model
class GasModel:
    """cost(kind) = units[kind] * price_wei. kinds: buy, approve, sell. A round trip = buy + approve + sell (the executor
    approves exactly the held qty before every sell; approvals are never reused)."""

    def __init__(self, units, price_wei, approve_per_trip=1.0):
        self.units, self.price_wei, self.approve_per_trip = dict(units), int(price_wei), float(approve_per_trip)

    def cost_wei(self, kind):
        return int(self.units[kind]) * self.price_wei

    def roundtrip_wei(self):
        return self.cost_wei("buy") + self.cost_wei("sell") + int(round(self.approve_per_trip * self.cost_wei("approve")))

    def per_fill_micro(self):
        """Mean cost per fill (buy/sell, approve amortised over the trip's two fills) in micro-ETH, for the paper constant."""
        return self.roundtrip_wei() / 2 / WEI_MICRO

    @classmethod
    def from_params(cls, p):
        g = p["gas_model"]
        return cls(g["units"], g["price_wei"], g.get("approve_per_trip", 1.0))


# ----------------------------------------------------------------------------- latency model
class LatencyModel:
    """Empirical inverse-ECDF of a delay (blocks or seconds) with linear interpolation; draws are deterministic for a seed."""

    def __init__(self, samples):
        if not samples:
            raise ValueError("empty latency sample")
        self.xs = sorted(float(s) for s in samples)

    def quantile(self, u):
        u = min(max(float(u), 0.0), 1.0)
        n = len(self.xs)
        if n == 1:
            return self.xs[0]
        pos = u * (n - 1)
        i = int(pos)
        if i >= n - 1:
            return self.xs[-1]
        return self.xs[i] + (self.xs[i + 1] - self.xs[i]) * (pos - i)

    def draw(self, rng):
        return self.quantile(rng.random())

    def draws(self, n, seed):
        rng = random.Random(seed)
        return [self.draw(rng) for _ in range(n)]

    def cdf(self, x):
        return bisect.bisect_right(self.xs, x) / len(self.xs)

    @classmethod
    def from_params(cls, p, key):
        return cls(p["latency_model"][key]["samples"])


def ks_two_sample(a, b):
    """Two-sample Kolmogorov-Smirnov D statistic and the asymptotic p-value."""
    import math
    a, b = sorted(a), sorted(b)
    d, i, j = 0.0, 0, 0
    for x in sorted(set(a) | set(b)):
        while i < len(a) and a[i] <= x:
            i += 1
        while j < len(b) and b[j] <= x:
            j += 1
        d = max(d, abs(i / len(a) - j / len(b)))
    ne = len(a) * len(b) / (len(a) + len(b))
    lam = (math.sqrt(ne) + 0.12 + 0.11 / math.sqrt(ne)) * d
    p = 2 * sum((-1) ** (k - 1) * math.exp(-2 * k * k * lam * lam) for k in range(1, 101))
    return d, min(max(p, 0.0), 1.0)


# ----------------------------------------------------------------------------- round-trip costing
def cost_roundtrip(state_at, decision_entry_block, decision_exit_block, size_wei, fee_bps, tax_bps,
                   lat_entry_blocks, lat_exit_blocks, gas):
    """Realistic P&L of a decided round trip.
    state_at(block) -> (q, t): reserves in force at the START of `block` (e.g. ReservePath.state_end_of(block-1)).
    The buy lands at decision_entry_block + lat_entry_blocks, the sell at decision_exit_block + lat_exit_blocks; both are
    priced on the reserves at the start of the landing block (our tx's in-block position is unknown: documented limit).
    Returns dict with pnl_wei (after gas), pnl_before_gas_wei, qty, out_wei, gas_wei, fee_wei (fee+tax both legs),
    landed blocks, and the decision-price counterfactual (no latency) for the drift attribution."""
    eb = int(decision_entry_block + round(lat_entry_blocks))
    xb = int(decision_exit_block + round(lat_exit_blocks))
    q, t = state_at(eb)
    b = chain_buy(size_wei, q, t, fee_bps, tax_bps)
    q2, t2 = state_at(xb)
    s = chain_sell(b["qty"], q2, t2, fee_bps, tax_bps)
    gas_w = gas.roundtrip_wei()
    d_q, d_t = state_at(decision_entry_block + 1)
    db = chain_buy(size_wei, d_q, d_t, fee_bps, tax_bps)
    x_q, x_t = state_at(decision_exit_block + 1)
    ds = chain_sell(db["qty"], x_q, x_t, fee_bps, tax_bps)
    return {"entry_block": eb, "exit_block": xb, "qty": b["qty"], "out_wei": s["out_wei"],
            "fee_wei": b["fee_wei"] + b["tax_wei"] + s["fee_wei"] + s["tax_wei"], "gas_wei": gas_w,
            "pnl_before_gas_wei": s["out_wei"] - size_wei, "pnl_wei": s["out_wei"] - size_wei - gas_w,
            "no_latency_pnl_wei": ds["out_wei"] - size_wei - gas_w}


def load_params(path):
    with open(path) as f:
        return json.load(f)
