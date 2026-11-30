# ACRA-2 — CLOSURE (Founder decision 29 Nov 23:38) and ACRA feasibility assessment (read-only)

## Closure
ACRA-2 (current design) is STOPPED: not frozen, not registered, not run. Classification: **EXPLORATORY —
INCONCLUSIVE.** The design is insufficiently powered within the resource budget and has unresolved validity limits
(power/decision-rule incompatibility, affordability leakage in the reference ablations, reference mis-specified for
intermittent availability). It is NOT evidence that architectural evolution cannot improve cognitive resource
allocation. Preserved unchanged: `impl/acra-2` (implementation, 60 tests), PILOT-DECLARATION.md, PILOT-RESULTS.md
(with deviation D-P1), VPS `ACRA-2-IMPL/` and `ACRA-2-PREREG/` (raw data, analyses, reviews I1–I5, P1, P2).
research-protocols baseline merge accepted (main = a9f3473); no live-skill migration.

## Feasibility assessment (existing pilot data and source only; no new run, probe or inference)
1. **Does the shift value survive the reference defect?** The defect (one failure → permanent outage) can only act
   when a call fails. In BASE, S1, S2, S3 and S6 the availability-blind reference is identical to the reference on
   every key, i.e. the defect never fires; the S2 (TRIAGE 0.157) and S6 (RECALL 0.166) values are unaffected by it.
   Two limits remain: the value is concentrated in one scenario per shift (S2 RECALL/SPECIALIST ≈ 0; S6
   TRIAGE/SPECIALIST ≤ 0.015), and the ablations still filter by real affordability, so these are effects of
   heuristic modifications, not clean information values.
2. **Common random numbers.** Arms with the same run index share search and selection keys. Pilot (R = 3):
   | contrast | corr (HARD / CARRY) | var(paired diff) / var(unpaired) | runs needed, point (HARD / CARRY) | at 80% UCB |
   |---|---|---|---|---|
   | E2 − E1 | 0.98 / 0.98 | 0.23 / 0.16 | 18 / 7 | 78 / 31 |
   | E2 − E3 | 0.56 / 0.28 | 0.57 / 0.73 | 43 / 66 | 193 / 292 |
   With 3 runs a correlation has one degree of freedom: |r| ≥ 0.98 occurs with ≈ 13% probability when the true
   correlation is 0. The E2 − E1 gain is plausible (shared search landscape) but unestablished. Pairing evaluation
   keys halves evaluation noise (0.00027 → 0.00012), but evaluation noise is only 2–8% of the difference variance;
   the remainder is search-outcome variance. E2 − E3, the contrast needed for any claim about internal circuits,
   barely benefits.
3. **Two stages: yes, logically.** Stage 1 (does the brain use economic information under shifts?) can be tested
   cheaply and without search variance by masking φ within the same champion genome (paired, evaluation only).
   Present evidence is weak: perceiving − blind brains in S6 +0.003, S1 +0.037, S2 +0.074 (unpaired, confounded by
   search), and the champions were selected where information is nearly worthless. Stage 2 is the architectural
   question and carries the whole cost problem (item 5). Stage 1 alone answers a perception question, not an
   evolution question.
4. **Valid price-blind controls.** (a) The view projection gives blind arms base prices, a hidden remaining
   budget and constant economic features; D_BLIND already reads neither quotes nor remaining budget. (b) The
   residual channel is refusal; make it indistinguishable from unavailability (same no-vote outcome, no exposed
   memory-refused flag), or keep it and report it as a disclosed leak. (c) Blind references must plan WITHOUT the
   affordability filter and let the gateway refuse; the current ablations filter with real quotes and budget
   (leak). (d) Validity test: a deterministic counterfactual-invariance check — the blind policy's decisions must
   be identical under different prices and budgets up to its first refusal.
5. **Architectural advantage within ≈ 50 CPU-h?** Not credibly. The binding contrast E2 − E3 needs 43–66 paired
   runs at point estimates (≈ 18–28 CPU-h for the three E arms) and 193–292 at the conservative bound (≈ 80–125
   CPU-h). Controls, shift evaluation and a dress rehearsal come on top, and a ≥ 10-run paired pilot (≈ 4–9 CPU-h)
   would be needed first just to establish the covariance. Prior evidence also points the other way: E2 is 0.093
   below E1 in HARD, and brains trail the best router by 0.07–0.12. Fitting the budget would require optimistic
   variance and a larger Δ than is scientifically justified.
6. **Telos value.** Adapting to changing prices is where conventional price-aware routers are strong by
   construction, because they read prices directly. A positive stage-1 result would mostly show cost-aware
   routing; only a stage-2 result (evolved structure beating tuned controllers, ideally through within-lifetime
   adaptation to unannounced shifts) would be distinctive for AlphaMorph, and that stage is the unaffordable one.

## Recommendation: **PARK_ACRA_RESEARCH**
No credible, affordable, falsifiable experiment for the architectural claim exists within ≈ 50 CPU-h with proper
controls. Possible reopening triggers (each requires separate approval; none performed): (i) a φ-mask diagnostic on
existing champions showing evolved brains use economic signals under shifts; (ii) a paired pilot with ≥ 10 runs
showing var-ratio ≤ 0.25 for BOTH E2 − E1 and E2 − E3.
