# Summary: Before recursive self-improvement — does the optimizer actually matter?

*AlphaMorph Research · Track G · Interim research update (exploratory, development data) · Published December 11, 2026 · CC BY 4.0*

AlphaMorph Research asks whether a system can improve the way it makes improvements: whether a better improver produces better successors, and whether feeding those successors back in adds anything. Our December 8 report found a working recursive loop but no established added value from the feedback. This update asks a prior question: can such a test be informative at all?

Two conditions must hold first. Changing the improver has to change what it produces, which we call **sensitivity**. And there has to be room above the current improver that some method can reach, which we call **headroom**. Without both, a recursion experiment compares two loops stuck on the same plateau, and a null result says nothing.

Six exploratory studies tested these conditions.

- **Learned optimizers (four studies).**
  - Acquired successor-makers reliably repaired poor optimizers: they beat the reference in 4 of 4 independent lineages.
  - On near-competent targets no approach was shown to beat the reference. Equivalence was not shown either.
  - Strong conventional search (CMA-ES) found no confirmed headroom at comparable budgets, and found headroom in one condition only with 8 times more search.
  - In a stronger optimizer class, swapping the maker's learned parameters made no detectable difference to successor quality, and the selection step accepted candidates at about chance.
  - The effect of recursion stayed inconclusive.
- **Program synthesis (two studies).**
  - Here, what the proposer suggests clearly matters.
  - An acquired proposer beat the starting configuration on separate development tasks, but a cheap conventional search at the same cost did about as well. The gain therefore cannot be credited to acquired knowledge.
  - In the second study, headroom above a strong fixed configuration replicated on fresh development tasks (+18 tasks with no losses), but it came almost entirely from one change to a fixed setting, not from acquired knowledge. Neither result is a held-out confirmation.
  - We also retract an earlier internal claim from that study. A check had counted programs that could not be evaluated as wrong answers (7–8% of one configuration's solutions on development tasks). The corrected check found no wrong answers.

**What this means.** Before testing recursion, we need a substrate where the improver measurably matters, confirmed headroom, a selection step that beats chance, equal-cost conventional comparisons, enough fresh tasks to resolve small effects, and a sealed held-out set. Repairing poor optimizers is not recursive self-improvement. None of these studies shows recursive self-improvement, generalization, or equivalence between approaches.

These results were cross-checked internally by a separate verification pass. They have not been externally peer reviewed or independently reproduced.
