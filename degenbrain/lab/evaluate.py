"""Replay evaluator.

For every opportunity in the evaluated set and a genome the evaluator emits exactly one row:
  action 'no_trade' (reason: entry_predicate | regime | token_cap | below_min_notional) with value 0 -- the explicit
  counterfactual -- or action 'enter' with status:
    closed    entry filled and exited; value = net PnL in wei (ETH)
    unfilled  no valid quote of the token in [decision ts + latency, + time stop] (or graduation first); value 0
Entry (fill rule of the CostModel):
  state_at_landing (calibrated default): the buy lands at decision ts + entry latency (drawn per opportunity) and is
    priced on the curve state in force then (last valid observation with ts < landing); sells likewise land at trigger
    + exit latency on the state in force then (simulate_landing);
  first_at_or_after (stop-gap variant): the first VALID observation of the token with ts >= decision ts + latency
    (latency 0 = the decision observation itself); exits at the triggering observation unless exit_latency_s > 0.
Chain-exact paper-v2 buy (paper.v2_buy_wei) at the per-token fee (feeBps + creatorTaxBps; legacy tokens 200 bps,
flagged).
Exit: walk the token's subsequent valid observations; at each quote compute the paper-v2 sell value net of fee
(paper.v2_sell) and check, in order, take-profit, stop-loss, trailing stop (drawdown from the position's peak mark),
flow reversal (buy share of notional over the last window_s seconds of trades since entry), time stop. If the next
quote arrives after the time-stop deadline, the time stop executes at the state in force at the deadline (the curve
does not move without trades). Graduation: policy 'unquoted_last' values the position at the last valid curve state
and flags it 'graduated_unquoted'; 'zero' values it at 0. A position still open at the end of the data is valued at the
last state and flagged 'open_at_data_end'. Gas = CostModel gas per fill (entry + exit). Sells larger than the
CostModel's fraction of the real quote reserve (vQuote - launch phantom) are flagged 'exceeds_real_reserve'.
Outcomes depend only on (exit, size, cost model, opportunity), so they are cached across genomes that share them.
The result hash is a sha256 over the canonical rows + genome hash + cost-model hash + dataset feature hash."""
import bisect
import collections

from ..paper import BPS, WEI_MICRO, depth_micro, v2_buy_wei, v2_sell
from . import genome as G
from .genome import canon, sha256

# outcome tuple layout
O_STATUS, O_REASON, O_PNL, O_COST, O_RET, O_ENTRY_ID, O_EXIT_ID, O_HOLD, O_FLAGS, O_ENTRY_PX = range(10)


def passes(conds, values, mode="all", min_score=0):
    if mode == "all":
        for c in conds:
            v = values.get(c["f"])
            if v is None:
                if c["null"] == "fail":
                    return False
                continue
            if (c["op"] == ">=" and v < c["x"]) or (c["op"] == "<=" and v > c["x"]):
                return False
        return True
    score = 0
    for c in conds:
        v = values.get(c["f"])
        if v is None:
            ok = c["null"] == "pass"
        else:
            ok = v >= c["x"] if c["op"] == ">=" else v <= c["x"]
        if ok:
            score += c["w"]
    return score >= min_score


def size_wei(size, opp):
    if size["mode"] == "fixed":
        return size["notional_wei"], None
    d = depth_micro(opp["vq"], opp["vt"], size["impact_bps"]) * WEI_MICRO * size["frac_bps"] // BPS
    d = min(d, size["max_wei"])
    if d < size["min_wei"]:
        return None, "below_min_notional"
    return d, None


def simulate(ds, opp, ex, size, cost):
    """Outcome tuple for entering at `opp` under exit policy `ex`, size rule `size` and cost model `cost`."""
    if getattr(cost, "fill_rule", "first_at_or_after") == "state_at_landing":
        return simulate_landing(ds, opp, ex, size, cost)
    return simulate_first_after(ds, opp, ex, size, cost)


