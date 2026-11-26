"""AM-0035 evaluators.py: the two evaluators under comparison (SPEC 2.2).

Both READ the same Replicate (SPEC 2.1), never regenerate it. `eval_cluster_robust` imports
`degenbrain.bench_stats` read-only (pure functions, F1/F2 -- unowned, pure stdlib `math`); it is a
self-contained reimplementation of the two-sided-reject decision and does NOT import an earlier internal
study's cluster test (ownership boundary, SPEC section 0/8.2). `eval_iid` is the deliberately naive
negative-control evaluator: it ignores `cluster_ids` entirely.

Both evaluators recompute `input_digest_seen` independently from the exact tuples they were given, so
the contract test (contract.py) can prove the evaluator saw the generator's exact frozen input.
"""
import os
import statistics
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_PKG = os.path.dirname(os.path.abspath(__file__))
if _PKG not in sys.path:
    sys.path.insert(0, _PKG)

from degenbrain import bench_stats  # noqa: E402  (read-only, pure functions only, F1/F2)
from gen import input_digest  # noqa: E402


def eval_cluster_robust(replicate, alpha=0.05, min_clusters=5):
    """Cluster-robust evaluator. Uses bench_stats.mean_test (cluster-robust SE, t_upper) for a two-sided
    reject decision at level alpha. reject=None (never coerced to False) when the SE/CI is undefined
    (too few clusters, undefined SE)."""
    values = replicate["values"]
    cluster_ids = replicate["cluster_ids"]
    digest_seen = input_digest(values, cluster_ids)
    res = bench_stats.mean_test(list(values), list(cluster_ids), alpha=alpha, min_clusters=min_clusters)
    mean = res["mean"]
    se = res["se"]
    df = res["df"] if res["df"] and res["df"] > 0 else None
    ci_reason = res["ci_reason"]

    reject = None
    if ci_reason is None and se is not None and se > 0 and df is not None and mean is not None:
        t_crit = bench_stats.t_upper(alpha / 2.0, df)
        t_stat = mean / se
        reject = abs(t_stat) >= t_crit
    elif ci_reason == "zero_variance":
        reject = mean != 0
    # else: ci_reason set (no_data / clusters<min / se_undefined) -> reject stays None

    return {
        "reject": reject,
        "se": se,
        "mean": mean,
        "df": df,
        "ci_reason": ci_reason,
        "input_digest_seen": digest_seen,
    }


def eval_iid(replicate, alpha=0.05):
    """Naive IID evaluator: treats every row as its own independent observation (ignores cluster_ids
    for the SE computation; statistics.pstdev, df=n-1). This is the historically-wrong negative-control
    evaluator (SPEC 2.2) -- it STILL recomputes input_digest_seen from the exact values tuple it was
    given, so input-sharing is verified even for the intentionally wrong evaluator."""
    values = replicate["values"]
    cluster_ids = replicate["cluster_ids"]
    digest_seen = input_digest(values, cluster_ids)

    n = len(values)
    if n == 0:
        return {"reject": None, "se": None, "mean": None, "df": None,
                "ci_reason": "no_data", "input_digest_seen": digest_seen}

    mean = sum(values) / n
    df = n - 1
    if n < 2:
        return {"reject": None, "se": None, "mean": mean, "df": df,
                "ci_reason": "clusters<2", "input_digest_seen": digest_seen}

    sd = statistics.pstdev(values)
    se = sd / (n ** 0.5)

    if se == 0:
        reject = mean != 0
        return {"reject": reject, "se": se, "mean": mean, "df": df,
                "ci_reason": "zero_variance", "input_digest_seen": digest_seen}

    t_crit = bench_stats.t_upper(alpha / 2.0, df)
    t_stat = mean / se
    reject = abs(t_stat) >= t_crit
    return {"reject": reject, "se": se, "mean": mean, "df": df,
            "ci_reason": None, "input_digest_seen": digest_seen}
