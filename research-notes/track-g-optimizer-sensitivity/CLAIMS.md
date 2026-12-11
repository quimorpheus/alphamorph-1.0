# Claim-to-evidence map

Classes:
- **negative**: tested, and did not help or was worse.
- **inconclusive**: the interval includes meaningful effects in both directions. This is not equivalence and not failure.
- **conditional**: holds only under the stated conditions.
- **positive-scoped**: positive within the stated scope only.

Evidence refers to `row_id` values in [aggregate.csv](aggregate.csv). All results are exploratory and use development data.

| # | Claim | Class | Evidence (aggregate rows) | Scope / limits |
|---|---|---|---|---|
| 1 | On poor targets, successor-quality-selected makers beat the inherited reference maker R. The fixed-proposer and recursive arms each beat it in 4/4 lineages. | positive-scoped | T1-P-CF, T1-P-CR | Repair of poor optimizers only. 4 lineages per arm, one evaluator, sampled degraded starts. |
| 2 | Competence-based acquisition (Arm S) is not shown to beat R on poor targets: the t interval includes 0 (3/4 lineages). | inconclusive | T1-P-STD | The successor-quality objective is not shown to be necessary (see claim 4). |
| 3 | On near-competent targets, no arm was shown to exceed R. Equivalence was not shown either. | inconclusive | T1-N-CF, T1-N-CR, T1-N-STD | No interval lies within the ±0.1 margin. |
| 4 | Successor-quality versus competence-based selection is unresolved on both strata. | inconclusive | T1-P-CS, T1-N-CS | n = 4 lineages. |
| 5 | Recursive proposer replacement was exercised but has no demonstrated effect. | inconclusive | T1-P-RF, T1-N-RF | The near-competent point estimate is positive in 4/4 lineages, but both intervals include 0. |
| 6 | Every arm repaired its own degraded start, on both strata. | positive-scoped | T1-P-STD-OWN, T1-P-CF-OWN, T1-P-CR-OWN, T1-N-STD-OWN, T1-N-CF-OWN, T1-N-CR-OWN | Repair is not improvement beyond the reference. |
| 7 | Near competence, CMA-ES found no confirmed headroom over the reference maker R, at comparable or at equal 8× budget. | inconclusive | H1-CMP, H1-EQ8, H1-8V1, H1-LES8 | Limited to the methods and budgets tested. Not a certified optimum. |
| 8 | The development-selected search configuration did not carry over to fresh blocks (winner's curse). | negative | H1-DEV, H1-8V1 | Selection on 12 development blocks. |
| 9 | A recursion study at T1's design would have low power for a +0.094 effect. Roughly 12 lineages per arm and 96 blocks would be needed for power ≈ 0.8. | conditional | H1-PW-4-48, H1-PW-8-48, H1-PW-12-96, H1-PW-16-96 | Exploratory projection. Conditional on a variance estimate with 3 df. |
| 10 | The instrument detects a deliberately degraded reference maker R under C2 and C3. Under higher task dimension (C2) it is also precise, but the reference maker R beats CMA-ES at comparable budget, and 8× search gives no confirmed headroom. | negative | X1-C2-SENS, X1-C2-CMP, X1-C2-8V1, X1-C2-EQ8, X1-C3-SENS | One condition, 32 fresh blocks. |
| 11 | Under structurally different readout families (C3), headroom appears only with 8× more CMA-ES search. | conditional | X1-C3-8V1, X1-C3-8V1-TR, X1-C3-CMP, X1-C3-EQ8 | Not at comparable budget. Not robust to Bonferroni over 8 headroom contrasts on the primary readout. |
| 12 | Meta-search over the reference maker's own parameters found no improvement. | inconclusive | X1-META-1, X1-META-2 | Limited to one method and budget. |
| 13 | In the hybrid optimizer class, learned adjustments change ordinary competence. | positive-scoped | CM-COMP-NEU, CM-COMP-FLIP | Ordinary optimization only. |
| 14 | In that class, successor quality was not detectably maker-dependent at either tested outer scale. | inconclusive | CM-A-SENS-FLIP, CM-A-SENS-NEU, CM-D-SENS-FLIP, CM-D-SENS-NEU | No equivalence test. Differences up to about +0.19 not excluded. The single nominal result (CM-D-SENS-NEU) is fragile. |
| 15 | In that class, conventional search did not beat the inherited maker at equal evaluations or equal compute, and meta-search found no better maker. | inconclusive | CM-A-EQE, CM-A-EQC, CM-A-EQ8, CM-D-EQE, CM-D-EQC, CM-B-1, CM-B-2 | Limited to the methods, budgets and scales tested. |
| 16 | The successor-selection gate in that class accepted candidates at about chance level. | negative | CM-GATE | Tested outer scales only. |
| 17 | On the program-synthesis substrate, proposal content changes successor quality strongly. | positive-scoped | P1-S2 | One-step successor quality on opened development tasks. |
| 18 | The selection gate resolves effects of about 10+ tasks in 431, but not effects of 6 or fewer. | conditional | P1-S1 | Development tasks. |
| 19 | Headroom above the inherited proposer was found in 3 of 4 incumbents at equal evaluations, and in 1 of 4 at equal compute. | conditional | P1-S3-S, P1-S3-L1, P1-S3-L2, P1-S3-L3 | Held-out halves of already-opened development tasks. Not independent confirmation. |
| 20 | On an separate truth block (development data), strong conventional search and both acquired proposers beat the incumbent at equal evaluations. | positive-scoped | P1-S4-CA, P1-S4-EA, P1-S4-E0A | 3 incumbents × 294 tasks. Effects are about 1–2 tasks per 100. |
| 21 | The acquired proposer's lower cost is not attributable to acquired knowledge: a cost-matched cheap conventional search did about as well. | negative | P1-S4-ECp, P1-S4-CpA, P1-S4-EC, P1-S4-CCp | E is non-inferior to strong search at about one third of its online compute, but so is the cost-matched search. |
| 22 | Incumbent-conditional proposal terms showed no value. | negative | P1-S4-EE0 | The conditional proposer proposed the same pair on all 3 primary incumbents. |
| 23 | At equal compute, no pooled improvement over the incumbent is established. | inconclusive | P1-S4-EQC-C, P1-S4-EQC-E, P1-S4-EQC-E0 | |
| 24 | Near competent incumbents, the gate accepted about a third of non-improving candidates. | negative | P1-S4-GATE-FA, P1-S4-GATE-TP | 63 candidate–incumbent pairs, mostly small effects. |
| 25 | Unconditional acquired proposer versus cost-matched search (+7) is a hypothesis only. | inconclusive | P1-S4-PH-E0Cp | Post hoc. Nominal p. Not robust to multiplicity. |
| 26 | A decisive test needs about 840 fresh truth tasks per incumbent, or more. Data, not compute, is the binding constraint. | conditional | P1-S4-REQ | Derived power calculation. |
| 27 | Stage-H headroom above the strongest fixed search configuration met the declared gate but was fragile. | conditional | P3-H-GATE, P3-H-TIE, P3-H-3X, P3-H-TUNE | It depended on a millisecond tie-break; the tied alternative fails. |
| 28 | Retraction: the earlier internal "7–8% false-match" claim (19 of 256 and 23 of 299 solved development tasks) is withdrawn. Corrected check: 0 value mismatches. | negative (retracted claim) | P3-RETRACT-V1, P3-RETRACT-V2 | The claim was internal and never published. |
| 29 | On fresh development tasks (not held-out confirmation), headroom above the strongest fixed configuration replicates for the pre-specified hypotheses. | positive-scoped | P3-HR-A-1X, P3-HR-B-1X, P3-HR-C-1X, P3-HR-A-3X, P3-HR-B-3X, P3-HR-C-3X | Development data from one generated task source. The third hypothesis is not rejected at 3× budget. |
| 30 | That headroom reduces to a better fixed configuration, not acquired knowledge, and leaves little room for conditional selection. | negative (for acquisition) | P3-HR-K, P3-HR-AK, P3-HR-UNION-1X, P3-HR-UNION-3X | Post-hoc, descriptive decomposition. |
| 31 | Neither the fixed refit proposer nor the fixed earlier-stage configuration established a gain over the incumbent, and the acquired proposer's advantage over each was not established. | inconclusive | P1-S4-BA, P1-S4-DA, P1-S4-EB, P1-S4-ED | S4 primary incumbents only. |
| 32 | Within CMA-ES, the 8× configuration produced better successors than the comparable-budget configuration. | conditional | H1-CMA8 | Secondary contrast, confounded: budget, population size and restart rule all differ. Not evidence of headroom over the maker. |
