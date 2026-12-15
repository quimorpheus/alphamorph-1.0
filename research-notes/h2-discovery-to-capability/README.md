# From Discovery to Capability: Reusing Programs to Solve New Problems

**Evidence from integer-sequence program synthesis**

*AlphaMorph Research · Research report · H-CONF1, H-TRANS3, H-ENDO1, H-ENDO2, H-ENDO3*

Published December 15, 2026. Text, aggregate results and figures: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

## Abstract

Can discoveries made by a computational system become reusable capabilities that improve its later problem solving? We report five closed studies in program synthesis for integer sequences, using public OEIS sequences and an independently generated synthetic task source, with a search procedure that stayed fixed throughout. On the two never-opened panels, a task counts as solved only if the program also reproduces terms that were withheld from the search (a confirmed solve). On a never-opened synthetic panel (H-CONF1), a compositional variant of the search solved 358 of 420 tasks against 218 for the strongest direct search (+141/−1, confirmed). On a fresh panel of 3,240 OEIS sequences (H-TRANS3), programs inherited from an external corpus and reused as building blocks beat a conventional enlargement of the search's building-block set (+130/−49, confirmed). On previously opened development data (H-ENDO1–3; development solves: all available terms reproduced, nothing withheld), reactivating the system's own first-round discoveries let a second round solve 33 targets that the identical schedule without reactivation missed, and none the other way. With continuous reuse inside one search (H-ENDO2), the search solved 35 targets that the same search without reuse missed (3 the other way); 10 of these 35 came through chains (a reused discovery that had itself been found with the help of an earlier one): multi-step reuse within one run, not compounding capability over generations. A supplementary repeat of the H-TRANS3 contrast on later OEIS entries, a population on which both arms confirmed under 0.5% of tasks, was inconclusive (18 vs 16 of 3,840; +0.052 percentage points, 95% interval −0.029 to +0.133), far below its +3-point practical threshold. Whether reuse beats simply searching longer, or reusing conventionally generated building blocks, was not established. The search procedure itself never changed: this is cumulative capability acquisition, not recursive self-improvement.

## 1. The question and what would count as an answer

The scientific question is **cumulative intelligence**: can a system turn what it has discovered into something it can use, so that later problems become solvable that were not solvable before at the same cost? Three things have to be distinguished:

- **Reuse of knowledge accumulated elsewhere.** A system can benefit from knowledge produced by another system. This is useful but says nothing about whether the system can accumulate knowledge itself.
- **Cumulative capability acquisition.** The system's *own* discoveries are kept and reused, and this causally changes what it finds next. The procedure that searches is unchanged; only the material it can build with grows.
- **Recursive self-improvement.** The system improves the procedure that produces improvements. **None of these studies tests this, and none demonstrates it.** In every study the search procedure was fixed by the experimenters.

For any claimed gain the relevant comparison is not the starting point but a **matched conventional alternative at the same cost**: more search time, a larger conventionally generated set of building blocks, or the same schedule without reuse. A gain over the starting point alone is not evidence of acquired capability.

## 2. Substrate and methods

**Tasks.** Each task is an integer sequence. The system must find a short program, in a fixed program language, that reproduces it. The search sees a block of leading terms. Two solve standards are used and are never mixed. A **confirmed solve** (H-CONF1 and H-TRANS3 panels, and the H-ENDO1 downstream runs on the H-TRANS3 panel) reproduces all visible terms *and* every later term that was withheld from the search. A **development solve** (H-ENDO1–3 acquisition on opened development sequences) reproduces all available terms of the sequence; no separate block is withheld, so this standard is weaker. Two other outcomes are recorded separately and never counted as solves: an **incorrect withheld value** (a genuine false discovery) and an **evaluation failure** (the program matches the visible terms but cannot be evaluated far enough to check the withheld ones).

**Task sources.** (i) Sequences from the public OEIS [3]. (ii) An independently generated synthetic task source, built separately from the search studied here and never used to tune it. Results from the two sources are reported separately.

