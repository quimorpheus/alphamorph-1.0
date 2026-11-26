"""AM-0035 contract.py: the discrimination contract (SPEC 2.3).

run_paired(replicate_factory, n_reps) generates each replicate ONCE (via replicate_factory), feeds the
identical immutable values/cluster_ids to BOTH evaluators, and records everything -- including explicit
undefined/crashed cells so a denominator never silently drops a record. Any exception raised by an
evaluator is caught and recorded as a *_crashed cell (counted in the denominator, never treated as a
non-rejection or silently dropped).
"""

STATUSES = ("reject", "no_reject", "undefined", "crashed")

# Full cross-product of per-evaluator statuses: every combination is its own cell so that NO
# combination of (cr1_status, iid_status) collapses another evaluator's valid decision -- fixes the
# QA Q1 defect where a single priority-ordered `cell` label (e.g. "cr1_undefined") silently discarded
# the OTHER evaluator's own reject/no_reject decision, corrupting that evaluator's own marginal
# denominator (SPEC 2.3/2.6, PREREG M2/M3: each evaluator's own FPR must be computable from its own
# eligible replicates alone, independent of the other evaluator's status).
CELLS = tuple("%s:%s" % (a, b) for a in STATUSES for b in STATUSES)

# Backward/human-readable aliases for the four "both evaluators defined" cells used by the paired
# McNemar-style difference (PREREG M4), which legitimately needs COMPLETE-PAIR eligibility (both
# evaluators must have a defined reject/no_reject decision for that replicate to count toward the
# paired comparison) -- this is intentionally a narrower eligibility set than each evaluator's own
# marginal FPR denominator.
PAIRED_CELL_ALIASES = {
    "reject:reject": "both_reject",
    "reject:no_reject": "cr1_only",
    "no_reject:reject": "iid_only",
    "no_reject:no_reject": "neither",
}


def _status(decision, crashed):
    if crashed:
        return "crashed"
    if decision["reject"] is None:
        return "undefined"
    return "reject" if decision["reject"] else "no_reject"


def _classify(dec_cr1, dec_iid, cr1_crashed, iid_crashed):
    """Returns the joined cell string "cr1_status:iid_status" (one of CELLS). The two statuses are
    ALSO recoverable independently (cr1_status_of/iid_status_of below) so neither evaluator's own
    decision is ever lost by collapsing into a single priority-ordered label."""
    cr1_status = _status(dec_cr1, cr1_crashed)
    iid_status = _status(dec_iid, iid_crashed)
    return "%s:%s" % (cr1_status, iid_status)


def cr1_status_of(record):
    return record["cell"].split(":", 1)[0]


def iid_status_of(record):
    return record["cell"].split(":", 1)[1]


def not_called_decision():
    """Sentinel Decision for an evaluator that was genuinely never invoked for a given replicate (SPEC
    2.4 MUT_MISSING_REPLICATE's precise "one evaluator call is skipped" shape -- as opposed to
    `*_crashed`, which means the evaluator WAS called and raised). Distinguished from a crash/undefined
    decision by `ci_reason == "not_called"` so `assert_no_missing_evaluator_calls` below can detect it
    and fail closed BEFORE any rate/FPR computation, independent of cell classification."""
    return {"reject": None, "se": None, "mean": None, "df": None,
            "ci_reason": "not_called", "input_digest_seen": None}


def assert_no_missing_evaluator_calls(records):
    """Shared production precondition (QA R3-Q2 fix): the same-null paired contract (SPEC 2.1/2.3)
    requires BOTH evaluators to see every replicate -- a record where one evaluator was never invoked
    at all (ci_reason == "not_called", from `not_called_decision()`) is a broken pair, structurally
    different from a legitimate crash/undefined decision, and must be rejected BEFORE any FPR/gate is
    computed, not silently folded into an "undefined" cell. Raises AssertionError naming the first
    offending replicate id and which side was skipped."""
    for r in records:
        if r["decision_cr1"].get("ci_reason") == "not_called":
            raise AssertionError(
                "replicate %s: cr1 evaluator was never called (missing-call contract violation, "
                "fails closed before any FPR)" % r["replicate_id"]
            )
        if r["decision_iid"].get("ci_reason") == "not_called":
            raise AssertionError(
                "replicate %s: iid evaluator was never called (missing-call contract violation, "
                "fails closed before any FPR)" % r["replicate_id"]
            )


def _run_one_eval(eval_fn, replicate):
    """Shared single-evaluator-call wrapper (QA R3-Q2 fix): calls eval_fn(replicate), catching any
    exception as a crashed decision (never silently swallowed, never treated as a non-rejection). Used
    by the honest run_paired loop below AND by build_record callers that genuinely have only ONE
    evaluator's decision for a given replicate id (SPEC 2.4's "one evaluator call is skipped" shape) --
    the exact same catch/record-shape logic either way, never a per-caller duplicate."""
    try:
        return eval_fn(replicate), False
    except Exception as exc:  # noqa: BLE001 -- deliberate: crashes fail closed, not silently excluded
        return ({"reject": None, "se": None, "mean": None, "df": None,
                 "ci_reason": "crashed:%s" % type(exc).__name__, "input_digest_seen": None}, True)