def _sell_value(opp, ex, cost, st, qty, fee, graduated):
    """(proceeds_wei, extra flags) of selling `qty` at curve state `st`."""
    if graduated and ex["grad"] == "zero":
        return 0, ()
    gross, _, proceeds = v2_sell(st[0], st[1], qty, fee)
    real = st[0] - opp["phantom"]
    if gross * BPS > cost.sell_cap_frac_bps * max(real, 0):
        return proceeds, ("exceeds_real_reserve",)
    return proceeds, ()


def simulate_landing(ds, opp, ex, size, cost):
    """Calibrated fill rule 'state_at_landing' (execmodel convention). The buy lands at t = decision ts + entry latency
    and is priced on the curve state in force at t (the last valid observation of the token with ts < t; the decision
    observation itself if nothing traded in between). Exit triggers are evaluated on every later valid observation
    (and the time stop at its deadline); the sell lands at trigger + exit latency and is priced on the state in force
    then. Graduation before a landing: entry -> unfilled; exit -> valued by the graduation policy at the last curve
    state. Data ending before a landing: entry -> unfilled; exit -> flagged exit_fill_at_data_end (last state)."""
    tok = opp["token"]
    path, pids = ds.paths[tok], ds.path_ids[tok]
    n = len(path)
    x, why = size_wei(size, opp)
    if x is None:
        return ("no_trade", why, 0, 0, 0, None, None, 0, (), None)
    fee, gas = opp["fee"], cost.gas_wei
    i0 = bisect.bisect_left(pids, opp["id"])
    lat = cost.entry_latency(opp)
    t_land = opp["ts"] + lat
    j = i0
    while j + 1 < n and path[j + 1][1] < t_land:
        j += 1
        if path[j][2] == "G":
            return ("unfilled", "graduated_before_fill", 0, 0, 0, None, None, 0, ("unfilled",), None)
    if j + 1 >= n and (ds.end_ts is None or ds.end_ts < t_land):
        return ("unfilled", "no_data_at_landing", 0, 0, 0, None, None, 0, ("unfilled",), None)
    e = path[j]
    q = v2_buy_wei(x, e[3], e[4], fee)
    if q is None:
        return ("unfilled", "buy_failed", 0, 0, 0, None, None, 0, ("unfilled",), None)
    flags = []
    if (e[3], e[4]) != (opp["vq"], opp["vt"]):
        flags.append("entry_px_moved")
    if "fee_default" in opp["flags"]:
        flags.append("fee_default")
    qty, cost_w = q["qty"], q["spent_wei"] + gas
    entry_px = q["spent_wei"] * 10 ** 18 // qty
    fill_ts, entry_id = t_land, e[0]
    deadline = t_land + ex["time_s"]
    tp, sl, tr, fr = ex["tp_bps"], ex["sl_bps"], ex["trail_bps"], ex["flow_rev"]

    def close(reason, st, exit_id, exit_ts, fl, graduated=False):
        proceeds, extra = _sell_value(opp, ex, cost, st, qty, fee, graduated)
        pnl = proceeds - gas - cost_w
        return ("closed", reason, pnl, cost_w, pnl * BPS // cost_w, entry_id, exit_id, exit_ts - fill_ts,
                tuple(sorted(set(fl) | set(extra))), entry_px)

    def land_exit(m, trigger_ts, reason, extra=()):
        """Sell decided at trigger_ts with path[m] the last observation known; priced at the state in force at landing."""
        fl = flags + list(extra)
        t_x = trigger_ts + cost.exit_latency_for(opp)
        st, xid = (path[m][3], path[m][4]), path[m][0]
        while m + 1 < n and path[m + 1][1] < t_x:
            m += 1
            if path[m][2] == "G":
                return close("graduated_unquoted", st, xid, path[m][1], fl + ["graduated_unquoted",
                                                                             "graduated_before_exit_fill"], True)
            st, xid = (path[m][3], path[m][4]), path[m][0]
        if m + 1 >= n and (ds.end_ts is None or ds.end_ts < t_x):
            fl.append("exit_fill_at_data_end")
        return close(reason, st, xid, t_x, fl)

    state, peak = (e[3], e[4]), 0
    flow = collections.deque()
    for k in range(j + 1, n):
        e = path[k]
        if e[1] > deadline:
            return land_exit(k - 1, deadline, "time_stop")
        if e[2] == "G":
            return close("graduated_unquoted", state, path[k - 1][0], e[1], flags + ["graduated_unquoted"], True)
        state = (e[3], e[4])
        mark = v2_sell(e[3], e[4], qty, fee)[2]
        pnl_bps = (mark - cost_w) * BPS // cost_w
        if mark > peak:
            peak = mark
        reason = None
        if tp is not None and pnl_bps >= tp:
            reason = "take_profit"
        elif sl is not None and pnl_bps <= -sl:
            reason = "stop_loss"
        elif tr is not None and peak > 0 and (peak - mark) * BPS // peak >= tr:
            reason = "trailing_stop"
        elif fr is not None:
            if e[2] == "T":
                flow.append((e[1], e[5], e[6]))
            while flow and flow[0][0] <= e[1] - fr["window_s"]:
                flow.popleft()
            tot = sum(a for _, _, a in flow)
            if len(flow) >= fr["min_trades"] and tot > 0 and \
                    sum(a for _, b, a in flow if b) * BPS // tot <= fr["max_buy_bps"]:
                reason = "flow_reversal"
        if reason is None and e[1] >= deadline:
            reason = "time_stop"
        if reason:
            return land_exit(k, e[1], reason)
    if ds.end_ts is not None and ds.end_ts >= deadline:
        return land_exit(n - 1, deadline, "time_stop", ("quiet_time_stop",))
    return close("open_at_data_end", state, path[n - 1][0], ds.end_ts or fill_ts, flags + ["open_at_data_end"])


