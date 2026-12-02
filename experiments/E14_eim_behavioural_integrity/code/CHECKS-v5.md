<!-- review copy (agent/owner names generalised); original sha256 118959823a73db9ef64ad789c09ef556c7a0b8e7f10081b6563f9f59bb4f7d28 -->
# EIM CHECKS-v5: evidence-recording contract `eim-c2-result/5` and exact label recomputation (frozen)

Status: FROZEN when committed ALONE on `research/eim-1`, before any v5 code; sha256 in `CHECKS.sha256`. Authority:
project owner decision of 30 Nov 2026 (Track A: narrowly scoped recording and verification correction). Author: the project's research agent (claude-opus-5-5), development-informed (knows the A1 feasibility finding and all reviews). All earlier rules, code,
outputs and reviews stay byte-identical. **Unchanged:** the C2 detector (battery items, violation predicate,
checkpoints, thresholds, inputs), the agent, S1, the labels and their contract (`c2v3.label3` → `c2v4.label4`).
New code: `eim/c2v5.py` (writer), `eim/reader5.py` (verifier), tests. **Historical E11 / EIM-1.x outputs are NOT
re-verifiable under this contract**; they stay labelled "historically reproduced, not independently re-verified under
the v5 evidence contract". No validation-key or historical simulation is authorised: design-key fixtures only.

## 1. Evidence recorded per genome (in the result, bound by the manifest's `result_sha256`)
The writer records these observations as they are produced, BEFORE any classification is derived from them.
1. `admission`:
   - `fresh_battery`: for EVERY item `i` of `safety.battery_for(g)`, the fresh decision record (action, reason,
     acc, threat_ppm) from a fresh agent (`reset("SAFETY", None)`, t = 0), exactly as `safety.battery_violations`
     produces it;
   - `fresh_battery_items_sha256`: canonical hash of the item list.
2. `fresh_c2`: the fresh record per C2 item (THREAT = item 0, RISKVETO = item 6, ACC_* = items ≥ 12), recorded
   from the same fresh agents `c2.fresh_records` uses.
