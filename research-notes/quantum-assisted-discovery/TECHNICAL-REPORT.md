# From Classical Discovery to Quantum Computation

**Testing whether quantum optimization helps an AI system choose where to start its search, in simulation and on IBM quantum processors**

AlphaMorph Research · Track Q · Research report · Published December 21, 2026

---

## Summary

AlphaMorph studies systems that make computational discoveries, here small verified programs, and then reuse what they have learned. One recurring decision in such a system is where to *start* a search. That choice can be written as an optimization problem, and quantum optimization algorithms are designed for problems of that shape. We therefore asked three questions:

1. Does acquired knowledge help this starting choice?
2. Does a simulated quantum optimization algorithm add value beyond matched classical alternatives?
3. Does the effect a noiseless simulation predicts survive on physical quantum hardware?

This report covers three completed pieces of work:

- **Q-WARM1** is a registered experiment in simulation across 18 synthetic worlds.
- **Q-HW1** is an exploratory calibration on two physical IBM Heron r2 processors, IBM Kingston and IBM Fez.
- **Q-WARM2** is a feasibility screen that did not find a problem regime suitable for a confirmatory follow-up.

**Main findings**

- **Acquired history helped, classically.** Starting libraries chosen with the recorded results of earlier discovery attempts produced 42.37 verified held-out discoveries out of 48. Random starting libraries produced 27.48, and the same history with its labels shuffled produced 25.56. History-informed starts scored higher than both controls in 18 of 18 worlds (registered hypotheses H1 and H2: SUPPORTED). That is 54% more than random starts.
- **Simulated quantum optimization learned something, but less than competent classical methods.**
  - A noiseless simulated QAOA (p = 1) beat its matched uniform-sampling null: 40.80 vs 36.65 (H3 SUPPORTED).
  - Exact classical optimization of the same objective was better: 45.50 vs 40.80 (H4 REVERSED).
  - A simulated warm-start QAOA (45.70) showed no established increment over sampling the classical relaxation it starts from (45.15; H5 NOT_SUPPORTED).
  - A simpler classical rule, which keeps the best 8 of 1,024 random right-size subsets, scored 43.17, higher than p = 1 QAOA.
- **Much of the ideal effect survived on physical hardware.** The 20 optimization circuits ran on IBM Kingston and IBM Fez, 2,048 measurement shots each, with no error mitigation. Measured by mean energy, the median circuit retained 0.81 of the ideal improvement over random guessing on Kingston and 0.62 on Fez for the 16-variable instances. At 12 variables on Kingston the median was 0.62, with two instances unstable.
- **What was not shown:**
  - that the surviving effect is specific to each problem instance at 16 variables;
  - that hardware samples improve discovery: the downstream comparison is descriptive, and exact classical starting candidates were highest or tied;
  - any form of quantum advantage.

**AI-assisted research, internally reviewed.** The research was planned, run, analysed and written by AI research agents working under human direction. It was checked by internally commissioned reviews from an AI model of a different vendor (OpenAI GPT-6.2 Astra). **These reviews are not independent human peer review.** See [PROVENANCE.md](PROVENANCE.md).

---

## 1. Why AlphaMorph is investigating quantum computing

A discovery system that keeps what it learns faces a choice each time it starts a new search: which of its stored building blocks to bring along. Bringing too few loses useful knowledge. Bringing too many crowds the search. In our setting the choice is a subset of a pool of candidate building blocks (16 or 18 items in Q-WARM1). It can be scored with a *surrogate objective* fitted from earlier attempts: how often each item, and each pair of items, helped solve earlier practice problems.

That surrogate is a quadratic function of binary variables (a QUBO), the problem shape that quantum optimization algorithms such as QAOA (the Quantum Approximate Optimization Algorithm; Farhi et al., 2014) are designed for. The scientific question is not whether a quantum computer can solve these small problems; an ordinary laptop can solve them exactly. It is whether the *distribution* of candidates a quantum algorithm produces is a useful place to start a discovery search, compared with matched classical alternatives. A second question follows: what physical hardware does to that distribution.