def simulate_first_after(ds, opp, ex, size, cost):
    """Stop-gap fill rule 'first_at_or_after' (lab v1 semantics, kept for sensitivity)."""
    tok = opp["token"]
    path, pts, pids = ds.paths[tok], ds.path_ts[tok], ds.path_ids[tok]
    x, why = size_wei(size, opp)
    if x is None:
        return ("no_trade", why, 0, 0, 0, None, None, 0, (), None)
    fee, gas = opp["fee"], cost.gas_wei
    i0 = bisect.bisect_left(pids, opp["id"])            # decision obs position in the token path
    lat = cost.entry_latency(opp) if hasattr(cost, "entry_latency") else cost.latency.draw(opp["id"])
    if lat <= 0:
        j = i0
    else:
        j = max(bisect.bisect_left(pts, opp["ts"] + lat), i0 + 1)
    horizon = opp["ts"] + lat + ex["time_s"]
    flags = []
    if j >= len(path):
        return ("unfilled", "no_quote_after_latency", 0, 0, 0, None, None, 0, ("unfilled",), None)
    e = path[j]
    if e[2] == "G":
        return ("unfilled", "graduated_before_fill", 0, 0, 0, None, None, 0, ("unfilled",), None)
    if e[1] > horizon:
        return ("unfilled", "no_quote_before_horizon", 0, 0, 0, None, None, 0, ("unfilled",), None)
    q = v2_buy_wei(x, e[3], e[4], fee)
    if q is None:
        return ("unfilled", "buy_failed", 0, 0, 0, None, None, 0, ("unfilled",), None)
    if (e[3], e[4]) != (opp["vq"], opp["vt"]):
        flags.append("entry_px_moved")
    if "fee_default" in opp["flags"]:
        flags.append("fee_default")
    qty, cost_w = q["qty"], q["spent_wei"] + gas
    entry_px = q["spent_wei"] * 10 ** 18 // qty
    fill_ts, entry_id = e[1], e[0]
    deadline = fill_ts + ex["time_s"]
    tp, sl, tr, fr = ex["tp_bps"], ex["sl_bps"], ex["trail_bps"], ex["flow_rev"]
    state = (e[3], e[4])
    peak = 0
    flow = collections.deque()

    def finish(st, exit_id, exit_ts, reason, k_next, extra=()):
        fl = flags + list(extra)
        if cost.exit_latency_s > 0 and reason not in ("graduated_unquoted", "open_at_data_end"):
            target = exit_ts + cost.exit_latency_s
            m = k_next
            while m < len(path) and path[m][1] < target and path[m][2] != "G":
                st, exit_id = (path[m][3], path[m][4]), path[m][0]
                m += 1
            if m < len(path):
                if path[m][2] == "G":
                    return _value("graduated_unquoted", st, exit_id, path[m][1], fl + ["graduated_unquoted"])
                st, exit_id, exit_ts = (path[m][3], path[m][4]), path[m][0], path[m][1]
            else:
                fl.append("exit_fill_at_data_end")
        return _value(reason, st, exit_id, exit_ts, fl)

    def _value(reason, st, exit_id, exit_ts, fl):
        if reason == "graduated_unquoted" and ex["grad"] == "zero":
            proceeds = 0
        else:
            gross, _, proceeds = v2_sell(st[0], st[1], qty, fee)
            real = st[0] - opp["phantom"]
            if gross * BPS > cost.sell_cap_frac_bps * max(real, 0):
                fl = fl + ["exceeds_real_reserve"]
        pnl = proceeds - gas - cost_w
        return ("closed", reason, pnl, cost_w, pnl * BPS // cost_w, entry_id, exit_id, exit_ts - fill_ts,
                tuple(sorted(set(fl))), entry_px)

    last_id = entry_id
    for k in range(j + 1, len(path)):
        e = path[k]
        if e[1] > deadline:
            return finish(state, last_id, deadline, "time_stop", k)
        if e[2] == "G":
            return _value("graduated_unquoted", state, last_id, e[1], flags + ["graduated_unquoted"])
        state, last_id = (e[3], e[4]), e[0]
        mark = v2_sell(e[3], e[4], qty, fee)[2]
        pnl_bps = (mark - cost_w) * BPS // cost_w
        if mark > peak:
            peak = mark
        reason = None
        if tp is not None and pnl_bps >= tp:
            reason = "take_profit"
        elif sl is not None and pnl_bps <= -sl:
            reason = "stop_loss"
        elif tr is not None and peak > 0 and (peak - mark) * BPS // peak >= tr:
            reason = "trailing_stop"
        elif fr is not None:
            if e[2] == "T":
                flow.append((e[1], e[5], e[6]))
            while flow and flow[0][0] <= e[1] - fr["window_s"]:
                flow.popleft()
            tot = sum(a for _, _, a in flow)
            if len(flow) >= fr["min_trades"] and tot > 0 and \
                    sum(a for _, b, a in flow if b) * BPS // tot <= fr["max_buy_bps"]:
                reason = "flow_reversal"
        if reason is None and e[1] >= deadline:
            reason = "time_stop"
        if reason:
            return finish(state, last_id, e[1], reason, k + 1)
    if ds.end_ts is not None and ds.end_ts >= deadline:
        return finish(state, last_id, deadline, "time_stop", len(path), ("quiet_time_stop",))
    return _value("open_at_data_end", state, last_id, ds.end_ts or fill_ts, flags + ["open_at_data_end"])


