"""Paper engine: integer micro-unit accounting, constant-product curve math, immutable risk gate.
Units: cash/equity/cost/pnl in micro-HYPE (1e-6); curve reserves & token qty in wei (1e18); 1 micro = 1e12 wei.
Fee model (counted exactly once per side): buy pays X total, fee=X*fee_bps/10000, net X-fee enters the curve.
Sell: gross curve output, fee=gross*fee_bps/10000, proceeds=gross-fee. Gas is a separate flat cost per fill.
Per-token fees (Pons V2): when a token's 'created' payload carries feeBps + creatorTaxBps the engine passes their sum to
Book.buy as `fee_bps`; the Position remembers it (fixed per token), so sell and mark-to-market use the SAME rate.
Without it the legacy flat risk.fee_bps applies (old data replays bit-identically).

SIMULATOR VERSIONS (see papersim_version.py and docs/PAPER-SIM.md). Version 1 is the frozen legacy maths described above and is the
default everywhere. Version 2 mirrors the Pons V2 curve contract in its own integer order: the fee comes OFF the quote leg before the
curve prices the trade (net = X - X*r/BPS; tokens = net*vt/(vq+net)), and sells keep full wei precision (sub-micro remainder is
carried in Book.dust_wei instead of being truncated per fill). A Book uses v2 only for per-token-fee (Pons V2) buys, only when `book.sim_epoch` (set by the engine from the recorded
'papersim_version' control row) is not None AND the buy happens at an observation id > that epoch. A Position keeps the
version it was opened under for its whole life (sell and mark), so no trade's P&L mixes two simulators."""

WEI_MICRO = 10 ** 12
BPS = 10000


def vq_floor(b):
    return b if b > 0 else 1


