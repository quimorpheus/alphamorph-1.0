# ACRA-2 — bounded implementation: status, parity evidence, rehearsal measurements

NON-REGISTERED ENGINEERING PHASE. No registered search, seal, held-out set, freeze, deployment or publication exists.
Branch `impl/acra-2` (local + VPS mirror, not pushed). Package `research/acra2/cb2`; tests `research/acra2/tests`.
Production engine (`degenbrain/circuits/*`), Brain Lab, services, tokens, BOC-2, AM-0041/AM-0054 files: unchanged
(`git diff 8a4d8ce..HEAD --name-only` lists only `research/acra2/` and `research/design/ACRA-2/`).

## 1. Code map (research layer only)
| file | role |
|---|---|
| `cb2/tasks.py` | copy of AM-0054 cb1 tasks (sha 1172dd06…), RNG namespace `cb2`, generic shift hooks (price factor / override / shock, outage, intermittent availability on an independent RNG stream, budget factor). No sealed values. |
| `cb2/env.py` | Gateway: one currency; first evaluation per round reserved; further evaluations only as pre-paid follow-ups of charged memory/consult attempts (A1); memory once/round; risk first; refused free; failed fee; repeat uncharged; ≤ 5 evaluations; HARD and CARRY (6-episode shared pool, no salvage, availability estimate carried within the block); public features φ (10 signals; prices scaled to 8× base). |
| `cb2/step.py` | `StepPolicy`: the single decision skeleton for every compared arm (veto → stop → terminal risk failure/refusal → memory → buy → stop); `RoundState` field allowlist; ONE memory semantics (`Episodic.retrieve`; the router nearest-neighbour list is derived from it). |
| `cb2/brain.py` | L1 brain: `evaluate_partial`, φ input edges into existing cerebellum / dopamine / amygdala inputs, post-settle readouts, common economically responsive root, B_HAND, gene classes numeric / io / internal, operators for E1, E3, E2, D_BLIND, random sampler, structural diff. |
| `cb2/routers.py` | A FIXED_ALL, B CHEAP_ONLY, C1 cascade, C2 cascade+cache, C3 online Beta-Bernoulli VOI per (pathway, score-bin), C4 receding-horizon public-belief planner (horizon H, shadow price from own demand and own realised value per cu), E_CTRL = default engine + simple price-aware controller (Founder item 4). |
| `cb2/legacy.py`, `legacy_agent.py` | D0: AM-0054 engine policy + AM-0041 agent, verbatim copies (unchanged engine lifecycle), HARD only. |
| `cb2/reference.py` | AM-0054 law-aware reference (normaliser, never an arm; keeps its own two-call lifecycle) + CARRY support. |
| `cb2/evalr.py` | D8 remediation: canonical-hash cache keys, bounded LRU, per-job clearing; design-key namespace enforced at the fitness boundary. |
| `cb2/search.py` | one search family for all searched arms (evo μ+λ / random / best-of-N), equal budget 384, champion = best SELECT among top-5. |
| `cb2/supervisor.py` | study-local aggregate-RSS supervisor writing atomic stage records; audit-hook / import guard (procedural; same-user trusted code). |
| `tools/probes.py`, `tools/rehearse.py` | design-key engineering probes; bounded resource rehearsal. |