def build_record(replicate, dec_cr1, cr1_crashed, dec_iid, iid_crashed):
    """Shared production record-assembly function (QA R3-Q2 fix): extracted from run_paired's own
    per-replicate body so a caller that has only ONE evaluator's REAL decision for a given replicate
    (and the other evaluator genuinely never called, e.g. MUT_MISSING_REPLICATE) can still build a
    record through the real digests_match/cell-classification logic -- not a mutant-owned duplicate.
    Both (dec, crashed) pairs must already be produced by _run_one_eval or an equivalent real call;
    this function does not call any evaluator itself."""
    input_dig = replicate["input_digest"]
    digests_match = (
        not cr1_crashed and not iid_crashed
        and dec_cr1["input_digest_seen"] == input_dig
        and dec_iid["input_digest_seen"] == input_dig
    )
    cell = _classify(dec_cr1, dec_iid, cr1_crashed, iid_crashed)
    return {
        "replicate_id": replicate["replicate_id"],
        "seed": replicate["seed"],
        "generator_id": replicate["generator_id"],
        "input_digest": input_dig,
        "decision_cr1": dec_cr1,
        "decision_iid": dec_iid,
        "digests_match": digests_match,
        "cell": cell,
    }


def run_paired(replicate_factory, n_reps, eval_cr1, eval_iid_fn, alpha=0.05, min_clusters=5):
    """replicate_factory(rep_idx) -> Replicate (called exactly n_reps times, each producing ONE frozen
    Replicate object handed unchanged to both evaluators). eval_cr1/eval_iid_fn: callables(replicate) ->
    Decision (may be a mutated/wrapped evaluator for the mutant battery, SPEC 2.4).
    Returns list[PairedRecord]. Record count is asserted == n_reps before returning (a short list from a
    dropped replicate raises -- SPEC 2.4 MUT_MISSING_REPLICATE, never silently zero-padded)."""
    records = []
    for rep_idx in range(n_reps):
        replicate = replicate_factory(rep_idx)
        dec_cr1, cr1_crashed = _run_one_eval(eval_cr1, replicate)
        dec_iid, iid_crashed = _run_one_eval(eval_iid_fn, replicate)
        records.append(build_record(replicate, dec_cr1, cr1_crashed, dec_iid, iid_crashed))

    assert_record_count(records, n_reps)
    return records


def assert_record_count(records, n_reps):
    """Shared production record-count invariant (QA Q2 fix): extracted from run_paired's own check so
    MUT_MISSING_REPLICATE can reuse the EXACT SAME assertion the honest path uses, rather than a
    mutant-owned duplicate check. Raises AssertionError with the identical message/shape run_paired
    itself raises when a replicate is silently dropped."""
    if len(records) != n_reps:
        raise AssertionError(
            "run_paired record count %d != n_reps %d (dropped replicate, fails closed)" % (len(records), n_reps)
        )


def digest_match_fraction(records):
    """H_digest metric M1 (SPEC/PREREG section 2): mean(digests_match) over all records. Computed
    EVERY time, before any FPR number -- the registered run asserts this == 1.0 exactly on the honest
    path before computing any reject rate (hard assertion, not a reported-and-ignored metric)."""
    if not records:
        return 0.0
    return sum(1 for r in records if r["digests_match"]) / len(records)


def cell_counts(records):
    counts = {c: 0 for c in CELLS}
    for r in records:
        counts[r["cell"]] += 1
    return counts


def assert_cells_reconcile(records):
    """Cell counts reconcile: sum of all cells == len(records) exactly (no record falls through)."""
    counts = cell_counts(records)
    total = sum(counts.values())
    if total != len(records):
        raise AssertionError("cell counts %d != record count %d" % (total, len(records)))
    return counts


def marginal_counts(counts):
    """Reduce the full 16-cell cross-product (CELLS) to each evaluator's OWN marginal status counts
    (QA Q1 fix): cr1's reject/no_reject/undefined/crashed totals, independent of what the IID
    evaluator did on that same replicate, and vice versa. These are the correct denominators for
    each evaluator's own FPR (PREREG M2/M3) -- NOT reconstructed from the old 8-cell priority label.
    """
    cr1 = {s: 0 for s in STATUSES}
    iid = {s: 0 for s in STATUSES}
    for cell, n in counts.items():
        a, b = cell.split(":", 1)
        cr1[a] += n
        iid[b] += n
    return cr1, iid


def paired_counts(counts):
    """Reduce the full 16-cell cross-product to the four COMPLETE-PAIR cells (both evaluators have a
    defined reject/no_reject decision) needed for the McNemar-style paired difference (PREREG M4).
    Replicates where either evaluator is undefined/crashed are excluded here (complete-pair
    eligibility is narrower than either evaluator's own marginal denominator, by design) but are
    NEVER excluded from the overall record count or from each evaluator's own marginal_counts above.
    """
    out = {"both_reject": 0, "cr1_only": 0, "iid_only": 0, "neither": 0}
    for cell, n in counts.items():
        if cell in PAIRED_CELL_ALIASES:
            out[PAIRED_CELL_ALIASES[cell]] += n
    return out
