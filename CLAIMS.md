# Claims ledger

Status words: **Supported** = reproduced from files in this repository. **Negative** = tested, no effect found. **Attributed** = stated from private work that this release does not let you re-run; cited, not reproduced. **Not claimed** = deliberately absent. `tools/claim_check.py` verifies that every evidence reference exists and that the numbers quoted in the documents equal the stored experiment outputs.

| # | Claim | Evidence | Status |
|---|---|---|---|
| C1 | A hash-chained ledger built with `degenbrain.store.Ledger` verifies read-only; a flipped body byte, swapped row content and a deleted row are each detected at the first offending sequence number | E0, `tests/test_e0_ledger_demo.py` (3 tamper cases + untouched-copy control) | Supported (synthetic ledger) |
| C2 | The E0 ledger head is identical on CPython 3.9.6, 3.12.3 and 3.14.0 (macOS arm64) | E0 on three interpreters: `experiments/E0_ledger/expected_e0.json`, `reproduce.sh` | Supported |
| C3 | On a fully synthetic graduation-shaped history, legacy pricing pays the whole virtual quote reserve for a position closed on a post-graduation reserve state (vToken = 0); capped pricing does not | E1, `tests/test_e1_phantom_diagnostic.py` (with a valid-state negative control and a generator-equality test) | Supported (mechanism on synthetic data) |
| C4 | The validator flags exactly the five phantom-shaped rows of that history | E1 | Supported (synthetic data) |
| C5 | The project's internal replay of its deployed engine on recorded real data also showed this artefact; its figures are withheld from this release | private internal report (not part of this release) | **Attributed, not reproducible here; figures withheld** |
| C6 | The strategy lab promotes genomes with a positive held-out interval in a planted-edge world and none in an all-losing world, for seed 1 | E2, `tests/test_e2_lab_selfcheck.py` | Supported for one seed |
| C7 | The four published benchmark artefacts record overall verdict `NO_IMPROVEMENT` in every run, and class-B paper-executed mean return per closed trade is negative with the recorded 95% interval below zero in every run and window | E3, `results/` | Supported as a statement about the published files; interpretation limited by limitations 3-7 |
| C8 | The four published benchmark artefacts are the files that were released | E3 hash check, `tests/test_e3_results_integrity.py` | Supported (integrity of the published, redacted files only) |
| C9 | Evolutionary selection improves out-of-sample performance | none on real data; on synthetic worlds see C16 (no significant advantage over random search) | **Not claimed** |
| C10 | Circuit or learning components learn, or specialist votes add information | none | **Not claimed** |
| C11 | Any strategy, book or system is profitable | none; every measured paper return is negative | **Not claimed** |
| C12 | The deployed engine's paper P&L, equity or win rate | withheld: affected by the artefact described in DATA.md | **Not published** |
| C13 | The libraries import only the Python standard library and open no network connection | `tools/check_stdlib_only.py`, `tests/test_stdlib_only.py` | Supported (static import scan) |
| C14 | Over seeds 1-50, the lab's search (evolutionary or random at an equal budget) promotes nothing in the synthetic null world | E4, `tests/test_e4_search_controls.py`, `experiments/E4_search_controls/expected_e4_seeds1-50.json` | Supported (synthetic worlds, one budget) |
| C15 | Over seeds 1-50, the search finds the planted synthetic edge in most seeds (42/50 for both methods) | E4 | Supported (synthetic worlds, one budget) |
| C16 | At an equal number of evaluated genomes, evolutionary search's promoted champions have higher holdout value than random search's | E4: 21 vs 14 paired wins, sign test p = 0.31 | Negative (no significant difference on synthetic worlds) |
| C17 | The search also promotes a mechanical artefact of the data generator (inventory-capped sells in the 'losing' world) in about half the seeds | E4 | Supported (synthetic worlds); a reason for data-validity checks, not a property of real markets |
| C18 | The per-class and per-policy benchmark tables are copied exactly from the four published artefacts | E5, `tests/test_e5_benchmark_tables.py`, `docs/BENCHMARK-TABLES.md` | Supported (published files only; rows are policies, not model measurements) |

The owners of the private work behind C5 and C7 have not confirmed the original wording of those claims; the conservative wording above is used, and no figure without support is published.

## Limitations
1. **E1 uses synthetic data.** It shows the mechanism, not that it occurred on any real token; any real-data occurrence is attributed to private work and its figures are withheld (C5).
2. **E2 is a self-check with one seed; E4 extends it to 50 seeds on synthetic worlds only.** Rates on real data, through the full replay, or at other search budgets are not shown. The execution-cost parameters it uses are synthetic placeholders (`docs/execmodel-params.json`), not fitted on real trades.
3. **E3 verifies artefact integrity only.** The benchmark was not re-run; its input database is private. Aggregates of real trades and inference-spend fields were removed before release, so the published files differ from the originals; the original hash is recorded as attribution and is not verifiable from this repository.
4. **One regime.** The benchmark data are about five days of a falling market on one launchpad (about 3,300 tokens). Nothing generalises beyond that.
5. **Reused held-out window.** The same later window served as "test" for more than one analysis; corrections for multiple comparisons are applied within, not across, studies.
6. **Components not released.** The benchmark also scored circuit and hosted-model policies whose code is private; their entries are present in the artefacts but cannot be reproduced here.
7. **Phantom check not applied to the benchmark.** The benchmark replay is separate code and was not checked for phantom-shaped closes. The four runs end before the two tokens on which the engine's phantom closes were observed, which is evidence but not a test.
8. **Determinism** is shown on CPython 3.9, 3.12, 3.14 on macOS. the E0 head and the E2 output are byte-identical on all three. Linux and other platforms are untested.
9. **Reviews.** This tree contains no review attestations (a hash cannot contain approvals of itself). Any independent reproduction or review is published separately and names the tree hash it covers.
