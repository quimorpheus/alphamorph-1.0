# ACRA-2 — power pilot + economic-information adequacy: RESULTS (NON-REGISTERED, design-pilot keys)

Revision 2 (after independent review P1, t_ae369e53: RESULTS_UNSOUND / REDESIGN). Corrections listed in section 4;
revision 1 is in git history (7400bdc).

Pre-declaration: `PILOT-DECLARATION.md` sha256 d989fe36…, committed at 358bf15 (22:49:43) and logged in
DECISIONS.log (22:49:46) BEFORE launch (22:50:04). Run: VPS `am-auto/dev/experiments/ACRA-2-PREREG/pilot-1/` at
358bf15 (clean tree; 60 tests passed inside the guard first). No margin, arm, cell, threshold or seed was changed
after any number was seen. Compute: 8,452 CPU-s ≈ 2.35 CPU-h (cap 3.5); peak tree RSS 191 MB.

## 1. Effect estimates and power (confirm keys: HARD 96 episodes, CARRY 16 blocks per scenario; R = 3)
Champion primary score per run:
| regime | E1 | E3 | E2 | D_BLIND | C2 | C4 |
|---|---|---|---|---|---|---|
| HARD | .556 .562 .620 | .573 .512 .570 | .452 .437 .570 | .561 .536 .587 | .664 .637 .637 | .648 .689 .655 |
| CARRY | .494 .546 .496 | .396 .511 .523 | .478 .560 .463 | .469 .572 .562 | .504 .412 .427 | .535 .551 .551 |

| contrast | mean diff | SE (R = 3) | n per arm needed (point σ²) | n needed (80% UCB σ², declared rule) | MDE at 12 runs (point / UCB) |
|---|---|---|---|---|---|
| HARD H2a E2 − E1 | −0.093 | 0.047 | 77 | 342 | 0.076 / 0.160 |
| HARD H2b E2 − E3 | −0.065 | 0.047 | 76 | 339 | 0.075 / 0.159 |
| CARRY H2a E2 − E1 | −0.012 | 0.034 | 42 | 186 | 0.056 / 0.118 |
| CARRY H2b E2 − E3 | +0.024 | 0.051 | 90 | 400 | 0.082 / 0.173 |
(independently reproduced by review P1.) **Power decision (declared rule, worst cell): n = 400 > 24 → NOT_FEASIBLE.**
Every cell also exceeds 24 at the optimistic point estimates (42–90).

Two qualifications from P1, both making the conclusion stronger, not weaker:
* These n power a test of "difference > 0" (normal approximation, conditional on the variance estimates). The
  declared superiority rule additionally requires the point estimate ≥ Δ_min; at a true effect of exactly Δ_min that
  rule succeeds with probability at most ≈ 50% (symmetric normal model) whatever n is. The declared power target and decision rule are incompatible
  at the boundary — a declaration defect to fix in any redesign. Claims requiring both regimes also need joint
  power planning.
* SELECT and confirm scores of the same champion mostly agree within 0.01 (max 0.059 brain, 0.066 router). This
  suggests between-run search variance dominates, but it is NOT a variance decomposition; evaluation noise is not
  separately identified, and shared run-index search keys may induce covariance between arms.
Cost (search CPU; E1 + E2 + E3 = 1,549 CPU-s per run over both regimes; all 11 searched arms ≈ 4,499 CPU-s per run):
* H2 arms alone at the point-estimate run counts: 42 runs ≈ 18 CPU-h, 77 ≈ 33, 90 ≈ 39 — these subsets alone DO fit
  the 42–50 CPU-h envelope;
* a complete study with H2 arms at 90 runs and the other 8 arms at 12 runs: ≈ 39 + 10 search + ≈ 5 confirm /
  transfer ≈ 54 CPU-h for one pass, before a dress rehearsal — just over the envelope, and powered only under the
  optimistic point variances;
* at the declared conservative rule (UCB, 400 runs worst cell): H2 arms ≈ 172 CPU-h; complete study ≈ 190 CPU-h;
* the full 11-arm matrix at 77 runs ≈ 96 CPU-h of search alone.
Under the declared rule the study is NOT_FEASIBLE within the envelope; and at any n the declared superiority rule
has at most ≈ 50% success probability at a true effect of Δ_min.

Descriptive only (no inference, R = 3): E2 is below E1 in both regimes and below E3 in HARD; in CARRY E2 (0.500) is
above E3 (0.477). Both routers are above every brain arm in HARD; C4 is highest in CARRY. HARD verified successes per
episode: routers 15–18, brains 8.5–15.5; wrong commits routers 3.3–6.8, brains 1.3–5.9; brains spend ≈ 95–100% of the
HARD budget (1,229–1,293 of 1,296 cu), routers 71–96%. These summaries are not causal evidence for why brains score
lower.

## 2. Economic-information adequacy (reference ablations; independent of every brain arm)
What is measured (P1 correction): the performance effect of specific modifications of the law-aware HEURISTIC
reference, not the optimal value of information. price-blind = plans with base prices (identical to the reference
whenever quotes equal base prices, so it measures nothing in unshifted cells); budget-blind = shadow price λ = 0
(pacing only; real affordability filtering still reads quotes and remaining budget); availability-blind = never
records a failure. ECON = all three.

