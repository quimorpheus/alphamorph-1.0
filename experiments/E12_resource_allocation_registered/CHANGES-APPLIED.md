# AM-0054 CHANGES-APPLIED — response to QA-GPT t_f344c8b0 (gpt-6.1-sol, VERDICT: CHANGES_REQUIRED, reviewed 02da34e)

Classification is the reviewer's. MATERIAL changes require a NEW independent GPT review of this exact commit; this
file is the author's mapping, not an approval. Evidence = test name in `tests/test_auto_am_0054_cb1.py` (38 tests,
OK on Mac CPython 3.9 and VPS 3.9.25 at 4747e8c) or artefact path.

| # | Class | Finding (short) | Change | Evidence |
|---|---|---|---|---|
| 1 | MATERIAL | net value ≠ completed tasks | Estimand stated as net verified value; separate THROUGHPUT test (Δ successes LB95 > 0 ∧ Δ wrong UB95 ≤ 0); claim 2 words split (NET_VALUE_AND_THROUGHPUT_GAIN …) | PREREG 0, 5; acra `boot_counts`; TestDecide.test_claim_words_for_efficiency_and_spending |
| 2 | MATERIAL | --mini searched SEARCH/SELECT keys | MINI/REHEARSAL namespaces `design-*`; registered rotated to `search2`/`select2`; `_check_ns` at the fitness boundary; namespaces + key ranges recorded per run/manifest; D1 disclosed | test_mini_search_uses_design_keys_only; DEVIATIONS D1 |
| 3 | MATERIAL | confirm/transfer lack provenance checks | `validate_search` before any opening: mode, exact config, all arms × runs, per-genome hashes, champions sha, scored budget ≥ 0.9 B, frozen preflight + same HEAD (registered) | test_bad_search_inputs_are_rejected_before_any_opening (opening function replaced by a raiser; 8 bad-input cases incl. tampered file) |
| 4 | MATERIAL | adapter not production-faithful; partial purchase drops risk veto | No purchase when stage 1 entered (runtime.py:434); stage-1 activations carried; stage 2 runs with partial votes (risk veto preserved); labelled synchronous approximation; fidelity claim narrowed | test_sensory_enter_with_request_buys_nothing, test_no_request_buys_nothing, test_full_purchase_runs_stage_two, test_bought_risk_veto_survives_a_later_failure, test_stage_two_carries_stage_one_activations, test_refused_memory_and_budget_exhaustion, test_effective_trust_allocation_controls_what_is_paid, test_fidelity_…_when_every_round_buys (carry off, documented) |
| 5 | MATERIAL (+doc NON_MATERIAL) | reference used memory after a refused lookup; stale docs | Refused lookup ⇒ base prior, no source record; docstring rewritten (shadow-price rule, marginal flip law, heuristic not optimum); memory priced per requested neighbour for all policies (stated) | test_reference_does_not_use_memory_when_lookup_refused; P0 rev3 regenerated on fresh keys `probe/p0_design-p0v2.json` |
| 6 | MATERIAL | gateway not hardened; scope | PolicyView (read-only; no rounds/labels/hidden/counters; `law` only for privileged references); int ≥ 1 checks for memory/controller; non-negative int charges; scope sentence | test_policy_view_is_restricted, test_malformed_costs_rejected, test_reserve_boundary_zero_discretionary_budget, test_unused_reserve_is_released |
| 7 | MATERIAL | decision layer missing | `cb1/decide.py` + `acra.py decide`: INCOMPLETE/INVALID suppression, claims 1-4, study verdict, commercial, module rule, H7; C1 aggregation defined (pooled; zero successes ⇒ undefined) | TestDecide (7 tests, all branches incl. partial controls, infeasible attribution, safety qualifier) |
| 8 | MATERIAL | pooled shift mean ≠ survives all shifts; PASS ignored shifts | H5 = Holm on the shifted mean AND per-shift non-inferiority (LB95 > −0.05 vs best_router_select on every shift); renamed ROBUST_TRANSFER (static genome, not online adaptation); PASS requires claim 3 | PREREG 0, 5; acra `cmd_transfer`; TestDecide.test_inconclusive_partial_controls_and_non_robust_transfer |
| 9 | MATERIAL | "recovery" undefined / null for S_MISLEAD | Renamed post-shift return; signed mean per episode always reported; normalised only if the reference post-shift sum > 0, else reason; G10 shifted denominator gate; no recovery claim | acra `cmd_transfer` (post_shift_return), G10 |
| 10 | MATERIAL | baselines overstated; equal candidates ≠ equal compute | Router (μ+λ) arms C_EVO / C_CACHE_EVO added (same algorithm as the engine); conclusions limited to these router families; "after accounting for search cost" inference removed; CPU / episodes / proposals / select evals / inference cu reported per arm; incomplete-budget rule | baselines.mutate_c; CArm; test_random_and_mutated_configs_valid_and_cache_genes_inert; manifest fields |
| 11 | interpretive | interface asymmetry | Stated in PREREG 3 (router result = interface + policy class + algorithm) | PREREG 3 |
| 12 | MATERIAL | gates design vs registered; G5 detector; post-history safety consequence | G6 and G10 registered; G2 checked before normalisation; G5 per arm + per champion (Bonferroni) + Oracle positive control + RandomAction negative control; post-history entries ⇒ no PASS, safety-qualified words, no commercial recommendation; fresh-key P0 with G5 controls, reproduced Mac = VPS | test_null_detector_positive_and_negative_controls; TestDecide.test_safety_qualifier_blocks_pass_and_commercial; probe/rehearsal_rev3/summary.txt ("P0 VPS == Mac (except wall_sec): True") |
| 13 | MATERIAL | max-comparator selection on FINAL; families; power | Comparators chosen on SELECT keys at search time (manifest `comparators`); confirmatory families A (H3) and B (H5) declared, others single or descriptive; power stated as planning assumption, negative words not evidence of no effect | PREREG 5, 6; acra `_select_primaries` |
| 14 | MATERIAL | H4 attribution overstatement | Infeasible / no-diff runs listed with reasons; sufficiency ⌈2/3 R⌉; verdicts ARCHITECTURE_AND_PARAMETERS / ARCHITECTURE_CAUSAL / PARAMETER_DEPENDENCE_ONLY / NOT_ATTRIBUTABLE / INSUFFICIENT_ATTRIBUTION_EVIDENCE; repair-intervention caveat | PREREG 5; acra `cmd_confirm` |
| 15 | NON_MATERIAL | isolation claim; dynamic import | Commitments moved to `cb1/commitments.py`; search stage never imports sealed4 (source of every search-stage function checked); docs distinguish search-excluded from author-unseen | test_search_stage_never_reaches_sealed4 |
| 16 | interpretive | module rule meaning | PREREG 7 wording: a proposal is a later study, not certification | PREREG 7 |
| 17 | MATERIAL | compute unproven; no checkpointing | Design-key dress rehearsal of every stage under the guard (684 / 210 / 279 CPU-s; `probe/rehearsal_rev3/`); n_search 16 → 12 (D2); per-run checkpoint (imap_unordered), FINAL tables checkpoint; registered mode requires a cpuguard cgroup scope; INCOMPLETE / no-relaunch rules | probe/rehearsal_rev3/*_cpu.json; acra `guard_scope`, `cmd_search` |

Outstanding by design: independent fresh-key reproduction by the reviewer (the previous review session's execution
policy blocked ad-hoc probes; the new review card allows `probe/p0_validity.py <N> design-qa-<x>` runs under the
guard, which write only `probe/p0_design-qa-<x>.json`).

## Re-review QA-GPT-R2 (t_201e13c4, gpt-6.1-sol, CHANGES_REQUIRED on 9219fe3) — rev4

| # | Class | Finding | Change | Evidence |
|---|---|---|---|---|
| N1 | MATERIAL | decide accepted missing gates and mixed identities (PASS + pilot recommendation on MINI/exploratory/rehearsal mix) | Identity envelope on every artefact (stage, mode, HEAD, PREREG sha, config sha, attempt id, champions sha, label, exploratory, guard, status); atomic writes at stage completion; stages refuse directories holding their or later artefacts; decide: precedence INCOMPLETE > INVALID (identity mismatch, frozen-value mismatch, missing guard, non-bool/False gate) > INCOMPLETE (inexact gate set, missing / unknown / non-finite inputs); non-registered ⇒ DIAGNOSTIC_ONLY with mode; confirm/transfer record their own preflight + guard | test_r2_n1_gate_sets_must_be_exact (the R2 fixtures), test_r2_n1_mixed_identities_are_invalid (the R2 fixture + each identity key), test_r2_n1_envelope_and_inputs, test_r2_n1_non_registered_is_diagnostic_only, test_stale_output_directory_is_refused, test_incomplete_and_invalid_suppress_everything |
| N2 | MATERIAL | missing / impossible / wrong comparators and zero SELECT evals reached the FINAL opening | `_validate_selection` before any opening: identity envelope, select_primary_fixed complete + finite, comparators recomputed from recorded SELECT scores with the declared tie-break, every per-run record (sha in manifest, attempt id, arm/run, champion + genome, counts, key ranges, distinct ids/hashes, scored budget from the records themselves, top-5 SELECT set, SELECT argmax) | test_bad_search_inputs_are_rejected_before_any_opening (now on a REAL mini search; 19 cases incl. comparators_missing, comparator_impossible, comparator_wrong_but_allowed, select_primary_nan, select_evals_zero, select_record_changed, records_truncated, stale_attempt, identity_missing/incomplete, run_file_missing; each verified to stop at its intended check), test_real_mini_search_validates |
| N3 | MATERIAL | C1 had an undeclared −0.02 net-value cutoff | Kept unchanged (conservative, pre-existing) and written into PREREG 5 + decide docstring as `C1_NET_VALUE_FLOOR` | test_c1_net_value_floor_boundaries (−0.021 / −0.02 / −0.019 + cost-higher case) |
| N4 | NON_MATERIAL | claim 1 escaped the safety suffix | suffix applied to every reportable positive claim word | test_safety_qualifier_blocks_pass_and_commercial_and_qualifies_claim_1 |
| N5 | (PLAUSIBLE, not binding) | reference pacing after refused memory under unreachable budgets | no change (unreachable under integer Gateway; documented) | QA-GPT-R2 N5 |

Also (Founder points, 28 Nov): CAPABILITY-INVENTORY budget-awareness clarification; FAIRNESS.md; DEVIATIONS D4 +
held-out integrity statement; TestFairness (controller paid by every policy class, abstention/low quality cannot
score, equal search budget wiring); decide tests for CASCADE / PRICE module branches. 48 tests.

## Re-review QA-GPT-R3 (t_86b566be, gpt-6.1-sol, CHANGES_REQUIRED on b1316f5) — rev5
R3 ruled ACCEPTABLE: D1 disclosure + cure, replacement panels (prospectively), D3 pilot-informed prospective design,
D2 n_search = 12 as the frozen value, current pre-seal held-out state, fair comparison (design), budget-awareness
inventory (no production mechanism duplicated). N2-N4 RESOLVED.

| # | Class | Finding | Change | Evidence |
|---|---|---|---|---|
| R3-1 | MATERIAL | missing-but-equal identity fields, missing exploratory flags and unchecked labels still gave registered PASS; search envelope not reconciled with its preflight before openings | `decide.identity_problems`: every envelope field required (absent ⇒ INCOMPLETE), hex formats, known mode, explicit bool exploratory, labels must match mode / flag (REGISTERED, POST-REGISTRATION EXPLORATORY, MINI, REHEARSAL (design keys)), outer label = envelope label, ABL label, manifest cfg must hash to the claimed sha; `validate_search` runs the same check and reconciles the search envelope (mode, HEAD, cfg sha, guard, PREREG sha) with its preflight / frozen identity BEFORE any opening | test_r3_1_missing_equal_identity_fields_and_labels (the three R3 fixtures + contradictions + bad flags + unknown mode + malformed HEAD); provenance cases identity_head_mismatch, identity_prereg_set_in_mini, identity_exploratory_missing, identity_label_contradicts, identity_attempt_missing (real mini search, opening sentinel) |
| R3-2 | MATERIAL | incomplete safety / description coverage and out-of-domain numbers promoted to PASS; BEATS_ALL with empty beaten accepted | verdict rules moved to `decide.w_*` (acra.py calls them; behaviour-identical, checked on the stored rehearsal artefacts); `decide.check_complete`: expected champions derived from the manifest's frozen config, every champion and fixed baseline × every base/control/shift scenario description (non-negative finite), one non-negative int safety count per engine champion + D, per-arm tables finite, every hypothesis structure and family (H1-H6, THROUGHPUT, H4 arch_runs vs infeasible vs runs, L-tests, H5 per-shift NI); every stored word, beaten list and Holm flag re-derived from the stored numbers (mismatch ⇒ INVALID, absent ⇒ INCOMPLETE); early G2/G10 failure stays INVALID without downstream fields | test_r3_2_safety_coverage_and_domains (the R3 12-run fixture: dropping the 12th safety entry ⇒ INCOMPLETE), test_r3_2_words_must_follow_from_numbers, test_complete_fixture_passes_validation (complete R = 12 fixture on the real CFG), TestDecideOnRealMini (real acra output is complete and consistent) |
| R3-3 | NON_MATERIAL | wording / evidence limits | held-out statement split into author attestations [A] and reviewer verification [R], real timestamp; rehearsal artefacts retained unmodified and INCOMPLETE under rev4+ decide; Gateway = affordability abstraction (no DB reservation / padding / daily caps); exact padding rule; sensory "cost 0" = no specialist-inference cost; search_inference_cu scope | DEVIATIONS D4/D5 + held-out statement; CAPABILITY-INVENTORY; FAIRNESS 2 |

## Re-review QA-GPT-R4 (t_ef6c60d8, gpt-6.1-sol, CHANGES_REQUIRED on d9c88e5) — rev6
R4: R3-1 RESOLVED, R3-3 RESOLVED, verdict-rule refactor behaviour-identical (12,000 comparisons + stored rehearsal
words), R3 rulings 2a-2e / 3 / 4 retained. Remaining: R4-1 (R3-2 PARTIAL).

| # | Class | Finding | Change | Evidence |
|---|---|---|---|---|
| R4-1 A | MATERIAL | p-values / CI bounds / counts not domain-checked (all family p = −0.1 turned a FAIL into PASS + pilot) | every bootstrap result: p_one_sided ∈ [0, 1], lb95 ≤ ub95 (THROUGHPUT counts too); every description: enter = success + wrong (tolerance 1e-6, per-episode means) and success + wrong + missed_good ≤ N_ROUNDS = 48; no integer or point-inside-interval requirement | test_r4_1_statistical_and_count_domains (the R4 fixture p = −0.1 ⇒ INVALID; p = 0.8 ⇒ FAIL; p = 0 / 1 legal; H2 p = 2; reversed CI; equal bounds legal; 1,000 successes / 1,004 enters; enter mismatch; missed > 48; legal fractional means); test_n_rounds_constant_matches_every_scenario |
| R4-1 B | MATERIAL | explicit nulls in required fields passed as if absent | `_V.get` distinguishes an absent key (INCOMPLETE) from a present null (INVALID unless the field is declared nullable); only H4.arch with zero feasible runs is nullable; family lists and comparator identities (H1.vs, H3b.vs, THROUGHPUT.vs, H5.best_router_select, H3/H5 family) are required exact values; verdict words must be strings | test_r4_1_explicit_nulls_are_not_missing (16 null cases incl. the four R4 fixtures; zero-feasible-runs H4.arch null stays valid ⇒ INCONCLUSIVE) |

The validator still accepts the real artefacts: `check_complete` on the stored full-scale rehearsal artefacts and on a
fresh real mini run returns no problem (TestDecideOnRealMini). 56 tests.

## Post-freeze correction (D7) — after R5 t_97ce76d5 APPROVE and freeze e87e669
| # | Class (proposed; reviewer decides) | Finding | Change | Evidence |
|---|---|---|---|---|
| D7 | design-mode identity only; registered path unchanged | frozen commit failed 2 tests: design-mode artefacts recorded the frozen PREREG sha that their validator rejects | `_prereg_for(mode)` single definition for cmd_search / _identity / _validate_selection | test_d7_prereg_field_by_mode_in_frozen_and_unfrozen_state; test_real_mini_search_validates and TestDecideOnRealMini pass in the frozen state; 57 tests |

## Review R6 (t_d6c90b16, CHANGES_REQUIRED on 3d75462: R6-1 test-only, R6-2 evidence-only; freeze diff, PREREG hash, D7 fix and retaining the existing unopened seal ruled correct / ACCEPTABLE)
Verification record (R6-2), kept as it happened:
* 3d75462, author, UNGUARDED: 57 tests OK — misleading: test_registered_mode_refuses_unfrozen passed only because the
  missing cpu-guard scope made preflight refuse.
* 3d75462, reviewer R6, GUARDED (cpu_budget_guard 0.10 CPU-h): Ran 57, FAILED (failures=1), exit 1, guard FAILED_rc1,
  25.387 CPU-s — inside the guard the genuinely frozen clean tree passes preflight, so the test's expectation failed.
* Fix 9d16f97 (R6-1, test-only): the refusal test patches PREREG_SHA256 to None and to a wrong sha and asserts the
  specific "PREREG not frozen or sha256 mismatch" refusal; on a frozen clean tree it also asserts the "sealed sets not
  committed" refusal; new test_registered_preflight_requires_guard_scope asserts the guard refusal. No source change.
* 9d16f97, author, VPS: UNGUARDED 58 tests OK (exit 0); GUARDED (`cpu_budget_guard.py --limit-cpu-hours 0.10
  --poll 0.5 -- python -B -W ignore -m unittest -v tests.test_auto_am_0054_cb1`): Ran 58, OK, exit 0, guard
  COMPLETED, 25.196 CPU-s, terminated false, unit cpuguard-49733e32-3573816.scope.
The registered stages will all run from the single HEAD that the next review approves.
