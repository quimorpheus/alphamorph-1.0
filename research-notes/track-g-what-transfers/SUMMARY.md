# Summary: What actually transfers in self-improving systems

*AlphaMorph Research · Track G synthesis · Published December 18, 2026 · CC BY 4.0*

A self-improving system needs more than the ability to get better at a task. It needs to acquire knowledge that makes its *next* improvement better. Track G studied this question in six lines of work: learned optimizers, a hybrid optimizer class, two kinds of search knowledge for program synthesis, executable improvement procedures for online bin packing, and knowledge about running experiments on two public optimization benchmarks (HPO-B and BBOB). This synthesis covers work to mid-December 2026; Track G research continues. Its central lesson is that an improvement over a starting point can come from four different sources, and only one of them is the capability that matters.

**What transferred.**
- *Solutions.* Archives of good heuristics and portfolios of good configurations carried over to related problems. On bin packing, starting from the best archived heuristic and then running ordinary local search beat local search alone by 2.33 percentage points of bins saved on families never used before.
- *Better fixed settings.* Several apparent gains were not shown to exceed a better fixed configuration or operator choice, which conventional search also finds.
- *Operator frequencies.* Knowing which kinds of edits tend to help transferred to unfamiliar heuristics, but was not shown to make improvements larger.
- *Repair.* Poor mechanisms were reliably moved toward competence. One learned-repair claim is retracted, because the learned model did not outperform an unlearned rule ("move toward the known good heuristic").
- *Task knowledge within a family.* On HPO-B, experimenters built from earlier histories beat a standard Bayesian optimizer at the same number of queries. Most of that gain was also obtained from random-search histories of the same search space.

**What was not established.** In no line was acquired knowledge shown to make an improver better than a competent inherited method at matched cost in a way that repair, configuration or solution transfer would not explain. On bin packing, neither a search over improvement procedures nor procedures proposed by a large language model was shown to beat the simple "archive + local search" reference (+0.12 and +0.06 percentage points; both intervals include zero). On BBOB, no benefit was shown when knowledge from one optimizer's histories was given to a different optimizer.

**How to read this.** These are exploratory results on development data. No sealed held-out test was run, and several tests could detect only moderately large effects. "Not established" therefore means not shown at this precision. It is not evidence that the methods compared are equivalent, and not evidence that no effect exists. Cumulative acquisition of capability was observed in narrow forms; recursive self-improvement was not demonstrated.

The results were recomputed internally by a separate verification pass; this is not external peer review, human review or independent reproduction.