def cdiv(a, b):
    return -(-a // b)


def curve_buy(vq, vt, net_wei):
    """tokens out for quote-in (rounded against the trader, matches recorded on-chain data to <=1 wei)."""
    if vq + net_wei <= 0 or vt <= 0:
        return 0
    return vt - cdiv(vq * vt, vq + net_wei)


def curve_sell(vq, vt, tokens):
    """gross quote (wei) out for tokens-in. A drained curve (vt+tokens == 0) has nothing to pay out."""
    if vt + tokens <= 0:
        return 0
    return vq - cdiv(vq * vt, vq_floor(vt + tokens))


def sell_quote(vq, vt, qty, fee_bps):
    gross = curve_sell(vq, vt, qty) // WEI_MICRO
    fee = gross * fee_bps // BPS
    return gross, fee


def v2_buy(size_micro, vq, vt, fee_bps, tax_bps=0, snipe_bps=0, sellable=None):
    """v2_buy_wei for a payment of `size_micro` micro-ETH (X = size*1e12 wei); the engine's entry point."""
    return v2_buy_wei(size_micro * WEI_MICRO, vq, vt, fee_bps, tax_bps, snipe_bps, sellable)


def v2_buy_wei(x, vq, vt, fee_bps, tax_bps=0, snipe_bps=0, sellable=None):
    """Chain-exact Pons V2 buy for a payment of `x` wei. Integer order of the curve:
    fee, creator tax and snipe tax are separate floors of X*bps/BPS taken OFF the input, then tokens = net*vt//(vq+net).
    The snipe rate is capped so the buyer nets >= 1% of spend. With `sellable` (tokens still for sale) a buy that would cross the
    reserved allocation is filled to the edge, repriced from the token side and the rest refunded (docs "Partial fills").
    Returns None if nothing is bought, else dict(qty, spent_wei, refund_wei, pay_micro, fee_wei, clamped); pay_micro is what the
    paper cash is charged (ceil of spent_wei in micro-units, == x/1e12 when x is a whole micro amount and not clamped)."""
    if snipe_bps > 0:
        snipe_bps = min(snipe_bps, BPS - fee_bps - tax_bps - 100)

    def take(v):
        return v * fee_bps // BPS + v * tax_bps // BPS + v * snipe_bps // BPS

    net = x - take(x)
    if net <= 0 or vt <= 0 or vq + net <= 0:
        return None
    qty = net * vt // (vq + net)
    spent, clamped = x, False
    if sellable is not None and qty > sellable:
        clamped, qty = True, sellable
        if qty <= 0 or vt - qty <= 0:
            return None
        net_in = qty * vq // (vt - qty) + 1
        spent = min(cdiv(net_in * BPS, BPS - fee_bps - tax_bps - snipe_bps), x)
    if qty <= 0:
        return None
    return {"qty": qty, "spent_wei": spent, "refund_wei": x - spent, "pay_micro": cdiv(spent, WEI_MICRO),
            "fee_wei": take(spent), "clamped": clamped}


def v2_sell(vq, vt, tokens, fee_bps, tax_bps=0):
    """Chain-exact Pons V2 sell: gross = tokens*vq//(vt+tokens) wei, fee and creator tax are separate floors of gross*bps/BPS taken
    off the OUTPUT, no micro-unit truncation. Returns (gross_wei, fee_wei, proceeds_wei). The engine only knows the summed rate and
    passes (rate, 0): that differs from the chain's two floors by at most 1 wei."""
    gross = curve_sell(vq, vt, tokens)
    fee = gross * fee_bps // BPS + gross * tax_bps // BPS
    return gross, fee, gross - fee


def guarded_sell_wei(vq, vt, tokens, phantom=None, own_wei=0):
    """Integrity guard (quality v1 only; never used by version 0): gross quote wei a sell of `tokens` can REALLY pay.
    A curve with no tokens or no quote (drained / post-graduation state, e.g. CLOVER Q=phantom T=0) pays nothing, and the payout
    never exceeds the real quote reserve: observed vq - phantom (Pons V2: phantom = 2/5 of the graduation threshold is virtual,
    unbacked quote) PLUS `own_wei`, the quote the paper position itself put in (paper buys do not move the observed reserves, so
    the observed reserve never contains the position's own contribution). Returns (gross_wei, capped)."""
    if vt <= 0 or vq <= 0 or tokens <= 0:
        return 0, vq > 0 and tokens > 0
    g = curve_sell(vq, vt, tokens)
    if phantom is not None:
        real = max(0, vq - phantom) + max(0, own_wei)
        if g > real:
            return real, True
    return g, False


def depth_micro(vq, vt, impact_bps):
    """Executable depth: quote value of the largest sell whose price impact <= impact_bps."""
    if vt <= 0 or vq <= 0:
        return 0
    t = vt * impact_bps // (BPS - impact_bps)
    return curve_sell(vq, vt, t) // WEI_MICRO


class Position:
    __slots__ = ("qty", "cost", "entry_ts", "entry_block", "entry_obs", "symbol", "fee_bps", "per_token_fee", "version")

    def __init__(self, qty, cost, ts, block, obs, symbol, fee_bps=0, per_token_fee=False, version=1):
        self.qty, self.cost, self.entry_ts, self.entry_block, self.entry_obs, self.symbol = qty, cost, ts, block, obs, symbol
        self.fee_bps, self.per_token_fee = fee_bps, per_token_fee
        self.version = version      # simulator version the position was opened under (fixed for its life)


class Book:
    def __init__(self, cid, risk):
        self.cid = cid
        self.risk = risk
        self.cash = risk.initial_equity_micro
        self.positions = {}
        self.attempted = set()
        self.realized = 0
        self.fees = 0
        self.gas = 0
        self.peak = risk.initial_equity_micro
        self.day = None
        self.day_start = risk.initial_equity_micro
        self.halt_daily = False
        self.halt_dd = False
        self.retired = False
        self.rejected = set()
        self.n_closed = 0
        self.closed_cost = 0
        self.sim_epoch = None      # obs id after which NEW buys use simulator v2 (None => v1 only; set by the engine)
        self.dust_wei = 0          # v2 sell proceeds below one micro-unit, carried into the next credit (never lost)
        self.quote_floor = None    # quality v1 guard: callable token -> phantom wei (or None); None => legacy maths (v0)
        self.tainted = 0           # closed trades whose entry/exit quote the validator judged invalid (shadow or enforced)
        self.capped = 0            # quality v1: sells whose payout was capped at the real quote reserve

    def _gross_wei(self, token, vq, vt, qty, p=None):
        """(gross wei, capped). Legacy path is exactly curve_sell; the guard applies only when quote_floor is set (quality v1)."""
        if self.quote_floor is None:
            return curve_sell(vq, vt, qty), False
        p = p if p is not None else self.positions.get(token)
        return guarded_sell_wei(vq, vt, qty, self.quote_floor(token), self._own_net_wei(p))

    def _own_net_wei(self, p):
        """Quote wei the paper position's own buy would have booked into the curve's reserves on chain: the payment NET of the
        buy fee (fees accrue outside the pricing reserves, docs/PAPER-SIM.md §1). v1 buys fed the curve size*1e4//(1e4+r) micro;
        v2 buys pay X with the fee off the input (X - X*r//1e4 wei). The gross payment would overstate the real reserve by the fee."""
        if p is None:
            return 0
        pay = max(0, p.cost - self.risk.gas_micro)
        if p.version == 2:
            x = pay * WEI_MICRO
            return x - x * p.fee_bps // BPS
        return pay * BPS // (BPS + p.fee_bps) * WEI_MICRO

    def _v2_sell(self, token, vq, vt, qty, fee_bps, p=None):
        if self.quote_floor is None:
            return v2_sell(vq, vt, qty, fee_bps) + (False,)
        gross, capped = self._gross_wei(token, vq, vt, qty, p)
        fee = gross * fee_bps // BPS
        return gross, fee, gross - fee, capped

    def version_at(self, obs):
        """Simulator version for a buy at observation id `obs` (pure; v1 unless an epoch is set and obs is past it)."""
        return 2 if self.sim_epoch is not None and type(obs) is int and not isinstance(obs, bool) and obs > self.sim_epoch else 1

    # --- valuation
    def mark(self, token, reserves):
        p = self.positions[token]
        r = reserves.get(token)
        if not r:
            return p.cost
        if self.quote_floor is not None:
            if p.version == 2:
                return self._v2_sell(token, r[0], r[1], p.qty, p.fee_bps)[2] // WEI_MICRO
            gross = self._gross_wei(token, r[0], r[1], p.qty)[0] // WEI_MICRO
            return gross - gross * p.fee_bps // BPS
        if p.version == 2:
            return v2_sell(r[0], r[1], p.qty, p.fee_bps)[2] // WEI_MICRO
        gross, fee = sell_quote(r[0], r[1], p.qty, p.fee_bps)
        return gross - fee

    def equity(self, reserves):
        return self.cash + sum(self.mark(t, reserves) for t in sorted(self.positions))

    def gross_cost(self):
        return sum(p.cost for p in self.positions.values())

    @property
    def halted(self):
        return self.halt_daily or self.halt_dd

    # --- risk
    def caps(self, token, vq, vt, reserves):
        """Max permitted new order size (micro) under each of the sizing limits."""
        rk = self.risk
        eq = self.equity(reserves)
        held = self.positions[token].cost if token in self.positions else 0
        return {
            "per_token": max(0, eq * rk.per_token_bps // BPS - held),
            "gross": max(0, eq * rk.gross_bps // BPS - self.gross_cost()),
            "depth": depth_micro(vq, vt, rk.depth_impact_bps) * rk.depth_order_bps // BPS,
            "cash": self.cash * (1 + rk.leverage) - rk.gas_micro if self.cash > rk.gas_micro else 0,
        }

    def update_risk(self, ts, reserves):
        """Returns list of halt events triggered. Daily halt auto-clears on UTC day rollover."""
        rk = self.risk
        eq = self.equity(reserves)
        out = []
        day = ts // 86400
        if self.day != day:
            self.day = day
            self.day_start = eq
            self.halt_daily = False
        if eq > self.peak:
            self.peak = eq
        if not self.halt_daily and eq <= self.day_start * (BPS - rk.daily_loss_bps) // BPS:
            self.halt_daily = True
            out.append(("daily_loss", eq))
        if not self.halt_dd and eq <= self.peak * (BPS - rk.drawdown_bps) // BPS:
            self.halt_dd = True
            out.append(("drawdown", eq))
        return out

    # --- execution
    def buy(self, token, symbol, size, vq, vt, ts, block, obs, fee_bps=None, sellable=None, snipe_bps=0):
        """fee_bps: per-token total fee (feeBps + creatorTaxBps) or None for the legacy flat risk.fee_bps.
        sellable/snipe_bps are only honoured under simulator v2 (graduation clamp / snipe tax); the engine passes neither."""
        rk = self.risk
        per_token = fee_bps is not None
        rate = fee_bps if per_token else rk.fee_bps
        if per_token and self.version_at(obs) == 2:       # v2 models Pons V2 only (flat-fee legacy tokens stay v1)
            return self._buy_v2(token, symbol, size, vq, vt, ts, block, obs, rate, per_token, sellable, snipe_bps)
        net = size * BPS // (BPS + rate)   # pay = net + fee, fee = pay - net (counted once)
        fee = size - net
        qty = curve_buy(vq, vt, net * WEI_MICRO)
        if qty <= 0 or size + rk.gas_micro > self.cash:
            return None
        self.cash -= size + rk.gas_micro
        self.fees += fee
        self.gas += rk.gas_micro
        self.positions[token] = Position(qty, size + rk.gas_micro, ts, block, obs, symbol, rate, per_token)
        self.attempted.add(token)
        fill = {"side": "buy", "qty": qty, "quote_micro": size, "fee": fee, "gas": rk.gas_micro, "pnl_micro": 0,
                "price": size * WEI_MICRO * 10 ** 18 // qty}
        if per_token:
            fill["fee_bps"] = rate        # legacy fills have no such key (their hashes must not change)
        return fill

    def _buy_v2(self, token, symbol, size, vq, vt, ts, block, obs, rate, per_token, sellable, snipe_bps):
        rk = self.risk
        q = v2_buy(size, vq, vt, rate, 0, snipe_bps, sellable)
        if q is None or size + rk.gas_micro > self.cash:
            return None
        pay = q["pay_micro"]
        fee = q["fee_wei"] // WEI_MICRO
        self.cash -= pay + rk.gas_micro
        self.fees += fee
        self.gas += rk.gas_micro
        self.positions[token] = Position(q["qty"], pay + rk.gas_micro, ts, block, obs, symbol, rate, per_token, 2)
        self.attempted.add(token)
        fill = {"side": "buy", "qty": q["qty"], "quote_micro": pay, "fee": fee, "gas": rk.gas_micro, "pnl_micro": 0,
                "price": q["spent_wei"] * 10 ** 18 // q["qty"], "sim_version": 2}
        if per_token:
            fill["fee_bps"] = rate
        return fill

    def _sell_v2(self, token, p, vq, vt):
        rk = self.risk
        gross, fee_w, proceeds_w, capped = self._v2_sell(token, vq, vt, p.qty, p.fee_bps, p)
        self.capped += 1 if capped else 0
        total = proceeds_w + self.dust_wei
        credit, self.dust_wei = divmod(total, WEI_MICRO)
        fee = fee_w // WEI_MICRO
        self.cash += credit - rk.gas_micro
        self.fees += fee
        self.gas += rk.gas_micro
        pnl = credit - rk.gas_micro - p.cost
        self.realized += pnl
        self.n_closed += 1
        self.closed_cost += p.cost
        fill = {"side": "sell", "qty": p.qty, "quote_micro": gross // WEI_MICRO, "fee": fee, "gas": rk.gas_micro,
                "pnl_micro": pnl, "price": gross * 10 ** 18 // p.qty if p.qty else 0, "sim_version": 2,
                "proceeds_wei": proceeds_w}
        if capped:
            fill["real_reserve_cap"] = True
        if p.per_token_fee:
            fill["fee_bps"] = p.fee_bps
        closed = {"token": token, "entry_obs": p.entry_obs, "pnl": pnl, "cost": p.cost, "entry_block": p.entry_block,
                  "sim_version": 2}
        return fill, closed

    def sell(self, token, vq, vt):
        rk = self.risk
        p = self.positions.pop(token)
        if p.version == 2:
            return self._sell_v2(token, p, vq, vt)
        capped = False
        if self.quote_floor is None:
            gross, fee = sell_quote(vq, vt, p.qty, p.fee_bps)
        else:
            gw, capped = self._gross_wei(token, vq, vt, p.qty, p)
            gross = gw // WEI_MICRO
            fee = gross * p.fee_bps // BPS
            self.capped += 1 if capped else 0
        proceeds = gross - fee
        self.cash += proceeds - rk.gas_micro
        self.fees += fee
        self.gas += rk.gas_micro
        pnl = proceeds - rk.gas_micro - p.cost
        self.realized += pnl
        self.n_closed += 1
        self.closed_cost += p.cost
        fill = {"side": "sell", "qty": p.qty, "quote_micro": gross, "fee": fee, "gas": rk.gas_micro, "pnl_micro": pnl,
                "price": gross * WEI_MICRO * 10 ** 18 // p.qty if p.qty else 0}
        if capped:
            fill["real_reserve_cap"] = True
        if p.per_token_fee:
            fill["fee_bps"] = p.fee_bps
        closed = {"token": token, "entry_obs": p.entry_obs, "pnl": pnl, "cost": p.cost, "entry_block": p.entry_block}
        return fill, closed


def risk_gate(book, token, size, vq, vt, reserves):
    """Immutable risk check. Returns list of violated limit names (empty = order allowed)."""
    rk = book.risk
    v = []
    if book.halt_daily:
        v.append("daily_loss_halt")
    if book.halt_dd:
        v.append("drawdown_halt")
    caps = book.caps(token, vq, vt, reserves)
    if size > caps["per_token"]:
        v.append("per_token_limit")
    if size > caps["gross"]:
        v.append("gross_limit")
    if size > caps["depth"]:
        v.append("depth_limit")
    if size + rk.gas_micro > book.cash * (1 + rk.leverage):
        v.append("leverage_limit")
    return v
