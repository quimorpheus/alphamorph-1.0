# AM-0054 ACRA-1 — REGISTERED RESULT REPORT (28 Nov 2026)

**Registered study verdict: INCOMPLETE** (`run/registered/decision.json`: "missing stage artefact: transfer").
Author: Forge (Claude, claude-opus-5-5). Frozen protocol: PREREG sha256 05db0289…2022 (freeze e87e669), registered
HEAD 2ae9993 for every stage (GO by independent GPT review R7 t_a3078088). Synthetic, offline, simulated prices;
no paid inference, nothing merged / pushed / deployed / published. This is a pilot-informed design evaluated
prospectively (DEVIATIONS D1-D8), not a design-blind study.

## Execution
| stage | status | CPU-s (guard, cap 7,200) | sealed opening |
|---|---|---|---|
| search (8 arms × 12 runs × 384 candidates) | COMPLETED 04:22 | 5,858 | — |
| confirm (FINAL 200 keys, ABL 200 keys) | COMPLETED 04:28, all 11 gates G1-G9 TRUE | 1,123 | FINAL, ABL registered |
| transfer (SHIFTED 200 keys) | KILLED by the OOM killer 04:33:58 | 1,035 | SHIFTED registered (consumed) |
| exploratory transfer (POST-REGISTRATION EXPLORATORY) | KILLED by the OOM killer 05:00:03 | 1,002 | SHIFTED exploratory (consumed) |
| decide | INCOMPLETE | — | — |

Root cause (D8): `cb1/evalr.py` caches episodes and reference runs keyed by `id(params)`. In transfer each pooled
job unpickles a fresh shifted-params dict, so the caches never hit and grow without bound over ~100 champion jobs
(the 8-champion design rehearsal stayed below the VPS memory limit, so no test or review caught it). Confirm passes
`params=None` (module-level objects), so its caches are correct; because each cached episode keeps its params alive,
no id can be reused and no wrong cache hit is possible — the registered confirm results are unaffected. No shifted
outcome was produced or seen by anyone. PREREG 6 forbids a registered relaunch after an opening; a fixed commit would
also fail the HEAD-provenance check by design. A valid transfer result therefore requires a new, separately
registered corrected study (not started: Founder instruction "do not start a new study").

## Registered confirm results (FINAL, 200 sealed keys, 12 runs per searched arm)
Primary = net verified value normalised by the law-aware reference (1.0 = reference); per-episode means over the
three base scenarios, 48 tasks and 1,392 cu (1,200 discretionary + 192 controller reserve) per episode.

| policy | score | verified successes / episode | wrong commits | missed good | cu spent | cu / verified success |
|---|---|---|---|---|---|---|
| **C_CACHE_EVO** (strongest router, also the SELECT-chosen best router) | **0.642** | **16.93** | 5.05 | 5.19 | 1,270 | 75.0 |
| C_EVO | 0.629 | 13.06 | 2.89 | 9.06 | 1,231 | 94.3 |
| C_CACHE_TUNED | 0.617 | 13.83 | 3.63 | 8.28 | 1,297 | 93.7 |
| C_TUNED | 0.616 | 13.09 | 3.12 | 9.03 | 1,258 | 96.2 |
| C_CACHE_DEFAULT (best non-searched, SELECT-chosen) | 0.497 | 15.81 | 5.65 | 6.30 | 943 | 59.7 |
| **EVO_ARCH** (evolved AlphaMorph, E) | **0.473** | **11.35** | 2.73 | 10.76 | 1,368 | 120.5 |
| B_CHEAP_ONLY | 0.431 | 11.35 | 4.45 | 10.76 | 1,382 | 121.7 |
| EVO_FIXED | 0.401 | 10.76 | 3.32 | 11.35 | 1,362 | 126.5 |
| BEST_OF_N | 0.285 | 4.77 | 0.01 | 17.35 | 1,387 | 291.0 |
| C_DEFAULT | 0.272 | 6.45 | 1.84 | 15.67 | 1,377 | 213.7 |
| RANDOM | 0.255 | 7.34 | 2.98 | 14.78 | 1,161 | 158.2 |
| A_FIXED_ALL | 0.187 | 4.62 | 1.35 | 17.50 | 1,368 | 296.3 |
| D_ENGINE_DEFAULT (existing AlphaMorph) | 0.084 | 1.50 | 0.01 | 20.61 | 1,387 | 923.6 |

Per scenario, EVO_ARCH vs C_CACHE_EVO: TRIAGE 0.729 vs 0.759, RECALL 0.493 vs 0.794, SPECIALIST 0.198 vs 0.371.