## 2. How acquired knowledge enters the search

In every Q-WARM1 world the system first tries each candidate building block, and each pair, on 24 *practice* problems (TRAIN). The record of which attempts succeeded is the system's **acquired history**. A fixed, human-designed procedure turns it into a surrogate objective. A *proposal method* then proposes up to 8 distinct starting libraries. An identical downstream search refines them using a second set of 32 problems (SELECT). Finally, the best library is scored on 48 **held-out** problems (CONFIRM) that neither the proposal method nor the search can see. A discovery counts only if an independent re-execution verifies it.

The primary endpoint is the number of verified held-out discoveries after **8 evaluations**: the library that scored best on SELECT after 8 evaluations, scored on CONFIRM. When a method supplies 8 distinct starting libraries, those 8 evaluations are exactly its starts, so the endpoint measures the quality of the *starting choice*. When it supplies fewer, the 8 evaluations include libraries generated by the search. This happened in 15 of 54 simulated-bifurcation runs, and in 3 of 54 runs each for the history-informed and shuffled-history arms; all other arms always supplied 8 (`data/qwarm1_start_counts.csv`).

## 3. Q-WARM1: a registered experiment in simulation

**Design.**
- **Worlds:** 18 synthetic worlds, 3 generator families × 6.
- **Sealing:** the world seeds were derived from a secret salt and opened once, after the protocol was frozen.
- **Arms:** 13 arms (proposal methods), each with 3 search seeds per world.
- **Hypotheses:** five, registered in advance with their decision rules.
- **Unit of analysis:** the paired world (n = 18).
- **Intervals:** 95% percentile bootstrap intervals over worlds (20,000 resamples).
- **Multiplicity:** Holm adjustment across all five hypotheses.
- **Hardware:** every quantum arm in Q-WARM1 is a **noiseless classical simulation** of a quantum circuit; no quantum hardware was used.

**Registered results** (verified held-out discoveries at 8 evaluations, of 48):

| | Comparison | Means | Difference [95% CI] | Worlds won/tied/lost | Holm p | Registered verdict |
|---|---|---|---|---|---|---|
| H1 | History-informed starts vs random starting libraries | 42.37 vs 27.48 | +14.89 [+12.07, +17.85] | 18/0/0 | 0.0002 | SUPPORTED |
| H2 | History vs the same history with labels shuffled | 42.37 vs 25.56 | +16.81 [+13.54, +20.48] | 18/0/0 | 0.0002 | SUPPORTED |
| H3 | Simulated QAOA p = 1 vs its matched uniform null | 40.80 vs 36.65 | +4.15 [+2.37, +5.87] | 15/2/1 | 0.0002 | SUPPORTED |
| H4 | Simulated QAOA p = 1 vs exact optimization of the same objective | 40.80 vs 45.50 | −4.70 [−6.69, −2.80] | 2/2/14 | 1.0 | REVERSED |
| H5 | Simulated warm-start QAOA vs sampling its own classical relaxation | 45.70 vs 45.15 | +0.56 [−0.54, +1.61] | 5/11/2 | 0.32 | NOT_SUPPORTED |

![Figure 1](figures/fig-1-acquired-history.svg)

*Figure 1. Acquired history versus random and shuffled history (H1, H2). Each dot is one world; squares are means with 95% bootstrap intervals.*

