"""AM-0035 gen.py: the ONE generator, called ONCE per replicate (SPEC 2.1).

make_replicate builds `n_clusters` clusters whose sizes are given by the scenario, draws one Rademacher
sign + one base magnitude per cluster (shared by every row in that cluster -- the "same-null" contract),
adds small per-row noise and an optional constant `delta` shift, then freezes the result into immutable
tuples with a sha256 input digest computed BEFORE either evaluator sees it. Pure stdlib (random, hashlib).
No DB, no network, no file writes.
"""
import hashlib

GENERATOR_ID = "am0035:wave_sign:v1"


def input_digest(values, cluster_ids):
    """sha256 of the (values, cluster_ids) tuple pair, used both at generation time (frozen into the
    Replicate) and independently inside each evaluator (input_digest_seen) to prove no evaluator saw a
    different array than what the generator produced."""
    return hashlib.sha256(repr((tuple(values), tuple(cluster_ids))).encode("utf-8")).hexdigest()


def make_replicate(rng, replicate_id, seed, cluster_sizes, delta=0.0, base_scale=1.0, noise_scale=0.1,
                    zero_variance=False):
    """rng: a random.Random instance, called exactly once per replicate (one RNG call sequence, no
    second instance, no re-seeding per evaluator -- SPEC 2.1).
    cluster_sizes: list[int], len == n_clusters, sum == n_rows (fixed by the caller's scenario).
    delta: constant shift added to every row (0.0 = null; non-zero = planted-effect case).
    zero_variance: when True (S5, SPEC 2.5), every row's value is the literal constant `delta` -- no
    per-cluster magnitude/sign draw, no per-row noise -- so the degenerate SE=0 path in
    `degenbrain.bench_stats.mean_test` (F1) is genuinely exercised, matching the F4 zero_variance tiny-
    table case exactly (all values identical, not merely "same magnitude with random sign"). `rng` is
    still consumed once per replicate (one call per cluster) so the RNG-call-sequence discipline (one
    generator call per replicate, SPEC 2.1) is identical across all scenarios, even though its draws are
    discarded in this branch.
    Returns an immutable Replicate dict: values/cluster_ids are plain tuples so an evaluator that tries
    to mutate them in place raises TypeError instead of silently corrupting the paired input.
    """
    n_clusters = len(cluster_sizes)
    values = []
    cluster_ids = []
    for cid in range(n_clusters):
        size = cluster_sizes[cid]
        base_mag = abs(rng.gauss(0.0, base_scale))
        sign = 1.0 if rng.random() < 0.5 else -1.0
        cluster_val = sign * base_mag
        for _ in range(size):
            noise = rng.gauss(0.0, noise_scale * base_scale)
            if zero_variance:
                values.append(delta)  # literal constant; base_mag/sign/noise draws discarded on purpose
            else:
                values.append(cluster_val + noise + delta)
            cluster_ids.append(cid)
    values = tuple(values)
    cluster_ids = tuple(cluster_ids)
    digest = input_digest(values, cluster_ids)
    return {
        "replicate_id": replicate_id,
        "seed": seed,
        "generator_id": GENERATOR_ID,
        "values": values,
        "cluster_ids": cluster_ids,
        "delta": delta,
        "input_digest": digest,
    }
