# Data dictionary

All files are in `data/`. CSV files use comma separators and a header row. Derived values in the results tables are stored to six significant digits and counts as integers; `qhw1_hardware_mean_energies.csv` and the JSON instance file keep full floating-point precision, so contrasts and unstable retention ratios can be recalculated from the published inputs. Documents round values for display.

## Q-WARM1

**`qwarm1_per_world.csv`**: one row per world and proposal method.

| Column | Meaning |
|---|---|
| world | W01–W18 (neutral labels; generator seeds are withheld) |
| family | F1, F2, F3: three synthetic generator families, 6 worlds each |
| arm | proposal method; see the arm table below |
| confirm8_seed1..3 | verified held-out discoveries (of 48) after 8 evaluations, for each of 3 search seeds |
| confirm8_mean | mean of the three seeds: the unit of analysis |

| Arm | Method | Type |
|---|---|---|
| A_conv | conventional default library (all items) plus 7 single-item drops | baseline |
| B_rand | uniform random libraries of the target size | control |
| B2_randfilt | 1,024 random libraries of the target size; best 8 distinct by surrogate energy | classical |
| B2u_randfilt | 1,024 uniform random bitstrings (QAOA with both angles set to zero); best 8 distinct by energy: the matched null for E_qaoa1 | control |
| B3_relax | 1,024 samples from the regularized classical relaxation that seeds warm-start QAOA; best 8: the matched null for E_wsqaoa1 | classical |
| C_sa | simulated annealing on the history-based surrogate; best 8 distinct: **acquired history** | classical |
| C_shuf | the same on a surrogate whose history labels were shuffled: **shuffled history** | control |
| D_sb | ballistic simulated bifurcation (classical, quantum-inspired) | classical |
| E_qaoa1 | noiseless simulated QAOA p = 1, 1,024 samples, best 8 by energy | simulated quantum |
| E_qaoa1_raw | the same simulation, first 8 distinct samples without energy selection | simulated quantum |
| E_qaoa3 | noiseless simulated QAOA p = 3, best 8 | simulated quantum |
| E_wsqaoa1 | noiseless simulated warm-start QAOA p = 1, best 8 | simulated quantum |
| X_exact | the 8 lowest-energy libraries by exact enumeration | classical |

**`qwarm1_registered_hypotheses.csv`**: the five registered hypotheses.

| Column | Meaning |
|---|---|
| mean_difference | mean over worlds of arm minus comparator |
| ci95_low, ci95_high | registered 95% percentile bootstrap interval over worlds |
| wins, ties, losses | number of worlds |
| p_holm | Holm-adjusted one-sided bootstrap p-value |
| delta_registered | registered minimum mean difference for SUPPORTED (2 for H1 and H2, 0 otherwise) |
| registered_verdict | verdict under the registered rule (SUPPORTED: Holm p < 0.05 and mean ≥ the registered threshold; REVERSED: interval entirely below 0; otherwise NOT_SUPPORTED) |
| comparator_at_ceiling_worlds | worlds in which the comparator reached the observed ceiling |

**`qwarm1_composite_verdicts.json`**: the three mechanical composite verdicts.

**`qwarm1_start_counts.csv`**: per arm, the number of runs (54 = 18 worlds × 3 seeds), how many returned fewer than 8 distinct starting libraries, and the minimum.

## Q-HW1

**`qhw1_instances.json`**: the 8 synthetic instances.

| Field | Meaning |
|---|---|
| label | n12-a…d or n16-a…d |
| M | number of binary variables, which equals the qubits used |
| K | target library size |
| qubo | `c`, `h`, `J_upper`. Energy E(x) = c + Σ h_i x_i + Σ_{i<j} J_ij x_i x_j. A sample is an integer whose bit i is x_i (little-endian) |
| qaoa_params_real | (γ, β) of the p = 1 circuit. The cost phase is applied to energies min-max normalized to [0, 1]; the circuit starts from uniform superposition with the standard X mixer |
| mean_energy_uniform | exact mean over all 2^M bitstrings |
| mean_energy_ideal | exact noiseless circuit mean |
| mean_energy_ideal_shuffled_circuit_on_real | exact mean on the real objective of the ideal shuffled-label circuit |
| exact_top8 | the 8 lowest-energy bitstrings |
| ideal_samples | 2,048 draws from the ideal distribution (classical simulation), recorded before submission |

