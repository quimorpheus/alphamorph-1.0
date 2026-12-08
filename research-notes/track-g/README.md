# Making better optimizers: what recursive feedback did and did not add

*AlphaMorph Research · Research report*

Published December 8, 2026. Text and aggregate results: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

AlphaMorph’s aim is not just to build a system that improves on a task, but to learn whether it can improve **how it makes its next improvement**. That requires separating three claims. An acquired optimizer can produce descendants; it can become better at producing useful descendants; and feeding acquired optimizers back into the search can itself add value. The first is an implementation claim, the second is a transfer measurement, and the third requires a matched causal comparison.

## 1. The recursive loop ran: A-OPA1

In a bounded synthetic operator space, all eight recursive lineages used acquired operators to produce accepted successors, with 13 such adoptions recorded. This demonstrates recursive operator acquisition in that system. It does not show that the recursive loop improved the ability to produce better successors.

Seven of eight recursive lineages ended with behavior equivalent to a conventional hill-climber in the tested space. On the operator-swap comparison, the estimated acquired-maker advantage was +0.0013 (reported interval −0.0092 to +0.0115). Precision did not meet the declared requirement. The frozen verdict was **NOT_MEASURABLE**, not evidence of no effect. No held-out-family test or compounding claim followed from this stage.

## 2. An acquired operator made better successors on average: G-LES-P8-R1

At generation 10, the study swapped the acquired operator and its own initial version onto the same original target, starting both searches from scratch. Both faced matched search conditions and fresh terminal evaluations. Smaller terminal normalized log10 gaps were better; the paired difference was initial minus acquired, so positive values favor acquisition. The sampling unit was a seed pair, not a terminal evaluation cell.

Across eight pairs, the mean was **+1.596353** (exploratory paired 95% t interval **+0.042593 to +3.150113**); six pairs favored the acquired operator and two favored the initial one. The initial operator itself improved on the starting target on average. A native CMA reference also reached a lower mean terminal gap than the acquired operator in the descriptive comparison. The result is a narrow transfer signal at one checkpoint, not evidence of superiority to conventional optimization, persistence across generations, or an effect caused by recursive feedback. Selection can favor better operators even when the proposing operator is fixed.

## 3. The added contribution of feedback was not established: G-LES-FA8 and FA64

G-LES-FA8 addressed the selection explanation directly. Both lineages selected and retained candidate operators. Only one fed its selected operator back into the proposing role during training. At generation 10, both swaps used the **selected** operator, even for the lineage whose proposer stayed fixed, on matched targets with fresh terminal evaluations. The paired difference was fixed-proposer lineage minus feedback lineage, so positive values favor feedback.

Across eight fresh pairs, the estimated feedback effect was **−0.036825** (exploratory paired 95% t interval **−1.939186 to +1.865536**). Four pairs favored feedback, three favored the fixed proposer, and one tied. The estimate is near zero, but the interval allows material effects in either direction. The result neither establishes a useful feedback effect nor establishes equivalence.

The larger FA64 follow-up started once and stopped after writing 25 of 64 planned pair files when the required memory limit no longer matched its execution specification. The cause of the limit change was not established. The protocol required all 64 valid pairs and a successful run before reduction. No partial outcomes were analyzed or pooled with FA8. **FA64 produced no estimate or interval.**

## What this means for AlphaMorph

The sequence moved from demonstrating a working recursive loop, to measuring whether an acquired operator could make better successors, to isolating what feedback added beyond selection. The evidence supports the first step in a bounded setting and a narrow positive signal for the second. It does not resolve the third. It does not establish compounding, cross-family transfer, general recursive self-improvement, or superiority to conventional optimizers.

The public evidence supplement contains aggregate estimates, sample sizes, and the result status of each stage. The estimates come from existing study records and internal checks. This is not external peer review or a runnable reproduction: operator implementations and parameters, evaluation harnesses, search traces, and partial FA64 records are withheld.
