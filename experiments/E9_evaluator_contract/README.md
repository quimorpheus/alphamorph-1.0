# E9: Same-null evaluator discrimination contract on synthetic data (study AM-0035)

**Result class: SYNTHETIC. Registered verdict: `CONTRACT_VERIFIED_SIZE_NOT_ESTABLISHED` (the contract discriminates; the strict size gate is not met: "M0 STRICT SIZE NOT ESTABLISHED"). The registered result is `report_v1_defective_q1q2q3q4.json`; `report.json` is a post-outcome corrective, exploratory run with no registered claim (section 7).** This study tests test machinery on synthetic data. It says nothing about any real evaluator, policy, market or decision.

## 1. Question
If two evaluator implementations are compared on synthetic null data, can a "generate once, feed both" contract reliably show that a cluster-robust test keeps its nominal false-positive rate while a naive test that ignores clustering does not, and does the contract fail closed when it is built wrongly? Concretely: (a) does a paired comparison on identical, immutable inputs separate the two evaluators; (b) is the cluster-robust evaluator's false-positive rate at most 0.05; (c) are six deliberate construction mistakes each caught by a structural check rather than silently producing a clean-looking result?

## 2. Motivation
Comparisons of evaluators are easy to get wrong in ways that produce plausible numbers: each side draws its own random data, row signs are substituted for cluster signs, clusters are relabelled, inputs are mutated in place, replicates go missing, or a crash is silently counted as "no rejection". An earlier internal study made the first kind of mistake in its own negative control. This study builds the comparison so that each of these mistakes leaves a structural signature (an input-digest mismatch, a record-count or missing-call assertion, or a crash routed to its own cell) and measures the size of the two evaluators on the same replicates.

## 3. Pre-registered hypotheses and decision rule (`PREREG.md`, frozen before any code was written)
* **H_oracle**: on six fixed tiny tables, the closed-form wave-sign variance equals full 2^G sign enumeration to 1e-9 and agrees with the row-sign variance only where clusters are singletons.
* **H_digest**: on the honest path the generator's `input_digest` equals both evaluators' independently recomputed digests in exactly every replicate (fraction 1.0).
* **H_mutant**: each of six mutants (separate RNG per evaluator, row-sign substitution, cluster relabelling, in-place input modification, a missing evaluator call, an evaluator crash) is caught by its documented structural signature.
* **H_control** (primary): on S1 (30 clusters of 8 rows, null, 3,000 replicates) the naive IID evaluator's Wilson 95% lower bound on its false-positive rate (FPR) exceeds 0.07 and the lower bound of the paired difference FPR_iid - FPR_cr1 exceeds 0.
* **H_size** (two separate fields): `nominal_compatibility` = the cluster-robust (CR1) evaluator's Wilson 95% interval contains 0.05; `strict_size_gate` = its upper bound is at most 0.05.
* **H_repro**: two renders of the report from the same stored records are byte-identical.
* Verdict words, in order: `CONTRACT_DEFECTIVE` (digest or mutant failure), `SYNTHETIC_CONTROL_NONDISCRIMINATING` (H_control fails), `CONTRACT_VERIFIED_SIZE_NOT_ESTABLISHED` (strict size gate fails), `CONTRACT_VERIFIED`. The registered run is executed exactly once; nothing is re-tuned after a result.

## 4. Method and setup
* `gen.make_replicate`: one generator call per replicate (seed string `am0035:<scenario>:<delta>:<rep>`); each cluster gets a random sign and magnitude, each row small noise (scale 0.1); values and cluster ids are immutable tuples; the sha256 `input_digest` is frozen before any evaluator runs.
* `evaluators.eval_cluster_robust`: two-sided test from `degenbrain.bench_stats.mean_test` (cluster-robust CR1 standard error, `t_upper`), no decision when fewer than 5 clusters; `evaluators.eval_iid`: the deliberately naive negative control (population SD over rows, df = n - 1, clustering ignored). Both recompute the digest from the exact tuples they receive. `degenbrain/bench_stats.py` is the published file, unchanged (same git blob as in r3).
* `contract.run_paired`: generate once, feed the same replicate to both evaluators, record both decisions including undefined and crashed ones, fail closed on record-count and missing-call violations. `gates.py`: Wilson intervals, the paired McNemar-style interval, the four separate gate fields. `mutants.py`: the six contract-breakers, each routed through the real contract functions. `battery.py`: scenarios S1 (primary) and S2-S6 (diagnostic: all singletons; unequal sizes with one cluster of 40; 3 clusters, below the minimum; zero variance; one cluster holding 150 of 250 rows). Registered sizes: S1 3,000 replicates, S2-S6 2,000 each, 500 replicates per mutant.
* `run_study.py --registered`: the single registered entry point (about 1-2 minutes).