**Reading the results carefully.**
- **H1 and H2 are about classical use of acquired knowledge.** The history-informed arm optimizes the surrogate with simulated annealing, a classical method.
- **What H2 isolates.** H2 keeps everything except the alignment between the history and the identities of the items. It shows that *correctly aligned* history matters. It does not attribute the whole H1 gain over random starts to history.
- **What this is.** It is a one-use, history-informed selection by a fixed, human-designed policy.
- **What this is not.** It is not the system learning to design its own optimizer. Nor is it inheritance across generations, recursive improvement, or a demonstrated benefit on real AlphaMorph libraries.
- **Generalization.** Practice and held-out problems are disjoint but come from the same generator. Generalization beyond this generator is untested.
- **H3: a matched null.** It compares QAOA with exactly what QAOA becomes when its angles are set to zero: uniform random bitstrings with the same post-selection filter. It shows that the simulated circuit *shapes* the distribution usefully. It shows neither superiority over a classical sampler that respects the target library size (43.17 vs 40.80) nor good raw sampling: the first 8 unfiltered QAOA samples scored 27.31.
- **H4.** The reversal rests on a two-sided interval lying entirely below zero; it is not a Holm-adjusted test in the reverse direction. Exact starts often reached the observed ceiling (12 of 18 worlds). The size of the gap on tasks with more headroom is unknown.
- **H5** was not supported in a comparison with little headroom (comparator at the ceiling in 8 of 18 worlds). This constrains the plausible difference here; it does not establish that the two are equivalent.

**Descriptive comparisons** (no confirmatory weight, no simultaneous coverage):
- The highest observed mean was simulated bifurcation, a classical *quantum-inspired* heuristic: 46.00.
- Simulated QAOA at depth p = 3 scored 42.94.
- The conventional default library (all items, plus single-item drops) scored 31.91.
- Matched nulls match *distributions under a common filter*, not computational effort. The QAOA arms also received full-statevector parameter optimization.
- The default simulated-annealing schedule was shared by all arms and was not competitively tuned.
- The simulated-bifurcation arm returned fewer than 8 distinct starts in 15 of 54 runs, so its 8-evaluation score there includes children of the search; its ranking should be read with that in mind.

![Figure 3](figures/fig-3-selection-methods.svg)

*Figure 3. All Q-WARM1 candidate-selection methods. Purple marks noiseless simulations of quantum circuits, blue classical methods, grey controls and baselines. Intervals are descriptive.*

## 4. Q-HW1: what survives on physical quantum hardware

Q-HW1 is an **exploratory calibration study**, declared and frozen before any of its hardware data existed. Its purpose was to measure how much of a simulated quantum circuit's optimization effect survives on real processors for problems built exactly like Q-WARM1's surrogates. It was not designed to test usefulness, advantage or any benefit to AlphaMorph.

### 4.1 Hardware and execution

| | |
|---|---|
| Processors | IBM Kingston and IBM Fez, both IBM Heron r2 superconducting processors with 156 physical qubits each |
| Qubits actually used | 12 or 16 per optimization circuit (one per binary variable); 2 for the Bell-state check |
| Problems | 8 synthetic instances, the same construction as Q-WARM1: 4 at 12 variables and 4 at 16 variables |
| Circuits | QAOA at depth p = 1. Angles were optimized beforehand in noiseless simulation. Circuits were compiled to a linear swap network: 203 two-qubit gates at 12 variables and 376 at 16 variables |
| Optimization circuits | 20 in total: Kingston 8 at 12 variables and 8 at 16 variables (each instance with its real and its shuffled-label circuit); Fez 4 at 16 variables (real circuits only) |
| Shots | 2,048 per circuit; 40,960 optimization measurements in total. Two readout-check circuits per job (6 in all) bring the total to 26 circuits and 53,248 shots |
| Settings | Dynamical decoupling on; no twirling; **no error mitigation**. Measurements were analysed without error mitigation; only aggregates are published |
| Bell-state check | Separate 4,000-shot two-qubit job on IBM Kingston: 3,937 correlated outcomes (00 or 11), **98.4%** |
| Date | 21 December 2026, one calibration day |
| Resources | 0.395 IBM resource units in total (Bell check 0.052 plus three jobs 0.343) on no-cost Open Plan access; no monetary charge |

