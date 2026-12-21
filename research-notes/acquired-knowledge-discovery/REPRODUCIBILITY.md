# Reproducibility

> **Mandatory qualification (verbatim).** "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."
>
> **Required qualifications:** The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.

## What can be checked from this package

```sh
python3 -B verify_results.py     # NumPy only; about one second; ends with "ALL CHECKS PASSED"
python3 -B figures.py --check    # rebuilds figures/*.svg in memory and compares them
sha256sum -c SHA256SUMS          # on macOS: shasum -a 256 -c SHA256SUMS
```

**`verify_results.py` re-derives from `data/`:**
- per-run AUC from the five CONFIRM counts, and per-world AUC and TTD from the two runs, for all 8 arms. Per-run TTD is a supplied input, not reconstructed from a SELECT trajectory (the trajectories are not published); the verifier aggregates it and re-censors it for the horizon variants;
- the 10 registered tests: mean differences (within 10⁻⁸ of the published values), SDs (within 10⁻⁷) and win/tie/loss counts (exactly); 95% percentile bootstrap intervals and one-sided p-values with its **own** random stream (20,000 resamples over worlds), which agree with the registered values within 0.005 AUC, 1.0 evaluation and 0.01 in one-sided p;
- Holm over the 10 tests: within 10⁻⁹ of the published Holm values when calculated from the published one-sided p-values (both published to ten significant digits); and from its own p-values, used only for its own verdicts; every verdict and the four composites on both endpoints;
- the ceiling, floor and censoring counts behind the annotations;
- the per-budget descriptive table, start counts, long-baseline stops, references and headroom, inclusive CPU and the best- and mean-start energy-gap comparisons and the best-gap correlation with AUC;
- the equal-CPU differences (means within 10⁻⁸ of the published values, from the 2,880 matched rows; intervals with its own stream within 0.25 targets; exhausted-baseline counts);
- the registered reference row and 24 of the 28 post-hoc rows of the sensitivity grid, with its own stream. Letters near α can depend on the stream; such cells are reported as borderline.

## What is reported, not re-derived

- **The registered bootstrap stream** (not calculated by this script). The registered intervals and p-values are published in `data/qds1_registered_hypotheses.csv` to ten significant digits; the verifier reproduces them only within tolerance, with an independent stream.
- **The expensive-regime projection** (`data/qds1_projection_summary.csv`): required inputs withheld; the per-world projection rows are not published.
- **Four post-hoc grid rows** (not calculated by this script): the rank/sign tests, whose paired per-world inputs are in `data/`, and the three alternative registered bootstrap streams.
- **The ideal QAOA distribution summaries.** The ideal QAOA distribution’s mean ground-state probability and mean expected energy gap are reported summaries (values in the technical report). Their per-world inputs are in qds1_worlds.csv; verify_results.py does not average them.
- **The gate status and the supplementary integrity screen.** The verifier reads the reported frozen verdict status (`frozen_verdict_status`: OK) and the separate supplementary screen result (`supplementary_screen`: PASS); it reruns neither. The retrospective reproduced the screen from committed records. It did not repeat the salt-based selection authentication.

## What cannot be reproduced from this package

- **The experiment.** Re-running it needs the world generator, the world definitions, seeds and salt, and the discovery engine, which are withheld. Its per-world results can be re-analysed.
- **The selection authentication.** It depends on the sealed salt. It was checked by the frozen verdict; the retrospective review did not repeat it.

## Independent recomputation done for publication (not part of the package)

For this publication the registered analysis was re-implemented from the raw per-world run records, without the frozen analysis code. With the registered bootstrap stream and floating-point order, 928 registered-stream quantities (test statistics, intervals, p-values, Holm values, verdicts, counts, annotations, composites, and the compared descriptive, equal-CPU, projection and contrast values) matched the frozen verdict exactly or within 10⁻⁹; 42 independent-stream checks passed within their stated tolerances; all 28 post-hoc grid rows matched letter for letter. Not every field of the frozen descriptive output was compared. With an independent stream, every verdict and composite was unchanged.

## Execution environment (recorded)

- **Q-DS1 run:** NumPy statevector simulation and the discovery engine on a laptop CPU, 4 worker processes, 21 December 2026; about 1,000 CPU-seconds; no quantum processor; no money spent.
- **Package is self-contained:** it needs no quantum SDK and no network access.