## 2. Founder item 3 — requirement → enforcement → test (52 tests pass, inside the CPU guard on the VPS, pipefail)
| requirement | enforced by | tests |
|---|---|---|
| same available information | every compared arm is a `StepPolicy` with framework methods un-overridden; `RoundState` allowlist; φ computed once by the gateway; one memory semantics | `test_every_arm_is_a_step_policy…`, `test_roundstate_allowlist…`, `test_view_hides_law…`, `test_identical_states_for_different_classes_under_identical_decisions` (cascade, VOI, brain: byte-identical state sequences, HARD + CARRY), `test_m1_router_and_brain_memory_views_identical` |
| identical action meaning, timing, cost | gateway contract + single skeleton | `TestGatewayContract` (7), `TestTransitionContract` (5), `test_m2_no_memory_after_failed_risk`, `test_a1_no_released_reserve…` |
| partial votes not treated as complete | `evaluate_partial` | `TestPartialVotes` (3) incl. legacy byte-identity on a state corpus |
| no budget bypass / no hidden information | integer charges, spent ≤ total; AST ban on private/hidden fields in policy modules | `test_negative_charge_and_overspend_impossible` (all arms, CARRY), `test_policy_modules_never_touch…`, `test_reserve_keeps_controller_payable_in_carry` |
| no leakage / shortcut | φ invariant under label + hidden-vote permutation; availability on its own RNG; φ not clipped over registered shifts; isolation guard; design-key boundary; no other-study imports | `TestLeakage` (4), `test_phi_not_clipped…`, `test_m3_availability…`, `test_package_never_imports_other_studies`; probe P2 NULL: no arm's 95% lower bound > 0 |
| original engine as unchanged diagnostic | D0 = verbatim AM-0054/AM-0041 code on the unchanged engine | `test_d0_reproduces_am0054_engine_policy_bit_for_bit`, `test_d0_runs_on_cb2_gateway` |
| D8 cache/OOM | canonical keys, LRU, clearing, maxtasksperchild=1, supervisor | `TestD8Cache` (3), `TestSupervisor` |
| arm boundaries / approved baselines | operator classes; C3/C4 as designed | `test_operator_classes…`, `test_root_feeds_every_phi_feature`, `test_mini_search…`, `test_m4_c3_is_beta_bernoulli…`, `test_risk_plan_fix…`, `TestI2Corrections` (5: C4 credits only executed purchases, no same-round feedback, horizon sensitivity, exact rounds-left, memory tie order), `TestI3Correction` (2: refused top candidate → cheaper fallback credited exactly; second purchase credited with its UPDATED value + exact next-round shadow price) |

Limits stated, not hidden: policies are trusted in-process code (`PolicyView._g` is reachable Python state); D0 and
REF are not information-matched competitors (diagnostic / normaliser); D_BLIND is blind by design.

**Offline vs online.** Search = offline selection between fixed genomes. Within-lifetime adaptation = state a fixed
genome updates while playing (memory, trust counts, C3/C4 posteriors). Reported separately; no search gain is
described as within-lifetime learning.

## 3. Amendments and corrections during engineering (all before any registered work; disclosed)
* **A1 controller accounting** (probe P4 on the first implementation): a reserve sized for 5 evaluations per round
  released unused reserve into purchases, so scores rose with the controller price (B_CHEAP 0.38 → 0.45 at ctrl_cu
  2 → 4). Now one reserved evaluation per round; follow-ups pre-paid with each charged attempt. After A1 (12 design
  keys) eight of nine non-searched arms score lower at ctrl_cu 4 than at 1; C3's default is flat (0.294 / 0.297 /
  0.300).
* **C3/C4 risk-first plan** (probe): plans {risk} / {risk, s} are valued jointly.
* **Independent review I1 (t_7b2ab06b, CHANGES_REQUIRED) → fixed in 4c99143:** M1 one memory semantics for all arms;
  M2 risk refused/failed is terminal (no memory afterwards); M3 availability estimate persists within CARRY blocks;
  M4 C3 = Beta-Bernoulli per (pathway, score-bin) and C4 = receding-horizon public-belief planner as approved. A new
  test then found φ price clipping under the registered inversion (awareness 5× base): scale changed from 4× to 8×.
* **Independent re-review I2 (t_bb11b9a9, CHANGES_REQUIRED; M1–M3 RESOLVED, R1–R3 and R6–R9 VERIFIED) → fixed in
  b28d875:** M4b C4's value-per-cu history was credited from scored candidates before execution; it now credits
  only purchases actually executed and paid, at round end (no same-round feedback), valued as the expected value per
  cu of the plan they started; rounds-left decoded exactly from public t and block position; memory tie test added.
* **Re-review I3 (t_1029f3c6, CHANGES_REQUIRED; residual of M4b) → fixed in 0cc9655:** a refused top candidate could
  be followed (same Decision, no re-evaluation) by an executed fallback whose plan value was never recorded; every
  executable candidate's decision-time plan value is now recorded and only executed purchases are credited. Note:
  r_hat is the EXPECTED plan value per cu conditional on execution, not a realised outcome value (disclosed).
* **Re-review I4 (t_7a99ab0b, CHANGES_REQUIRED; new stale-value path) → fixed in 3e88684:** candidate values are
  refreshed at every Decision; values attached to purchases already made are kept; an executed purchase is credited
  with the value of the Decision it came from.
* **B_HAND** written once before any brain probe; weak (≈ 0.14–0.15); unchanged, disclosed control.

