# Data dictionary

All files are in `data/`. CSV files use comma separators and a header row. Counts are integers; CPU times, energy gaps and the equal-CPU summary's `baseline_evals_mean` are stored to six significant digits; registered statistics and the summary differences and interval bounds to ten significant digits. Booleans are `true` / `false`. Documents round values for display. World labels W01–W24 are neutral (W01–W08 family F1, W09–W16 F2, W17–W24 F3, in the order of the registered analysis); world definitions, generator seeds and the selection salt are withheld.

Arms (see TECHNICAL-REPORT §3):

| Arm | Method |
|---|---|
| A_default | conventional default library: all items plus 7 single-item drops (no history) |
| B_rand | 8 uniform random libraries of the target size (no history) |
| B2u | 1,024 uniform random bitstrings, 8 lowest surrogate energy: the matched null for E_qaoa1 and E_hwmodel |
| C_shuf_sb | simulated bifurcation (SB) on the surrogate with item identities shuffled (knowledge-off control) |
| C_strong | SB on the TRAIN-history surrogate: the history-informed classical warm start |
| X_exact | exact 8 lowest-energy libraries of the surrogate |
| E_qaoa1 | noiseless simulated ideal QAOA p = 1, 8 lowest-energy distinct of 1,024 samples |
| E_hwmodel | the same distribution through the declared noise model (not hardware) |

## `qds1_runs.csv`: one row per world, arm and run (384 rows)

| Column | Meaning |
|---|---|
| world, family | W01–W24; F1 (compositional), F2 (decoy), F3 (larger) |
| arm, run | arm name; run 1 or 2 (run seeds shared by all arms within a world) |
| n_starts | distinct starting libraries the arm supplied (≤ 8) |
| confirm_8 … confirm_128 | verified held-out discoveries (CONFIRM, of 48) of the library ranked best on SELECT so far, after 8, 16, 32, 64 and 128 evaluations (it can fall at a later cut when a library with more SELECT hits replaces it) |
| ttd | evaluations until the search first reached the oracle-level SELECT count; 129 if not reached within 128 (a supplied value; SELECT trajectories are not published) |
| cpu_s_8 … cpu_s_128 | inclusive measured CPU seconds at each cut: TRAIN probes (surrogate arms), surrogate formulation, the arm's own proposal or solver CPU and search CPU; CONFIRM scoring is not charged |
| pre_search_cpu_s, solver_cpu_s | measured CPU before the search, and of the arm's own proposal or solver step |
| start_best_energy_gap, start_mean_energy_gap | surrogate energy of the best start, and mean surrogate energy of the starts, above the surrogate optimum (C_shuf_sb measured on the true surrogate) |
| long_evals, long_confirm, long_stopped_by_cap, long_prefix_identical | A_default and B_rand only: the separate 512-evaluation trajectory's realised evaluations, final CONFIRM, whether it stopped by the proposal cap, and whether it coincided with the 128-evaluation run on their common prefix |

Per-run AUC = (confirm_8 + confirm_16 + confirm_32 + confirm_64 + confirm_128) / (5 × 48).

## `qds1_worlds.csv`: one row per world

| Column | Meaning |
|---|---|
| pool_items | number of candidate library items (16 or 18) |
| n_train, n_select, n_confirm | split sizes (24, 32, 48) |
| oracle_select_threshold | SELECT problems solved by the generator's true building blocks: the TTD threshold |
| ref_none_select, ref_none_confirm | primitive-only reference counts on SELECT and CONFIRM |
| ref_all_default_confirm, ref_oracle_confirm | CONFIRM of the all-items library and of the true building blocks (oracle; evaluator-only, not a ceiling) |
| observed_max_confirm | the world's observed maximum CONFIRM over every arm, run, cut, reference, long run and matched cut: the registered ceiling used by the annotation counts |
| train_probes, train_probe_cpu_s | number of TRAIN probe runs (1 + M + M(M − 1)/2) and their CPU |
| noise_model_F, noise_model_2q_gates | the noise model's mixing weight F = (1 − 5.6 × 10⁻⁴)^N and N = 3M(M − 1)/2 |
| qaoa_ideal_ground_state_probability, qaoa_ideal_expected_energy_gap | ideal p = 1 QAOA distribution: probability of the surrogate optimum, and expected energy above it |