## 5. Results (registered artifact `report_v1_defective_q1q2q3q4.json`)
| field (S1, 3,000 null replicates) | value | 95% interval |
|---|---|---|
| FPR, cluster-robust (CR1) | 0.049 (147 rejections) | Wilson [0.041836, 0.057318] |
| FPR, naive IID | 0.495 (1,485 rejections) | Wilson [0.477127, 0.512886] |
| paired difference FPR_iid - FPR_cr1 | 0.446 (IID-only 1,338, CR1-only 0) | [0.428213, 0.463787] |
| digest match fraction | 1.0 in every scenario S1-S6 | |
| mutants caught | 6 of 6 (see the caveat in section 7) | |

Gate fields: `contract_integrity` true, `synthetic_control_discrimination` true, `nominal_compatibility` true, `anti_conservative_evidence` false, `strict_size_gate` false ("M0 STRICT SIZE NOT ESTABLISHED"), `mutant_fail_closed` true. Overall verdict `CONTRACT_VERIFIED_SIZE_NOT_ESTABLISHED`: the contract separates the two evaluators by a wide margin, and the cluster-robust evaluator's estimated size is compatible with 0.05, but its upper bound 0.0573 exceeds the strict 0.05 bar, so strict size is not established (CLAIMS.md C37: Inconclusive). The protocol named this the most likely outcome before the run.

Diagnostic scenarios (registered cell counts; not gated): with all-singleton clusters (S2) both evaluators reject in 105 of 2,000 replicates (0.0525); with unequal cluster sizes (S3) the cluster-robust evaluator rejects in 254 of 2,000 (0.127) and the naive one in 1,398 of 2,000 (0.699); with one dominant cluster (S6) they reject in 1,425 of 2,000 (0.7125) and 1,764 of 2,000 (0.882). So the cluster-robust evaluator is close to nominal only when clusters are many and equal-sized; with strongly unequal clusters it over-rejects under the null as well. With 3 clusters (S4) it gives no decision in all 2,000 replicates (by design); with zero variance (S5) neither evaluator rejects.

## 6. Baselines and controls
The naive IID evaluator is the negative control (it must over-reject); the six mutants are the positive controls for the contract's own integrity (each must be caught); S2 (singletons, where the two evaluators should agree: identical counts 105 / 2,000) and S5 (zero variance) are sanity checks; the tiny-table oracle checks the variance algebra exactly. The unit tests (27; `tests/test_e9_am0035_*.py`) cover the oracle cases, the honest path, each mutant and regression tests showing that each catch depends on the real contract functions.

## 7. Provenance of the two report files, and the disclosed defects
* **Registered result**: `report_v1_defective_q1q2q3q4.json`, the output of the first and only authorised execution of `run_study.py --registered`, produced by the code revision at the time of registration. An independent review run by the project (an AI reviewer separate from the builder) then found four defects in that revision's aggregation and mutant code (Q1-Q4, below). They are disclosed and **preserved**: the registered artifact is not corrected. The S1 gate numbers above are identical in both report files.
  * Q1: the per-replicate cell label was an 8-way priority label that could hide the other evaluator's decision when one evaluator was undefined or crashed (in S4 the registered file shows `cr1_undefined: 2000` and not the IID split; the corrected code reports IID 1,278 rejections of 2,000, 0.639, in the exploratory file).
  * Q2: some mutants used hand-written loops or constructed their own "caught" signal instead of exercising the real contract functions. The registered `mutant_results` (all six true) are therefore evidence of that earlier mechanism only, not of the corrected mechanism.
  * Q3: there was no hard digest check before any FPR was computed (all digests matched, so no number was affected).
  * Q4: the generator oracle test did not exercise the real generator.
* **Exploratory file**: `report.json` comes from a second execution of the registered command after the Q1-Q4 code corrections. That execution was not authorised under the protocol's run-once rule; it is labelled POST-OUTCOME CORRECTIVE / EXPLORATORY and supports no registered claim. It shows what the corrected code produces (16-cell status table, per-evaluator marginals, diagnostic rates with intervals).
* **Later corrections without a new registered run**: the missing-replicate mutant now omits exactly one evaluator call for one replicate id (the generator is called N times, one evaluator N times and the other N - 1 times), a shared precondition rejects any record with a missing call, and the scenario runner rejects a short record list before any rate is computed. These change mechanics and preconditions only; the honest-path output is unchanged (the released code reproduces `report.json` byte for byte, REPRODUCING.md).
* **Registered revision**: the code revision that produced the registered artifact is not part of this release. The project re-ran it offline on the published r3 `degenbrain/` and obtained the registered file byte for byte (sha256 `4863c660372f886c...` before the scope-string adaptation below); that check is project-run and cannot be repeated from this repository.

