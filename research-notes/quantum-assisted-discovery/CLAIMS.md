# Claim-to-evidence map

Each public claim, its status, and where it can be checked. "Recomputed" means `verify_results.py` re-derives it from `data/`. "Reported" means it is a value from a frozen analysis that the public data cannot fully re-derive, and the reason is given. Values taken from the frozen analyses, not recomputed: Holm-adjusted p-values, hardware shot-bootstrap intervals, readout-null estimates, noise-model predictions, effective attenuation, hardware low-energy masses, and the per-instance downstream means. Per-circuit hardware mean energies are published inputs derived from the unpublished raw shots.

| # | Claim | Status | Evidence |
|---|---|---|---|
| C1 | History-informed starting libraries produced 42.37 verified held-out discoveries out of 48, vs 27.48 for random starting libraries and 25.56 for shuffled history (18 worlds, 8 evaluations) | Registered H1 and H2, SUPPORTED; recomputed | `data/qwarm1_per_world.csv`, `data/qwarm1_registered_hypotheses.csv` |
| C2 | History-informed starts beat both controls in 18 of 18 worlds; +14.89 [+12.07, +17.85] and +16.81 [+13.54, +20.48] | Registered; win counts recomputed exactly, intervals recomputed by an independent bootstrap (agree within about 0.1) | same |
| C3 | Relative gain over random starts of about 54% (42.37 / 27.48 − 1 = 0.542) | Derived; recomputed | same |
| C4 | Simulated p = 1 QAOA beat its matched uniform null: 40.80 vs 36.65, +4.15 [+2.37, +5.87] | Registered H3, SUPPORTED; recomputed | same |
| C5 | Exact optimization beat simulated p = 1 QAOA: 45.50 vs 40.80, −4.70 [−6.69, −2.80] | Registered H4, REVERSED (two-sided interval below 0; not a Holm-adjusted reverse test); recomputed | same |
| C6 | Simulated warm-start QAOA 45.70 vs its classical relaxation sampler 45.15: no established increment | Registered H5, NOT_SUPPORTED; not an equivalence result | same |
| C7 | Random right-size subsets (best 8 of 1,024) scored 43.17, above simulated p = 1 QAOA; simulated bifurcation had the highest mean (46.00) | Descriptive | `data/qwarm1_per_world.csv` |
| C8 | Q-HW1 ran on IBM Kingston and IBM Fez, both IBM Heron r2 processors with 156 qubits; each circuit used 12 or 16 qubits | Execution record | `data/qhw1_execution.csv` (processor and qubit counts); circuit widths from `data/qhw1_instances.json` and `data/qhw1_hardware_mean_energies.csv` (M = 12 or 16) |
| C9 | 20 optimization circuits × 2,048 shots = 40,960 optimization measurements (26 circuits and 53,248 shots including readout checks) | Recomputed | `data/qhw1_execution.csv`, `data/qhw1_hardware_mean_energies.csv` |
| C10 | Separate 4,000-shot Bell-state check on IBM Kingston: 98.4% correlated outcomes (3,937 of 4,000) | Counts reported; percentage recomputed | `data/bell_validation.csv` |
| C11 | Median retention at 16 variables: 0.81 on Kingston and 0.62 on Fez; 0.62 at 12 variables on Kingston (two unstable instances) | Recomputed from the published per-circuit hardware mean energies (derived from the raw shots, which are not published), exact uniform means and independently simulated ideal means | `data/qhw1_instances.json`, `data/qhw1_hardware_mean_energies.csv`, `data/qhw1_instance_results.csv` |
| C12 | Improvement over random guessing survived on every device and size (lower bound > 0 in 4/4, 4/4 and 3/4 instances) | Frozen rule; bootstrap intervals reported, point estimates recomputed | `data/qhw1_instance_results.csv` |
| C13 | Independent readout asymmetry explains little of the retained improvement | Reported (the readout-null calculation uses readout-check shots, which are not published) | same |
| C14 | Two cheap noise models bracket the hardware at 16 variables; the pessimistic model under-predicts median retention by about 0.2 | Reported (the noise-model simulations are not re-run here) | same |
| C15 | Instance specificity was not established. At 16 variables all four contrasts were unresolved; at 12 variables three contrasts agreed descriptively with ideal; Kingston labels: 1 real better, 2 shuffled better, 5 unresolved | Contrasts recomputed from per-circuit hardware mean energies; intervals reported; labels checked against intervals | `data/qhw1_hardware_mean_energies.csv`, `data/qhw1_instances.json`, `data/qhw1_instance_results.csv` |
| C16 | In the descriptive downstream comparison (n = 4 per size), exact classical starting candidates were highest at 16 variables (48.0 of 48) and tied at 12 variables | Descriptive; group means re-aggregated from published per-instance means of two blocks; downstream discovery not re-run | `data/qhw1_downstream_confirm8.csv` |
| C17 | Q-WARM2 found no discriminating regime under the declared gates (pool-order solvability failed in 8, 4 and 12 of 12 worlds) | Gate table; admission re-checked from the gate columns | `data/qwarm2_screen.csv`, `data/qwarm2_verdict.txt` |
| C19 | Fewer than 8 distinct starts occurred in 15 of 54 simulated-bifurcation runs and 3 of 54 runs each for the history-informed and shuffled-history arms | Recorded start-count summaries (checked, not recomputed from run-level data) | `data/qwarm1_start_counts.csv` |
| C18 | Total quantum usage 0.395 IBM resource units; no monetary charge | Resource-unit sum recomputed; no monetary charge reported (no-cost access) | `data/qhw1_execution.csv`, `data/bell_validation.csv` |

## Claims not made

- No quantum advantage, speed-up or superiority over classical computing.
- A hardware discovery benefit was not established.
- Kingston specificity was unresolved at 16 variables, and Fez had no shuffled control.
- No equivalence between any two arms.
- No learned optimizer design, inheritance or recursive self-improvement.
- No production integration into AlphaMorph 2.0.
- No IBM partnership, sponsorship or endorsement.

## Withdrawn wording from internal records, not reused here

- A summary line labelling quantum warm starts as "falsified", withdrawn after cross-vendor review.
- Statements that the shuffled-history control shows the whole gain comes from history.
- Descriptions of warm-start QAOA as "a tie" with, or "deriving its value from", its relaxation.
- An earlier statement that hardware specificity was established at 16 variables.
- A "roughly twofold" noise-model error statement.
