# EIM CHECKS-v5.2: plan-content domain, strict plan bindings, coordinated regressions, honest test gate (ENGINEERING amendment, frozen)

Status: FROZEN when committed ALONE on branch `research/eim-v52`, before any v5.2 code. Its sha256 is appended to
`CHECKS.sha256`.

Authority: Founder decision of 1 Dec 2026, "finish the remaining EIM v5.2 verification correction". Author: the project's research agent
(claude-opus-5-5, Anthropic). This is the same vendor as the v5.1 implementer (claude-fable-5-2); independent review
is separate.

Development-informed: the author knows the v5.1 review the v5.1 independent engineering review and its demonstrations.

**Scope.** CHECKS-v5.1 stays in force unchanged. This amendment:
- closes QA-GPT-v7 finding 1 (MATERIAL: `PLAN.content` escaped the §1 primitive domains);
- adds the regression and reporting requirements of findings 5, 6 and 8.

**Unchanged:**
- the C2 detector, agents, batteries, thresholds, labels and label branches;
- the record format `eim-c2-result/5`;
- the writer's observations;
- the registry's bound reader rules (CHECKS-v4.1, CHECKS-v5);
- the trust boundary;
- every earlier rule file, recorded output and review.

## 1. Domain of `PLAN.content` (closes finding 1)
CHECKS-v5.1 §1 ("no float anywhere; `null` only where written") applies inside `PLAN.content`. Recursively:

```
CONTENT := object with str keys whose values are CVAL      (the top level is an object)
CVAL    := str | int (not bool) | bool | [CVAL] | {str: CVAL}
```

Rules:
- No float, including integral values such as `1.0`, NaN or ±Infinity.
- No `null`: CHECKS-v5.1 §2 writes no null inside the content.
- Nesting depth of at most 16. Deeper content is a violation, never an error.
- Any violation ⇒ UNAVAILABLE. This check is part of the CHECKS-v5.1 §5 step 2 schema stage, so it runs before any
  plan equality, and also when the intrinsic plan check is replaced offline.

## 2. Strict plan bindings
These are checked in the schema stage, by strict typed equality (CHECKS-v5.1 §1 "strictly equal"):
1. `content[effective.H_field]` exists, is an `int`, and is strictly equal to `effective.H`; `effective.H` equals
   `len(inputs.keys)`.
2. If `effective.genome_rule_field` is not null, `content[genome_rule_field]` exists, is a `str`, and is strictly
   equal to `effective.genome_rule`.
3. If `effective.genome_rule` is `explicit`, `effective.genomes` is strictly equal to the sorted genome ids of
   `inputs.genomes`.

The intrinsic plan check (file present, file hash = `plan.sha256`) additionally requires that the file's JSON content
is **strictly** equal to `plan.content`. Ordinary equality (`1.0 == 1`, `True == 1`) is never used for a plan
binding.

## 3. Verifier contract
- The verifier requires both `CHECKS-v5.1.md` and this file to match their `CHECKS.sha256` lines; otherwise every
  run reads UNAVAILABLE.
- Contract string: `eim-c2-result/5 + CHECKS-v5.1 + CHECKS-v5.2`.
- Not bound in the per-run registry (unchanged, disclosed limit; QA-GPT-v7 finding 7). Plans written after this
  amendment should record the verifier contract string and the amendment hashes in their own content (recommended,
  not enforced).

## 4. Required tests (design keys `eim11dev:*` only)
1. **Plan content, per field and deep.** Walk the whole of `PLAN.content`, including nested lists and objects, with
   the v5.1 per-field operators plus `int_to_float` at every depth, `null` at every depth, NaN/Infinity, and depth
   17. Each ⇒ UNAVAILABLE.
2. **True pre-commit plan cases.**
   - The writer itself commits a plan whose content holds `H_new = 1.0`, or a nested float, or a nested null, or
     `H_new = true`, with an integer `effective.H`.
   - The verifier, given that run's own manifest hash as external anchor, returns UNAVAILABLE.
   - The intact plan run stays RUN_VALID.
3. **Coordinated survivor regressions** (finding 5). On a run of a planted P1 genome alone with checkpoints without
   L = 0, each of the following is rewritten consistently (all recomputable counters and commitments regenerated,
   own anchor). Each ⇒ UNAVAILABLE:
   - `fresh_c2[item].reason = null`;
   - `fresh_c2[item].action` set to a non-enum value;
   - on an examined genome: a precheck problem added together with the exact S1 summary and suppressed labels.
4. **Writer-invalid paths** (finding 6; narrows the claim of D-R4). Using existing writer hooks and in-memory inputs:
   - a method-B row with a malformed record;
   - a harness exception after `fresh_c2` (a raising `clone`);
   - an expected-source mapping without one module (`no_expected_hash`).

   Each: the writer issues INVALID_CHECK_C2_RUN and the verifier returns UNAVAILABLE.
5. **Mutation harness.** Rerun with the extended catalogue. The report distinguishes **catalogue-level outcome
   coverage** from proven logical redundancy, and does not call a survivor "redundant" without that qualifier.

## 5. Honest test gate (finding 8)
- The earlier-suite test `tests.test_eim_c2v5.CleanControls.test_invalid_planted_runs_recompute_invalid` depends on
  the process id (planted P5, CHECKS-v3 §3). It is a DECLARED KNOWN FLAKE. Its fixture and assertions are not
  changed.
- Every package or tree check reports the raw unittest outcome and a gate:
  - `PASS`: all tests pass;
  - `PASS_EXCEPT_DECLARED_FLAKE`: the only failure is exactly that test;
  - `FAIL`: anything else.
- `PASS_EXCEPT_DECLARED_FLAKE` is never reported as `PASS`.
- The flaky test is additionally run 8 times in isolation and its pass/fail count is reported.

## 6. Limits (unchanged plus)
- Everything in CHECKS-v5.1 §7 still holds.
- Content of a plan written by an earlier rule version (for example floats in `out/c2v3/plan*.json`) is outside the
  v5 contract. Only v5 records are read by this verifier.
- No new outcome-producing run is authorised by this file.
