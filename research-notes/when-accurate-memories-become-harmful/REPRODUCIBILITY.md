# Reproduce the publication exhibits, not the experiments

From the package root, use Python 3.10+ and the standard library. No network, NumPy, raw archive or Git checkout is needed for the following checks:

```sh
python3 -B build_exhibits.py --check
python3 -B build_figures.py --check
```

Remove `--check` to regenerate the tables, three SVGs and plot-data CSV from the supplied aggregate exhibits. These commands do not execute any SHIFT-X learner, bootstrap any new intervals, or read any raw holdout. `evidence/MANIFEST.json` records the originating studies, the SHA-256 of every distributed code file and aggregate copy, block dimensions and charged CPU. It lists hashes of distributed files only: private study commit ids and digests of unpublished archive records were removed for publication, and eight frozen records are distributed as marked redacted copies (see `REDACTED-RECORDS.md`). The exact decimals in `evidence/effects.csv` preserve the archive's numeric values; human-facing tables round once. `PRECISION.md` resolves a display discrepancy without altering original records.

## What the archive already verified

- **01:** Verified raw coverage, episode pairing and all 12 effect point estimates; frozen intervals are preserved as archived. The distributed `evidence/01/units.csv` is the published candidate's per-unit aggregate, not a per-decision panel.
- **02:** The saved verification reconstructed all nine frozen contrasts, intervals and decisions from archived reward streams. `cumulative-results.json` is the separate post-result total; totals and equal-life reward differ.
- **03/04:** Existing separate implementations replayed scoring from recorded decisions and evaluator inputs, reproduced 12 and 16 contrasts respectively, and checked accounting. The `verification.json` reports are included as redacted copies (two private archive digests withheld in each; results unchanged). They do not independently confirm the exploratory 04 intervals from raw data; the candidate verifies those against the pinned archived analysis.

Scientific Python source is included per study, including tests and the read-only verifiers where archived. The published candidate does not include raw per-decision panels, reserved one-time opening markers, launch scripts, private host configuration, or operational ledgers. All original confirmation runs used NumPy 1.26.4; source inspection and fixture checks should not be confused with recreating the historical panels. Some frozen tests and authorship/launch guards have original Linux or archive preconditions; the portable reproduction contract here is the aggregate exhibit check above. Do not invoke any study runner with the registered holdout split, re-key, or retune. This closure does not authorize raw archive access or re-analysis.

For technical or publication review cite the study number, scenario, endpoint, direction, baseline, and evidence class in `EFFECTS.md`, not a rounded number alone. Existing pre-opening and reconstruction reviews were internal; no external peer review is claimed.
