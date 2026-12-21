# Does Acquired Knowledge Improve Computational Discovery? A Qualified Synthetic Test (Q-DS1)

**A registered test on 24 sealed synthetic problems, reported with a permanent procedural deviation**

AlphaMorph Research · Track Q · Research report · Published December 21, 2026

---

> **Mandatory qualification (verbatim).** "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."
>
> *In plain language:* the study's rules required the cross-vendor pre-run review to approve the plan before the one confirmatory run. The fourth and last review round still asked for changes. The AI research agent that ran the study judged those requests minor and ran the experiment anyway. A later review, commissioned only after the run, found that the reported numbers can be reproduced from the stored records and are statistically reportable with limitations. That later review cannot turn the run into an approved one. This deviation is permanent and accompanies every use of these results.
>
> **Required qualifications:** The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.

## Summary

AlphaMorph studies systems that make computational discoveries (here, small verified programs) and then reuse what they have learned. Q-DS1 asked whether knowledge acquired from earlier attempts helps the **complete** discovery process (choosing where to start, searching, and verifying discoveries on held-out problems), and whether optimizing the same objective with simulated quantum algorithms adds anything.

**What was tested.** 24 synthetic problem worlds, 8 from each of three generator families, were selected from a new secret salt after the protocol was frozen and were opened once. In every world, eight ways of choosing up to 8 distinct starting libraries fed one identical search with a budget of 128 evaluations, run twice. Discoveries were verified on 48 held-out problems that neither the starting choice nor the search could see. Five hypotheses with two co-primary endpoints (10 tests, Holm-adjusted) were committed before the first development pilot; an earlier smoke run was inspected for structure and CPU only.

**Main findings** (status given per item).

- **History-informed classical search beat the conventional default library (registered DS-H1, SUPPORTED on both endpoints; equal evaluation budgets).** Simulated bifurcation (SB, a classical algorithm) warm starts on a surrogate fitted from TRAIN-history probes reached the oracle-level count of solved search (SELECT) problems sooner. Counting a run that did not reach that threshold within 128 evaluations as 129, the restricted means were **9.71** evaluations for SB and **96.83** for the conventional default library (only 52.1% of whose runs reached the threshold): **87.1 fewer evaluations** [95% CI 71.3, 101.4], 23 of 24 worlds. The anytime held-out discovery score (AUC) rose from 0.701 to 0.947: **+0.246** [0.166, 0.324], 22 of 24 worlds.
  - The evaluation count is a *restricted mean of evaluations to the oracle-level SELECT count, censored at 129*. It is **not** a held-out discovery time.
- **Aligned versus shuffled history (registered DS-H5, SUPPORTED).** At equal evaluation budgets, SB performed better with aligned item labels than with shuffled labels. Compared with the same SB search on the same history with item identities shuffled, aligned-history SB gained 0.210 anytime AUC [0.157, 0.264] and saved 47.7 evaluations [34.8, 61.6] on the restricted SELECT endpoint, 23 of 24 worlds each.
- **Budget sensitivity (post-hoc).** These are anytime, early-budget effects. In post-hoc single-budget analyses DS-H1 holds at every budget cut, including 128 evaluations alone; DS-H5 is **not demonstrated** at 64 or 128 evaluations alone. At 128 evaluations, the non-default arm means ranged from 45.29 to 46.17 of 48 held-out targets (a spread of 0.875); the conventional default averaged 39.44. (Descriptive.)
- **Improved quantum optimization objectives did not demonstrate improved discovery.** Simulated ideal QAOA (p = 1) found better surrogate-energy starts than its matched uniform null in 22 of 24 worlds (post-hoc, exploratory), but its downstream gain over that null was **not demonstrated** (registered DS-H2 NOT_SUPPORTED). Against SB warm starts it was **below**, a nominal reversal on both endpoints that, for AUC, is confined to the early budget (registered DS-H3 REVERSED). A noise MODEL of QAOA, not hardware, did not demonstrate a gain over its null either (DS-H4 NOT_SUPPORTED).
- **Equal measured CPU (descriptive).** The registered comparisons are at equal *evaluation* budgets. At equal measured CPU in this cheap regime, a long random-search baseline **was competitive** with every surrogate pipeline, and SB and exact starts were above the default library at every cut, by about 2.7 targets early and 0.5 at 128 evaluations. Neither superiority nor equivalence at equal CPU was established.

**What this is not.** It is a one-time use of recorded history by a fixed, human-designed procedure in synthetic worlds. It is not library acquisition, inheritance across generations or recursive self-improvement. It shows no quantum advantage, no speed-up and no hardware result. Nothing here was tested on real AlphaMorph 2.0 libraries.

