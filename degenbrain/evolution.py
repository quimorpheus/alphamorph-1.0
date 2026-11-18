"""Tournament mechanics: scoring, evidence gate, bounded seeded mutation. Pure functions (deterministic)."""
import math
import random

from .store import canon, sha

PPM = 1_000_000


class Stat:
    """Integer accumulators per strategy: closed trades, pnl, deployed cost, wins, sum/sumsq of returns (ppm)."""
    __slots__ = ("n", "pnl", "cost", "wins", "s1", "s2")

    def __init__(self):
        self.n = self.pnl = self.cost = self.wins = self.s1 = self.s2 = 0

    def add(self, pnl, cost):
        r = pnl * PPM // cost if cost > 0 else 0
        self.n += 1
        self.pnl += pnl
        self.cost += cost
        self.wins += 1 if pnl > 0 else 0
        self.s1 += r
        self.s2 += r * r

    @property
    def score(self):
        """Net paper PnL per unit of risk deployed (ppm). pnl is already net of 2% fees, curve impact and gas."""
        return self.pnl * PPM // self.cost if self.cost > 0 else 0

    def as_dict(self):
        return {"trades": self.n, "pnl_micro": self.pnl, "score": self.score,
                "win_rate": round(self.wins / self.n, 4) if self.n else 0.0}

    def snapshot(self):
        return [self.n, self.pnl, self.cost, self.wins]


def welch_t(a, b):
    """t statistic for mean(b) > mean(a). None if undefined (n<2)."""
    if a.n < 2 or b.n < 2:
        return None
    ma, mb = a.s1 / a.n, b.s1 / b.n
    va = max(0.0, (a.s2 - a.n * ma * ma) / (a.n - 1))
    vb = max(0.0, (b.s2 - b.n * mb * mb) / (b.n - 1))
    se = math.sqrt(va / a.n + vb / b.n)
    if se == 0:
        return math.inf if mb > ma else 0.0
    return (mb - ma) / se


def pooled(stats):
    p = Stat()
    for s in stats:
        p.n += s.n
        p.pnl += s.pnl
        p.cost += s.cost
        p.wins += s.wins
        p.s1 += s.s1
        p.s2 += s.s2
    return p


def judge_elimination(alive, stats, min_trades, t_crit):
    """alive: list of strategy dicts. Returns (eliminated_id|None, detail).
    Elimination only if the weakest has >= min_trades closed trades AND is worse than the rest of its region
    with Welch t >= t_crit. Otherwise verdict 'insufficient_evidence' and nothing is removed."""
    cands = [s for s in alive if stats[s["id"]].n >= min_trades]
    if not cands:
        return None, {"verdict": "insufficient_evidence", "reason": "no_strategy_with_min_trades", "min_trades": min_trades}
    weakest = min(cands, key=lambda s: (stats[s["id"]].score, s["id"]))
    rest = pooled([stats[s["id"]] for s in alive if s["id"] != weakest["id"]])
    if rest.n < min_trades:
        return None, {"verdict": "insufficient_evidence", "reason": "rest_below_min_trades", "weakest": weakest["id"]}
    t = welch_t(stats[weakest["id"]], rest)
    detail = {"weakest": weakest["id"], "t": None if t is None else (round(t, 4) if math.isfinite(t) else 999.0),
              "t_crit": t_crit, "n": stats[weakest["id"]].n, "score": stats[weakest["id"]].score}
    if t is None or t < t_crit or stats[weakest["id"]].score >= rest.score:
        detail["verdict"] = "insufficient_evidence"
        detail["reason"] = "difference_not_significant"
        return None, detail
    detail["verdict"] = "eliminated"
    return weakest["id"], detail


def mutate(parent, ranges, seed_key):
    """Bounded integer mutation: 1-2 params each change by <=20% of that param's range, clamped to range.
    Seeded RNG => deterministic. Returns (params, seed_key, changes)."""
    rng = random.Random(seed_key)
    names = sorted(parent["params"])
    k = 1 if len(names) == 1 else rng.choice([1, 2])
    chosen = rng.sample(names, k)
    params = dict(parent["params"])
    changes = {}
    for nme in sorted(chosen):
        lo, hi = ranges[nme]
        maxd = max(1, (hi - lo) * 20 // 100)
        d = rng.randint(-maxd, maxd)
        if d == 0:
            d = rng.choice([-1, 1])
        v = min(hi, max(lo, params[nme] + d))
        if v == params[nme]:
            v = min(hi, max(lo, params[nme] - d))
        params[nme] = v
        changes[nme] = [parent["params"][nme], v]
    return params, seed_key, changes


def tournament_hash(prev, record):
    return sha(prev + canon(record))
