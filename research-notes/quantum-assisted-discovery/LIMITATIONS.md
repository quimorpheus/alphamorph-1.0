# Limitations

## Synthetic problems and scale

- **Synthetic data only.** Every world and hardware instance is synthetic and made by one family of generators. Generalization to other generators, real AlphaMorph libraries or real-world tasks is untested.
- **Small problems.** Q-WARM1 used 16 or 18 binary variables, Q-HW1 12 or 16, and Q-WARM2 20: all small enough to solve exactly on a laptop. The study does not address problem sizes at which classical exact methods become impractical.

## Q-WARM1 (simulation)

- **Simulated quantum arms.** The quantum arms are noiseless statevector simulations. Their CPU time measures a simulator, not a quantum processor.
- **Ceiling effects.** Competent classical methods were near the observed ceiling in many worlds: the H4 comparator in 12 of 18, the H5 comparator in 8 of 18. Saturation can compress differences; the size of the gaps with more headroom is unknown.
- **Matched nulls.** They match *distributions under a common filter*, not computational effort.
- **Simulated annealing schedule.** The default schedule was common to all arms but not competitively tuned.
- **Distinct starts.** Simulated bifurcation returned fewer than 8 distinct starts in 15 of 54 runs, and the history-informed and shuffled-history arms in 3 of 54 runs each; those 8-evaluation scores include search-generated children.
- **Statistics.** H4's REVERSED verdict rests on a two-sided interval, not a Holm-adjusted reverse test. H5's NOT_SUPPORTED verdict is not an equivalence result. Descriptive comparisons carry no simultaneous coverage.
- **What H2 isolates.** H2 isolates the value of correctly aligned history. It does not attribute the whole H1 gain to history.
- **Not re-runnable from this package.** Q-WARM1 cannot be re-run from this package: the world generator, world definitions and discovery engine are withheld. Its per-world aggregates can be re-analysed.

## Q-HW1 (hardware)

- **Exploratory calibration, not a confirmatory test.** It covers one calibration day, two processors, eight instances at two sizes, and depth p = 1, with no error mitigation.
- **What retention measures.** It is a ratio of mean energies. It does not describe whole sample distributions, distance from the optimum, or discovery. It is unstable when the ideal-versus-uniform gap is small (two 12-variable instances).
- **Instance specificity** was not established, and the test had essentially no power at 16 variables. Fez had no shuffled-label control.
- **Downstream comparison.** It is descriptive, with 4 instances per size on Kingston and no classical heuristic. Exact classical starts were highest at 16 variables and tied at 12.
- **Values not re-derived here.** The readout-null, noise-model and effective-attenuation columns are reported from the frozen analysis. They rely on readout-check shots, calibration data and noise simulations that are not redistributed.
- **IBM job identifiers and account details are withheld.** Provenance of the hardware runs therefore rests on the execution summary and the per-circuit aggregates, not on public IBM job records.
- **Raw hardware samples are not published.** Raw hardware measurement samples are not included: the applicable IBM service terms for redistributing them under an open licence that permits commercial reuse could not be confirmed. The package instead gives the hardware mean energy of each of the 20 optimization circuits, an aggregate derived from its 2,048 recorded shots. Distribution-level hardware statistics beyond those reported (for example, other quantiles) cannot be checked from this package.
- **No extrapolation.** Results may not extend to larger problems, deeper circuits, other days, other processors or error-mitigated execution.

## Q-WARM2 (feasibility)

- The negative feasibility verdict applies to three declared generator revisions and their gates only. How much of the measured headroom came from enumeration-order effects was not isolated.

## Later work not included

- Other Track Q studies are outside this note and may be reported separately.

## Review

- **AI-assisted research.** The research was carried out with AI research agents under human direction.
- **Internal reviews, not peer review.** Reviews were internally commissioned AI reviews, some by a model of another vendor, and are not independent human peer review.
- **No external reproduction.** No external reproduction has taken place.
