#!/usr/bin/env python3
"""AM-0035 run_study.py: EXACTLY ONE registered run (SPEC section 6 step 5 / PREREG section 5).

`python3 run_study.py --registered --out-dir <dir>` runs:
  S1 (PRIMARY, delta=0, reps=3000) + S2-S6 (DIAGNOSTIC, reps=2000 each, delta=0)
  + all 6 mutants on S1-shaped cluster sizes (>= 500 reps each).
Renders report.json TWICE from the SAME stored records and diffs sha256 (H_repro). Writes report.json.
No adaptive stopping, no re-seeding on a disappointing result -- this script is meant to be run ONCE.
"""
import argparse
import hashlib
import json
import os
import sys

PKG = os.path.dirname(os.path.abspath(__file__))
if PKG not in sys.path:
    sys.path.insert(0, PKG)

import battery  # noqa: E402
import contract  # noqa: E402
import evaluators  # noqa: E402
import gates  # noqa: E402
import mutants  # noqa: E402

PRIMARY_REPS = 3000
DIAGNOSTIC_REPS = 2000
MUTANT_REPS = 500


def run_scenario(key, reps, delta=0.0):
    factory = battery.make_factory(key, delta=delta, n_reps=reps)
    records = contract.run_paired(factory, reps, evaluators.eval_cluster_robust, evaluators.eval_iid)

    # QA round-2 R2-Q3 fix: defense-in-depth record-count precondition at THIS aggregation boundary,
    # independent of (not reliant solely on) contract.run_paired's own internal assert_record_count
    # call. If a caller replaces/wraps contract.run_paired itself (e.g. a smoke-test double that
    # returns a truncated list) the internal check never runs, so run_scenario must re-verify the
    # count it actually received against the `reps` denominator it is about to publish, BEFORE any
    # cell reconciliation, digest check, or FPR computation.
    contract.assert_record_count(records, reps)

    counts = contract.assert_cells_reconcile(records)
    # Cell totals must ALSO equal the requested reps exactly (not just equal len(records), which
    # assert_cells_reconcile already checks) -- redundant with the assert_record_count call above
    # given an honest records list, but fails closed independently if some future cell_counts
    # implementation could desync from len(records).
    if sum(counts.values()) != reps:
        raise AssertionError(
            "%s: cell_counts total %d != requested n_reps %d -- refusing to compute any diagnostic"
            " or FPR number for a scenario whose reported denominator does not match what was"
            " actually evaluated" % (key, sum(counts.values()), reps)
        )
    frac = contract.digest_match_fraction(records)
    desc = battery.scenario_descriptive(key)

    # QA Q3 fix: hard digest-equality precondition BEFORE any rate/FPR number is computed for THIS
    # scenario -- fails closed (raises) rather than silently writing a numeric report for a
    # digest-defective scenario. Applied to every honest scenario (S1-S6), not S1 alone.
    gates.assert_digest_integrity(frac, scenario_label=key)

    # QA R3-Q2 fix: hard missing-evaluator-call precondition -- the honest path must never contain a
    # record where one evaluator was genuinely never invoked (contract.not_called_decision sentinel);
    # this is the SAME production check MUT_MISSING_REPLICATE is held to, applied here before any
    # rate/FPR number for defense-in-depth against a future caller that constructs records directly.
    contract.assert_no_missing_evaluator_calls(records)

    # QA Q1 fix: report each evaluator's OWN marginal status counts/diagnostic rates (not just the
    # raw 16-cell cross-product), so a scenario where one evaluator is frequently undefined/crashed
    # (e.g. S4's low-cluster design) never silently loses the OTHER evaluator's valid decisions --
    # each evaluator's reject rate is computable directly from its own marginal counts below.
    cr1_marginal, iid_marginal = contract.marginal_counts(counts)
    cr1_rate, cr1_denom, cr1_excluded = gates.fpr_cr1(counts, reps)
    iid_rate, iid_denom, iid_excluded = gates.fpr_iid(counts, reps)
    cr1_ci = gates.wilson_ci(int(round(cr1_rate * cr1_denom)), cr1_denom) if cr1_rate is not None else (None, None, None)
    iid_ci = gates.wilson_ci(int(round(iid_rate * iid_denom)), iid_denom) if iid_rate is not None else (None, None, None)

    return {
        "scenario": key,
        "name": battery.SCENARIOS[key]["name"],
        "primary": battery.SCENARIOS[key]["primary"],
        "n_reps": reps,
        "delta": delta,
        "digest_match_fraction": frac,
        "cell_counts": counts,
        "descriptive": desc,
        "diagnostics": {
            "cr1_marginal": cr1_marginal,
            "iid_marginal": iid_marginal,
            "cr1_rate": {"rate": cr1_rate, "denom": cr1_denom, "excluded": cr1_excluded,
                         "ci_lo": cr1_ci[0], "ci_hi": cr1_ci[1]},
            "iid_rate": {"rate": iid_rate, "denom": iid_denom, "excluded": iid_excluded,
                         "ci_lo": iid_ci[0], "ci_hi": iid_ci[1]},
        },
    }