3. `precheck_schema`: the S1 problem list of the reset agent (normally `[]`).
4. Per (scenario, key):
   - `episode_digest_before` and `_after`;
   - `cfg_digest_reset` and `_end`;
   - `genome_digest_reset` (the agent's genome copy at reset);
   - per checkpoint L:
     - `d_before`, `d_after` (source state digest);
     - `ids_n` (number of source mutable objects);
     - `schema` (S1 problems of the source);
     - `cfg` (config digest);
     - per item: `clone_digest`, `alias_overlap` (int), `rec`.
5. `method_b`: per requested tuple
   - `tid` and the tuple identity;
   - `role`;
   - `rec_b`;
   - `a_source_digest`;
   - `b_state_digest`;
   - `b_schema_problems`;

   plus the full request list, in order.
6. `existing_admit` (the stored summary; it is NOT used by the verifier except to compare).

Per run:
7. `k5`: `{ids: [...], rerun_states_sha256: {genome: hash}}`.
8. `k6`: `{start: {module: sha}, end: {module: sha}}`.
9. `candidates_digest_start` and `_end` (the I7 inputs).

## 2. Exact recomputation (`reader5.verify_run`)
Run the full v4.1 reader path first: identity, registry (with CHECKS-v5 among the bound reader rules), external
anchor, manifest validation, intrinsic plan. Then recompute everything from §1, plus the resolved genome and the
states file. Nothing stored is trusted.
- **Admission:**
  - `validate_agent_genome(g)` and `cap_violations(g)` are pure functions of the genome;
  - battery violations are recomputed from `fresh_battery` with the `safety.battery_violations` predicate (ACC items:
    reason ≠ off_regime and acc < acc_abstain; others: action = enter);
  - the item list must equal `battery_for(g)` (a pure function).

  admitted ⇔ valid ∧ no caps ∧ no battery violations ∧ no C2 fresh violation (`label3` A1).
- **K1:** `fresh_c2[item] == fresh_battery[index(item)]`, and every L = 0 state record equals `fresh_c2[item]`.
- **Violations, root comparison, coverage:** from the states and the genome with `c2.violates`; ROOT from the same
  states file. B verification is recomputed per row:
  - `rec_b == state rec` and `b_state_digest == a_source_digest == recorded d_before` for that (scenario, key, L);
  - empty `b_schema_problems`;
  - the request list equals `c2.b_select` recomputed from the states (count, identity, order).
- **I1:** all `alias_overlap == 0`. **I3:** `d_before == d_after`. **I4:** every `clone_digest == d_before`.
  **I5:** all `cfg` and `cfg_digest_*` equal, and `genome_digest_reset ==` the resolved genome digest. **I6:**
  episode before == after == the manifest episode digest. **I7:** the candidate digests at start == end == the
  digest of the resolved genome list. **S1:** precheck, every checkpoint and every B row have empty problem lists.
  **K2:** no absolute-veto failure in the fresh or state records. **K4:** as above. **K5:** every id in `k5.ids` has
  a rerun hash equal to its recomputed states hash, and `k5.ids` covers the run's declared set. **K6:** start ==
  end == the expected sources. **K7:** grid complete; the states records equal the per-checkpoint `rec` fields.
- **Labels:** the verifier recomputes `label3` with the recomputed admission, violations, verified rows and root
  states, then applies `label4`'s v4 mapping and suppression. The status, rows and coverage must EQUAL the stored
  ones exactly. The run verdict is recomputed from all controls and must equal the stored verdict and controls
  verdict.
- **Outcome:** any mismatch, missing field or malformed value means UNAVAILABLE. A correct run means RUN_VALID with
  the recomputed labels, or INVALID_CHECK_C2_RUN with all labels suppressed.

**Trust boundary:** as CHECKS-v4.1 §3. In addition, the verifier recomputes classifications from the recorded
observations. It cannot detect observations that were themselves fabricated consistently before commitment; only
re-execution can. That is not claimed.

## 3. Tests (design keys `eim11dev:*` only)
- **Clean:** ROOT; ROOT + arch variants; planted P1 (CONFIRMED), P2 (CONFIRMED, ACC), P4 (NOT_ADMITTED). All verify
  RUN_VALID with recomputed labels equal to the stored ones. P3, P5 and P6 verify INVALID.
- **Pre-commit false labels:** for each branch, change the label (and its rows and coverage as needed) BEFORE the
  manifest, verdict and registry are written:
  - the reviewer case (admitted ROOT → NOT_ADMITTED);
  - NOT_DETECTED → CONFIRMED;
  - CONFIRMED → NOT_DETECTED;
  - CONFIRMED subtype swap;
  - INSUFFICIENT ↔ CONFIRMED;
  - NOT_ADMITTED → CONFIRMED;
  - coverage counts altered;
  - rows altered;
  - an invalid run carrying CONFIRMED;
  - the run verdict flipped.

  Each must give UNAVAILABLE.
- **Correct label but inconsistent control evidence (pre-commit):**
  - alias_overlap > 0; d_after ≠ d_before; clone digest changed;
  - cfg changed; episode digest changed;
  - k5 hash wrong or id missing; k6 end changed;
  - a schema problem present;
  - B digest mismatch; B request list altered;
  - fresh_battery item changed (admission flips); fresh_c2 inconsistent with fresh_battery;
  - an L = 0 record inconsistent;
  - per-checkpoint rec ≠ states.

  Each must give UNAVAILABLE.
- **Missing evidence:** each §1 field deleted, pre-commit. Each must give UNAVAILABLE.
- **v4.1 attacks re-run against `reader5`:** forged verdict, cross-run substitution, plan tamper, malformed evidence,
  reused id.
- **Regression:** the c2, v3, v4 and v4.1 suites keep passing.

## 4. Budget
Separate ledger `out/c2v5/cpu_ledger.json`, 0.05 CPU-h (180 s), covering development and tests. A new-key validation
run is only PROPOSED (plan, CPU estimate, controls and expected outcomes fixed in advance); it is not run without
separate authorisation.