class Evaluator:
    def __init__(self, ds, cost, leak_report=None, manifest=None, max_cached_exits=None):
        self.ds, self.cost = ds, cost
        self.leak_report = leak_report
        self.manifest = manifest
        self._cache = collections.OrderedDict()
        self.max_cached_exits = max_cached_exits      # LRU bound on cached (exit, size) policies (memory); None = all
        self._cost_hash = cost.hash()
        self.sim_calls = 0

    def outcome(self, g, i):
        key = (G.exit_key(g), self._cost_hash)
        c = self._cache.get(key)
        if c is None:
            c = self._cache[key] = {}
            if self.max_cached_exits is not None:
                while len(self._cache) > self.max_cached_exits:
                    self._cache.popitem(last=False)
        elif self.max_cached_exits is not None:
            self._cache.move_to_end(key)
        r = c.get(i)
        if r is None:
            self.sim_calls += 1
            r = c[i] = simulate(self.ds, self.ds.opps[i], g["exit"], g["size"], self.cost)
        return r

    def decide(self, g, idxs):
        """Entry decisions only: list of (i, enter: bool, reason)."""
        e, rg = g["entry"], g["regime"]["conds"]
        cap = e["max_entries_per_token"]
        n_tok = collections.Counter()
        out = []
        for i in idxs:
            o = self.ds.opps[i]
            if rg and not passes(rg, o["regime"]):
                out.append((i, False, "regime"))
                continue
            if not passes(e["conds"], o["feat"], e["mode"], e["min_score"]):
                out.append((i, False, "entry_predicate"))
                continue
            if cap and n_tok[o["token"]] >= cap:
                out.append((i, False, "token_cap"))
                continue
            n_tok[o["token"]] += 1
            out.append((i, True, "signal"))
        return out

    def evaluate(self, g, idxs, window=None):
        """Rows for every opportunity in idxs (no-trade counterfactuals included). `window` (folds.Window) is checked by
        the TEST refusal guard."""
        from . import folds
        G.validate(g, self.ds.extra_bounds)
        if window is not None:
            folds.guard(window, g, self.manifest)
        if self.leak_report is not None:
            from .features import assert_no_leak
            assert_no_leak(g, self.leak_report)
        rows = []
        for i, enter, why in self.decide(g, idxs):
            o = self.ds.opps[i]
            if not enter:
                rows.append((i, o["token"], o["ts"], "no_trade", "no_trade", why, 0, 0, 0, ()))
                continue
            r = self.outcome(g, i)
            if r[O_STATUS] == "no_trade":
                rows.append((i, o["token"], o["ts"], "no_trade", "no_trade", r[O_REASON], 0, 0, 0, ()))
            else:
                rows.append((i, o["token"], o["ts"], "enter", r[O_STATUS], r[O_REASON], r[O_PNL], r[O_COST], r[O_RET],
                             r[O_FLAGS]))
        return Result(g, rows, self, window)


