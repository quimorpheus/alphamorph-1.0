"""AM-0041 statistics: primary metric and two-level (search-run x episode-seed) paired bootstrap, Holm.

Primary metric of a set of champions C (one per independent search run) on seed set E:
    P(C) = mean_{s in SCENARIOS} [ sum_{e in E} mean_{c in C} R_c(s, e) ] / [ sum_{e in E} Ref(s, e) ]
Bootstrap replicate: resample the run indices of each arm (with replacement; shared indices when `paired_runs`,
i.e. ablation variants of the same champions), resample episode seeds (shared by all arms: paired), recompute P.
One-sided p for H: P(A) - P(X) > 0 is the bootstrap fraction of replicates with difference <= 0 (+1 smoothing).
Pure stdlib; deterministic (random.Random keyed by a string).
"""
import random

from .tasks import SCENARIOS


def primary(runs, ref, seed_idx=None, run_idx=None, scenarios=SCENARIOS):
    """runs: list over runs of {scenario: [R per seed]}; ref: {scenario: [Ref per seed]}."""
    n_seeds = len(ref[scenarios[0]])
    seed_idx = range(n_seeds) if seed_idx is None else seed_idx
    run_idx = range(len(runs)) if run_idx is None else run_idx
    k = len(run_idx)
    vals = []
    for s in scenarios:
        num = 0.0
        den = 0
        for e in seed_idx:
            num += sum(runs[r][s][e] for r in run_idx) / k
            den += ref[s][e]
        vals.append(num / den if den else 0.0)
    return sum(vals) / len(vals)


def per_scenario(runs, ref, scenarios=SCENARIOS):
    return {s: primary(runs, ref, scenarios=(s,)) for s in scenarios}


def boot_diff(a_runs, x_runs, ref, n_boot, key, paired_runs=False, scenarios=SCENARIOS):
    """Point estimate, one-sided p (H: A > X), and 90%/95% one-sided lower bounds for P(A) - P(X)."""
    rng = random.Random("am0041:boot:" + key)
    n_seeds = len(ref[scenarios[0]])
    point = primary(a_runs, ref, scenarios=scenarios) - primary(x_runs, ref, scenarios=scenarios)
    diffs = []
    for _ in range(n_boot):
        sidx = [rng.randrange(n_seeds) for _ in range(n_seeds)]
        ra = [rng.randrange(len(a_runs)) for _ in range(len(a_runs))]
        rx = ra if paired_runs else [rng.randrange(len(x_runs)) for _ in range(len(x_runs))]
        diffs.append(primary(a_runs, ref, sidx, ra, scenarios) - primary(x_runs, ref, sidx, rx, scenarios))
    diffs.sort()
    le0 = sum(1 for d in diffs if d <= 0)
    p = (le0 + 1) / (n_boot + 1)
    return {"point": point, "p_one_sided": p, "lb95": diffs[int(0.05 * n_boot)], "lb90": diffs[int(0.10 * n_boot)],
            "ub95": diffs[int(0.95 * n_boot) - 1], "n_boot": n_boot}


def holm(pvals, alpha=0.05):
    """pvals: {name: p}. Returns {name: (adjusted_p, reject)} with Holm step-down."""
    items = sorted(pvals.items(), key=lambda kv: (kv[1], kv[0]))
    m = len(items)
    out = {}
    running = 0.0
    stop = False
    for i, (name, p) in enumerate(items):
        adj = min(1.0, max(running, (m - i) * p))
        running = adj
        rej = (not stop) and adj < alpha
        if not rej:
            stop = True
        out[name] = (adj, rej)
    return out