All three jobs passed the pre-declared readout validity check. One deviation is recorded: the first attempt to submit job A was rejected by the client software before reaching IBM (it requires equal shot counts per circuit). No job was created and nothing was charged; the fix was recorded as a pre-data amendment.

### 4.2 How retention is measured

For each instance we compare three average *energies*, that is, surrogate-objective values, where lower is better:

- **uniform**: random guessing, every bitstring equally likely. Its mean is calculated exactly.
- **ideal**: what a perfect, noiseless quantum computer running the same circuit would produce. Its mean is calculated exactly by simulation.
- **hardware**: the average energy of the 2,048 measured samples.

**Retention** = (uniform − hardware) ÷ (uniform − ideal).

The denominator is the improvement over random guessing that the ideal circuit would deliver. The numerator is the improvement the hardware actually delivered.
- A retention of **1** means the hardware delivered all of the ideal improvement; **0** means it did no better than random guessing.
- Retention measures how faithfully the hardware reproduced the *ideal circuit's mean-energy improvement*. It says nothing about how close either is to the best possible answer, and nothing about discovery.
- When the ideal improvement is small, the ratio becomes unstable. Small shifts in the numerator then produce large swings.

### 4.3 Results

| Processor, size | Median retention | Per instance [95% shot-bootstrap CI] | Readout-asymmetry null (median) |
|---|---|---|---|
| Kingston, 16 variables | **0.81** | 0.80 [0.78, 0.83]; 0.81 [0.79, 0.83]; 0.82 [0.80, 0.84]; 0.81 [0.79, 0.83] | 0.79 |
| Fez, 16 variables | **0.62** | 0.61 [0.58, 0.64]; 0.63 [0.60, 0.66]; 0.63 [0.61, 0.66]; 0.60 [0.57, 0.63] | 0.61 |
| Kingston, 12 variables | **0.62** | 0.83 [0.81, 0.86]; 0.88 [0.85, 0.90]; 0.08 [−0.31, 0.48]; 0.40 [0.03, 0.75] | 0.56 |

![Figure 2](figures/fig-2-hardware-retention.svg)

*Figure 2. Retention of the ideal energy improvement on hardware, per instance.*

- **Improvement over random guessing survived on every device and size.** By the pre-declared rule the lower bound must exceed zero in at least 3 of 4 instances. That held in 4/4 at 16 variables on both processors and in 3/4 at 12 variables.
- **Independent readout asymmetry explains little of the improvement.** We recomputed retention with a readout-asymmetry null in the numerator only: (readout-null mean − hardware mean) ÷ (uniform mean − ideal mean). The null is built from each job's own readout-check shots and models preparation and readout errors as independent bit flips. Retention then fell by only 0.01–0.02 in the ten stable instance-and-processor cases, and by about 0.09 in the two unstable ones, whose adjusted intervals both span zero. Correlated noise and relaxation during the circuit were not modelled.
- **Two unstable instances.** Instances c and d at 12 variables had small ideal-versus-uniform gaps, which amplify shot uncertainty. Both point estimates fall below the noise-model bracket described next, and the cause is unresolved.
- **Noise models.** Two cheap models bracket the hardware at 16 variables on both processors: a pessimistic global-depolarizing model driven by the reported two-qubit error rates, and an optimistic Pauli-trajectory model. The hardware sat 58% (Kingston) and 38% (Fez) of the way from the pessimistic to the optimistic model. The pessimistic model under-predicted median retention by about 0.22 on Kingston and 0.20 on Fez.
- **Effective attenuation.** The fitted effective energy attenuation per two-qubit gate was about 5.6 × 10⁻⁴ on Kingston and 1.3 × 10⁻³ on Fez at 16 variables. This parameter describes net loss of the energy signal. It is not a measurement of the physical gate error.
- **Low-energy samples.** At 16 variables, 3.1–9.0% of hardware samples fell in the lowest 1% of energies, against 6.5–14.4% for the ideal circuit and about 1% for random guessing.