| test | registered word | estimate [95 % bounds] |
|---|---|---|
| H1 existing architecture D − best simple heuristic (B) | EXISTING_LESS_EFFICIENT | −0.347 [−0.361, −0.332] |
| H2 evolved − existing (EVO_ARCH − D) | IMPROVEMENT_ON_HELD_OUT | +0.389 [+0.361, +0.419] |
| H3 EVO_ARCH vs equal-budget controls (Holm) | BEATS_SOME: EVO_FIXED, RANDOM, BEST_OF_N | vs EVO_FIXED +0.072, RANDOM +0.218, BEST_OF_N +0.189; vs C_TUNED −0.142, C_CACHE_TUNED −0.143, C_EVO −0.156, C_CACHE_EVO −0.168 [−0.211, −0.125] |
| H3b EVO_ARCH − C_CACHE_DEFAULT | NO_EFFICIENCY_GAIN | −0.024 [−0.053, +0.006] |
| THROUGHPUT vs C_CACHE_DEFAULT | NO_THROUGHPUT_GAIN | successes −4.46 / episode [−5.50, −3.50]; wrong −2.92 |
| H6 retention vs D | RETAINED | all three scenarios improved |
| H4 attribution (ABL, 12/12 feasible runs) | ARCHITECTURE_AND_PARAMETERS | architecture +0.030 [+0.014, +0.049]; numeric +0.389 [+0.360, +0.418] |
| Mechanism groups (descriptive) | — | SENSORY +0.338, MEMORY_NUMERIC +0.053, SPECIALIST_ALLOC +0.042, DECISION +0.029, ATTENTION_GATE +0.010 |
| L_CASCADE / L_MEM (reference capability value) | — | +0.078 [+0.073, …] / +0.053 [+0.040, …] |
| Safety (post-history battery, all engine champions) | 0 entries | — |
| G5 NULL leakage (per arm, per champion, Oracle trips, Random quiet) | TRUE | — |

Search cost (reported separately; equal 384 scored candidates + 5 SELECT evaluations for every arm-run):
EVO_ARCH 1,500 CPU-s, EVO_FIXED 1,419, BEST_OF_N 1,384, RANDOM 967, C_CACHE_EVO 220, C_CACHE_TUNED 130, C_EVO 125,
C_TUNED 109; simulated search inference 0.96-2.41 × 10^8 cu per arm.

## What the protocol's rules imply independently of the missing transfer stage
The official verdict stays INCOMPLETE and the decision layer suppresses every claim word. The following follow
mechanically from the registered confirm words alone (no transfer value can change them):
* Claim 4 (evolutionary architectural self-improvement): cannot be DEMONSTRATED — it requires H3 = BEATS_ALL_CONTROLS;
  all four router arms beat EVO_ARCH.
* Claim 2 (task efficiency): NO_EFFICIENCY_GAIN (H3b and THROUGHPUT both negative words).
* Claim 1 (reduced spending): not established — EVO_ARCH's 120.5 cu per verified success is above C_CACHE_DEFAULT's 59.7.
* PASS is impossible; the commercial rule (all four routers beaten) cannot be met → DO_NOT_RECOMMEND.
* Module rule (descriptive only, suppressed): L_CASCADE ≥ 0.05 with LB > 0 and a router gap of +0.156 would meet the
  pre-declared PROPOSE_FOLLOW_ON_MODULE[CASCADE] criterion; no module is proposed or built here.
Unknown (needs a new corrected study): transfer under the six preregistered shifts (claim 3), and therefore the
exact registered study word (INCONCLUSIVE would be the best attainable; FAIL is not reachable because H2 improved
and H3 beat some controls).

## Interpretation (bounded, synthetic)
Evolution does improve the existing brain a lot (0.084 → 0.473, mostly by re-tuning numeric genes, with a small but
statistically supported architectural share of +0.030), and it beats evolutionary / random / best-of-N search over
the same circuit. It does not reach a conventional price-aware cascade router: every searched router family wins by
0.14-0.17 normalised net value and completes ~5.6 more verified tasks per equal budget than EVO_ARCH, at ~7-14 × less
search CPU. The untuned cache router already matches EVO_ARCH. The deficit is largest where the circuit lacks
interface inputs (price/budget-aware per-task purchase, memory-gated escalation): RECALL and SPECIALIST. This is
evidence against a resource-allocation advantage of the current evolving architecture in this synthetic setting; it
is not evidence that no architecture could win.
