# ACRA-2 design rev3 — response to independent re-review D2 (CHANGES_REQUIRED)

Amends DESIGN.md + RESPONSE-D1.md; governs where they differ. Design only. Items D2 marked RESOLVED (4, 5, 7, 10 at
design level) are unchanged. Items D2 explicitly allowed to be finalised in PREREG + design-key rehearsal (numeric
margins, power numbers, reset details, sealing mechanics) are fixed here as RULES, with numbers to follow in PREREG.

## M2 — cost (author error, corrected with measured units)
Two author errors: RESPONSE-D1's table mis-multiplied, AND its per-arm-run input was wrong. AM-0054
`results/registered/search_manifest.json` `cpu_sec_by_arm` is the TOTAL per arm over 12 runs (EVO_ARCH 1,500.0,
EVO_FIXED 1,419.1, BEST_OF_N 1,384.4, RANDOM 966.7, routers 109–220; sum 5,854 = `cpu_sec_workers`). So one
evolutionary arm-run ≈ 125 CPU-s, a router arm-run ≈ 9–18 CPU-s. Confirm 1,123 CPU-s; transfer reached 1,035 CPU-s
before the OOM kill (not a completed-stage figure).

| item | basis | CPU-h (provisional) |
|---|---|---|
| search, brain-space arms (D, E1, E3, E2, RANDOM, BEST_OF_N): 6 × 12 runs × 2 regimes | 125 CPU-s × 1.5–2.0 step-machine factor = 190–250 CPU-s per arm-run | 7.6–10.0 |
| search, routers C1–C4: 4 × 12 × 2 | 18 CPU-s × 2–4 (C3/C4 heavier) | 1.0–1.9 |
| RETUNE (12 runs × 2) | as a brain arm-run | 1.3–1.7 |
| confirm + ablations, 2 regimes | 1,123 CPU-s × (16/8 arms) × 1.75 × 2 | 2–3 |
| transfer: ≥ 2 held-out laws, joint shifts, ~20 cells | no completed AM-0054 figure; bounded by cap | 3–6 (cap 8) |
| design probes | | 1–3 |
| full dress rehearsal = one complete pass on design keys | ≈ sum of the rows above | 16–26 |
| **total** | | **≈ 32–52 CPU-h**, ≈ 8–13 h wall at 4 cores |
Stage caps requested at implementation time: per stage = 1.5 × the rehearsal-measured CPU and peak RSS. Search for
one regime alone ≈ 4.3–6.0 CPU-h, so it exceeds the AM-0054 2.0 CPU-h per-stage cap: the cap must be re-sized from the
rehearsal, not inherited. Ratio check: these are the only arithmetic figures; each row = arms × runs × regimes ×
per-run CPU ÷ 3,600.

## M1 — economically responsive common root
* Φ input edges are PRESENT in the common root with declared default magnitudes and a-priori signs (budget
  pressure → NoGo +, next-pathway relative price → cerebellum +, availability loss → cerebellum +, time-left → none;
  full table in PREREG), magnitudes chosen once on design keys so the root is responsive but not saturating.
* Numeric genes (E1, E3, E2 identically): magnitude of EVERY present edge incl. Φ edges in [0, WMAX], 0 allowed
  (an edge at 0 stays present; numeric search can re-activate it). Sign, presence, add/remove are architectural
  genes (E2; for Φ input edges also E3).
* Gate before any search: on design keys the root must (a) distinguish each registered Φ contrast at the readouts
  (activation difference ≥ a declared minimum), (b) not saturate. Fail → design revised before PREREG.
* E1 therefore has functioning economic perception through the root wiring; E2−E1 is architecture, not access.
* Attribution is limited to what is identified: E2−E1 = full architectural package; E2−E3 = package of {internal
  edges, AM-0041 module switches, order gene} beyond readout/input structure. No claim about internal-edge topology
  alone (an extra arm would be needed; declared limitation, not added).

## Finding 2 — total transition / decoder contract (all arms; routers supply their own gate functions)
Per round: eval₀ on sensory evidence (charged). Then at each evaluation, decode in this fixed priority:
1. risk vote present with veto → stop, abstain. 2. `stop_gate` ≥ θ_stop → stop; action = Go/No-Go of this evaluation.
3. memory not yet used and `mem_gate` ≥ θ_mem → `memory(mem_k)` (width = genome `mem_k`; the readout decides only
whether) → re-evaluate. 4. best unbought, not-failed, not-refused pathway by `buy_gate_s` ≥ θ_buy (risk forced
first) → consult → re-evaluate. 5. otherwise stop with the current evaluation's action.
Refused (unaffordable) → that pathway is excluded for the round, decoding continues without a new evaluation;
failed → excluded, fee charged, re-evaluate (its absence is information). Maximum evaluations = 1 + memory + 3
pathways = 5, exactly the reserve; the stop decision is read from the latest evaluation (no extra charge), so the
cap can never force a wasted step. Ties broken by fixed specialist order. Routers: identical skeleton and charges.

## L1 / `evaluate_partial` contract (D2 note)
Two separate test classes. (i) Legacy contract: with all consulted votes present, Φ edges absent and the legacy
readout, the record fields produced by `engine.evaluate` are byte-identical (recorded corpus incl. AM-0054 design
keys). (ii) New-behaviour tests for partial votes, Φ inputs and post-settle readouts. It is a declared research-layer
structural intervention, not an existing production capability.

## Finding 6 — CARRY definition
Block = 6 consecutive episodes; discretionary budget = 6 × `budget_disc`, controller reserve per episode as in env;
unspent discretionary budget carries to the next episode of the block; nothing carries across blocks; value at block
end = 0. Policy state (memory, posteriors, trust, outage memory) persists within a block and resets between blocks,
identically for every arm, so CARRY tests budget carry-over AND within-block learning; both are stated. Block REF =
law-aware reference under the same carry rule.

## Finding 8 — decision rules
Per regime the confirmatory family (Holm) = {H2a E2−E1 superiority, H2b E2−E3 superiority, H2-eq E2−E1 equivalence
(TOST ±Δ_eq), H3 E2 vs strongest router non-inferiority, quality gates ×2}. ARCH_ADDS requires H2a in BOTH regimes
(conjunction; no extra alpha). PARAMETERS_SUFFICIENT requires H2-eq in both. Otherwise INCONCLUSIVE. Secondary
family (Holm): H1, H4, H5. Power: declared alternative = the AM-0054 measured architectural share (+0.030) for H2 and
a true difference of 0 for H3 non-inferiority at margin δ; precision target CI half-width ≤ Δ_min / 2; N runs set
from rehearsal variance including search-run variance.

## Finding 9 — transfer wording and sealing
"Retains an advantage" (RETAINS) = E2 − strongest router lb95 > 0 on the pre-weighted pooled transfer score AND no
mandatory cell failing; per-cell non-inferiority reported, with the passing-cell fraction ≥ a preregistered value
used only as a secondary descriptor. Held-out parameter values are chosen by NO person: a precommitted sampler draws
them from the declared held-out prior regions with a seal salt generated at freeze (si-v5); the reviewer-proposal
idea of RESPONSE-D1 is withdrawn.

## Finding 10 — leakage threat model (D2 note)
Registered stages run from a clean export containing only the allowlisted study package and a read-only engine
copy (AM-0054 directories are absent from the run tree), plus a `sys.addaudithook` guard refusing `open` outside the
allowlist; the import allowlist stays. Threat model: same-user author; mitigations are procedural and recorded, not
an isolation guarantee.
