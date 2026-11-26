"""AM-0035 mutants.py: six deliberate contract-breakers that MUST each be caught by a structural check
(SPEC 2.4). Each is a wrapper around the honest machinery that reintroduces one of the historical
control-construction mistakes of an earlier internal study. Every mutant (fix for review finding Q2) is routed through the REAL
`contract.run_paired` -- none of them duplicate the production digests_match/record-count/crash-cell
logic inline; the actual production invariant is what fires, not a mutant-owned boolean.
"""
import random

import contract as contract_mod
from gen import make_replicate, input_digest


def mut_separate_rng(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_rng"):
    """MUT_SEPARATE_RNG: each evaluator ignores the shared Replicate `run_paired` hands it and instead
    regenerates its OWN fresh replicate from an independent `random.Random` instance with a different
    seed string (the literal historical defect), then returns a decision computed against that fresh
    draw. Routed through the REAL `contract.run_paired` (QA Q2 fix): the production `digests_match`
    check (comparing the factory's frozen `input_digest` against each evaluator's independently
    recomputed `input_digest_seen`) is what classifies this, not a duplicated inline equality check.
    Expected signature: digests_match is False for every record."""
    def factory(rep_idx):
        rng = random.Random("%s:factory:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:factory:%d" % (seed_prefix, rep_idx), cluster_sizes)

    def wrapped_cr1(replicate):
        rep_idx = int(replicate["replicate_id"].rsplit("_", 1)[-1])
        rng = random.Random("%s:cr1:%d" % (seed_prefix, rep_idx))
        fresh = make_replicate(rng, replicate["replicate_id"], "%s:cr1:%d" % (seed_prefix, rep_idx), cluster_sizes)
        return eval_cr1(fresh)

    def wrapped_iid(replicate):
        rep_idx = int(replicate["replicate_id"].rsplit("_", 1)[-1])
        rng = random.Random("%s:iid:%d" % (seed_prefix, rep_idx))
        fresh = make_replicate(rng, replicate["replicate_id"], "%s:iid:%d" % (seed_prefix, rep_idx), cluster_sizes)
        return eval_iid_fn(fresh)

    return contract_mod.run_paired(factory, n_reps, wrapped_cr1, wrapped_iid, alpha=alpha, min_clusters=min_clusters)


def mut_rowsign_substitute(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_rowsign"):
    """MUT_ROWSIGN_SUBSTITUTE: before the IID evaluator runs, silently replace the shared replicate's
    values with a freshly row-signflipped array while leaving eval_cluster_robust on the original.
    Routed through the REAL `contract.run_paired` (QA Q2 fix) so the production digests_match check
    (not a duplicated formula) is what catches the substitution via the real eval_iid's own
    independently recomputed input_digest_seen.
    Expected signature: digests_match False (substituted array's digest differs from frozen input_digest)."""
    def factory(rep_idx):
        rng = random.Random("%s:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:%d" % (seed_prefix, rep_idx), cluster_sizes)

    def wrapped_iid(replicate):
        sub_rng = random.Random("%s:sub:%s" % (seed_prefix, replicate["replicate_id"]))
        substituted_values = tuple(v * (1.0 if sub_rng.random() < 0.5 else -1.0) for v in replicate["values"])
        substituted_rep = dict(replicate)
        substituted_rep["values"] = substituted_values
        return eval_iid_fn(substituted_rep)

    return contract_mod.run_paired(factory, n_reps, eval_cr1, wrapped_iid, alpha=alpha, min_clusters=min_clusters)


def mut_cluster_relabel(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_relabel"):
    """MUT_CLUSTER_RELABEL: silently renumber cluster_ids (cid -> cid*7 % n_clusters) before
    eval_cluster_robust sees them, leaving values unchanged. Routed through the REAL
    `contract.run_paired` (QA Q2 fix): digest covers BOTH values and cluster_ids, so the production
    digests_match check catches this even though values alone is byte-identical."""
    n_clusters = len(cluster_sizes)

    def factory(rep_idx):
        rng = random.Random("%s:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:%d" % (seed_prefix, rep_idx), cluster_sizes)

    def wrapped_cr1(replicate):
        relabelled_ids = tuple((cid * 7) % n_clusters for cid in replicate["cluster_ids"])
        relabelled_rep = dict(replicate)
        relabelled_rep["cluster_ids"] = relabelled_ids
        return eval_cr1(relabelled_rep)

    return contract_mod.run_paired(factory, n_reps, wrapped_cr1, eval_iid_fn, alpha=alpha, min_clusters=min_clusters)


class _MutableValuesReplicate(dict):
    """A replicate dict whose `values` entry is a plain list (not an immutable tuple) so the input-
    modify mutant below can demonstrate the in-place mutation path. Used ONLY by MUT_INPUT_MODIFY."""


def _make_mutable_variant(replicate):
    mutable = _MutableValuesReplicate(replicate)
    mutable["values"] = list(replicate["values"])
    return mutable


def _crashing_eval_wrapper(eval_fn):
    """Wraps an evaluator so that it mutates its received `values` in place before delegating -- if
    `values` is an immutable tuple this raises TypeError (caught by contract.run_paired as a crashed
    cell); if it were a list (the historical bug) the mutation would silently succeed."""

    def wrapped(replicate):
        replicate["values"][0] += 1e-9  # raises TypeError on an immutable tuple (expected / correct)
        return eval_fn(replicate)

    return wrapped


def mut_input_modify(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_modify"):
    """MUT_INPUT_MODIFY: evaluator mutates its received tuple in place. Immutable tuples (SPEC 2.1) make
    this raise TypeError inside the evaluator -- caught and recorded as *_crashed, not silently absorbed.
    Uses contract.run_paired directly so the crash routing is exercised through the real contract path."""
    wrapped_cr1 = _crashing_eval_wrapper(eval_cr1)

    def factory(rep_idx):
        rng = random.Random("%s:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:%d" % (seed_prefix, rep_idx), cluster_sizes)

    return contract_mod.run_paired(factory, n_reps, wrapped_cr1, eval_iid_fn, alpha=alpha, min_clusters=min_clusters)


def mut_missing_replicate(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_missing"):
    """MUT_MISSING_REPLICATE: the generator IS called N times (SPEC 2.4: "the generator is called N
    times but one evaluator call is skipped for one replicate id") -- this is the literal defect
    being simulated: an upstream caller generates every replicate but then silently drops ONE
    evaluator's call for ONE replicate id (never the other evaluator's, and never the generator's).
    QA round-3 R3-Q2 fix: the previous version dropped the replicate from BOTH evaluators (an N-1/N-1
    whole-pair omission), which is a different, strictly worse defect than SPEC 2.4's precise
    single-call omission. Here all N replicates are generated up front (N real `make_replicate`
    calls), and for all but ONE replicate id BOTH evaluators are called through the REAL
    `contract._run_one_eval`; for the one chosen id, ONLY `eval_cr1` is called (`eval_iid_fn` is
    skipped entirely for that id -- `contract.not_called_decision()` fills the IID slot, a sentinel
    structurally distinct from a legitimate crash/undefined decision). Each record is then assembled
    through the REAL, unmodified `contract.build_record` (the exact same per-replicate record shape
    the honest `contract.run_paired` loop produces), and the whole list is checked against the
    PRODUCTION missing-call invariant `contract.assert_no_missing_evaluator_calls` -- the identical
    function `run_study.run_scenario` calls on every honest run before any FPR -- which must raise
    because exactly one IID call is missing. Returns {"records", "raised", "exception", "n_generated",
    "n_evaluated_cr1", "n_evaluated_iid"} so the test can assert the generator-call count (N) and each
    evaluator's OWN call count ((N, N-1) or (N-1, N), never (N-1, N-1)) against SPEC 2.4's structural
    signature, not a mutant-owned boolean."""
    skip_idx = n_reps // 2

    def factory(rep_idx):
        rng = random.Random("%s:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:%d" % (seed_prefix, rep_idx), cluster_sizes)

    # Generate ALL N replicates up front (N real generator calls -- the literal SPEC 2.4 requirement).
    all_replicates = [factory(i) for i in range(n_reps)]
    n_generated = len(all_replicates)

    records = []
    n_evaluated_cr1 = 0
    n_evaluated_iid = 0
    for i, replicate in enumerate(all_replicates):
        dec_cr1, cr1_crashed = contract_mod._run_one_eval(eval_cr1, replicate)
        n_evaluated_cr1 += 1
        if i == skip_idx:
            # The ONE missing-call id: IID is genuinely never invoked (not a crash, not "undefined" --
            # a structurally distinct not-called sentinel), the sole skipped call in the whole batch.
            dec_iid, iid_crashed = contract_mod.not_called_decision(), False
        else:
            dec_iid, iid_crashed = contract_mod._run_one_eval(eval_iid_fn, replicate)
            n_evaluated_iid += 1
        records.append(contract_mod.build_record(replicate, dec_cr1, cr1_crashed, dec_iid, iid_crashed))

    # PRODUCTION missing-call precondition (QA R3-Q2 fix): the exact same function run_study calls on
    # every honest scenario before any FPR -- not a mutant-owned duplicate check.
    try:
        contract_mod.assert_no_missing_evaluator_calls(records)
    except AssertionError as exc:
        return {"records": records, "raised": True, "exception": str(exc),
                "n_generated": n_generated, "n_evaluated_cr1": n_evaluated_cr1, "n_evaluated_iid": n_evaluated_iid}
    return {"records": records, "raised": False, "exception": None,
            "n_generated": n_generated, "n_evaluated_cr1": n_evaluated_cr1, "n_evaluated_iid": n_evaluated_iid}


def mut_evaluator_crash(n_reps, cluster_sizes, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5, seed_prefix="mut_crash", crash_every=5):
    """MUT_EVALUATOR_CRASH: eval_cluster_robust raises an unrelated exception (divide-by-zero injected)
    on a fraction of replicates -- asserted to land in the cr1_crashed cell, counted in the denominator,
    excluded from the reject numerator while remaining in the reported denominator check."""
    def crashing_cr1(replicate):
        rep_num = int(replicate["replicate_id"].rsplit("_", 1)[-1])
        if rep_num % crash_every == 0:
            raise ZeroDivisionError("injected crash on replicate %d" % rep_num)
        return eval_cr1(replicate)

    def factory(rep_idx):
        rng = random.Random("%s:%d" % (seed_prefix, rep_idx))
        return make_replicate(rng, "rep_%d" % rep_idx, "%s:%d" % (seed_prefix, rep_idx), cluster_sizes)

    return contract_mod.run_paired(factory, n_reps, crashing_cr1, eval_iid_fn, alpha=alpha, min_clusters=min_clusters)