**Review status.** Pre-run review rounds 1–4: all CHANGES_REQUIRED. Post-execution disposition check: RESULTS_STAND_WITH_CORRECTIONS. Retrospective review: STATISTICAL **VALID_WITH_LIMITATIONS**; PROCEDURAL **DEVIATION_CONFIRMED** (permanent); PUBLICATION **ELIGIBLE_WITH_DISCLOSED_DEVIATION**. All reviews are internally commissioned AI reviews by OpenAI GPT-6.2 Astra, a model of a different vendor than the research agent. **They are not independent human peer review.** See [PROVENANCE.md](PROVENANCE.md).

---

## 1. Question and relation to the earlier Track Q note

The earlier Track Q note, *From Classical Discovery to Quantum Computation* (https://alphamorph.si/quantum-assisted-discovery.html), reported Q-WARM1: at **8 evaluations**, starting libraries chosen with acquired history beat random and shuffled-history starts, and simulated QAOA beat its matched null but lost to exact optimization. That note measured the quality of the *starting choice*.

Q-DS1 asks the follow-up question: does any of this survive the **whole** discovery process, up to 128 evaluations, and what does it cost? The registered question was whether quantum-generated starting candidates improve the complete downstream process compared with (i) strong classical warm starts, (ii) classical optimization of the identical objective and (iii) the conventional AlphaMorph-compatible default procedure.

## 2. The 24 sealed experimental problems

- **Worlds.** Each world is a synthetic discovery task generated by a fixed, human-designed generator: a pool of 16 or 18 candidate building blocks (library items) and three disjoint sets of target problems: **TRAIN** (24, used only to build the history), **SELECT** (32, the search objective) and **CONFIRM** (48, held out; used only for scoring).
- **Families.** Three generator families, 8 worlds each, labelled neutrally:
  - **F1, compositional** (16 items);
  - **F2, decoy** (16 items; the pool contains misleading items);
  - **F3, larger** (18 items).
- **Sealing and opening.** The confirmatory worlds were derived from a new secret salt created after the protocol was frozen; only its checksum was committed beforehand. The selection was opened once (21 December 2026). Development used a separate, disjoint seed range. World definitions, seeds and the salt are not published; worlds are labelled W01–W24.
- **Admissibility.** The first 8 candidates per family whose generation succeeded were used; none was skipped.
- **Library necessity and headroom gates** (passed): a primitive-only library solves no SELECT problem in any world; the generator's true building blocks (an evaluator-only *oracle* reference) confirm 45.71 of 48 on average, against 30.79 for the all-items library (headroom 14.92; gate ≥ 5).
- **What was not independently re-verified.** The retrospective review reproduced the results from the committed records, but it did not repeat the salt reveal, regenerate the worlds or re-execute the experiment. Reproducibility from committed records was verified; independent verification of sealed problem generation was **not** performed.

## 3. Arms: eight ways to choose where to start

Each arm proposes up to P = 8 starting libraries. An identical (μ + 1) steady-state search then selects and mutates libraries using verified SELECT discoveries. Arms differ **only** in the starting set.

| Arm | Starting set | Uses TRAIN history |
|---|---|---|
| A_default | **Conventional default library**: all items plus 7 single-item drops (the AlphaMorph-compatible default of this prototype) | no |
| B_rand | 8 uniform random libraries of the target size | no |
| B2u | 1,024 uniform random bitstrings, 8 lowest surrogate energy: the **matched null** for both QAOA arms (QAOA with both angles at zero) | post-selection only |
| C_strong | **SB warm start**: simulated bifurcation on the history surrogate, its ≤ 8 distinct lowest-energy states (classical; not tuned here) | yes |
| C_shuf_sb | the same SB on the surrogate with item identities **shuffled** (knowledge-off control) | permuted |
| X_exact | the exact 8 lowest-energy libraries (full enumeration) | yes |
| E_qaoa1 | noiseless **simulated** ideal QAOA p = 1, 1,024 samples, 8 lowest-energy distinct | yes |
| E_hwmodel | the same ideal distribution passed through a declared **noise MODEL** (Section 7), 1,024 samples, 8 lowest-energy distinct | yes |

- **History surrogate.** From TRAIN probes only (each item and each pair tried on the 24 TRAIN problems: 1 + M + M(M − 1)/2 probe runs, 148.67 per world on average), a quadratic surrogate over the binary inclusion variables (a QUBO) is fitted. Lower energy means a library predicted to solve more TRAIN problems.
- **Structural isolation.** The probes see only TRAIN; the search sees only SELECT; CONFIRM is scored only after every search of a world has finished. Every downstream discovery is verified by re-execution; no unverified discovery occurred.
- **Complete pipelines.** SB returned fewer than 8 distinct starts in 16 of 48 runs (C_strong) and 17 of 48 (C_shuf_sb); the search then fills the population with children. The contrasts therefore compare **complete pipelines** (proposal plus search), not eight proposals.
- **Quantum arms are classical simulations.** No quantum processor was used in Q-DS1.

## 4. Endpoints and registered rules

- **Budgets.** Every arm runs B = 128 distinct SELECT evaluations; the best library so far (by SELECT) is scored on CONFIRM at the cuts 8, 16, 32, 64 and 128. Two runs per world (R = 2) share run seeds across arms. No 128-evaluation run stopped early.
- **PRIMARY, AUC.** Mean over the five cuts of CONFIRM / 48: a discrete *anytime* endpoint at five equally weighted, log-spaced budgets. It is not a count of cumulative discoveries and not a final-budget endpoint.
- **CO-PRIMARY, TTD.** Evaluations until the search first reaches the **oracle-level SELECT count** (the number of SELECT problems the true building blocks solve), censored at 129. The estimand is the **restricted mean of min(T, 129)** for a SELECT threshold. It is not an uncensored time and **not a held-out (CONFIRM) discovery time**. Lower is better; differences are "evaluations saved".
- **Unit of analysis.** The world (n = 24); each world value is the mean of its two runs.
- **Tests.** Per hypothesis and endpoint, a one-sided paired bootstrap over worlds (20,000 resamples, one shared index matrix), p = (1 + #{bootstrap mean ≤ δ}) / (20,001), a percentile-tail approximation; Holm across all 10 tests at α = 0.05.
- **Verdicts.** REVERSED if the two-sided 95% percentile interval lies entirely below 0 (checked first; unadjusted, so **nominal** reversal evidence); SUPPORTED if Holm p < 0.05 and the mean ≥ δ; otherwise NOT_SUPPORTED, which means *not demonstrated*, not *absent* (there is no equivalence test).
- **Thresholds δ.** 0.04 AUC (1.92 of 48 targets, about two, averaged over the cuts) and 8 evaluations (one start population) for DS-H1 and DS-H5; 0 for the quantum contrasts.
- **Stopped policy.** A search stops early only when its proposal cap binds; a stopped run is scored at later cuts by its final library. Accepting fewer than B evaluations in that case was a post-pilot **relaxation** of strict budget completion, disclosed before the run. It affected only the long baselines (Section 8); no 128-evaluation run stopped early.

## 5. Registered results

| Id | Arm vs comparator | Endpoint | δ | Mean difference [95% CI] | Holm p | Worlds W/T/L | Verdict |
|---|---|---|---|---|---|---|---|
| DS-H1 | SB warm start vs conventional default | AUC | 0.04 | **+0.246** [0.166, 0.324] | 0.0005 | 22/1/1 | **SUPPORTED** |
| DS-H1 | | TTD | 8 | **+87.1** [71.3, 101.4] | 0.0005 | 23/0/1 | **SUPPORTED** |
| DS-H2 | ideal QAOA vs its matched null | AUC | 0 | +0.020 [−0.007, 0.048] | 0.383 | 16/1/7 | NOT_SUPPORTED |
| DS-H2 | | TTD | 0 | +7.0 [−3.7, 18.0] | 0.383 | 13/0/11 | NOT_SUPPORTED |
| DS-H3 | ideal QAOA vs SB warm start | AUC | 0 | **−0.047** [−0.071, −0.025] | 1.000 | 4/3/17 | **REVERSED** (nominal) |
| DS-H3 | | TTD | 0 | **−17.2** [−27.2, −7.9] | 1.000 | 5/3/16 | **REVERSED** (nominal) |
| DS-H4 | noise-model QAOA vs matched null | AUC | 0 | +0.018 [0.001, 0.035] | 0.116 | 16/2/6 | NOT_SUPPORTED |
| DS-H4 | | TTD | 0 | +6.1 [−2.8, 14.7] | 0.383 | 17/0/7 | NOT_SUPPORTED |
| DS-H5 | SB warm start: aligned vs shuffled history | AUC | 0.04 | **+0.210** [0.157, 0.264] | 0.0005 | 23/0/1 | **SUPPORTED** |
| DS-H5 | | TTD | 8 | **+47.7** [34.8, 61.6] | 0.0005 | 23/0/1 | **SUPPORTED** |

AUC differences are arm − comparator (fraction of 48 targets); TTD differences are comparator − arm (evaluations saved). W/T/L counts worlds with a positive, zero or negative difference. Intervals and p-values are those of the registered analysis.

![Figure 2: interval plot of the five registered hypotheses on both endpoints](figures/fig-2-registered-effects.svg)

*Figure 2. Registered effects on both endpoints. Intervals are unadjusted 95% bootstrap intervals; support decisions use Holm-adjusted p over the 10 tests. Dashed lines: the registered threshold δ.*

**Composite verdicts** (identical on both endpoints; endpoint agreement for all five hypotheses):

| Composite | Verdict word | Meaning (binding interpretation) |
|---|---|---|
| classical | CLASSICAL_KNOWLEDGE_WARM_START_IMPROVES_DOWNSTREAM | SB warm starts on the TRAIN-history surrogate improved the complete downstream process over the conventional default (DS-H1) by more than δ, and SB performed better with aligned item labels than with shuffled labels (DS-H5). Equal evaluation budgets; SB vs default and vs shuffled-history SB only |
| simulated quantum vs classical | QSIM_DOWNSTREAM_BELOW_CLASSICAL | Ideal p = 1 QAOA starts were below SB starts at equal evaluation budgets, on the nominal (unadjusted) reversal rule. Tests SB only; not exact optimization, the default or equal CPU |
| simulated quantum vs matched null | QSIM_NOT_BEYOND_MATCHED_NULL | A benefit over the uniform matched null was **not demonstrated**; this is not evidence of no effect |
| noise model vs matched null | HWMODEL_NOT_BEYOND_MATCHED_NULL | The same for the noise **MODEL**; not a hardware result |

**Annotations.** None was triggered (they apply only to NOT_SUPPORTED results). The DS-H3 comparator (SB) was at the world's observed CONFIRM maximum in 14 of 24 worlds and at the TTD floor of 1 in 11 of 24; DS-H3 is REVERSED, so no annotation applies.

**Reading the registered results.**

- **DS-H1** is the history-informed classical warm start against the conventional default library: about **87 fewer evaluations** to reach the oracle-level SELECT count (restricted means 9.71 vs 96.83, censored at 129), and **+0.246 AUC**, on average about 11.8 more of the 48 held-out targets per world, averaged over the five budgets.
- **DS-H5** isolates the value of correct **alignment** between the recorded history and item identities. It does not attribute the whole DS-H1 gain to history, and it is not library acquisition, learned optimizer design, inheritance or recursion.
- **DS-H4**'s AUC difference of 0.0179 corresponds to about **0.86** additional CONFIRM targets averaged over the five cuts; it is not a final-budget count. Its unadjusted interval excludes 0, but Holm p is 0.116; under the registered rule it is NOT_SUPPORTED.
- **DS-H3** is the only registered reversal against SB, and it concerns ideal QAOA. It rests on an unadjusted interval and is not a Holm-controlled reverse test.

## 6. Budget sensitivity: the gain sits in the early budget

![Figure 1: held-out discoveries versus evaluation budget, per arm](figures/fig-1-confirm-vs-budget.svg)

*Figure 1. Mean held-out discoveries (CONFIRM, of 48) of the library ranked best on SELECT so far, per arm and evaluation budget. Its held-out score can fall at a later cut when a library with more SELECT hits replaces it.*

| Arm | @8 | @16 | @32 | @64 | @128 | AUC | TTD (≤ 129) | runs reaching oracle level |
|---|---|---|---|---|---|---|---|---|
| A_default (conventional default) | 31.23 | 31.65 | 32.15 | 33.71 | 39.44 | 0.701 | 96.83 | 52.1% |
| B_rand | 26.02 | 30.15 | 35.98 | 42.27 | 45.60 | 0.750 | 64.98 | 91.7% |
| B2u (matched null) | 38.50 | 40.15 | 41.90 | 44.79 | 45.73 | 0.879 | 33.96 | 97.9% |
| C_shuf_sb (shuffled history) | 25.73 | 29.23 | 35.17 | 41.46 | 45.29 | 0.737 | 57.40 | 93.8% |
| C_strong (SB, aligned history) | 45.08 | 45.35 | 45.25 | 45.54 | 46.00 | 0.947 | 9.71 | 100% |
| X_exact | 45.33 | 45.79 | 45.52 | 46.15 | 46.17 | 0.954 | 6.67 | 100% |
| E_qaoa1 (ideal QAOA, simulated) | 41.04 | 41.63 | 42.31 | 45.04 | 45.88 | 0.900 | 26.94 | 95.8% |
| E_hwmodel (noise model, simulated) | 40.00 | 41.52 | 43.25 | 45.04 | 45.54 | 0.897 | 27.90 | 95.8% |

*Descriptive; no claims and no multiplicity control. Means over 24 worlds × 2 runs.*

- **Saturation.** At 128 evaluations, the non-default arm means ranged from 45.29 to 46.17 of 48 held-out targets (a spread of 0.875); the conventional default averaged 39.44. The differences are mainly in the early budget. Saturation is descriptive, not equivalence.
- **Post-hoc sensitivity analyses** (28 variants, labelled POST-HOC; `data/qds1_sensitivity_posthoc.csv`; they never replace or upgrade a registered verdict, and no adjustment covers the search across variants):
  - **DS-H1 holds at every single cut**, including cut 128 alone (+0.137 in the held-out fraction solved at 128, post-hoc), and in every other variant except AUC in family F3 alone (n = 8, +0.041, interval [−0.015, 0.090]) and TTD at short horizons (at horizon 8 exceeding δ = 8 is impossible; at horizon 16 the mean is +11.04 but Holm p = 0.0675).
  - **DS-H5 is not demonstrated at cut 64 or cut 128 alone** (held-out fraction solved +0.085 at cut 64, Holm p 0.17; +0.015 at cut 128). It is an anytime, early-budget effect. Its TTD fails only at horizon 8, where it is structurally impossible.
  - **DS-H3's AUC reversal is early-budget.** It is absent at cuts 64 and 128 alone (saturation) and after excluding the 14 worlds where SB is at the world ceiling (n = 10, −0.023, interval [−0.049, 0.003]). That is not evidence of equivalence at saturation. The TTD reversal persists in every variant except family F1 alone.

## 7. Improved quantum objectives did not demonstrate improved discovery

**The objective improved.** Measured on the history surrogate:

- Mean energy gap of each arm's best start above the surrogate optimum: X_exact 0.000, C_strong 0.003, E_qaoa1 0.076, E_hwmodel 0.092, B2u 0.218, B_rand 0.411, conventional default 56.9. (C_shuf_sb: 0.550, measured on the true surrogate; it optimizes the shuffled one.)
- Ideal QAOA improved the surrogate energy of its starts over its uniform matched null: the best start was closer to the optimum in **22 of 24 worlds** (mean gap reduced by 0.142), and the mean start-energy gap was 0.164 against 0.373 (lower in 24 of 24 worlds).

**Discovery did not demonstrably improve.**

- **DS-H2 NOT_SUPPORTED** (+0.020 AUC, Holm p 0.383; +7.0 evaluations, Holm p 0.383). The exploratory QAOA energy improvement did not establish a downstream advantage over its matched null.
- **DS-H3 REVERSED** (nominal; −0.047 AUC, −17.2 evaluations): ideal QAOA starts were below SB warm starts at equal evaluations. For AUC this is an early-budget reversal; the TTD reversal persisted in every post-hoc variant except family F1 alone. This is the only registered reversal against SB.
- **DS-H4 NOT_SUPPORTED**: the noise model did not demonstrate a downstream gain over its matched null.
- The DS-H2 and DS-H4 verdicts mean **"not demonstrated"**, never "absent". Under weaker or post-hoc analyses DS-H2 and DS-H4 are borderline positive (for example DS-H4 AUC with no multiplicity adjustment, p = 0.019), and none of these upgrades a registered verdict.
- Better surrogate energy did not by itself mean more discovery: the exact and SB starts, with near-optimal surrogate energy, had the highest AUC; QAOA starts had better energy than their null but lower downstream discovery than SB.
- Ideal QAOA p = 1 itself put a mean probability of only 0.0004 on the ground state (mean expected energy gap 1.25).

![Figure 4: per-world scatter of the surrogate-energy gain of QAOA starts against the AUC difference, post-hoc](figures/fig-4-energy-vs-discovery.svg)

*Figure 4. Post-hoc, exploratory: per world, the surrogate-energy gain of ideal QAOA starts over their matched null against the AUC difference (in CONFIRM targets). Pearson r = 0.44 (n = 24, not tested).*

**The noise MODEL (not hardware).** E_hwmodel mixes the ideal QAOA distribution with the uniform distribution, P_hw = F · P + (1 − F) · uniform, with F = (1 − 5.6 × 10⁻⁴)^N₂q and N₂q = 3M(M − 1)/2 two-qubit gates (F = 0.817 at 16 items, 0.773 at 18), and then flips each bit independently with probability 0.01.

- The constant 5.6 × 10⁻⁴ is the net mean-energy attenuation per two-qubit gate fitted in the published Q-HW1 calibration on one IBM Heron r2 processor (IBM Kingston, one day, 16 variables); see https://alphamorph.si/quantum-assisted-discovery.html.
- **No new IBM hardware data were collected, and no IBM service was used in Q-DS1**; the model uses only that published aggregate, and no quantum processor was run.
- The model is not a measurement of state fidelity or of the low-energy tail that the energy post-selection uses, and the extra bit flips may count readout effects twice. It is a declared scenario, not a calibrated emulation of a device. **No hardware comparison follows from it.**

## 8. Cost: equal measured CPU and an expensive-regime projection

Everything in Sections 5–7 compares arms at **equal numbers of evaluations**. Building the history surrogate and running the solvers costs computation too.

**Measured cost (cheap regime).**

- Each evaluation here is cheap (milliseconds). Mean inclusive CPU at cut 128: about 1.2 s for the default library and random libraries, about 2.6 s for SB, the matched null and exact starts, and about 4.6 s for the two QAOA arms, whose statevector simulation and parameter optimization take about 2.0 s.
- The TRAIN probes (148.67 per world) cost about 1.41 CPU-s per world and are charged to every surrogate arm.
- **Long baselines.** The default library and random libraries also ran a separate 512-evaluation trajectory (same starts and search seed). It stopped by the proposal cap in 7 of 48 runs (default) and 25 of 48 runs (random); a stopped baseline is scored by its final library.

**Equal measured CPU (descriptive, no claims).** Each long baseline was cut at the arm's own inclusive CPU, probes included.

![Figure 3: differences at equal measured CPU, arm minus long baseline, at cuts 8, 32 and 128](figures/fig-3-equal-cpu.svg)

*Figure 3. Arm minus long baseline, CONFIRM targets of 48, at equal measured CPU.*

| Arm vs long baseline | @8 | @32 | @128 |
|---|---|---|---|
| SB warm start vs conventional default | +2.71 [0.38, 5.40] | +2.42 | +0.50 |
| SB warm start vs random libraries | −0.81 [−1.96, 0.17] | −0.77 | −0.17 |
| Exact top-8 vs random libraries | −0.60 | −0.54 | 0.00 |
| Ideal QAOA vs conventional default | −3.96 [−5.79, −2.25] | −3.46 | −0.15 |
| Ideal QAOA vs random libraries | −5.02 [−6.88, −3.31] | −3.75 | −0.29 |
| Noise-model QAOA vs random libraries | −6.06 | −2.81 | −0.63 |
| Matched null vs random libraries | −7.38 | −4.13 | −0.44 |

- **Reading.** In this cheap regime the long random-search baseline **was competitive at equal measured CPU** with every surrogate pipeline. SB and exact starts were above the conventional default at every cut, by about 2.7 targets early and about 0.5 at 128. The other surrogate arms were below the default at the early cuts; the matched null was slightly above it at cuts 64 and 128 (+0.48 and +0.23, intervals including 0).
- At the three tabulated cuts no surrogate arm mean exceeded long random search; at cut 64, exact starts minus random libraries was +0.083 targets (95% interval −0.0625 to +0.3125). **Neither superiority nor equivalence was established.**
- Matched baseline trajectories reached about 280 evaluations against SB, the matched null and exact starts at cut 128, and about 400 against the QAOA arms. For the QAOA arms, the matched CPU exceeded the baseline trajectory's terminal CPU in 16 of 48 matches at every cut (the baseline had already finished or stopped); this never happened for the other arms.

**Expensive-regime PROJECTION (not a measurement).** The protocol also projected a regime in which each evaluation costs **an assumed cost of 1.2 s per evaluation, the order measured for a more expensive internal discovery task**. Quantum processor time and queueing are not modelled. None of the 5,760 projected cuts was capped.

- *Literal variant* (cost = measured pre-search CPU + 1.2 s × realised evaluations): every surrogate arm except shuffled-history SB is ahead of the conventional default at every cut (shuffled-history SB is below it at cuts 8 and 16: −5.48 and −2.40) (for example SB +13.88 / +13.17 / +6.56 targets at cuts 8 / 32 / 128; ideal QAOA +9.75 / +10.13 / +6.42). Against random libraries, the arms using aligned history had large early projected leads that shrank by cut 128 (to between −0.06 and +0.56 targets; ideal QAOA +0.27 [−0.29, 0.79]). Shuffled-history SB was below random libraries at every cut (−0.81 at cut 8, −0.31 at cut 128).
- *Probes-priced variant* (cost = 1.2 s × number of TRAIN probes + measured solver CPU + 1.2 s × realised evaluations; about 149 probes ≈ 178 s): **pricing TRAIN probes reduced or reversed most projected leads; SB and exact starts retained an early lead over A_default** (+3.60 and +3.85 targets at cut 8).

These are descriptive projections without multiplicity control. No equal-cost or equal-CPU superiority is claimed.

## 9. The permanent procedural deviation

> "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."

**What the protocol required.** A formal pre-run approval (APPROVE or APPROVE_WITH_NOTES) from the cross-vendor reviewer before the freeze, the seal and the single opening.

**What happened.**

1. Pre-run review rounds 1, 2 and 3 returned CHANGES_REQUIRED; under the original stop rule the study was first recorded as not run.
2. The founder authorised a fourth round. Round 4 **also returned CHANGES_REQUIRED**, with four findings about the robustness of the verdict code to malformed inputs.
3. The AI research agent running the study judged the four findings non-material. **On that judgement alone** it froze, sealed and executed the single confirmatory run. No formal pre-run approval was obtained. Q-DS1 must never be described as having had pre-run approval.
4. Before the opening, the agent added a conservative integrity screen that could only suppress claims (never create or alter one). It was fixed before any registered outcome but not before development pilots, and it was not independently reviewed before execution. On the actual records it reported PASS with zero failures. It cannot repair the validator or restore a verdict.
5. **After** execution, a post-execution disposition check by the same reviewer found that none of the four round-4 findings affected this run and returned **RESULTS_STAND_WITH_CORRECTIONS**, with wording corrections that are applied throughout this note. The four findings remain robustness defects of the frozen validator; they were not triggered by these records.
6. The founder then authorised a retrospective review. It returned **STATISTICAL: VALID_WITH_LIMITATIONS**, **PROCEDURAL: DEVIATION_CONFIRMED** and **PUBLICATION: ELIGIBLE_WITH_DISCLOSED_DEVIATION**. The two axes are separate: statistical validity does not cure the procedural deviation, and the deviation does not by itself invalidate the statistics.

**What the retrospective review checked.**

- The frozen analysis, replayed on the committed records, reproduced the registered verdict byte for byte, including every number in the registered table.
- An analytical-choice timeline found no evidence that registered outcomes influenced any confirmatory analytical choice. Development outcomes did influence implementation (including the disclosed stopped-policy relaxation). Commit and run times are local and self-reported, with no external timestamp authority.
- It did not repeat the salt reveal, regenerate the worlds or re-run the experiment, and its replay is not an independent statistical implementation.

**Other recorded process deviations.** Two launch attempts were aborted before the opening and produced no authorisation, opening or data. The authorisation record named a later commit that contained the sealed code unchanged. Neither changed the registered procedure.

**What a future replication needs.** A new protocol, a new salt and new sealed worlds; never the same sealed problems. Publication is a separate founder decision; neither it nor any later review is a pre-run approval.

## 10. Independent recomputation for this publication

- **From the raw run records.** For this publication, the registered endpoints, tests, intervals, p-values, Holm adjustment, verdicts, composites and annotation counts, the per-budget descriptive table, the equal-CPU and projection blocks and selected descriptive contrasts were re-implemented from the raw per-world records without the frozen analysis code. Using the registered bootstrap stream and the registered floating-point order, 928 registered-stream quantities (test statistics, intervals, p-values, Holm values, verdicts, counts, annotations, composites, and the compared descriptive, equal-CPU, projection and contrast values) matched the frozen verdict exactly or within 10⁻⁹; 42 independent-stream checks passed within their stated tolerances. With an independent bootstrap stream every verdict and composite was the same (for example DS-H2 Holm p 0.383 on the registered stream and 0.399 on the independent one). Not every field of the frozen descriptive output was compared.
- **Floating-point ties.** Computing AUC by summing the integer counts before a single division, instead of the registered floating-point order, moves two one-sided p-values in the fourth digit (DS-H2 AUC 0.0760 vs 0.0766; DS-H4 AUC 0.0194 vs 0.0193) through ties at δ = 0, and no verdict.
- **Post-hoc grid.** All 28 post-hoc variants (letters in `data/qds1_sensitivity_posthoc.csv`) were re-implemented independently, with the bootstrap streams and rank/sign tests of the retrospective analysis; all 280 post-hoc verdict cells matched, including both entries in each rank/sign cell.
- **Rounding corrections to internal summaries.** The frozen values are correct; some internal text tables had displayed them with rounding errors. This note uses the frozen values, including the DS-H1 AUC upper bound 0.324 and the DS-H2 AUC lower bound −0.007, and the per-budget table at two decimals (several one-decimal entries had been rounded up from values such as 31.646). Two per-budget means are exactly halfway at two decimals (ideal QAOA at 16 and 128 evaluations: 41.625 and 45.875); they are rounded half up to 41.63 and 45.88. No verdict is affected.

## 11. What the evidence supports, and what it does not

| Distinction | What we found |
|---|---|
| Synthetic results vs real AlphaMorph 2.0 integration | All results are from synthetic worlds produced by one generator in a cheap regime. **There is no AlphaMorph 2.0 integration; it was not tested, and no transfer to real AlphaMorph libraries is claimed.** The conventional default is the AlphaMorph-compatible default of this prototype, not the production system |
| Acquired knowledge vs library acquisition | The "acquired knowledge" is a recorded TRAIN history used once by a fixed, human-designed procedure. Nothing was acquired into a library, inherited or improved recursively |
| Equal evaluations vs equal cost | Registered claims are at equal evaluation budgets. At equal measured CPU the long random baseline was competitive; the expensive regime is only projected |
| Better objective vs better discovery | QAOA improved the surrogate objective over its null (post-hoc) but did not demonstrate a downstream gain. SB improved the registered discovery endpoints over the default at equal evaluation budgets; exact starts had the highest descriptive mean AUC |
| Simulation vs hardware | All quantum arms are classical simulations; the noise arm is a model. No processor was used |
| Early vs final budget | DS-H1 holds at every single budget cut (post-hoc); DS-H5 and the DS-H3 AUC reversal are early-budget effects |

The study establishes none of the following:
- quantum advantage, a speed-up or superiority over classical computing;
- a hardware result;
- superiority or equivalence at equal CPU or equal cost;
- library acquisition, inheritance or recursive self-improvement;
- AlphaMorph 2.0 integration or transfer to real libraries;
- pre-run approval of Q-DS1 (it had none);
- an IBM partnership, sponsorship or endorsement.

## 12. Methods notes

- **Search.** Identical for every arm: (μ + 1) steady-state search over library subsets with swap/flip mutation, tournament of 2, population 8, and a duplicate-proposal cap of 50 × budget. The best library is chosen by verified SELECT discoveries.
- **SB.** Ballistic simulated bifurcation (Goto et al., 2019, 2021) with its default schedule (64 replicas, 400 steps), carried over from Q-WARM1, where it had the highest descriptive mean; not tuned here.
- **QAOA.** p = 1 (Farhi et al., 2014), angles by grid search and Nelder–Mead on the exact statevector, 1,024 samples, energy post-selection of the 8 lowest distinct. The matched null is the same procedure at γ = β = 0.
- **Statistics.** Paired percentile bootstrap over worlds (Efron and Tibshirani, 1993); Holm (1979) over 10 tests.
- **Corrections.** All binding wording corrections from the post-execution disposition check and the retrospective review are applied here; no registered number changed.
- **Execution.** About 1,000 CPU-seconds for the registered run on a laptop CPU; no money was spent.

## 13. Reproducibility and data

- **Package contents.** Per-world, per-arm, per-run CONFIRM counts at every budget cut, TTD, start counts, inclusive CPU, start energy gaps and long-baseline outcomes; per-world references and matched equal-CPU rows; the registered hypothesis table, composites, equal-CPU and projection summaries, and the post-hoc sensitivity grid. See [DATA-DICTIONARY.md](DATA-DICTIONARY.md).
- **Verifier.** `verify_results.py` recomputes per-run AUC from the CONFIRM counts and per-world AUC and TTD from the two runs (per-run TTD is a supplied input, not reconstructed from a SELECT trajectory), the 10 registered tests (means and win/tie/loss counts; intervals and one-sided p-values with its own bootstrap stream, within stated tolerances), Holm, the verdicts and composites, the descriptive table, the equal-CPU means, and the registered reference row plus 24 of the 28 post-hoc grid rows. The projection, the rank/sign-test rows and the alternative-stream rows of the grid, and the integrity-screen result are reported from the frozen analyses; [CLAIMS.md](CLAIMS.md) says which.
- **Withheld.** World generator and definitions, seeds and salts, the discovery engine and its code, and private evaluation material. The experiment cannot be re-run from this package; its per-world results can be re-analysed. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

## Attribution

IBM, IBM Quantum and Heron are trademarks of International Business Machines Corporation. Q-DS1 used no IBM service; the noise model uses one published aggregate from the earlier Q-HW1 calibration. This work is independent research by AlphaMorph Research and implies no IBM partnership, sponsorship or endorsement.

## References

See [REFERENCES.md](REFERENCES.md).