## `qds1_per_world_endpoints.csv`

Per world and arm: `auc` and `ttd`, each the mean of the two runs. These are the registered endpoints (computed in the registered floating-point order).

## `qds1_registered_hypotheses.csv`: the 10 registered tests

| Column | Meaning |
|---|---|
| hypothesis, arm, comparator, endpoint | DS-H1…DS-H5; AUC or TTD |
| delta | registered practical threshold (0.04 AUC and 8 evaluations for DS-H1, DS-H5; 0 otherwise) |
| mean_difference, sd | over 24 worlds; AUC: arm − comparator; TTD: comparator − arm (evaluations saved) |
| ci95_low, ci95_high | registered 95% percentile bootstrap interval (20,000 resamples over worlds) |
| p_one_sided, p_holm | one-sided bootstrap tail p = (1 + #{bootstrap mean ≤ δ}) / 20,001, and Holm-adjusted over the 10 tests |
| wins, ties, losses | worlds with a positive, zero or negative difference |
| verdict | REVERSED if ci95_high < 0; else SUPPORTED if p_holm < 0.05 and mean ≥ delta; else NOT_SUPPORTED |
| annotation | ceiling, floor or censoring annotation (applies only to NOT_SUPPORTED) |
| comparator_at_ceiling_worlds, comparator_at_floor_worlds, both_censored_worlds | counts behind the annotations |

## `qds1_composite_verdicts.json`

The four composite verdict words for the primary (AUC) and co-primary (TTD) endpoints, endpoint agreement, the frozen verdict status and the supplementary integrity screen result.

## `qds1_equal_cpu.csv`: matched equal-CPU rows (2,880)

Per world, surrogate arm, long baseline (A_default or B_rand), run and cut: the arm's inclusive CPU at that cut, the evaluations the baseline's 512-evaluation trajectory had made at that CPU, the baseline's CONFIRM there, `baseline_exhausted` (the matched CPU exceeded the baseline trajectory's terminal CPU; it is then scored by its final library) and `baseline_stop` (`budget` or `stagnated`, i.e. stopped by the proposal cap).

## `qds1_equal_cpu_summary.csv`

Per arm, baseline and cut: the mean over worlds of (arm CONFIRM − baseline CONFIRM at equal CPU), its reported 95% bootstrap interval, the mean matched baseline evaluations and counts of exhausted, cap-stopped and no-evaluation baselines. Descriptive, without multiplicity control.

## `qds1_projection_summary.csv`

Expensive-regime **projection** (not a measurement), per arm, baseline, variant and cut: mean difference and reported interval, capped baseline cuts and shortfall. `literal`: cost = measured pre-search CPU + 1.2 s × realised evaluations; `probes_priced`: cost = 1.2 s × number of TRAIN probes + measured solver CPU + 1.2 s × realised evaluations. The baseline receives floor(cost / 1.2) evaluations. Per-world projection rows are not published, so this file is reported, not re-derived.

## `qds1_sensitivity_posthoc.csv`: POST-HOC sensitivity grid

One row per analysis (row 00 is the registered analysis as a reference; rows 01–28 are POST-HOC). Columns `DS-H1_auc` … `DS-H5_ttd` give the verdict letter: S = SUPPORTED, N = NOT_SUPPORTED, R = REVERSED; for the rank/sign-test row, Wilcoxon / sign test (Holm-adjusted one-sided support; nominal two-sided reversal). The three "other bootstrap stream" rows repeat the registered analysis with different resampling streams. None of these analyses replaces or upgrades a registered verdict, and no adjustment covers the search across variants.

**Qualification fields.** `qds1_registered_hypotheses.csv`, `qds1_sensitivity_posthoc.csv`, `qds1_equal_cpu_summary.csv` and `qds1_projection_summary.csv` end with a `qualification` column (the two summaries also carry a `regime` column: MEASURED, cheap-regime, descriptive, or PROJECTION, not a measurement), and `qds1_composite_verdicts.json` has `mandatory_qualification_verbatim` and `required_qualifications`: the mandatory qualification sentence (verbatim) and its required companions, which must accompany every use of these results.
