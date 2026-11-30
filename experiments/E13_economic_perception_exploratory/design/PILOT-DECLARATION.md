# ACRA-2 — PRE-DECLARATION for the power pilot and the economic-information adequacy check

Written and committed BEFORE any pilot or adequacy number exists (Founder approval 29 Nov 21:42: PREREG
preparation; design-only keys; no registration, freeze, seal or held-out opening). Its sha256 is logged in
am-auto/control/DECISIONS.log before the pilot starts. Every number below is fixed here; the pilot only estimates
variance and adequacy, it does not choose margins. Preserved prior evidence: rehearsal-1/-2 (R = 1) showed no E2 > E1,
no perception benefit, a stronger router; no setting was changed after those observations.

Planning sources for the margins (not the pilot): AM-0054 PREREG deltas (delta_h2 = 0.03, delta_h3 = 0.02) and its
measured architectural share (+0.030 [+0.014, +0.049]); champion level ≈ 0.4–0.7 on the reference-normalised scale.

## 1. Effect sizes, margins, multiplicity (binding for the PREREG unless an independent review rejects them)
* Primary score: per-run champion mean reference-normalised net value, primary = mean over TRIAGE/RECALL/SPECIALIST
  (cb2.evalr.normalised), per regime (HARD, CARRY).
* Δ_min (smallest scientifically meaningful architectural effect) = **0.03** for H2a (E2 − E1) and H2b (E2 − E3).
* Equivalence margin Δ_eq = **0.02** (TOST, ±0.02). Disjointness: equivalence requires the adjusted interval inside
  ±0.02, superiority requires adjusted lb > 0 AND point ≥ 0.03, so both cannot hold.
* Non-inferiority margin vs the strongest router (H3) δ = **0.03**; strongest router chosen on SELECT.
* Quality gates (non-inferiority vs strongest router): verified successes per episode m_s = **1.0**; wrong commits
  per episode m_w = **0.5** (HARD; CARRY per block-episode equivalent).
* Alpha: one-sided α = 0.05 per regime; confirmatory family per regime = {H2a, H2b, H2-eq, H3, Qs, Qw} (6), Holm.
  Claims: STRUCTURE_ADDS (beyond tuning) needs H2a in BOTH regimes; INTERNAL_CIRCUIT_ADDS needs H2a AND H2b in BOTH
  regimes; PARAMETERS_SUFFICIENT needs H2-eq in both; otherwise INCONCLUSIVE. COMPETITIVE needs H3 + both quality gates
  in both regimes. Conjunctions spend no extra alpha.
* Power target: 0.80 at a true difference of exactly Δ_min, computed at the Bonferroni worst case α' = 0.05/6.

## 2. Power pilot (design-only namespace `design-pilot`)
* Arms: E1, E3, E2, D_BLIND, C2, C4 (C2/C4 = the two strongest routers in rehearsal-2; listed here, not re-chosen).
  R = 3 independent runs per arm per regime, full per-run configuration (search.CFG).
* Each champion re-evaluated on design-pilot-confirm keys: HARD 96 episodes, CARRY 16 blocks per scenario.
* Variance model: champion score of run r of arm a = μ_a + u_ar + e_ar (u = between-run search variance σ_r²,
  e = evaluation noise on the confirm keys). Arms are independent searches, so a contrast's variance per run pair
  is σ²_A + σ²_B, with σ² = between-run variance of observed champion scores (which already contains e).
* Planning variance: the one-sided 80% upper confidence bound of each arm's σ² (chi-square, df = R − 1 = 2), pooled
  for the two arms of a contrast. Required runs per arm: n = (z_{1−α'} + z_{0.80})² (σ²_A,U + σ²_B,U) / Δ_min².
  Also reported: n at the point estimate, and the MDE at n = 12 runs.
* Feasibility rule (applied mechanically to H2a and H2b, both regimes; the worst cell decides):
  - n ≤ 12: FEASIBLE within the proposed study budget;
  - 12 < n ≤ 24: FEASIBLE_ONLY_WITH_BUDGET_INCREASE (report the CPU);
  - n > 24: NOT_FEASIBLE → recommend REDESIGN (e.g. variance-reduction design reviewed independently) or STOP.
* E2 − E3 (internal circuit beyond economic I/O wiring) is tested with exactly the same machinery as E2 − E1 and is
  reported separately; it is never inferred from E2 − E1.

## 3. Economic-information adequacy (reference-based; never uses E2's performance)
Environment fact (env._play): reward R counts task payoffs only; spend is not subtracted and unspent budget is worth
0. Economic information can therefore change the optimal decision only through scarcity (a binding budget) and
availability (failed attempts cost fees and evaluations). The ablations below measure exactly that. Implemented as
subclasses in `cb2/ref_ablate.py`; `reference.py` is unchanged.
Value of economic information for a law-aware planner, measured by ablating the information from the AM-0054 /
cb2 reference policy (reference.py) on the SAME episodes:
* REF_PRICE_BLIND (existing): plans with base prices (real affordability still enforced).
* REF_BUDGET_BLIND (new, cb2): shadow price λ = 0 (ignores remaining budget / future demand when pacing).
* REF_AVAIL_BLIND (new, cb2): never learns outages (keeps attempting failed pathways).
* REF_ECON_BLIND: all three.
EVI_x(cell) = (ΣR_REF − ΣR_REF_x) / ΣR_REF on the cell's keys; 95% interval by bootstrap over keys (2,000 resamples,
seed fixed).
Cells (design-only values, chosen here, never used for held-out sealing): base HARD and CARRY × 3 scenarios; shifts
in HARD × 3 scenarios: S1 global price ×2; S2 inversion (timing 16, awareness 80); S3 timing shock ×3 at t ∈ [10, 30];
S4 timing outage from t ∈ [16, 32]; S5 intermittent awareness p = 0.3; S6 budget ×0.5; S7 budget ×1.5.
Keys: 48 HARD episodes per cell, 8 CARRY blocks per base cell.
Environment classification (threshold τ = Δ_min = 0.03), using REF_ECON_BLIND:
* RELEVANT: lb95(EVI) > τ in at least one base cell, or in at least two shift cells;
* LOW_VALUE: ub95(EVI) < τ in every cell;
* UNDETERMINED: otherwise.
Brain-use classification (only if RELEVANT; uses pilot champions, never chosen by outcome): per relevant cell,
G = mean over runs of (MEAN of the E1, E3, E2 champion scores) − (D_BLIND champion score), paired by run index,
normalised to the reference on the cell's keys, with a bootstrap interval over runs × keys (a best-of over arms on
the evaluation cell would be selection-biased towards USES and is not used). HARD champions on HARD cells, CARRY
champions on the CARRY base cell:
* FAILS_TO_USE: ub95(G) < τ in every relevant cell;
* USES: lb95(G) > 0 in at least one relevant cell;
* UNDETERMINED: otherwise (states that R = 3 is insufficient).
Interpretation map to the Founder's question: RELEVANT + FAILS_TO_USE = "relevant but the brain fails to use it";
LOW_VALUE = "little decision value in this environment"; UNDETERMINED = "insufficiently informative".
If LOW_VALUE or UNDETERMINED: no task-distribution change is made in this phase; any proposed environment change is
documented, independently reviewed, and its evidence stays exploratory until a new protocol is frozen.

## 4. Cost bound for this step
Pilot search ≈ 2.2 CPU-h, confirm-key evaluation ≈ 0.1, adequacy references + champion shift evaluation ≈ 0.4:
≈ 2.7 CPU-h on the VPS under cpu_budget_guard (cap 3.5 CPU-h) and the study-local RSS supervisor.
