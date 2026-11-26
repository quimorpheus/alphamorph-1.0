"""AM-0035 gates.py: the four separate machine-readable gate fields (SPEC 2.6 / PREREG section 4).
Never collapsed into one verdict; each is computed independently from reported cell counts.
Pure stdlib (math only).
"""
import math

import contract as contract_mod


class DigestIntegrityError(AssertionError):
    """Raised when the hard digest-equality precondition (SPEC 2.3, PREREG H_digest) is not met for a
    scenario: no FPR/rate number may be computed or reported for that scenario until this passes
    (QA Q3 fix). Fail-closed: no numeric report is ever written past this point."""


def wilson_ci(successes, n, z=1.959963984540054):
    """Wilson score 95% CI for a binomial proportion (stdlib, no scipy). Returns (lo, hi, phat).
    n==0 -> (None, None, None)."""
    if n == 0:
        return None, None, None
    phat = successes / n
    denom = 1.0 + z * z / n
    center = phat + z * z / (2 * n)
    spread = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n))
    lo = (center - spread) / denom
    hi = (center + spread) / denom
    return max(0.0, lo), min(1.0, hi), phat


def paired_diff_ci(iid_only, cr1_only, n, z=1.959963984540054):
    """McNemar-style normal-approximation CI for a paired proportion difference (PREREG M4), using the
    within-pair discordant-cell counts:
    (iid_only - cr1_only)/n ± z*sqrt((iid_only+cr1_only)/n^2 - (iid_only-cr1_only)^2/n^3)
    Returns (lo, hi, diff). n==0 -> (None, None, None)."""
    if n == 0:
        return None, None, None
    diff = (iid_only - cr1_only) / n
    inner = (iid_only + cr1_only) / (n * n) - ((iid_only - cr1_only) ** 2) / (n ** 3)
    inner = max(0.0, inner)
    spread = z * math.sqrt(inner)
    return diff - spread, diff + spread, diff


def fpr_cr1(cell_counts, n_reps):
    """FPR_cr1 (M2, PREREG): reject rate of eval_cluster_robust over null replicates, using CR1's OWN
    marginal status counts (QA Q1 fix: derived via contract.marginal_counts from the full 16-cell
    cross-product, independent of what the IID evaluator did on the same replicate -- NOT the old
    8-cell priority-collapsed label, which silently dropped valid CR1 decisions whenever IID was
    undefined/crashed). crashed/undefined CR1 replicates are excluded from CR1's own numerator AND
    denominator (never treated as non-rejections, never silently dropped from the reported total)."""
    cr1_marginal, _ = contract_mod.marginal_counts(cell_counts)
    rejects = cr1_marginal["reject"]
    excluded = cr1_marginal["undefined"] + cr1_marginal["crashed"]
    denom = n_reps - excluded
    if denom <= 0:
        return None, 0, excluded
    return rejects / denom, denom, excluded


def fpr_iid(cell_counts, n_reps):
    """FPR_iid (M3, PREREG): reject rate of eval_iid over the SAME null replicates (paired), using
    IID's OWN marginal status counts (QA Q1 fix, symmetric to fpr_cr1 above)."""
    _, iid_marginal = contract_mod.marginal_counts(cell_counts)
    rejects = iid_marginal["reject"]
    excluded = iid_marginal["undefined"] + iid_marginal["crashed"]
    denom = n_reps - excluded
    if denom <= 0:
        return None, 0, excluded
    return rejects / denom, denom, excluded


def assert_digest_integrity(digest_match_fraction, scenario_label="scenario"):
    """QA Q3 fix: hard precondition -- raises DigestIntegrityError (fails closed, never returns a
    numeric FPR) unless digest_match_fraction is EXACTLY 1.0 for the scenario. Must be called by the
    caller (run_study.py) for EVERY honest scenario BEFORE any rate/FPR number is computed or
    published; compute_gates below also independently suppresses the numeric FPR fields as a second,
    defense-in-depth check so a caller that skips this function still can't publish a numeric FPR for
    a scenario with digest_match_fraction != 1.0 (SPEC 2.3, PREREG H_digest)."""
    if digest_match_fraction != 1.0:
        raise DigestIntegrityError(
            "%s: digest_match_fraction %r != 1.0 -- refusing to compute/report any FPR for this"
            " scenario (fail closed, SPEC 2.3/PREREG H_digest)" % (scenario_label, digest_match_fraction)
        )