**`qhw1_hardware_mean_energies.csv`**: one row per optimization circuit run on hardware (20 rows): processor, instance, M, circuit (REAL, or SHUF for the shuffled-label control), shots (2,048) and mean_energy, the mean of E(x) over the recorded shots. Raw hardware measurement samples are not included: the applicable IBM service terms for redistributing them under an open licence that permits commercial reuse could not be confirmed. 

**`qhw1_instance_results.csv`**: one row per processor and instance.

| Column | Meaning |
|---|---|
| two_qubit_gates | number of two-qubit gates in the compiled circuit |
| retention | (uniform mean − hardware mean) / (uniform mean − ideal mean) |
| retention_ci95_low, retention_ci95_high | shot-bootstrap interval |
| retention_readout_null | (readout-null mean − hardware mean) / (uniform mean − ideal mean): the numerator's baseline is a readout-asymmetry null built from the job's readout-check shots (independent bit flips); the denominator is unchanged |
| model_global_depolarising, model_pauli_trajectory | retention predicted by the two noise models |
| low_energy_mass_hardware, low_energy_mass_ideal | share of samples among the lowest 1% of energies (reported from the frozen analysis) |
| specificity_label | REAL_BETTER, SHUF_BETTER, UNRESOLVED, or NOT_TESTED (no shuffled control) |
| specificity_contrast_ideal, specificity_contrast_hardware, specificity_ci95_low, specificity_ci95_high | mean energy of the shuffled circuit minus that of the real circuit, both on the real objective |
| bracket_position_phi | position between the pessimistic (0) and optimistic (1) model |
| inside_padded_bracket | whether the result falls inside the padded bracket |
| effective_attenuation_per_2q_gate | fitted net energy attenuation per two-qubit gate (not a physical gate error) |
| reported_2q_error_mean_used_edges | mean of the processor's reported two-qubit error on the couplings used |

**`qhw1_downstream_confirm8.csv`**: descriptive downstream comparison. Verified held-out discoveries (of 48) after 8 evaluations, mean of two disjoint 1,024-shot blocks, per Kingston instance and source of starting candidates (EXACT, HW_REAL, HW_SHUF, IDEAL, UNIF).

**`qhw1_execution.csv`**: one row per hardware job (A, B, C).

| Column | Meaning |
|---|---|
| processor | processor type |
| processor_qubits | physical qubits on the device |
| circuits | all circuits in the job |
| optimization_circuits | circuits of the optimization experiment |
| readout_check_circuits | circuits used only for the readout check |
| shots_per_circuit, shots_total, optimization_shots | shot counts |
| charged_resource_units | IBM resource units charged |
| date_utc | execution date |
| dynamical_decoupling, twirling, error_mitigation | execution settings |

**`bell_validation.csv`**: one summary row for the 4,000-shot two-qubit Bell-state check: processor, shots, number of correlated outcomes (00 or 11), charged resource units, date. The outcome distribution is not published.

## Q-WARM2

**`qwarm2_screen.csv`**, **`qwarm2_verdict.txt`**: the gate outcomes for the three declared generator revisions (12 development worlds each) and the overall verdict. Sanity requires all three of: no SELECT problem solved by a primitive-only library in any world; the true building blocks in pool order solving every SELECT and CONFIRM problem (count of failing worlds given); generator rejection rate ≤ 0.25.

## Website replay

**`figures/replay.json`**: per instance, normalized energy histograms (36 bins) for uniform and ideal, both exact over all 2^M states, with their means, and, for each real-label circuit, the recorded hardware mean energy (rounded to four decimals) and its retention, computed from the published full-precision means and serialized without display rounding (no hardware distribution). Replay uniform and ideal means are rounded to four decimals. The bins run from the minimum energy to the 99.5th percentile of energies over all states; higher energies are pooled in the last bin. Means use unbinned energies. Generated by `figures.py`. It replays recorded results only.
