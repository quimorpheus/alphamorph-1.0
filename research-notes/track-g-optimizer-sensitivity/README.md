# Before Recursive Self-Improvement: Does the Optimizer Actually Matter?

*AlphaMorph Research · Track G · Interim research update — exploratory results on development data*

Published December 11, 2026. Text, aggregate results and figures: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

This update continues the Track G report of December 8, 2026, [*Making better optimizers: what recursive feedback did and did not add*](https://alphamorph.si/track-g.html). That report found a working recursive loop, a narrow transfer signal for one acquired operator, and no established added value from recursive feedback. Its numbers are not restated here.

The next question was whether a recursion experiment could be informative at all. Before asking whether an improver gets better when it improves itself, two things have to be true. Changing the improver must change what it produces, and there must be room above the current improver that some method can reach. This update reports six exploratory studies that tested these prerequisites: **G-CTSQ-T1, G-CTSQ-H1, G-CTSQ-X1, G-CMALES1, G-PROPOSE1** (stages S0–S4) and **G-PROPOSE3** (stage H, a retraction, and stage HR).

All results are exploratory and use development data. They are interim. **No recursive advantage, generalization or equivalence is claimed.**

## Findings at a glance

| Study | Question | Finding | Class |
|---|---|---|---|
| G-CTSQ-T1 | Do acquired successor-makers beat the inherited one? | Yes on poor targets, in 4/4 lineages (repair of poor optimizers). Near-competent targets: no arm was shown to exceed the reference, and equivalence was not shown either. Recursion was exercised but its effect is inconclusive. | positive-scoped; inconclusive |
| G-CTSQ-H1 | Is there headroom near competence? | No confirmed headroom from CMA-ES at comparable or equal 8× budget. The development pick shrank from +0.97 to +0.02 on fresh data. | inconclusive; negative (selection carry-over) |
| G-CTSQ-X1 | Do other measurement conditions create headroom? | The best-measured condition shows no headroom. A second condition shows headroom only with 8× more conventional search. Meta-search over the maker's own parameters found no improvement. | negative; conditional |
| G-CMALES1 | Does a stronger optimizer class make the maker matter? | Its learned adjustments change ordinary competence, but successor quality is not detectably maker-dependent. No headroom; selection at chance. | inconclusive; negative |
| G-PROPOSE1 | Does proposal content matter, and does acquired content transfer? | Content matters strongly. Acquired proposers beat the incumbent on fresh truth tasks, but not a cost-matched conventional search. | positive-scoped; negative (attribution) |
| G-PROPOSE3 | Is there headroom above a strong fixed search configuration? | Yes, on fresh development tasks, but it reduces to a better *fixed* configuration. An earlier internal "false-match" claim is retracted. | positive-scoped (conventional); retraction |

## Why sensitivity and headroom come first

A recursion test compares two loops. In one, an improver is replaced by its own improved successor. In the other, it stays fixed. A difference can only be read as an effect of recursion if three conditions hold.

1. **Optimizer sensitivity.** Different improvers ("makers") must produce measurably different successors, and the instrument must detect a deliberately degraded maker. If successor quality does not depend on the maker, replacing the maker cannot change the outcome. A null result would then say nothing about recursion.
2. **Measurable headroom.** Some method must be able to produce better successors than the incumbent maker. Strong conventional search at a matched budget is the natural probe. Without headroom, both loops sit on the same plateau and there is nothing to acquire.
3. **A selection signal that discriminates.** The gate that accepts or rejects candidate successors must do better than chance. Otherwise accepted changes are mostly noise.

A fourth requirement concerns attribution. **Matched conventional controls** at equal cost are needed before any gain is credited to acquired knowledge. A gain over the starting point is not enough: conventional search, a constant configuration change, or simply spending more compute may produce the same gain.

## Setting and measurement

**Optimizer studies (G-CTSQ-T1, -H1, -X1, G-CMALES1).** A *maker* is an optimizer that searches over the parameters of another optimizer, the *target*, and returns a *successor*. Successor quality is measured by running the successor on fresh benchmark optimization tasks. The measure is based on terminal optimality gaps on a normalized log10 scale, where smaller gaps are better. The *signed successor gain* is the successor's quality minus the target's quality, so positive values are better. Reported contrasts are differences in signed gain between two makers on the same paired blocks; positive values favour the first-named maker. The units are the same family (normalized log10 gaps) as the December 8 report, but the evaluation harness differs, so values are not directly comparable across the two reports.

Targets come in two kinds. *Poor* targets are randomly initialised optimizer parameter vectors. *Near-competent* targets are the reference optimizer with added parameter noise. A *block* is one fresh target with its own evaluation draws. The unit of analysis is the paired block, or the lineage in G-CTSQ-T1. A difference counts as "confirmed" only when both reported intervals exclude 0. In G-CTSQ-T1 these are a hierarchical bootstrap over lineages and blocks plus a t(3) interval over lineages; elsewhere they are a block bootstrap plus a t interval.

Arms are given neutral experimental labels with functional descriptions; their implementations are not published.

- **R**: the inherited learned optimizer, used as the reference maker.
- **Arm S**: acquisition that selects candidate makers by their ordinary optimization performance; the proposing maker stays fixed.
- **Arm Q**: acquisition that selects candidate makers by a transfer-aware successor-quality objective; the proposing maker stays fixed.
- **Arm QR**: as Arm Q, but every accepted maker becomes the proposer for later search (recursive proposer replacement).
- **CMA-ES**: the conventional covariance-matrix-adaptation evolution strategy, used as maker-independent search at a comparable or an 8× larger evaluation budget.
- **Class H (hybrid optimizer class)**: a stronger optimizer class that combines a conventional evolution-strategy core with learned adjustments.

**Program-synthesis studies (G-PROPOSE1, G-PROPOSE3).** These studies use a program-synthesis search substrate with a fixed enumerator. Its implementation is held and described here only generically. A task is solved when the search finds a program that reproduces the task's target. The metric is tasks solved out of N. A *net* contrast counts tasks solved by one arm but not the other, minus the reverse. Tests are exact one-sided sign tests on these discordant tasks.

## 1. G-CTSQ-T1: reproducible repair, not improvement near competence

Each arm had 4 independent lineages. Each lineage started from a different, freshly sampled degraded maker, and lineages were paired across arms. Acquisition mixed poor and near-competent targets. The protocol was frozen before any final data. The final evaluation used 48 fresh blocks per stratum, which never fed back into selection ([Figure 1](figures/fig-1.svg)).

**Poor targets.**
- Arm Q beat R by **+0.603** (hierarchical 95% interval +0.365 to +0.857; t interval +0.537 to +0.669), in 4/4 lineages.
- Arm QR beat R by **+0.559** (+0.251 to +0.859), in 4/4 lineages.
- Arm S is **inconclusive** at +0.496. Its hierarchical interval (+0.093 to +0.876) excludes 0, but its t interval (−0.102 to +1.094) does not; 3/4 lineages beat the reference.

**Near-competent targets.**
- Arm Q: −0.033 (−0.197 to +0.134).
- Arm QR: +0.061 (−0.103 to +0.238).
- Arm S: +0.019 (−0.121 to +0.165).

No arm was shown to exceed R. Equivalence was not shown either: no interval lies inside the declared ±0.1 margin.

**Repair of each arm's own start.** Every arm improved on its own degraded starting maker, in 4/4 lineages and on both strata: +0.92 to +1.03 on poor targets and +0.35 to +0.45 on near-competent ones.

**Successor-quality versus competence-based selection** is inconclusive on both strata: +0.107 on poor targets and −0.052 on near-competent ones.

**Recursion** (Arm QR − Arm Q) was exercised in 4/4 lineages and is inconclusive on both strata:
- poor targets: −0.044 (−0.311 to +0.193);
- near-competent targets: +0.094 (−0.039 to +0.228). The point estimate is positive in 4/4 lineages, but both intervals include 0.

**Category.** Reproducible repair of poor optimizers only, with no demonstrated benefit on near-competent targets and no evidence for recursion. Repair is a weak test: every arm, including competence-based selection, repaired its own start. The informative regime is near competence, and there no arm separated from the reference.

## 2. G-CTSQ-H1: is there headroom near competence?

This study asked whether existing maker-independent searches could produce better successors from near-competent targets than the reference maker R. Candidate CMA-ES and SimpleES configurations were screened on 12 development blocks. The best configuration in each budget class was then confirmed on 48 fresh blocks. The evaluator was unchanged.

- **Comparable budget:** CMA-ES − R = **−0.214** (−0.452 to +0.040). This excludes a mean improvement larger than about +0.04.
- **Equal 8× budget:** CMA-ES − R (also given 8×) = **+0.071** (−0.130 to +0.276).
- 8× CMA-ES versus R at its own budget: +0.024 (−0.178 to +0.234).
- R at 8× versus 1×: −0.047 (−0.244 to +0.147).

**Winner's curse.** On development blocks, the selected 8× configuration looked strong: +0.970 (+0.442 to +1.565). On fresh blocks it fell to +0.024. The four configurations not carried forward have development evidence only.

**Precision for a future recursion study.** This projection is exploratory and conditional on T1's variance estimate, whose between-lineage component has only 3 degrees of freedom. If the true near-competent recursion effect were +0.094, the planned rule would confirm it with probability 0.17 at T1's design (4 lineages per arm, 48 blocks), 0.49 at 8/48, 0.83 at 12/96 and 0.92 at 16/96.

**Implication.** Near competence, the tested searches found no confirmed headroom. A recursion study there would compare makers on a plateau with nothing confirmed to acquire. On poor targets it would characterize repair, not improvement beyond the inherited optimizer.

## 3. G-CTSQ-X1: changing the measurement conditions

This study changed one factor at a time, screened each condition on development blocks, and confirmed the two selected conditions on 32 fresh blocks each ([Figure 2](figures/fig-2.svg)).

- **C1, longer inner optimization horizon:** development data only. The instrument got worse: more evaluation cells hit the scoring floor, and sensitivity fell.
- **C2, higher task dimension:** the best instrument tested. It had no readout saturation, about 3× lower paired noise, and clear sensitivity to a degraded maker (+0.235; +0.140 to +0.326). However, the reference maker R was **confirmed better than CMA-ES** at comparable budget (CMA-ES − R = −0.086; −0.156 to −0.017). With 8× search the difference was not confirmed (+0.069), and at equal 8× budget it was +0.007.
- **C3, structurally different readout function families:** sensitivity +0.642. Headroom appeared **only with 8× more CMA-ES search**: +0.267 (+0.056 to +0.463), and +0.612 (+0.299 to +0.928) on unseen readout families. There was none at comparable budget (−0.042). At equal 8× budget the difference was not confirmed on the primary readout (+0.170). The +0.267 meets the declared unadjusted rule but would not survive a Bonferroni adjustment over the 8 headroom contrasts.
- **Phase 2:** meta-search over the reference maker's own parameters under C3, validated on 48 fresh blocks, found no improvement (−0.035 and +0.045 for the two primary candidates).

**Conclusion.** No tested condition gave headroom that a maker could reach at comparable budget. The study recommended moving away from R as the self-referential substrate.

## 4. G-CMALES1: a stronger optimizer class, still no maker sensitivity

This study used the hybrid optimizer class under condition C2, with near-competent targets. As an ordinary optimizer the class is clearly stronger, and its learned adjustments matter for ordinary optimization. Relative to the inherited optimizer, the core without learned adjustments scored −0.368 and the inverted-adjustment version −1.069; both intervals exclude 0.

As *makers*, however, the three versions produced successors whose differences were not confirmed (confirmation on 24 fresh blocks):
- inherited − inverted adjustments: +0.042 (−0.095 to +0.185);
- inherited − neutral adjustments: +0.043 (−0.099 to +0.183).

No equivalence test was run. Differences up to about +0.19 cannot be excluded.

**Headroom.** None was confirmed:
- CMA-ES search − inherited maker at equal evaluations: +0.030;
- at equal compute: +0.006;
- at equal 8× evaluations: +0.097 (+0.001 to +0.189). This is bootstrap-only (the t interval includes 0) and not compute-matched.

Meta-searched makers, validated on 32 fresh blocks, scored +0.006 and −0.022. The successor-selection gate accepted candidates at about the rate expected from pure noise.

**Addendum at a 4× smaller outer search scale.** Still no confirmed maker sensitivity:
- inherited − inverted: +0.041 (−0.016 to +0.098);
- inherited − neutral: +0.078 (+0.008 to +0.147). This is nominal and fragile: the unadjusted p is about 0.043, it is not robust to multiplicity, and its clipped and transfer versions are not confirmed.

Still no headroom: CMA-ES − maker was +0.022 at equal evaluations and −0.034 at about equal compute. Gate acceptance stayed at chance.

**Lesson.** Ordinary optimization competence and the ability to make good successors are separate properties. A better optimizer is not automatically a better self-improver. At the tested scales, the selection signal was also too weak to turn different search trajectories into different successor quality.

## 5. G-PROPOSE1: proposal content that matters

The programme then moved to a substrate where acquired content directly shapes **which successor candidates are proposed**: a program-synthesis search substrate with a fixed enumerator. Here the proposer's content controls the search distribution. At equal evaluations the measurement is deterministic, so there is no run-to-run noise.

- **S0 (diagnostic).** In the optimizer studies, chance-level gate acceptance came from too little true spread among proposals relative to measurement noise, combined with a selection signal partly misaligned with the readout.
- **S1 (selection reliability).** The gate reliably separates effects of about 10 or more tasks out of 431. It has little or no power for effects of 6 tasks or fewer, which is the regime of a competent incumbent.
- **S2 (sensitivity).** Proposal content changes successor quality strongly, from −61 to +38 tasks including controls. The sensitivity prerequisite is met here, unlike in the optimizer studies.
- **S3 (headroom; development data).** Conventional search found headroom above the inherited proposer in 3 of 4 incumbents: +10, +8 and +10 tasks on held-out halves of already-opened development tasks; the fourth was 0. At equal compute, only 1 of 4 passed. This is not independent confirmation.

**S4: transfer test on a separate truth block (development data).** S4 used three independent competent incumbents, each scored on 294 truth tasks. These tasks had not been used by any earlier Track G stage and were not used for any S4 selection, but a separate internal study had opened them earlier. They are therefore development data, not a sealed held-out confirmation set. Seven arms were compared ([Figure 3](figures/fig-3.svg)):
- **A:** the incumbent, unchanged;
- **B:** a fixed conventional refit proposer;
- **C:** a strong conventional search over 6 candidates;
- **C′:** a cheap conventional search over 2 candidates, at a cost matched to E;
- **D:** a fixed configuration carried over from S3;
- **E:** an acquired proposer learned from records of earlier improvement searches, conditional on incumbent features;
- **E0:** the same acquired proposer without incumbent features (ablation).

"Established" means a pooled one-sided p < 0.05, at least 2 of 3 incumbents positive, and none significantly negative.

| Contrast (pooled over 3 × 294 tasks, equal evaluations) | Net tasks | p | Established |
|---|---|---|---|
| C strong search − A | +9 | 0.039 | yes |
| E acquired (conditional) − A | +8 | 0.038 | yes |
| E0 acquired (unconditional) − A | +14 | 0.006 | yes |
| B refit − A | +3 | 0.29 | no |
| D fixed configuration − A | +3 | 0.33 | no |
| C′ cost-matched cheap search − A | +7 | 0.084 | no |
| E − C′ | +1 | 0.50 | no |
| E − E0 | −6 | 0.93 | no |

**Why the matched control decides the reading.**
- E beat the incumbent and was non-inferior to the strong search C (E − C = −1; lower bound −0.79 per 100 tasks against a −1.0 margin), at about one third of C's online compute.
- The cost-matched conventional search C′ did about as well: C − C′ = +2, and E − C′ = +1. So the cost advantage **cannot be attributed to acquired knowledge**.
- The conditional terms showed no value: E − E0 = −6, and the unconditional ablation did better. E0 behaves like a constant learned configuration, not adaptive intelligence.
- At equal compute, no pooled improvement over the incumbent is established: C +3 (p 0.31), E +6 (p 0.09), E0 +8 (p 0.07).

**Gate reliability.** Scored on the separate truth block, the gate accepted about a third of non-improving candidates near competent incumbents: P(accept | no gain) = 0.33.

**Post hoc, not declared.** E0 versus C′ was +7 (nominal p 0.095; positive in all 3 incumbents). This is a hypothesis for a pre-registered test, not a finding.

**What a decisive test would need.** About 840 fresh truth tasks per incumbent, and several times more if the test is sized against the winner's curse. The admissible supply of such tasks was exhausted. **Data, not compute, is the blocker.** Recursion was not justified.

## 6. G-PROPOSE3: headroom that turned out to be a better fixed setting — and a retraction

This study used an independently generated synthetic source of program-synthesis tasks. Stage H used development tasks from its first release; stage HR used fresh development tasks from a second release. Neither stage used the held-out evaluation tasks, which remain unopened. The question was whether there is headroom above the substrate's strongest established *fixed* search configuration, at equal compute per run.

**Stage H.** The declared gate was met: the matched-search pick scored **+6 / −0** against the strongest fixed configuration (p 0.016). The result is fragile, for three reasons:
- Two configurations tied on the selection half, and the pick was decided by milliseconds of search time.
- The equally admissible tied alternative scores +6 / −1 (p 0.0625) and fails the gate.
- In a diagnostic at 3× budget, the other tied configuration passes (+5 / −0, p 0.031) and the base-budget pick fails. That diagnostic also had deviations made after the runs.

One-at-a-time tuning found nothing (−1).

**Retraction.** The first internal write-up of stage H (exploratory, development data) reported that 7–8% of the strongest fixed configuration's solutions matched the visible terms of a task but not its withheld terms ("false matches"): 19 of its 256 solved tasks at the base budget (7.4%) and 23 of 299 at three times the budget (7.7%). It used this to argue that the strongest fixed configuration's results were partly a validation artefact, and in effect overrode the declared gate. An internal recomputation showed that the check had counted **evaluation failures** as false matches. These were programs that could not be evaluated out to the withheld positions, for example because intermediate values overflowed. A corrected check separates wrong values from evaluation failures and found **0 value mismatches** across all runs. The false-match claim is withdrawn, and the declared outcome stands as the protocol result. The claim had not been published.

**Methodological implications.**
- Distinguish "wrong answer" from "could not be checked".
- Do not let an analysis chosen after the runs override a frozen decision rule.
- Declare a deterministic tie-break in advance.
- Report whether a conclusion survives equally admissible choices.

**Stage HR: replication on fresh development tasks.** Three hypotheses were frozen in advance, with Holm adjustment. At base budget, all three beat the strongest fixed configuration:
- the previous stage-H winner: **+18 / −0** (p = 3.8e-6);
- the tied alternative: **+16 / −0** (p = 1.5e-5);
- a new matched-search pick: **+10 / −0** (p 0.001).

At 3× budget the scores were +13 / −0, +11 / −0, and +8 / −2 (p 0.055; not rejected). Equal-evaluation diagnostics agree. The effect shrinks as the budget grows.

**What the headroom is.** A post-hoc decomposition shows that a single change to one constant setting of the fixed configuration accounts for +15 / −0 of the +18. The remaining difference is +3 / −0 (p 0.125). Pooling the best of all 13 whole-run configurations adds 3 tasks over the best single configuration at base budget and 0 at 3× budget. This is descriptive, not a bound on per-task selection. The gain is a **better fixed configuration**, reachable by conventional search and simple heuristics. It is not evidence of acquired knowledge, and there is little room for conditional strategy selection. No acquisition or recursion stage followed.

## What this means

- **Optimizer line.** The learned-optimizer instrument can detect a degraded maker. But near competence, no tested method found headroom that a maker could reach at a comparable budget. In the stronger hybrid class, the maker's own parameters did not detectably affect successor quality, and selection ran at chance. A recursion test on these substrates would not be interpretable. Repair of poor optimizers is real but a weak test.
- **Program-synthesis line.** Here sensitivity is met, and improvements over incumbents exist. So far, every improvement is matched by cost-matched conventional search or reduces to a fixed configuration. **An apparent improvement cannot automatically be attributed to acquired knowledge.**
- **Before the next recursion test,** the programme needs:
  - a supply of fresh tasks large enough to resolve small effects, and a sealed held-out set for confirmation;
  - matched conventional controls at equal cost;
  - deterministic tie-breaks declared in advance;
  - a selection signal shown to discriminate above chance.

## Four distinctions this update keeps

- **Fresh development tasks are not held-out confirmation.** G-PROPOSE1 S4 and G-PROPOSE3 stage HR used tasks new to the question, but both are development data; no sealed held-out evaluation set was opened.
- **Failure to demonstrate an improvement is not equivalence.** Where intervals include zero, effects in either direction are not excluded; no equivalence test passed.
- **Matched-cost conventional search is not acquired knowledge.** A gain counts toward acquisition only if it exceeds a conventional search of equal cost; none did.
- **Repairing a poor optimizer is not recursive self-improvement.** Acquired makers repaired poor optimizers, and on poor targets did so better than the inherited maker. Recursive self-improvement would additionally require that feeding improved makers back into the loop improves later improvement; that recursion contrast was inconclusive, and no benefit was shown on near-competent targets.

These studies do not establish recursive self-improvement, compounding, generalization beyond the tested settings, equivalence between any arms, or superiority to conventional optimization.

## Evidence and verification

The aggregate results are in [aggregate.csv](aggregate.csv), with one row per reported contrast. Their meaning is documented in [EVIDENCE.md](EVIDENCE.md), and claims map to rows in [CLAIMS.md](CLAIMS.md). Limitations are in [LIMITATIONS.md](LIMITATIONS.md). Each study's protocol was frozen before its confirmation data; exceptions are listed in LIMITATIONS.md.

**Verification status.** The results were cross-checked internally: a separate internal verification pass recomputed them from the study records. This is not external peer review, human review, or independent reproduction. Maker, proposer and substrate implementations, evaluation harnesses, task sources, and per-seed or per-task records are withheld, so the results are not independently reproducible from this package.