**Search.** A fixed enumerative program search is used throughout; its implementation is withheld. Arms differ only in what the search may *build with*: building blocks are programs that the search can combine into larger candidate programs. Arm labels used in this report:

| Label | Meaning |
|---|---|
| ENUM | Plain enumeration of programs in a fixed order (conventional). |
| DIRECT | The strongest of three direct whole-program search references, chosen by a pre-declared rule. |
| COMP / BASE | A compositional variant of the same search: it can assemble a candidate from smaller programs it has already enumerated. Called COMP in H-CONF1 and BASE on OEIS. |
| COMP-LOOP | COMP plus an additional hand-designed composition route for recurrence-structured targets. |
| COMP-L / ENUM-L | COMP with a larger fixed set of enumerated building blocks. This is a conventional configuration change, of the kind reported in our [Track G update](https://alphamorph.si/track-g-optimizer-sensitivity.html). |
| INHERIT | BASE plus whole programs from an inherited corpus, used only as building blocks, never as direct answers. |
| FIRST-ROUND, COMPOUND, SCHED, AMOUNT | H-ENDO1 acquisition arms (section 5). |
| OWN, OFF, CONV, CONV-S | H-ENDO2 and H-ENDO3 acquisition arms (sections 6 and 7). |

**Inherited corpus.** The inherited corpus is a fixed corpus of verified programs produced by QSynt [1, 2], an earlier, independently developed program-synthesis system for OEIS sequences. Only programs for sequences in our development split are used. That system's own search had been trained on the whole OEIS, so its programs may carry indirect influence from sequences that later appear in our test panels. This cannot be removed and is treated as a limitation throughout (section 8).

**Budgets.** Within each study every arm had the same processor-time budget per run. All costs of building, indexing, admitting and looking up building blocks, and of validation, are charged inside that budget. Equal-evaluation comparisons are reported as diagnostics. The compute the external system spent producing the inherited corpus is **not** charged to any arm.

**Statistics.** Each comparison counts tasks solved by one arm and not the other (*gained*), and the reverse (*lost*); the *net* is gained − lost. Tasks are grouped into families of related tasks (generator templates for synthetic tasks; predefined shift, affine and difference relations between sequences for OEIS), and every primary test is an **exact family-clustered sign-flip permutation test** on the per-family nets, so that related tasks are not counted as independent evidence. H-CONF1 tested one-sided in the claimed direction with a Holm adjustment over its three primary hypotheses; H-TRANS3, H-ENDO1 and H-ENDO2 tested two-sided with a Holm adjustment over two; H-ENDO3 had a single two-sided primary test. Intervals are 95% family-bootstrap percentile intervals of the net. Each study also froze a **minimum meaningful net** before its data were opened (for OEIS and H-ENDO studies, 1% of the tasks). Full definitions are in `EVIDENCE.md`.

**Finding classes.** **Confirmed** is used only where a pre-declared confirmation on a never-opened panel passed its frozen rule. **Contradicted**: the pre-declared test was significant in the opposite direction. **Positive-scoped**: favourable and statistically clear within the stated scope, but on previously opened development data or as a secondary test. **Inconclusive**: neither direction established; this is never evidence of equivalence. **Descriptive** rows support interpretation and are not tests.

## 3. H-CONF1: compositional discovery on a never-opened synthetic panel

**Design.** The confirmation panel had 420 synthetic tasks in 177 generator-template families. It had never been opened by any study; near-relatives of previously exposed tasks were removed before the study. A calibration set with **disjoint templates** fixed the measurement point by a frozen ceiling rule before the confirmation panel was opened. Searchers saw only the visible terms; withheld terms were read only after search. All arms ran with equal processor time.

**Primary results** (confirmed solves at the primary checkpoint; ENUM 110, DIRECT 218, COMP 358, COMP-LOOP 339):

| Contrast | Gained / lost | Net | Test, adjusted p | Class |
|---|---|---|---|---|
| COMP vs DIRECT | +141 / −1 | +140 | one-sided family test, Holm p = 2.48e-24 | **confirmed** |
| COMP-LOOP vs DIRECT | +135 / −14 | +121 | Holm p = 3.36e-15 | **confirmed** |
| COMP-LOOP vs COMP | +0 / −19 | −19 | significant in the reverse direction, Holm p = 2.29e-05 | **contradicted** |

The compositional search solved 1.64 times as many tasks as the strongest direct reference. The hand-designed loop route, which had looked useful on earlier OEIS development data, lost 19 tasks and gained none; in 18 of the 19, its programs matched the visible terms but could not be evaluated far enough to check the withheld ones. These are evaluation failures, not wrong values.

**Structural overlap with the external corpus.** 14 of the 420 tasks share a coarse program shape with programs in the external corpus described in section 2; the other 406 do not. Excluding the 14, COMP confirmed 345 and DIRECT 207 of the 406 tasks (descriptive solve counts; gained and lost tasks were not recorded per stratum).

**Robustness.** With only one-twentieth of the budget, COMP confirmed 302 tasks, more than DIRECT with the full budget (236). At equal numbers of evaluated programs, COMP confirmed 365 against 236. A larger fixed set of enumerated building blocks (COMP-L) added +12 / −1 over COMP (secondary test, p = 0.0017; 369 confirmed). Across the 21 calibration, confirmation and retention runs, the search accepted 6,293 programs, that is, programs that reproduced every visible term, counted once per run (a task solved in several runs or arms is counted several times). Checked against the withheld terms, 6,180 reproduced them, 113 could not be evaluated far enough (evaluation failures, included in the 6,293 and counted neither as solves nor as incorrect values), and **none** had an incorrect withheld value.

**Retention across unfamiliar problems: inconclusive.** Knowledge acquired by COMP on the calibration tasks (three disjoint acquisition histories) was carried over to the confirmation panel, whose templates the calibration tasks did not share. Retained intermediate results against matched caching of whole solutions gave +3 / −3; against a capacity control +2 / −2; against no retention +2 / −0 (all on 1,260 task-history pairs; all inconclusive). There is no measurable benefit of carrying knowledge across unfamiliar templates at this precision. This is not evidence of no effect; COMP alone already solved 358 of the 420 tasks.

## 4. H-TRANS3: inherited programs as building blocks on a fresh OEIS panel

**Why this test.** In an earlier fresh-panel study (H-TRANS2), reusing inherited whole programs as building blocks was the strongest arm, but that arm was singled out after the results were seen. H-TRANS3 was designed and frozen to test it prospectively on a new panel, against the strongest conventional alternative.

**Panel.** 3,240 OEIS sequences never examined by any earlier study, drawn in a hashed order from a portion of the OEIS that had been set aside. All previously examined sequences were excluded, and sequences that are shifted or prefix relatives of development sequences, of earlier panels or of already accepted panel sequences were rejected before any search. The panel was restricted, using sequence identifiers only, to sequences for which the external system reports a solution; those programs were not read or used. The panel forms 1,306 related-sequence families, and 1,380 of its sequences are related to a sequence in the inherited corpus by the predefined shift, affine or difference criteria.

**Results** (confirmed solves; equal processor time, three search chunks; BASE 1,692, ENUM-L 1,753, INHERIT 1,834):

| Contrast | Gained / lost | Net [95% interval] | Holm p | Class |
|---|---|---|---|---|
| INHERIT vs ENUM-L | +130 / −49 | +81 [40, 127] | 2.69e-05 | **confirmed** |
| INHERIT vs BASE | +152 / −10 | +142 [82, 212] | 5e-13 | **confirmed** |

Both exceed the frozen minimum of +33 (1% of the panel). The advantage over ENUM-L held in every search chunk (+52 / −22, +40 / −13, +38 / −14), at equal evaluations (+130 / −49), and on the 1,860 sequences **unrelated** to the inherited corpus (+83 / −38, p = 0.002). In 120 of the 130 gained tasks the solving program used an inherited program as a part, and only 47 of the 130 gained targets are related to the inherited corpus. The conventional enlargement also helped (ENUM-L vs BASE +84 / −23, secondary).

**What is and is not separated.** ENUM-L had more building blocks than INHERIT, so the advantage is **unlikely to be explained by the number of building blocks alone**. It is not separated from other properties of whole inherited programs, such as their size and depth, or from their earlier availability in the search. A later count-matched comparison (section 5) is consistent with the corpus's size and coverage accounting for a substantial part of the advantage.

**Correctness.** INHERIT produced more programs that matched the visible terms but were wrong on withheld terms: 14 of 1,881 visible-term solves (0.74%) against 8 of 1,794 (0.45%) for ENUM-L and 8 of 1,738 (0.46%) for BASE. These were not counted as solves, but they show that checking on withheld terms remains necessary when inherited knowledge is reused.

**Cost basis.** The comparison is at equal search cost. Building and indexing the inherited blocks is charged inside each run. The compute that produced the inherited corpus is not charged, so this is an advantage of **reusing existing knowledge**, not an advantage at equal total cost.

![Figure 1](figures/fig-1.png)

*Figure 1. Pre-declared contrasts on never-opened panels: tasks gained (right) and lost (left) by the first-named arm, with net and class. Left: H-CONF1 synthetic panel (420 tasks). Right: H-TRANS3 OEIS panel (3,240 tasks).*

## 5. H-ENDO1: does reusing its own discoveries change what the system finds next?

H-TRANS3 shows that knowledge accumulated by *another* system can be reused. H-ENDO1 asks whether the system's *own* discoveries can play that role.

**Design.** Two independent acquisition histories (A: 866 targets; B: 897 targets) of opened OEIS development sequences, 1,763 targets in 1,171 related-sequence families. Each history's search was configured using information from the *other* history only, so no acquisition search saw reference solutions of its own targets. Every arm had the same total acquisition processor time per history:

- **FIRST-ROUND**: one quarter of the budget on all targets.
- **COMPOUND**: FIRST-ROUND, then a second round with the remaining three quarters on the targets still unsolved, with the first-round discoveries **activated as building blocks**.
- **SCHED**: the same two-round schedule on the same targets, **without** activation. This controls for splitting the budget and restarting the search.
- **AMOUNT**: one uninterrupted search with the whole budget. This controls for the amount of search.

A target counts as a **development solve** when the program reproduces all available terms of the development sequence (these sequences have no separately withheld block). The test is the exact two-sided family sign-flip on the pooled 1,763 targets, Holm-adjusted over the two primary contrasts.

![Figure 2](figures/fig-2.png)

*Figure 2. Left: development solves per acquisition arm in the two histories, shown as a dot plot (the axis does not start at zero). Right: net differences with 95% family-bootstrap intervals for the activation contrasts of H-ENDO1 to H-ENDO3; the dashed line is the frozen minimum meaningful net.*

**Results** (development solves, history A / B: FIRST-ROUND 506 / 504; SCHED 557 / 548; COMPOUND 569 / 569; AMOUNT 571 / 560):

| Contrast | Gained / lost | Net [95% interval] | Holm p | Class |
|---|---|---|---|---|
| COMPOUND vs SCHED (activation, causal contrast) | +33 / −0 | +33 [20, 49] | 7.45e-09 | **positive-scoped** |
| COMPOUND vs AMOUNT (activation vs searching longer) | +30 / −23 | +7 [−6, 21] | 0.3817 | **inconclusive** |
| SCHED vs AMOUNT (cost of restarting; descriptive) | +0 / −26 | −26 [−39, −15] | — | descriptive |

**What +33 / −0 means.** COMPOUND and SCHED share the same first round and differ only in the second round, which ran on targets the first round had left unsolved. A discordant target is one solved by one arm and not the other: 33 were solved by COMPOUND and not by SCHED (12 in history A, 21 in history B), and none the other way. The two histories are pooled; the 33 discordant targets fall in 29 families, all favouring COMPOUND, which gives the exact p before adjustment of 2 / 2^29. Within this design, activating first-round discoveries **causally** increased what the second round found. In history A 22 of 63, and in history B 30 of 65, second-round discoveries contain a first-round discovery as a part; activation cost no target that SCHED solved. The largest programs built on reused discoveries were larger than any program found without activation, but all stayed inside the same grammar bounds: the gain is **reach** within the fixed language, not new expressiveness.

The pre-registered rule was met, but the class here is positive-scoped, not confirmed, because the targets were previously opened development data rather than a never-opened panel. A calibration replicate on other opened data pointed the same way (COMPOUND vs SCHED +34 / −0).

**What it does not show.** (i) That activation beats spending the same compute on **one longer search**: COMPOUND vs AMOUNT is inconclusive (+7; the histories gave −2 and +9). Restarting costs targets (SCHED vs AMOUNT −26); activation appears to recover that cost, but is not shown to beat one long search. (ii) That the gain comes from **what was learned** rather than from **adding building blocks**: SCHED received no added blocks, so P2 does not separate content from block count. (iii) Generalization beyond these two histories.

**Downstream reuse on another panel (secondary).** Count-matched corpora of each history's own discoveries were reused as building blocks on the H-TRANS3 panel, which was by then opened data; outcomes here are confirmed solves, with withheld terms checked as in H-TRANS3. Each own corpus beat BASE (COMPOUND corpora +58 / −3 and +52 / −1; AMOUNT corpora +54 / −3 and +52 / −1; Holm-adjusted over four, positive-scoped), including on corpus-unrelated sequences (+31 / −1, +22 / −1). Against the conventional enlargement ENUM-L they were not distinguishable (net −6 [−24, 14] and −10 [−28, 9], inconclusive). A count-matched sample of the inherited corpus pointed in its own favour against the own corpora but did not differ clearly (net +9 and +13, inconclusive), and the full inherited corpus beat its count-matched sample by +89 / −11, which is consistent with size and coverage accounting for a substantial part of H-TRANS3's inherited advantage. COMPOUND and AMOUNT corpora differed in only a few items and their comparison (+5 / −1) is uninformative by design.

## 6. H-ENDO2: continuous activation inside one search

H-ENDO1's restart design cost targets. H-ENDO2 activated each validated discovery immediately, as a building block inside the same uninterrupted search (**OWN**), and compared it with the identical uninterrupted search without activation (**OFF**, the earlier AMOUNT runs: same code, targets and budget, run in an earlier session). Outcomes are development solves.

| Contrast | Gained / lost | Net [95% interval] | Holm p | Class |
|---|---|---|---|---|
| OWN vs OFF (pooled, 1,763 targets) | +35 / −3 | +32 [17, 49] | 2.56e-06 | **positive-scoped** |
| OWN vs CONV (history A only) | +10 / −6 | +4 [−5, 15] | 0.6321 | **inconclusive** |

History A alone gave +12 / −3 (not significant), history B +23 / −0. OWN completed fewer program evaluations than OFF in the same processor time (activation has overhead), so higher throughput is unlikely to explain the gain. All targets OWN solved beyond OFF were reached through an activated discovery, and 10 of these 35 through a chain: the activated discovery they used had itself been found with the help of an earlier activated discovery. This is multi-step reuse within one run on development data, not compounding capability over generations and not recursive self-improvement. Descriptively, at the same budget OWN also exceeded the restart-based COMPOUND (+25 / −0) and SCHED (+58 / −0).

The conventional control **CONV** activated conventionally enumerated programs instead of own discoveries. It was not matched as intended: it admitted fewer building blocks than OWN and none at the start of the search, which favours OWN. The OWN vs CONV comparison is inconclusive and does not isolate acquired content.

## 7. H-ENDO3: own discoveries versus a corrected conventional control

**Design.** **CONV-S** replayed OWN's admission schedule, as evaluation counts only (no program identities, targets or outcomes), and at each due point activated the earliest-enumerated eligible program that was not yet a building block. OWN runs were reused from H-ENDO2; CONV-S ran later. Single primary contrast: OWN vs CONV-S at equal processor time, pooled over both histories, exact two-sided family sign-flip, frozen minimum meaningful net +18.

| Contrast | Gained / lost | Net [95% interval] | p | Class |
|---|---|---|---|---|
| OWN vs CONV-S, equal processor time (primary) | +31 / −16 | +15 [2, 28] | 0.03136 | **inconclusive** (small exploratory estimate; not established) |
| OWN vs CONV-S, equal evaluations | +29 / −17 | +12 [−1, 24] | 0.08843 | **inconclusive** |
| CONV-S vs OFF (descriptive) | +20 / −3 | +17 [7, 29] | — | descriptive |

Outcomes are development solves. The primary estimate is a small exploratory estimate: positive before adjustment, below the frozen meaningful size of +18, and not significant after the programme-wide adjustment described below; it is not established. The interval includes +18, so an effect of meaningful size is neither established nor excluded. The histories differed (A: +2, B: +13). The comparison is between **two specific activation policies**. It does not isolate the value of acquired content, because the policies also differed in:

- **Timing.** When the schedule's initial block fell due, CONV-S had admitted only 13 of 196 (history A) and 27 of 216 (history B) building blocks; it caught up later in the run.
- **Size.** Median admitted block size was 9 for CONV-S against 18 for OWN.
- **Throughput.** CONV-S evaluated fewer programs per unit of processor time (13,951 vs 15,186 and 13,827 vs 14,570 per second) and recorded many more candidate-match attempts; the cause of the speed difference is not isolated. Truncating OWN at CONV-S's evaluation count reduces the net from +15 to +12. A short contemporaneous rerun of OWN reproduced its early results exactly and ran about 2% faster than the original; it cannot exclude drift later in the runs.

Conventional activation alone also gained over no activation (+17), alongside OWN's +32; this is descriptive, not a causal breakdown. Across the five H-ENDO primary tests, a Holm adjustment (re-derived for this report from the reported exact p-values) leaves the two activation-versus-no-activation results significant and raises H-ENDO3's p to 0.09409.

## 8. How the evidence was checked

**Numbers.** Every number in this report was traced to a field of the study records and cross-checked against the separate verification pass; arithmetic identities (for example COMPOUND = FIRST-ROUND + second-round additions, pooled = sum of histories), the exact sign-flip p-values that can be computed from counts alone, the Holm adjustments and the equal-budget accounting were re-derived for this report.

**Panel integrity.**

- *H-CONF1.* The confirmation panel was never opened before the study and was opened once; calibration used templates disjoint from it (the calibration and confirmation tasks share no template family or program skeleton; separately, 14 confirmation tasks share a coarse program shape with the external corpus, section 3); the measurement rule was fixed on calibration data before the panel was opened; searchers never received withheld terms or evaluator labels. The generator was developed separately from the search studied here. After this study the panel counts as opened data.
- *H-TRANS3.* The panel consisted of OEIS sequences never examined before. The verification pass reproduced its selection and found no overlap with previously examined sequences, the development split, the inherited corpus or the earlier fresh panel. Exact and shifted copies of inherited-corpus sequences are excluded by construction, because the corpus comes from the development split and shifted or prefix relatives of development sequences were rejected. Affine and difference relatives were not excluded; they were flagged before outcomes (1,380 of 3,240), and the result holds on the 1,860 unrelated sequences. In an earlier study on a different fresh panel, using inherited programs as direct answers produced no direct hits. No screen based on OEIS cross-references or editorial lineage was applied.
- *Residual exposure that cannot be removed.* The external system's search was trained on the whole OEIS, including sequences that later entered our panels, and the panel is restricted to sequences that system solved. Inherited programs may therefore carry indirect influence from test sequences, and the results do not extend to sequences that system could not solve.
- *H-ENDO1–3.* Acquisition used opened development sequences, searched repeatedly in earlier work; the downstream panel of H-ENDO1 was the already opened H-TRANS3 panel, whose sequences were excluded from all acquisition targets. These are development results.

**Budgets.** Equal processor time per arm in every study, with block building, indexing, admission, lookup and validation charged in-run; where equal-evaluation diagnostics were reported (H-CONF1, H-TRANS3, H-ENDO1 downstream, H-ENDO3) they agree in direction with the processor-time results, but in H-ENDO3 the equal-evaluation contrast is inconclusive. In H-ENDO1, COMPOUND and SCHED evaluated almost the same number of programs (differences under 0.5%). The external corpus's production cost is not charged (section 4).

**Alternative explanations.**

| Explanation | Status |
|---|---|
| Splitting the budget and restarting | Controlled in H-ENDO1 (SCHED); restarting itself costs targets (−26). |
| Simply searching more | Controlled (AMOUNT, OFF). Activation beats the same search without it (H-ENDO2); against one longer search it is inconclusive (H-ENDO1). |
| Number of building blocks | Controlled to first order in H-TRANS3 (ENUM-L has more). Not controlled in H-ENDO1's causal contrast. Attempted in H-ENDO2 (control not matched) and H-ENDO3 (count matched at the end, not at the start). Own corpora were not distinguishable from ENUM-L downstream. |
| Size and depth of reused programs | Not separated in H-TRANS3 or H-ENDO3. |
| Throughput and run timing | H-CONF1 robust to a twenty-fold budget difference; H-TRANS3 robust at equal evaluations; H-ENDO2's OWN ran fewer evaluations than OFF; H-ENDO3 not robust at equal evaluations. H-ENDO2 and H-ENDO3 compare runs from different sessions. |
| Leakage through the inherited corpus | Exact and shifted copies excluded; related sequences flagged and analysed separately; upstream training exposure cannot be removed. |
| Selection on opened data | H-TRANS3 tested a post-hoc observation prospectively on a new panel. All H-ENDO results are on opened data and are classed accordingly. |
| Multiple comparisons | Holm within each study's primary family. Confirmed results have adjusted p ≤ 2.69e-05. H-ENDO3's small exploratory estimate does not survive an adjustment across the H-ENDO series. |

## 9. What this shows and what it does not

**Supported.**

1. On never-opened panels, a compositional variant of a fixed search confirmed far more tasks than direct search (H-CONF1), and knowledge accumulated by an external system, reused as building blocks, beat the strongest conventional alternative at equal search cost (H-TRANS3).
2. On development data (development solves), a system's own discoveries, reactivated as building blocks, increased what the same fixed search found next: causally within the H-ENDO1 design (+33 / −0 against the identical schedule), and by +32 net for continuous activation against the same search without it, run in an earlier session; 10 of those 35 additional solves came through chains within one run.
3. Own discoveries reused on another panel improved on the base search (confirmed solves on the reopened H-TRANS3 panel).

**Not established.**

1. That reusing own discoveries beats **spending the same compute on more search** (inconclusive).
2. That own discoveries are more valuable than **conventionally generated building blocks** of matched number and timing (inconclusive, or a small exploratory estimate that is confounded), or than a conventional enlargement of the block set downstream (inconclusive).
3. That intermediate results carry over to **unfamiliar problem templates** (inconclusive).
4. **Generalization** beyond the tested OEIS stratum, the synthetic source and these histories. On later OEIS entries the inherited-building-block advantage was not shown (H-TRANS3-S, section 11, inconclusive).
5. **Recursive self-improvement.** The search procedure was never modified by the system; chains of discoveries describe individual programs, not an improving learning rule.

![Figure 3](figures/fig-3.png)

*Figure 3. Evidence ladder: net effect as a percentage of the tasks in each comparison, with 95% intervals where reported, grouped by data class and coloured by finding class; the marker shape shows the solve standard (circle: confirmed solves; square: development solves).*

**Implication for building cumulative systems.** In these studies, discovered programs became capabilities when the search could *use* them as parts, and the effect was visible at equal search cost. Whether a system's own accumulation outpaces conventional alternatives is the open question; answering it needs a never-opened panel, matched conventional building blocks in number, size and timing, and comparisons at both equal time and equal evaluations.

## 10. Relation to earlier publications

The conventional configuration change used here as ENUM-L / COMP-L belongs to the program-synthesis line reported in the [Track G update](https://alphamorph.si/track-g-optimizer-sensitivity.html); its earlier numbers are not restated. The [Track G report](https://alphamorph.si/track-g.html) concerned optimizer acquisition and recursive feedback and does not overlap these results.

## 11. Supplementary result: the H-TRANS3 contrast on later OEIS entries (H-TRANS3-S)

**Why this test.** The H-TRANS3 panel was restricted to sequences the external system had solved. A supplementary study repeated its primary contrast, unchanged, on a different population: OEIS entries that are absent from the database snapshot behind the inherited corpus and were first seen in OEIS database exports between February 2023 and November 2026, after identity, related-family and lineage screens against the inherited corpus, earlier panels and development data. They were not restricted to sequences any system had solved. Inclusion is relative to these snapshots; it does not establish that a sequence is historically new. The design, threshold and analysis were frozen before any task was opened.

**Design.** 3,840 screened families, one task each, in eight matched chunks of 480. The same inherited-building-block configuration (INHERIT) was compared with the same larger conventional set (ENUM-L), at equal processor time per arm and chunk, with no learning or updates between chunks. A confirmed solve required the first program that matched the visible terms to reproduce the withheld terms. The pre-declared primary analysis is the paired difference in confirmed-solve proportion with a chunk-level 95% t interval; the pre-declared practical threshold was +3 percentage points.

**Result** (confirmed solves): INHERIT 18 of 3,840 (0.469%), ENUM-L 16 (0.417%); 16 solved by both, 2 gained, 0 lost. Paired difference +0.052 percentage points, 95% interval −0.029 to +0.133; chunk-level sign-flip p = 0.5. In neither arm did a program match the visible terms and then fail the withheld terms. Cutting both arms at the lower arm's evaluation count in each chunk left the counts unchanged. **Inconclusive:** a positive advantage was not established, and the whole interval lies far below the +3-point practical threshold.

**How to read it.** The evaluation population differs from H-TRANS3's in the respect that matters most. H-TRANS3 used sequences the external system had solved, and both arms confirmed more than half of them (1,834 and 1,753 of 3,240). On these later entries both arms confirmed under 0.5%, and only two families separated the arms, so the study says little about effects of modest size, and the design had assumed far more discordant families. The result does not invalidate H-TRANS3, which remains confirmed for its population, and it is not evidence that inherited knowledge is ineffective in general. It shows that, at this search budget, neither configuration solved many of these later entries, and that the H-TRANS3 advantage has not been shown to extend to them. The aggregate result was rechecked internally by a separate recalculation and by an internally commissioned review of the aggregate records; individual tasks were not rerun or rescored in that check.

## Verification status and materials

Results were recomputed internally by a separate verification pass for each study (for H-ENDO3, that pass reproduced every number and required the narrower interpretation used here). This is not external peer review, human review or independent reproduction. This folder contains this report, `SUMMARY.md`, `CLAIMS.md`, `aggregate.csv`, `EVIDENCE.md`, `LIMITATIONS.md`, three figures, `figures.py` (regenerates the figures from `aggregate.csv`) and `SHA256SUMS`. The search implementation, building-block construction, guidance and validation settings, the synthetic task generator, the inherited corpus, panel contents, per-task records and the list of solved sequences are withheld, so the results are not independently reproducible from these materials.

## References

1. T. Gauthier and J. Urban. Learning Program Synthesis for Integer Sequences from Scratch. AAAI 2023. arXiv:2202.11908, https://arxiv.org/abs/2202.11908
2. QSynt software, https://github.com/barakeel/oeis-synthesis (GPL-3.0). We redistribute none of its code or programs.
3. OEIS Foundation Inc. The On-Line Encyclopedia of Integer Sequences, https://oeis.org. We redistribute no sequence data.
