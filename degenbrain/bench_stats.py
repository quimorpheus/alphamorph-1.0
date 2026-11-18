"""Pure statistics for the Phase 6 benchmark (no I/O, no clock, no randomness; deterministic).

Everything is a function of its arguments. Clusters are tokens: decisions on one token overlap in time and are not
independent, so every standard error is cluster-robust (research_eval._cluster_var_of_mean, reused) and a confidence
interval / p-value exists ONLY when there are at least MIN_CLUSTERS_CI clusters (small-sample safeguard).
"""
import math

from .research_eval import _cluster_var_of_mean

MIN_CLUSTERS_CI = 5


def rd(x, nd=4):
    """Fixed rounding for the JSON body (None passes through; -0.0 is normalised)."""
    if x is None:
        return None
    r = round(float(x), nd)
    return 0.0 if r == 0 else r


# ------------------------------------------------------------------ Student t (regularised incomplete beta)
def _betacf(a, b, x):
    tiny, qab, qap, qam = 1e-30, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        de = d * c
        h *= de
        if abs(de - 1.0) < 3e-14:
            break
    return h


def _betainc(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_sf(t, df):
    """P(T > t) for Student t with df degrees of freedom (one-sided upper tail)."""
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    tail = 0.5 * _betainc(df / 2.0, 0.5, x)
    return tail if t > 0 else 1.0 - tail


def t_upper(alpha, df):
    """t such that P(T > t) = alpha (bisection: deterministic, no table)."""
    alpha = min(max(alpha, 1e-12), 0.5)
    lo, hi = 0.0, 1.0
    while t_sf(hi, df) > alpha and hi < 1e9:
        hi *= 2.0
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if t_sf(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ------------------------------------------------------------------ clusters
def kish_ess(sizes):
    """Effective sample size of clusters of unequal size: (sum n_g)^2 / sum n_g^2 (== G when all clusters are equal,
    -> 1 when one cluster dominates). Counts clusters, not rows."""
    sizes = [s for s in sizes if s > 0]
    if not sizes:
        return 0.0
    return sum(sizes) ** 2 / sum(s * s for s in sizes)


def cluster_summary(xs, gs):
    """{n, n_clusters, mean, se, ess}; se None unless >= 2 clusters."""
    n = len(xs)
    if n == 0:
        return {"n": 0, "n_clusters": 0, "mean": None, "se": None, "ess": 0.0}
    sizes = {}
    for g in gs:
        sizes[g] = sizes.get(g, 0) + 1
    m = sum(xs) / n
    v = _cluster_var_of_mean(list(xs), list(gs))
    return {"n": n, "n_clusters": len(sizes), "mean": m, "se": None if v is None else math.sqrt(v),
            "ess": kish_ess(list(sizes.values()))}


def bounds(mean, se, df, alpha):
    """One-sided bounds at level 1-alpha each: (lcb, ucb). None when se is unavailable."""
    if mean is None or se is None or df < 1:
        return None, None
    t = t_upper(alpha, df)
    return mean - t * se, mean + t * se


def mean_test(xs, gs, alpha=0.05, min_clusters=MIN_CLUSTERS_CI):
    """Cluster-robust one-sided test of H1: mean > 0 plus a two-sided 1-2*alpha interval.
    Returns {n, n_clusters, ess, mean, se, df, t, p_one_sided, ci, ci_reason}. No CI/p when clusters < min_clusters or when
    the standard error is undefined."""
    s = cluster_summary(xs, gs)
    out = {"n": s["n"], "n_clusters": s["n_clusters"], "ess": s["ess"], "mean": s["mean"], "se": s["se"],
           "df": max(0, s["n_clusters"] - 1), "t": None, "p_one_sided": None, "ci": None, "ci_reason": None}
    if s["n"] == 0:
        out["ci_reason"] = "no_data"
        return out
    if s["n_clusters"] < min_clusters:
        out["ci_reason"] = "clusters<%d" % min_clusters
        return out
    if s["se"] is None:
        out["ci_reason"] = "se_undefined"
        return out
    if s["se"] == 0:
        # all cluster contributions identical: no sampling variation to test against
        out["ci_reason"] = "zero_variance"
        out["p_one_sided"] = 0.0 if s["mean"] > 0 else 1.0
        out["ci"] = [s["mean"], s["mean"]]
        return out
    out["t"] = s["mean"] / s["se"]
    out["p_one_sided"] = t_sf(out["t"], out["df"])
    lo, hi = bounds(s["mean"], s["se"], out["df"], alpha)
    out["ci"] = [lo, hi]
    return out


# ------------------------------------------------------------------ multiple comparisons
def holm(pvals, m_eff):
    """Holm step-down adjusted p-values. pvals: {id: p or None}. The step-down multiplier for the j-th smallest of the
    tested hypotheses is max(1, m_eff - j + 1), so the first step is Bonferroni over m_eff (m_eff >= number tested is
    the conservative case: untested hypotheses in the family still count). Returns ({id: p_holm|None}, {id: p_bonf|None})."""
    tested = sorted(((p, i) for i, p in pvals.items() if p is not None), key=lambda t: (t[0], str(t[1])))
    m = max(1, int(m_eff), len(tested) if m_eff is None else 0)
    adj, run = {}, 0.0
    for j, (p, i) in enumerate(tested, 1):
        run = max(run, min(1.0, max(1, m - j + 1) * p))
        adj[i] = run
    bonf = {i: (None if p is None else min(1.0, m * p)) for i, p in pvals.items()}
    return {i: adj.get(i) for i in pvals}, bonf


def holm_alpha(p_holm_rank_multiplier, alpha):
    """Per-hypothesis alpha implied by a Holm multiplier (used to place the CI at the corrected level)."""
    return alpha / max(1, p_holm_rank_multiplier)


# ------------------------------------------------------------------ trades
def max_drawdown(pnls, equity0):
    """Max peak-to-trough fall of the equity curve equity0 + cumulative pnl over CLOSED trades in the given (chronological)
    order. Returns (dd_micro, dd_ppm_of_peak)."""
    eq = peak = equity0
    dd = dd_ppm = 0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        d = peak - eq
        if d > dd:
            dd = d
        if peak > 0:
            dd_ppm = max(dd_ppm, d * 1_000_000 // peak)
    return dd, dd_ppm


def collapse_overlaps(trades):
    """Overlapping positions on the same token count once. trades: dicts with token, entry_obs, exit_obs (exit_obs may be
    None for an open position). Per token, in entry order, a trade whose entry falls at/before the exit of the position
    already kept is dropped. Returns (kept sorted by (exit_obs, token, entry_obs), n_dropped)."""
    by = {}
    for t in trades:
        by.setdefault(t["token"], []).append(t)
    kept, dropped = [], 0
    for tok in sorted(by):
        cur_exit = None
        for t in sorted(by[tok], key=lambda r: (r["entry_obs"], r.get("exit_obs") or 0)):
            if cur_exit is not None and t["entry_obs"] <= cur_exit:
                dropped += 1
                continue
            kept.append(t)
            cur_exit = t.get("exit_obs") if t.get("exit_obs") is not None else float("inf")
    kept.sort(key=lambda r: (r.get("exit_obs") if r.get("exit_obs") is not None else 1 << 62, r["token"], r["entry_obs"]))
    return kept, dropped