## 4. Measured cost (VPS, existing guard)
| run (HEAD) | tests | probes | search R = 1, 11 arms × 2 regimes | evaluator, 132 champions/regime | total |
|---|---|---|---|---|---|
| rehearsal-1 (75b2c96) | 16 s | 52 s | 4,817 s (wall 1,666 s, 3 workers; peak tree RSS 142 MB) | 884 s (peak 130 MB, worker 38 MB, cache ≤ 144) | 5,769 CPU-s |
| rehearsal-2 (4c99143) | 15 s | 47 s | 4,499 s (wall 1,554 s; peak 137 MB) | 827 s (peak 131 MB, worker 38 MB, cache ≤ 144) | 5,388 CPU-s |
| rehearsal-3 (b28d875; C4 only, after M4b) | 14 s | — | 461 s (C4 HARD 222 s, CARRY 239 s) | — | 475 CPU-s |
| rehearsal-4 (0cc9655; C4 only, after I3) | 14 s | — | 460 s (C4 HARD 221 s, CARRY 238 s) | — | 474 CPU-s |
| rehearsal-5 (3e88684; C4 only, after I4) | 14 s | — | 457 s (C4 HARD 220 s, CARRY 236 s) | — | 471 CPU-s |
Per arm-run (rehearsal-2): brain arms 213–314 CPU-s, C1 26–28, C2 46–61, C3 157–205, C4 206–229, E_CTRL 211–217.
**Implementation-phase compute: 12,577 CPU-s ≈ 3.5 CPU-h (VPS) + < 0.1 CPU-h (Mac). No paid inference.**

Full-study projection (provisional): search 12 × ≈ 4,500 ≈ 15 CPU-h; RETUNE ≈ 1.8; confirm ≈ 1–2; transfer ≈ 3–6;
one pass ≈ 21–25 CPU-h ≈ 7–9 h wall at the measured ≈ 2.9-core parallelism; plus a full dress rehearsal of the same
size → ≈ 42–50 CPU-h (upper part of the 32–52 estimate). Memory is flat in champion count for this workload.

## 5. Preliminary design-key observations — NON-REGISTERED, R = 1, design SELECT keys, no inference
rehearsal-2 champion SELECT score (normalised to the reference; brain root ≈ 0.12–0.15):
HARD: C2 0.698, C4 0.663, C1 0.620, C3 0.573, D_BLIND 0.571, E1 0.520, E3 0.518, RANDOM 0.453, E2 0.424, E_CTRL 0.419,
BEST_OF_N 0.331. CARRY: C2 0.598, C4 0.560, C1 0.560, C3 0.559, E1 0.505, E2 0.492, RANDOM 0.453, D_BLIND 0.446,
E3 0.439, E_CTRL 0.415, BEST_OF_N 0.334. (rehearsal-1, before the I1 corrections, ranked similarly.) After the M4b
correction (rehearsal-3) C4 HARD 0.652 / CARRY 0.577; after I3 (rehearsal-4) C4 HARD 0.641 / CARRY 0.578; after I4
(rehearsal-5) C4 HARD 0.652 / CARRY 0.577. The strongest router per regime stays C2.
Reading (descriptive only): search lifts the brain far above its root, but at R = 1 every brain arm is below the best
router; E2 (largest space) is not above E1; price-blind D_BLIND is not below the perceiving arms; the simple
controller E_CTRL is not above evolved brains. One run per arm gives no run-variance estimate: nothing here bears
on H1–H5, and no setting was changed after seeing these numbers.

## 6. Still required before a PREREG can be frozen
Frozen learning / reset / root / gene specification tables and baseline-amendment hash chronology; φ tests over
the full registered joint-shift domain; RETUNE arm and BLIND-constant ablation; per-difference revert ablations (which evolved changes cause any gain and
whether they transfer); decision-invariant purchase-cost replay; ≥ 2 held-out task laws + joint shifts +
law-randomisation sampler with freeze-time sealing (restricted permissions, ledger); registered driver (identity
envelopes, atomic stages, stale-artefact refusal) and pure decision layer implementing the frozen adjusted bounds,
global alpha allocation and disjoint superiority/equivalence thresholds (D3); power pilot (R ≥ 3 for the H2 arms) to
set N, Δ_min, Δ_eq, δ; clean-export run with the isolation guard and mutant-leakage tests; full all-stage dress
rehearsal with approved caps; approved research-protocols baseline (no waiver).