**Unresolved: is the surviving effect specific to the problem?** Each Kingston instance was also run with a *shuffled-label* circuit, built from the same history with the item labels permuted. The test compares the hardware contrast (shuffled minus real, both on the real objective) with the signed ideal contrast.

- **At 16 variables the test had essentially no power.** The ideal difference was below 0.01 energy units, and all four hardware intervals include zero (UNRESOLVED).
- **At 12 variables, three of four contrasts were resolved.** Each agreed in sign and approximate size with the ideal simulation:
  - +2.82 against an ideal +2.93;
  - −3.40 against −3.12;
  - −2.35 against −2.35.
- **What the 12-variable agreement does and does not show.** It is descriptive agreement. It is not an equivalence test, it does not exclude generic hardware bias, and specificity was **not established**. In the two "shuffled better" cases, the ideal shuffled circuit is itself better on the real objective, so those labels are not evidence against specificity either.
- **Fez had no shuffled-label control.**
- **Kingston label counts:** 1 real better, 2 shuffled better, 5 unresolved.

### 4.4 Limited downstream comparison

The study also fed hardware samples into the same downstream discovery pipeline as Q-WARM1, using two disjoint 1,024-shot halves per circuit. This comparison is **descriptive only**: 4 instances per size on Kingston, not confirmatory.

| Starting candidates (Kingston) | 12 variables | 16 variables |
|---|---|---|
| Hardware samples, real circuit | 40.4 | 44.4 |
| Hardware samples, shuffled circuit | 44.8 | 40.9 |
| Ideal QAOA samples | 44.3 | 42.6 |
| Uniform samples (matched null) | 41.6 | 32.5 |
| **Exact classical optimization** | **44.8** | **48.0** |

*Verified held-out discoveries at 8 evaluations, out of 48; mean of 4 instances × 2 blocks (exact values in `data/qhw1_downstream_confirm8.csv`).*

- **At 16 variables:** hardware-sampled starts had an observed mean of 44.4, against 42.6 for ideal-QAOA starts and 32.5 for uniform starts, across four instances. This was not an equivalence test.
- **Exact classical starting candidates were highest at 16 variables (48.0) and tied at 12 variables** in this tested comparison, consistent with Q-WARM1 (H4).
- **At 12 variables:** the arms sit near the ceiling and do not separate. Exact optimization ties the shuffled-circuit samples.
- **Coverage:** no classical heuristic was included in this comparison, and nothing here tests equivalence.

## 5. Q-WARM2: why the successor experiment did not proceed

Q-WARM1 left little room to tell quantum and classical starting distributions apart: competent classical methods were near the ceiling in many worlds. Q-WARM2 was planned to find a harder problem regime first. Three revisions of the problem generator were declared, and committed, **before** any screening, together with three gates:

- **Headroom:** a gap of at least 4 between a long reference search and the best competent classical start, in at least 8 of 12 worlds.
- **Ceiling:** exact optimization at the ceiling in no more than 4 of 12 worlds.
- **Sanity:** in every world, a primitive-only library solves no SELECT problem; the generator's true building blocks, in pool order, solve every SELECT and CONFIRM problem; and the generator rejects at most 25% of attempted worlds. All three revisions passed the first and third conditions and failed the second.

| Generator revision | Headroom (need ≥ 8 of 12) | Ceiling (need ≤ 4) | Sanity: worlds failing solvability | Admitted |
|---|---|---|---|---|
| Q2-TAIL | 10 — pass | 0 — pass | 8 of 12 — fail | no |
| Q2-DEEP | 7 — fail | 3 — pass | 4 of 12 — fail | no |
| Q2-TAILDEEP | 5 — fail | 2 — pass | 12 of 12 — fail | no |

The verdict was **NO_DISCRIMINATING_REGIME_FOUND**.