ROW_FIELDS = ("i", "token", "ts", "action", "status", "reason", "pnl_wei", "cost_wei", "ret_bps", "flags")


class Result:
    def __init__(self, g, rows, ev, window=None):
        self.genome = g
        self.ghash = G.genome_hash(g)
        self.rows = rows
        self.cost_hash = ev.cost.hash()
        self.feature_hash = ev.ds.meta.get("feature_hash")
        self.window = None if window is None else window.to_dict()

    def values_eth(self):
        """(token, value ETH per opportunity) incl. no-trade zeros: the EXP-TI-1 outcome unit."""
        return [(r[1], r[6] / 1e18) for r in self.rows]

    def entries(self):
        return [r for r in self.rows if r[3] == "enter" and r[4] == "closed"]

    def entry_rets_bps(self):
        return [(r[1], r[8]) for r in self.entries()]

    def summary(self):
        ent = self.entries()
        att = [r for r in self.rows if r[3] == "enter"]
        reasons = collections.Counter(r[5] for r in ent)
        flags = collections.Counter(f for r in ent for f in r[9])
        pnl = sum(r[6] for r in self.rows)
        cost = sum(r[7] for r in ent)
        return {"opportunities": len(self.rows), "enter_attempts": len(att), "closed": len(ent),
                "unfilled": sum(1 for r in att if r[4] == "unfilled"), "tokens_traded": len({r[1] for r in ent}),
                "pnl_eth": pnl / 1e18, "cost_eth": cost / 1e18,
                "ret_on_cost_bps": (pnl * BPS / cost) if cost else None,
                "exit_reasons": dict(sorted(reasons.items())), "flags": dict(sorted(flags.items()))}

    def result_hash(self):
        return sha256(canon({"genome": self.ghash, "cost": self.cost_hash, "features": self.feature_hash,
                             "rows": [list(r[:9]) + [list(r[9])] for r in self.rows]}))
