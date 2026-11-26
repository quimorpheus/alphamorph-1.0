"""AM-0035 battery.py: the synthetic scenario battery (SPEC 2.5).

Fixed cluster-size/count per scenario, drawn once per replicate from that scenario's generator. S1 is
PRIMARY (used for gates); S2-S6 are DIAGNOSTIC (reported, not gated).
"""
import random

from gen import make_replicate

MIN_CLUSTERS_CI = 5  # matches degenbrain.bench_stats.MIN_CLUSTERS_CI (F1); S4 is deliberately below it


def s1_positive_correlation_sizes():
    """30 clusters of size 8 (240 rows)."""
    return [8] * 30


def s2_singleton_diagnostic_sizes():
    """240 clusters of size 1 (no clustering at all)."""
    return [1] * 240


def s3_unequal_sizes_sizes():
    """Cluster sizes drawn from {1,2,3,4,5,10,20} with a long right tail (one cluster of size 40)."""
    base = [1, 1, 1, 2, 2, 3, 3, 4, 5, 5, 10, 10, 20, 20]
    return base + [40]


def s4_low_cluster_undefined_sizes():
    """Only 3 clusters total (< MIN_CLUSTERS_CI=5)."""
    return [10, 10, 10]


def s5_zero_variance_sizes():
    """Every cluster's values identical in magnitude (degenerate SE=0 case): handled by
    make_replicate's noise_scale=0.0 argument, not by the cluster-size shape, so sizes mirror S1."""
    return [8] * 30


def s6_dominant_cluster_sizes():
    """One cluster holds 60% of all rows (size 150 out of 250 total), the rest singletons (100 of
    size 1)."""
    return [150] + [1] * 100


SCENARIOS = {
    "S1": {"name": "positive_correlation", "primary": True, "sizes_fn": s1_positive_correlation_sizes,
           "noise_scale": 0.1, "zero_variance": False},
    "S2": {"name": "singleton_diagnostic", "primary": False, "sizes_fn": s2_singleton_diagnostic_sizes,
           "noise_scale": 0.1, "zero_variance": False},
    "S3": {"name": "unequal_sizes", "primary": False, "sizes_fn": s3_unequal_sizes_sizes,
           "noise_scale": 0.1, "zero_variance": False},
    "S4": {"name": "low_cluster_undefined", "primary": False, "sizes_fn": s4_low_cluster_undefined_sizes,
           "noise_scale": 0.1, "zero_variance": False},
    "S5": {"name": "zero_variance", "primary": False, "sizes_fn": s5_zero_variance_sizes,
           "noise_scale": 0.0, "zero_variance": True},
    "S6": {"name": "dominant_cluster", "primary": False, "sizes_fn": s6_dominant_cluster_sizes,
           "noise_scale": 0.1, "zero_variance": False},
}


def make_factory(scenario_key, delta, n_reps):
    """Returns a replicate_factory(rep_idx) for contract.run_paired, using the fixed seed-string
    convention `random.Random("am0035:<scenario>:<delta>:<rep_idx>")` (SPEC section 3)."""
    scen = SCENARIOS[scenario_key]
    sizes = scen["sizes_fn"]()
    noise_scale = scen["noise_scale"]
    zero_variance = scen["zero_variance"]

    def factory(rep_idx):
        seed = "am0035:%s:%s:%d" % (scenario_key, delta, rep_idx)
        rng = random.Random(seed)
        return make_replicate(rng, "rep_%d" % rep_idx, seed, sizes, delta=delta, noise_scale=noise_scale,
                               zero_variance=zero_variance)

    return factory


def scenario_descriptive(scenario_key):
    """M6 (PREREG): n_clusters, n_rows, cluster-size min/median/max for a scenario (reported, decides
    nothing alone)."""
    sizes = SCENARIOS[scenario_key]["sizes_fn"]()
    sorted_sizes = sorted(sizes)
    n = len(sorted_sizes)
    median = sorted_sizes[n // 2] if n % 2 == 1 else (sorted_sizes[n // 2 - 1] + sorted_sizes[n // 2]) / 2.0
    return {
        "n_clusters": n,
        "n_rows": sum(sizes),
        "cluster_size_min": min(sorted_sizes),
        "cluster_size_median": median,
        "cluster_size_max": max(sorted_sizes),
    }