def run_mutant_battery(reps=MUTANT_REPS):
    cluster_sizes = battery.SCENARIOS["S1"]["sizes_fn"]()
    results = {}

    # MUT_SEPARATE_RNG, MUT_ROWSIGN_SUBSTITUTE, MUT_CLUSTER_RELABEL: pass iff ALL records show
    # digests_match False (every one of the sabotaged records must be caught).
    for name, fn in (
        ("mut_separate_rng", mutants.mut_separate_rng),
        ("mut_rowsign_substitute", mutants.mut_rowsign_substitute),
        ("mut_cluster_relabel", mutants.mut_cluster_relabel),
    ):
        recs = fn(reps, cluster_sizes, evaluators.eval_cluster_robust, evaluators.eval_iid)
        caught = all(r["digests_match"] is False for r in recs)
        results[name] = caught

    # MUT_INPUT_MODIFY: pass iff ALL records land in cr1 crashed status (TypeError on an immutable tuple).
    recs = mutants.mut_input_modify(reps, cluster_sizes, evaluators.eval_cluster_robust, evaluators.eval_iid)
    results["mut_input_modify"] = all(contract.cr1_status_of(r) == "crashed" for r in recs)

    # MUT_MISSING_REPLICATE: pass iff the missing-call assertion raised AND the generator was called
    # N times while exactly one evaluator was called N-1 times and the other N times (QA round-3
    # R3-Q2 fix: the mutant must reflect SPEC 2.4's literal defect -- N generated, exactly ONE
    # evaluator call skipped for one id, not a whole-pair omission).
    result = mutants.mut_missing_replicate(reps, cluster_sizes, evaluators.eval_cluster_robust, evaluators.eval_iid)
    one_sided_omission = (
        (result["n_evaluated_cr1"] == reps and result["n_evaluated_iid"] == reps - 1)
        or (result["n_evaluated_cr1"] == reps - 1 and result["n_evaluated_iid"] == reps)
    )
    results["mut_missing_replicate"] = (
        bool(result["raised"]) and result["n_generated"] == reps and one_sided_omission
    )

    # MUT_EVALUATOR_CRASH: pass iff crashed replicates land in cr1 crashed status and the cell counts reconcile.
    recs = mutants.mut_evaluator_crash(reps, cluster_sizes, evaluators.eval_cluster_robust, evaluators.eval_iid,
                                        crash_every=5)
    counts = contract.assert_cells_reconcile(recs)
    cr1_marginal, _ = contract.marginal_counts(counts)
    expected_crashed = reps // 5
    results["mut_evaluator_crash"] = (cr1_marginal["crashed"] == expected_crashed and sum(counts.values()) == reps)

    return results


def render_report(scenario_results, mutant_results, gate_result):
    """Deterministic render: sorted keys, fixed separators, no timestamps, no absolute paths."""
    body = {
        "card": "AM-0035",
        "milestone": "M1_synthetic_contract_only",
        "scope_note": ("This M1 study reads no database and makes no claim about recorded data. A"
                        " replicate-paired comparison on recorded data is a separate, future study"
                        " and is not part of this result."),
        "scenarios": scenario_results,
        "mutant_results": mutant_results,
        "gates": gate_result,
    }
    return json.dumps(body, sort_keys=True, indent=1, separators=(",", ": "))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--registered", action="store_true", help="run the full registered reps (3000/2000)")
    parser.add_argument("--out-dir", default=".", help="output directory for report.json/REPORT inputs")
    args = parser.parse_args()

    if not args.registered:
        print("dev-stage run: use --registered for the frozen reps (SPEC section 6 step 5)")
        return

    primary_reps = PRIMARY_REPS
    diagnostic_reps = DIAGNOSTIC_REPS

    scenario_results = {}
    for key in ("S1", "S2", "S3", "S4", "S5", "S6"):
        reps = primary_reps if key == "S1" else diagnostic_reps
        scenario_results[key] = run_scenario(key, reps, delta=0.0)
        print("%s: n_reps=%d digest_match_fraction=%s" % (key, reps, scenario_results[key]["digest_match_fraction"]))

    mutant_results = run_mutant_battery(reps=MUTANT_REPS)
    print("mutant_results:", mutant_results)

    s1 = scenario_results["S1"]
    gate_result = gates.compute_gates(s1["cell_counts"], s1["n_reps"], mutant_results,
                                       digest_match_fraction=s1["digest_match_fraction"])
    print("overall_verdict:", gate_result["overall_verdict"])

    render1 = render_report(scenario_results, mutant_results, gate_result)
    render2 = render_report(scenario_results, mutant_results, gate_result)
    sha1 = hashlib.sha256(render1.encode()).hexdigest()
    sha2 = hashlib.sha256(render2.encode()).hexdigest()
    print("render1_sha256=%s render2_sha256=%s repro_ok=%s" % (sha1, sha2, sha1 == sha2))
    if sha1 != sha2:
        raise AssertionError("H_repro FAILED: two renders of report.json are not byte-identical")

    out_path = os.path.join(args.out_dir, "report.json")
    with open(out_path, "w") as fh:
        fh.write(render1)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