## 8. Limitations
* Synthetic data only, from this study's own generator; no claim about any recorded or real data stream.
* The 0.07 pass band for the naive evaluator and the S1 shape were chosen for continuity with an earlier internal study, not derived from first principles; they were frozen before any result.
* The six mutants are specific historical mistake classes, not a complete taxonomy of evaluator-comparison errors.
* `min_clusters = 5` is the floor of the reused `bench_stats` code; S4 exercises the undefined path, not the floor's correctness.
* The cluster-robust evaluator over-rejects with strongly unequal cluster sizes (S3, S6); the primary scenario has equal clusters.
* Size was estimated at one alpha (0.05) and one primary design; no power curve under a planted effect was computed in this milestone.

## 9. What this does NOT establish
That any evaluator used anywhere is correctly sized, any real-data finding, any improvement of decisions, profitability, or that the cluster-robust test is valid for unequal cluster sizes. The verdict words describe only whether this synthetic contract is sound and how its two evaluators are sized on its own battery.

## 10. Reproduce (standard library only, no network, no database)
```bash
python3 experiments/E9_evaluator_contract/run_study.py --registered --out-dir /tmp/e9   # about 1-2 minutes
cmp /tmp/e9/report.json experiments/E9_evaluator_contract/report.json                   # byte-identical to the exploratory file
python3 -m unittest discover -s tests -t . -p 'test_e9_*.py'                            # 27 tests
```
Never run it with the default `--out-dir .` inside this folder: that would overwrite `report.json`. The registered artifact cannot be regenerated by the released code (its schema predates the Q1 correction); its S1 gate values equal those of the re-run, which `tools/claim_check.py` checks. `bash reproduce.sh` (repository root) re-runs this study into a temporary directory and compares.

## 11. Files
| file | role |
|---|---|
| `PREREG.md` | frozen pre-registration (public copy; internal identifiers redacted) |
| `gen.py`, `evaluators.py`, `contract.py`, `gates.py`, `mutants.py`, `battery.py`, `run_study.py` | the study code (as accepted after review) |
| `report_v1_defective_q1q2q3q4.json` | THE registered result (defects Q1-Q4 disclosed, not corrected) |
| `report.json` | post-outcome corrective / exploratory run, no registered claim |
| `../../tests/test_e9_am0035_{oracle,contract,battery}.py` | 27 unit tests |

`PREREG.md` refers to sections of the development specification, which is not published (it contains internal build instructions). Its references map as follows: SPEC 2.1 the generate-once contract (`gen.py`, `contract.py`); 2.2 the two evaluators (`evaluators.py`); 2.4 the six mutants (`mutants.py`); 2.5 the scenarios (`battery.py`); 2.6 the gate fields (`gates.py`); F1/F2 the read-only reuse of `degenbrain/bench_stats.py`; F4 the six tiny-table oracle cases (`tests/test_e9_am0035_oracle.py`); section 3 the seed convention; section 0 the scope (synthetic milestone only); sections 5.1-5.3 the unit tests; section 6 the single registered run.

## 12. Documented source adaptations in this release (details and hashes: PROVENANCE.md)
* `report_v1_defective_q1q2q3q4.json` and `report.json`: the value of the top-level key `scope_note` (one line) named an internal database file and two internal study identifiers; it now reads "This M1 study reads no database and makes no claim about recorded data. A replicate-paired comparison on recorded data is a separate, future study and is not part of this result." Every other byte is unchanged. Registered file sha256: original `4863c660372f886c...`, published `cbaca6aabbb8fb6d...`; exploratory file: original `372d12a293352799...`, published `0b8f3f8ea876136b...`.
* `run_study.py`: the same `scope_note` string literal (so that the released code reproduces the published `report.json` byte for byte), and an output-directory example in the docstring.
* `evaluators.py`: the repository-root line `_REPO_ROOT = ...` climbs three directory levels instead of four (folder location in this tree); a docstring phrase naming another internal study.
* `mutants.py`: two docstring phrases naming another internal study, and the label "(QA Q2 fix)" in the module docstring, now "(fix for review finding Q2)". No code change (AST identical apart from docstrings).
* Tests: the study-folder path (`experiments/E9_evaluator_contract`), one docstring path and one comment naming an internal probe file. Assertions unchanged.
* `PREREG.md`: internal identifiers redacted in place (draft label and freeze bookkeeping, author role, work-item identifiers, other internal study identifiers, the name of an internal file, the internal study-directory path in section 7, now "in the original study directory"); hypotheses, metrics, bands, sample sizes and decision rule unchanged. The frozen original's sha256 is `f28581da6e09d9ac...`.
* Kept: the top-level JSON key `card` in both report files (and in `run_study.py`) is the field name for the study identifier (`AM-0035`); renaming it would change the registered artifact beyond the `scope_note` adaptation.
* Not published: the development SPEC, the development README, REPORT.md (review-round narration), REUSE.md and INTEGRATION.md (internal adoption notes). Their scientific content is in this README.