Declared scenario-level cells (27; corrected from the pooled 9, deviation D-P1, section 4). ECON EVI with 95%
bootstrap over keys (2,000 resamples, declared seed); cells with lb > 0 or |EVI| > 0.03 shown:
| cell | ECON EVI [95%] | price | budget | availability |
|---|---|---|---|---|
| BASE HARD TRIAGE | 0.010 [0.003, 0.018] | 0 | 0.010 | 0 |
| BASE CARRY TRIAGE | 0.009 [0.003, 0.018] | 0 | 0.009 | 0 |
| S1 price × 2, RECALL | 0.062 [−0.035, 0.158] | 0.068 | 0.062 | 0 |
| **S2 inversion, TRIAGE** | **0.157 [0.133, 0.181]** | 0.177 | 0.028 | 0 |
| S6 budget × 0.5, RECALL | 0.166 [**0.023**, 0.292] | 0 | 0.166 | 0 |
| S5 intermittent, SPECIALIST | −0.565 [−0.688, −0.456] | 0 | 0 | −0.574 |
All other cells: |EVI| ≤ 0.03 and lb ≤ 0. Largest base-cell upper bound: 0.018.

**Environment decision (declared rule, declared seed): UNDETERMINED — borderline.** One cell (S2/TRIAGE) is clearly
relevant; the second needed for RELEVANT, S6/RECALL, has lb 0.023 vs τ = 0.03 (P1's independent bootstrap: 0.036).
Monte Carlo sensitivity (reported, not used): 2 of 4 other seeds give RELEVANT. Reading:
* base cells: the pointwise ECON 95% upper bounds are all ≤ 0.018 of the reference's value (not a simultaneous
  bound, and not a bound on optimal information value). This does not prove economic
  information is worthless in general, only that these reference modifications lose little in the base
  environment (reward counts payoffs only; price/budget matter only when the budget binds);
* economic information clearly changes reference decisions under a price inversion (S2/TRIAGE ≈ 16%) and probably
  under budget halving (S6/RECALL ≈ 17%, wide interval);
* **S5 validity defect:** the reference records one failed call as a permanent outage (reference.py, `down`),
  correct for S4's law and wrong for intermittent availability; the availability-blind version is 57% better in
  S5/SPECIALIST. The reference is a handicapped normaliser in intermittent-availability cells. Not repaired here.

**Brain use: UNDETERMINED under either reading.** Declared rule: NOT_INTERPRETED (environment not RELEVANT). If the
borderline cell is counted (RELEVANT), the relevant cells give G (mean perceiving brain − price-blind brain):
S2/TRIAGE −0.014 [−0.088, +0.049], S6/RECALL +0.083 [−0.004, +0.195] → neither FAILS_TO_USE (upper bounds > τ) nor
USES (no lower bound > 0). R = 3 cannot tell whether the brains use the information where it matters.

## 3. Consequences (declared rule: NOT_FEASIBLE → recommend REDESIGN or STOP; no registration)
1. H2a/H2b at Δ_min = 0.03 are not detectable within the envelope (≈ 2–8× the CPU at point estimates, more at the
   declared bound; the superiority rule is also capped at ≤ ≈ 50% at the boundary). Lowering power or raising Δ_min
   to fit the budget would be choosing margins to fit resources and is not done.
2. In the base environment the ECON ablation's pointwise upper bounds are ≤ 0.018, so the
   primary base-environment comparison is a weak test of economic perception; information matters in specific
   shifts (S2, plausibly S6).
3. A legitimate redesign would have to: fix the declaration defects (cell definition, claim-level and joint power,
   power/decision-rule compatibility); justify margins independently of these results; validate genuinely
   information-restricted controls and a reference that handles intermittent availability; make
   information-relevant conditions primary only on reference-based adequacy evidence obtained before any brain
   search (documented, independently reviewed, exploratory until a new protocol is frozen); and show affordable
   precision on fresh design-only evidence.

## 4. Corrections after review P1
* D-P1 (declaration deviation, coded before launch, not post-hoc): `analyze` pooled the three scenarios into 9
  cells; the declaration specifies 27 scenario-level cells. Re-analysed exactly as declared from the same raw files
  (`analysis-declared.json`); the pooled output (`analysis.json`) is kept for disclosure. Decision unchanged
  (UNDETERMINED), now reported as borderline with seed sensitivity.
* Removed overclaims ("perfect planner gains < 1%", "deficit not explained by missing information", "little to
  perceive"); EVI described as heuristic-modification effects; price-blind weakness at base stated.
* Corrected a false descriptive statement (CARRY E2 > E3).
* Variance-source claim weakened to "suggestive"; power/decision-rule incompatibility disclosed.
* After re-review P2 (t_d67d2cea, RESULTS_SOUND_WITH_CORRECTIONS, RECOMMENDATION: STOP): cost sentence split into
  H2-subset / complete-study / conservative figures; base bound qualified as pointwise; "≈ 50%" → "at most ≈ 50%".
  Mac (Python 3.9.6) and VPS (3.9.25) analyses agree except ≤ 3e-17 in seven MDE floats.