- **Q2-TAIL came closest.** It passed the headroom and ceiling gates but failed the declared sanity check. In those worlds the order in which candidates are enumerated decided which problems the true building blocks could reach. How much of the measured headroom reflects that property was not isolated.
- **No post-hoc admission.** Admitting it on a reading made after seeing the results would have changed a gate after the data, and this was not done.
- **Effort closed.** Generating ever more artificial problems only to obtain a positive quantum result has been closed.
- **Scope of the negative result:**
  - it applies to these three generator revisions and gates;
  - it is not a statement about quantum computation in general;
  - it is not a statement about other, independently motivated problem classes.

## 6. What the evidence supports, and what it does not

| Distinction | What we found |
|---|---|
| Physical quantum execution vs quantum simulation | Q-WARM1's quantum arms are noiseless simulations. Only Q-HW1 and the Bell check ran on physical processors |
| Improvement over random sampling vs over competent classical methods | Simulated QAOA beat its matched uniform null (H3). It lost to exact optimization (H4) and did not exceed simpler classical samplers |
| Optimization objective vs verified discovery | Q-HW1 retention measures surrogate *energy*. Discovery was compared only descriptively (n = 4), and exact classical starts were highest or tied |
| Practical computational advantage | Not tested and not claimed. All problems are small enough to solve exactly on a laptop |
| Acquired optimization knowledge | Shown, classically: aligned history beat random and shuffled history in 18 of 18 synthetic worlds (H1, H2) |
| Inheritance and recursive improvement | Not tested and not shown. The history is used once by a fixed, human-designed policy |

We make **no** claim of:
- quantum advantage or superiority over classical computing;
- a quantum-powered autonomous system;
- production integration into AlphaMorph 2.0;
- demonstrated recursive self-improvement;
- any IBM partnership, sponsorship or endorsement.

## 7. What this means for AlphaMorph 2.0

- **No integration.** Quantum computation is not integrated into AlphaMorph 2.0, and these results do not justify integration. In the comparisons reported here, exact and competent classical methods matched or outperformed the quantum options for the starting choice.
- **Acquired history is useful, classically.** The positive finding is classical: knowledge acquired from earlier attempts improves where a discovery search starts. That supports continuing to treat acquired history as a first-class input.
- **Hardware has a measured cost and retention for these circuits.** The observed batched charge was roughly 6 × 10⁻⁶ resource units per shot, and median mean-energy retention was 0.6–0.8 of ideal at 16 variables on these processors on one calibration day.
- **Open question.** Whether a learning policy can decide *when* to use such an option remains open. On the evidence reported here it should usually decide not to.

![Figure 4](figures/fig-4-resource-selection-concept.svg)

*Figure 4. Conceptual illustration only: how resource selection could become one learned decision. It is not part of the studies reported here, and nothing in it runs in production.*

## 8. What remains unresolved

- **Specificity.** Whether the effect that survives on hardware is specific to each problem instance (unresolved at 16 variables).
- **Discovery benefit.** Whether hardware or simulated quantum starting distributions improve verified discovery is not established by the studies reported here.
- **Scale and settings.** Behaviour at more than 16 variables, at greater circuit depth, on other days or devices, or with error mitigation.
- **Problem regime.** Whether an independently motivated problem class offers a regime where quantum starting distributions can be told apart from competent classical ones.
- **A learned resource policy.** Whether a policy can learn when to use a quantum option.
- **Other studies.** Other Track Q studies are outside this note and may be reported separately.

## 9. Methods notes

- **Surrogate objective.** A quadratic surrogate over the binary inclusion variables, fitted from single-item and pair results on the practice problems, with a penalty that steers the library toward a size chosen on the practice problems only. Lower energy means a library predicted to solve more practice problems.
- **Proposal methods.** Uniform and filtered random sampling, a classical relaxation sampler, simulated annealing, ballistic simulated bifurcation (Goto et al., 2019, 2021), exact enumeration, and simulated QAOA:
  - at depths 1 and 3;
  - a warm-start variant (Egger, Mareček and Woerner, 2021);
  - a variant that keeps the first 8 samples.
  All quantum arms in Q-WARM1 are exact statevector simulations.