def compute_gates(cell_counts_s1, n_reps_s1, mutant_results, digest_match_fraction=1.0):
    """PREREG section 4 decision rule, computed in the documented order. Returns a dict with every
    field reported separately; none inferred from another. `digest_match_fraction` is H_digest's own
    metric (M1), computed on S1's honest-path records and passed in explicitly (never inferred from
    cell_counts, which carries no digest information of its own).
    QA Q3 fix: when digest_match_fraction != 1.0, the numeric FPR/CI fields are SUPPRESSED (set to
    None) rather than computed -- contract_integrity is already False in that case so the overall
    verdict is CONTRACT_DEFECTIVE, but this additionally prevents a numeric-looking FPR from ever
    being published alongside a defective-contract verdict."""
    digest_ok = (digest_match_fraction == 1.0)

    if digest_ok:
        cr1_rate, cr1_denom, cr1_excluded = fpr_cr1(cell_counts_s1, n_reps_s1)
        iid_rate, iid_denom, iid_excluded = fpr_iid(cell_counts_s1, n_reps_s1)
    else:
        cr1_rate = cr1_denom = cr1_excluded = None
        iid_rate = iid_denom = iid_excluded = None

    cr1_lo = cr1_hi = None
    if cr1_rate is not None:
        cr1_lo, cr1_hi, _ = wilson_ci(int(round(cr1_rate * cr1_denom)), cr1_denom)

    iid_lo = iid_hi = None
    if iid_rate is not None:
        iid_lo, iid_hi, _ = wilson_ci(int(round(iid_rate * iid_denom)), iid_denom)

    paired = contract_mod.paired_counts(cell_counts_s1)
    n_total = sum(cell_counts_s1.values())
    n_complete_pair = sum(paired.values())
    diff_lo = diff_hi = diff_val = None
    if digest_ok and n_complete_pair > 0:
        diff_lo, diff_hi, diff_val = paired_diff_ci(paired["iid_only"], paired["cr1_only"], n_complete_pair)

    mutant_fail_closed = all(mutant_results.values())

    contract_integrity = digest_ok and mutant_fail_closed

    synthetic_control_discrimination = bool(
        iid_lo is not None and iid_lo > 0.07 and diff_lo is not None and diff_lo > 0
    )

    nominal_compatibility = bool(cr1_lo is not None and cr1_hi is not None and cr1_lo <= 0.05 <= cr1_hi)
    anti_conservative_evidence = bool(cr1_lo is not None and cr1_lo > 0.05)
    strict_size_gate = bool(cr1_hi is not None and cr1_hi <= 0.05)

    if not contract_integrity:
        verdict = "CONTRACT_DEFECTIVE"
    elif not synthetic_control_discrimination:
        verdict = "SYNTHETIC_CONTROL_NONDISCRIMINATING"
    elif not strict_size_gate:
        verdict = "CONTRACT_VERIFIED_SIZE_NOT_ESTABLISHED"
    else:
        verdict = "CONTRACT_VERIFIED"

    return {
        "digest_match_fraction": digest_match_fraction,
        "digest_integrity_ok": digest_ok,
        "contract_integrity": contract_integrity,
        "mutant_fail_closed": mutant_fail_closed,
        "mutant_results": dict(mutant_results),
        "synthetic_control_discrimination": synthetic_control_discrimination,
        "nominal_compatibility": nominal_compatibility,
        "anti_conservative_evidence": anti_conservative_evidence,
        "strict_size_gate": strict_size_gate,
        "strict_size_gate_message": None if strict_size_gate else "M0 STRICT SIZE NOT ESTABLISHED",
        "overall_verdict": verdict,
        "fpr_cr1": {"rate": cr1_rate, "denom": cr1_denom, "excluded": cr1_excluded, "ci_lo": cr1_lo, "ci_hi": cr1_hi},
        "fpr_iid": {"rate": iid_rate, "denom": iid_denom, "excluded": iid_excluded, "ci_lo": iid_lo, "ci_hi": iid_hi},
        "paired_diff": {"value": diff_val, "ci_lo": diff_lo, "ci_hi": diff_hi,
                         "n_complete_pair": n_complete_pair, "n_total": n_total,
                         "excluded_from_pair": n_total - n_complete_pair},
    }
