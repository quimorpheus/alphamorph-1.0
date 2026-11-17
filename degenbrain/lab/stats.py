"""Token-clustered statistics.

All inference treats the TOKEN as the independent unit (opportunities of one token are correlated): cluster-robust
standard errors (CR1: sqrt(k/(k-1)) * sqrt(sum_k (S_k - n_k m)^2) / n), Student-t critical values with k-1 df.
Duplicating every row of a token leaves the mean and the SE unchanged, so duplicated data cannot inflate evidence."""
import collections
import math
import random

# two-sided 95% / one-sided 95% t critical values by df (df > 120 -> normal)
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
         12: 2.179, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042, 40: 2.021, 60: 2.000, 120: 1.980}
_T95 = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833, 10: 1.812,
        12: 1.782, 15: 1.753, 20: 1.725, 25: 1.708, 30: 1.697, 40: 1.684, 60: 1.671, 120: 1.658}


def _tcrit(df, table, z):
    if df <= 0:
        return float("inf")
    if df > 120:
        return z
    keys = sorted(table)
    for k in keys:
        if df <= k:
            return table[k]
    return z


def t975(df):
    return _tcrit(df, _T975, 1.959964)


def t95(df):
    return _tcrit(df, _T95, 1.644854)


def norm_ppf(p):
    """Inverse standard normal CDF (Acklam's rational approximation, |err| < 1.2e-9)."""
    if not 0 < p < 1:
        raise ValueError(p)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549671435318885e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - pl:
        return -norm_ppf(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def clustered(pairs):
    """pairs: iterable of (token, value). Returns dict n, k, mean, se, ci95 (two-sided, t_{k-1}), lcb95 (one-sided),
    t, p (two-sided, normal approx) or None if empty."""
    by = collections.defaultdict(lambda: [0.0, 0])
    n, tot = 0, 0.0
    for t, x in pairs:
        if x is None:
            continue
        s = by[t]
        s[0] += x
        s[1] += 1
        n += 1
        tot += x
    if n == 0:
        return None
    k = len(by)
    m = tot / n
    if k > 1:
        ss = sum((s - c * m) ** 2 for s, c in by.values())
        se = math.sqrt(ss) / n * math.sqrt(k / (k - 1))
    else:
        se = float("inf")
    if se == 0:
        se = 0.0
    tc, t1 = t975(k - 1), t95(k - 1)
    tstat = (m / se) if se and se != float("inf") else (float("inf") if m > 0 else float("-inf") if m < 0 else 0.0)
    return {"n": n, "k": k, "mean": m, "se": se, "ci95": [m - tc * se, m + tc * se], "lcb95": m - t1 * se,
            "t": tstat, "p": 2 * norm_sf(abs(tstat)) if math.isfinite(tstat) else 0.0}


def paired(rows_a, rows_b):
    """Paired difference A - B on IDENTICAL opportunities. rows_*: list of (opp_key, token, value). Raises if the
    opportunity sets differ (no silent unpaired comparison)."""
    da = {k: (t, v) for k, t, v in rows_a}
    db = {k: (t, v) for k, t, v in rows_b}
    if set(da) != set(db):
        raise ValueError("paired comparison on different opportunity sets (%d vs %d)" % (len(da), len(db)))
    return clustered((da[k][0], da[k][1] - db[k][1]) for k in sorted(da))


def holm(pvals, alpha=0.05):
    """Holm step-down. pvals: dict name -> p. Returns dict name -> {"p", "p_holm", "reject"}."""
    items = sorted(pvals.items(), key=lambda kv: (kv[1], kv[0]))
    m = len(items)
    out, running, stop = {}, 0.0, False
    for i, (name, p) in enumerate(items):
        adj = min(1.0, max(running, (m - i) * p))
        running = adj
        rej = (not stop) and p <= alpha / (m - i)
        if not rej:
            stop = True
        out[name] = {"p": p, "p_holm": adj, "reject": rej}
    return out


def half_split(triples):
    """triples: (ts, token, value). Splits at the median timestamp; returns both halves' clustered stats and whether
    their means agree in sign."""
    xs = sorted(triples, key=lambda r: (r[0], r[1]))
    if len(xs) < 2:
        return None
    mid = len(xs) // 2
    a = clustered((t, v) for _, t, v in xs[:mid])
    b = clustered((t, v) for _, t, v in xs[mid:])
    agree = a is not None and b is not None and (a["mean"] > 0) == (b["mean"] > 0)
    return {"first": a, "second": b, "split_ts": xs[mid][0], "same_sign": agree,
            "both_positive": bool(a and b and a["mean"] > 0 and b["mean"] > 0)}


def concentration(pairs, limit=0.20):
    """Share of total PnL from the largest single token. Reports max positive-token share of total (when total > 0)
    and max |token| share of sum |token|. ok = both <= limit."""
    by = collections.defaultdict(float)
    for t, v in pairs:
        by[t] += v
    if not by:
        return None
    tot = sum(by.values())
    absum = sum(abs(v) for v in by.values())
    top_tok = max(sorted(by), key=lambda t: by[t])
    share_pos = by[top_tok] / tot if tot > 0 else None
    abs_tok = max(sorted(by), key=lambda t: abs(by[t]))
    share_abs = abs(by[abs_tok]) / absum if absum > 0 else 0.0
    ok = share_abs <= limit and (share_pos is None or share_pos <= limit)
    return {"tokens": len(by), "total": tot, "top_token": top_tok, "top_share_of_total": share_pos,
            "top_abs_token": abs_tok, "top_abs_share": share_abs, "limit": limit, "ok": ok}


def bootstrap_ci(pairs, n_boot=500, seed=0, alpha=0.05):
    """Token-cluster bootstrap CI of the mean (deterministic seed)."""
    by = collections.defaultdict(list)
    for t, v in pairs:
        by[t].append(v)
    toks = sorted(by)
    if len(toks) < 2:
        return None
    sums = [(sum(by[t]), len(by[t])) for t in toks]
    rng = random.Random(seed)
    ms = []
    for _ in range(n_boot):
        s = c = 0
        for _ in toks:
            a, b = sums[rng.randrange(len(toks))]
            s += a
            c += b
        ms.append(s / c)
    ms.sort()
    return [ms[int(alpha / 2 * n_boot)], ms[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]]


def mde(se, alpha=0.05, power=0.8, n_tests=1, one_sided=True):
    """Minimum detectable effect for a test with standard error `se` (Holm/Bonferroni worst case alpha/n_tests)."""
    a = alpha / max(1, n_tests)
    za = norm_ppf(1 - a) if one_sided else norm_ppf(1 - a / 2)
    return (za + norm_ppf(power)) * se


def power_at(effect, se, alpha=0.05, n_tests=1):
    if se <= 0:
        return 1.0
    za = norm_ppf(1 - alpha / max(1, n_tests))
    return 0.5 * math.erfc(-(effect / se - za) / math.sqrt(2))


def fold_se(fold_means, fold_weights=None):
    """SE of the pooled mean implied by the dispersion of per-fold means (equal-weight if no weights)."""
    xs = [x for x in fold_means if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    var = sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
    return math.sqrt(var / len(xs))