- **Hardware circuits.** p = 1 QAOA from uniform superposition, compiled to a linear swap network (O'Gorman et al., 2019). Circuits were built and compiled with Qiskit 2.6.3 (Javadi-Abhari et al., 2024) and executed with the Qiskit Runtime sampler (qiskit-ibm-runtime 0.53.0) on `ibm_kingston` and `ibm_fez`, IBM Heron r2 processors (IBM Quantum, 2026). Logical circuits matched the exact logical distribution to a total variation distance below 10⁻⁹ before submission.
- **Statistics.**
  - Q-WARM1: paired world bootstrap (20,000 resamples), one-sided p-values with Holm adjustment across five hypotheses. SUPPORTED requires Holm p < 0.05 and a mean difference of at least the registered threshold (2 discoveries for H1 and H2, 0 otherwise); REVERSED requires the two-sided interval to lie below 0. Ceiling flags as registered.
  - Q-HW1: shot bootstraps per instance, frozen labelling rules applied mechanically.
- **Corrections.** Cross-vendor reviews required wording corrections to earlier internal summaries; they are all applied here:
  - an earlier "falsified" summary line was withdrawn;
  - the interpretation of the shuffled-history control was narrowed;
  - the specificity and noise-model statements were corrected.
  No registered number changed.

## 10. Reproducibility and data

- **What the package contains.** The public package holds the aggregate per-world results of Q-WARM1, the registered hypothesis table, and the 8 synthetic Q-HW1 problem instances (coefficients and optimized angles). It also holds the recorded ideal-circuit samples (from classical simulation), the hardware mean energy of each of the 20 optimization circuits, the execution summary, the Bell-state counts and the Q-WARM2 gate table. Raw hardware measurement samples are not included: the applicable IBM service terms for redistributing them under an open licence that permits commercial reuse could not be confirmed. The package instead gives the hardware mean energy of each of the 20 optimization circuits, an aggregate derived from its 2,048 recorded shots.
- **Verifier.** `verify_results.py` recomputes the Q-WARM1 arm means, paired differences, win/tie/loss counts and bootstrap intervals, the hardware energy retention (including the ideal circuit means, which it simulates independently), execution totals, the Bell-state fraction, resource units, Q-WARM2 admission from its gates, and the downstream table means (re-aggregated from the published per-instance means of two blocks; downstream discovery is not re-run). It also checks the recorded start-count summaries. Holm p-values, hardware intervals, the readout-null and noise-model values and attenuation are reported from the frozen analyses; [CLAIMS.md](CLAIMS.md) identifies which.
- **Figures.** `figures.py` rebuilds the figures.
- **Withheld:** the world generator, world definitions and seeds, the discovery engine, private evaluation material, raw hardware measurement samples, and account and job identifiers.

The public package supports recalculation of unadjusted hardware retention and the observed specificity contrasts from the published per-circuit hardware mean energies. Hardware intervals, readout-null estimates, noise-model predictions and attenuation are reported from the frozen analyses. Q-WARM1 cannot be re-run from this package; its per-world aggregates can be re-analysed. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) and [DATA-DICTIONARY.md](DATA-DICTIONARY.md).

## Acknowledgements and attribution

We acknowledge the use of IBM Quantum services for this work. The views expressed are those of the authors, and do not reflect the official policy or position of IBM or the IBM Quantum team. In this work we used `ibm_kingston` and `ibm_fez`, which are IBM Heron r2 processors. IBM, IBM Quantum, Heron and Qiskit are trademarks of International Business Machines Corporation. This work is independent research by AlphaMorph Research and implies no IBM partnership, sponsorship or endorsement.

## References

See [REFERENCES.md](REFERENCES.md).
