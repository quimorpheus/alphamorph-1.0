# E8: Public-code reproduction of a memory engagement audit and counterfactual-episode memory arm (study AM-0014)

Scope (SHADOW_CIRCUIT_SYNTHETIC): "These results concern shadow circuits on synthetic data; they say nothing about production decisions."

**Result class: SYNTHETIC. Port verdict (registered word): `REPRODUCED`. Reproduced scientific verdict: `no evidence of improvement` (four registered bands FAILED). Nothing here is evidence of better decisions, profitability or trading ability.**

## 1. Question
Study AM-0014 asks one narrow question: does an earlier internal study of the circuit memory (AM-0002: a hippocampus engagement audit plus a counterfactual-episode memory arm on synthetic worlds) give exactly the same registered output when it is run on the code published in this repository, and on nothing else? The original study imported modules that are not public (an internal benchmark-replay layer, the private benchmark runner and configuration). AM-0014 is the pre-registered port that removes that dependency and checks the result.

## 2. Motivation
A result that can only be produced with private code cannot be checked by readers. If the AM-0002 numbers depend only on the published memory, engine and statistics modules, readers can re-run them; if the port gives different numbers, the original result depended on unpublished code and must be treated as unverifiable. The scientific content of AM-0002 (whether counterfactual episodes would help the memory circuit) is reported here as it is, with its negative outcome; the port does not re-judge it.

## 3. Pre-registered hypotheses and acceptance criteria (`PREREG.md`, frozen before any code was written)
* **H_repro (primary)**: the port, run on the published r3 tree with the registered configuration (100 planted seeds 5000-5099, 300 null seeds 6000-6299, 2,000 property sets, SyntheticFeed seed 7 x 400 tokens, descriptive secondary runs), produces a `report.json` equal to the original study's `report.json` (stored as `ref/original_report.json`, sha256 `15c7d3e7836f155d...`), leaf by leaf, outside the frozen allow-list `/item`, `/base`, `/port`.
* **H_closed**: every `degenbrain` module loaded during the run is byte-identical to the published release file (pinned sha256 in `public_manifest.json`, taken from `releases/r3/EXPORT-MANIFEST.json`) and lives under the published root; four non-public module names are blocked at import time.
* **H_core**: every definition of the study's scientific core (51 names) is AST-identical to the original source (`ref/memory_audit_am0002.py.txt`); only four declared definitions may differ.
* Decision rule (section 6): `REPRODUCED` iff M1 (exact registered report), M1q (exact quick report against a quick run of the unmodified original), M2 (public-only closure with at least 20 modules) and M3 (frozen core) all hold and every control N1-N5 behaves as stated; any control failure makes the run `VOID`. A port that "improves" a number is `NOT REPRODUCED`.
* Controls: N1 three seeded corruptions of the pipeline must each be detected; N1b five in-memory perturbations of the report must each be detected and an identical copy must compare equal; N2 the original R6 function, a modified published file and fabricated imports of non-public modules must each be refused by the guard; N3 the closure scan must see the study modules (positive control); N4 the quick-report hash must not depend on `PYTHONHASHSEED`; N5 a full recompute must equal the stored report (the stored report is not a copy of the original).

## 4. Method and setup
* `memory_audit.py` is the original study file with four declared edits (E1-E4): the import header (boot the guard instead of a repository-relative `sys.path`); the R6 engagement-table function (the published `braincore.fixture.run_fixture`, `braincore.feed.SyntheticFeed` and `circuits.runtime.CircuitLayer`, with a small `AuditLayer` subclass that records the same `(type, candidate, obs_id, token, body)` tuples the original audit layer recorded); `build_report` (item and base strings, one added `port` key evaluated last); report and CLI strings. All 51 other definitions are AST-identical to the original (tested in `inner_tests.py`, class M3CoreAst).
* `public_boot.py` verifies the sha256 of the 66 pinned files (`degenbrain/**`, `risk.json`, `risk.sha256` of r3) and of `releases/r3/EXPORT-MANIFEST.json` before anything is imported, refuses a foreign `degenbrain` that is already imported, and installs a meta-path finder that raises `NonPublicModuleError` for any `degenbrain` module that is not pinned or is one of four blocked names. `closure()` re-hashes every loaded module after the run. These files are unchanged in r8, so the r3 pins still hold.
* The study itself (unchanged science): synthetic worlds of 60 waves x 25 cells with 12 context types; in the planted world each context type has a hidden mean return (tau = 1), in the null world none. A memory arm scores each held-out cell (waves 36-59, 600 cells) with the mean return of the episodes retrieved by the real `circuits.memory.Episodic` and drives the real `circuits.engine.hippo_drive`. Arms: PROD (the candidate's own and baseline episodes only), CF (plus counterfactual, walk-labelled episodes pooled with the baseline source), SHUF (CF with labels shuffled among already-resolved cells: a label-shuffle control) and PEEK (CF whose own outcome is visible before its query: a leakage control that the leakage audit must catch). Two memory genomes: `def` (k = 5, baseline weight 250,000 ppm) and `unl` (k = 8, 500,000 ppm, which unlocks baseline-only drive). Metric: rank information coefficient (IC) of the arm's score against the realised return within each wave, averaged over held-out cells, with a wave-clustered 90% interval (`degenbrain.bench_stats.mean_test`). The registered IMPROVEMENT rule for one seed requires the lower bounds of IC(CF), IC(CF) - IC(PROD) and IC(CF) - IC(SHUF) above 0, engagement at least 0.20 and a clean leakage audit; Holm correction over the two genomes.
* R1 pins the drive threshold behaviour of the real memory and engine functions; R2 checks six properties of the counterfactual memory over 2,000 random episode sets; R6 tabulates memory engagement on the published SyntheticFeed (seed 7, 400 tokens) through the published circuit layer.

## 5. Results (all from `report.json`; registered run, Python 3.9.6)
**Reproduction (the registered claim of AM-0014).** `compare.py report.json ref/original_report.json` finds 0 differing paths outside `/item`, `/base`, `/port`. The import closure (`/port/closure`) lists 22 `degenbrain` modules, all under the published root, all with the pinned sha256, none blocked (`hash_mismatch`, `outside_root`, `forbidden_loaded` empty). The quick configuration of the port equals the quick run of the unmodified original (0 differing paths; printed sha256 of report.json + REPORT.md `380642dcfa7ba1cb...`, see section 13). Verdict: `REPRODUCED`.

**Reproduced scientific outcome (the original study's registered bands, unchanged).** Result word `no evidence of improvement (at least one registered band FAILED, or quick run)`; 10 of 14 bands PASS, 4 FAILED:

| band | registered rule | value | threshold | result |
|---|---|---|---|---|
| A4_ratio | planted world, `unl` genome: IC(CF) / oracle IC | 0.8982 | >= 0.8 | PASS |
| A4_n_held | held-out cells per seed (minimum) | 600 | >= 500 | PASS |
| A4_power | share of planted seeds with Holm IMPROVEMENT, `unl` | 1.0 | >= 0.8 | PASS |
| A5_cover_def | null world: 90% interval of IC(CF) covers 0, `def` | 0.93 | >= 0.93 | PASS |
| A5_false_improvement_def | null world: IMPROVEMENT rule before Holm, `def` | 0.0 | <= 0.07 | PASS |
| A5_cover_unl | null world: 90% interval of IC(CF) covers 0, `unl` | 0.89 | >= 0.93 | FAILED |
| A5_false_improvement_unl | null world: IMPROVEMENT rule before Holm, `unl` | 0.01 | <= 0.07 | PASS |
| A6_peek_raises | leakage audit raises on PEEK in every null seed | 1.0 | 1.0 | PASS |
| A6_noguard_false_improvement | guard-less rule declares PEEK an IMPROVEMENT in null seeds | 0.1867 | >= 0.5 | FAILED |
| A6_shuf_cover | null world: 90% interval of IC(SHUF) covers 0 | 0.8867 | >= 0.93 | FAILED |
| A6_shuf_planted_lcb | planted world: share of seeds with lower bound of IC(SHUF) > 0 | 0.34 | <= 0.1 | FAILED |

A1 (characterisation pins), A2 (0 property violations in 2,000 sets) and A7 (engagement table) PASS.

Effect sizes (seed means over 100 planted / 300 null seeds; `report.json` `r3_planted_L0`, `r4_r5_null_L0`): in the planted world the oracle IC is 0.6189; IC(CF) is 0.5559 for `unl` (ratio 0.8982) and 0.5271 for `def` (ratio 0.8516), IC(PROD) is close to zero (-0.0062 `unl`, 0.0029 `def`) and IC(SHUF) is 0.0029. With the default genome the counterfactual episodes never reach the circuit-visible drive (engagement 0.000), so `def` never meets the IMPROVEMENT rule (Holm rate 0.0); with `unl` engagement is 0.9999 and the Holm rate is 1.0. In the null world (oracle IC 0.0) the mean IC(CF) is -0.0028 (`unl`) and -0.003 (`def`); the IMPROVEMENT rule fires in 0.01 (`unl`) and 0.0 (`def`) of seeds before Holm and in none after Holm.

**Interpretation.** On the planted synthetic world the counterfactual memory arm recovers about nine tenths of the oracle's rank information, but the registered guards that were meant to show that this signal is not an artefact of the interval procedure fail: the 90% intervals cover zero in only 0.89 (CF) and 0.8867 (SHUF) of null seeds instead of at least 0.93, the shuffled-label control has a lower bound above zero in 0.34 of planted seeds, and removing the leakage guard makes the PEEK arm pass the rule in only 0.1867 of null seeds instead of at least half. The study therefore registers `no evidence of improvement`: the planted-world signal is not separated from its null and shuffle controls at the registered standard. The reproduction shows that this negative outcome, and every number behind it, comes from published code.

R6 engagement table (SyntheticFeed seed 7, 400 tokens): 7,923 circuit decisions over 19 candidates; 2,468 decisions with no own episodes, of which 0 had a positive memory drive; for candidates whose genome keeps baseline-only memory locked (k x w < 2,000,000) the drive>0 total is exactly 0 (A7 PASS). The synthetic feed is far denser than any live stream; this table says nothing about live engagement.

Secondary runs (descriptive, not registered): with weaker planting (tau = 0.3, 50 seeds) IC(CF) is 0.1451 (`unl`) against an oracle IC of 0.2458 and the Holm rate is 0.42; in regimes where own and baseline episodes are plentiful (L1, L2) the CF arm adds nothing over PROD (Holm rate 0.0 for both genomes).

## 6. Baselines and controls
Baselines: the PROD arm (no counterfactual episodes) and the oracle IC (the planted context means). Negative controls: SHUF (label shuffle), PEEK with and without the leakage guard, the null world, and the `def` genome (CF episodes cannot reach the drive). Reproduction controls N1-N5 (section 3) all behaved as registered (`inner_tests.py`, 65 tests, classes N1Corruptions, N1bComparator, N2Guard, M2Closure, N4Determinism, N5AntiCopy).

## 7. Negative and inconclusive outcomes
* The original study's own result is negative/inconclusive: `no evidence of improvement`, four FAILED bands (table above). It is reproduced, not changed.
* The reference outcome was known before the port was built, so the reproduction is a consistency check, not a blind prediction; the guards against a motivated match are M3 (frozen core), N1 (comparator sensitivity), N2 (closure) and N5 (no copying).

## 8. Limitations
* Synthetic worlds and a synthetic feed only. Nothing is measured on real or recorded data.
* The reproduction was registered on Python 3.9.6; this release reports the interpreters on which it was re-run (REPRODUCING.md). The comparator compares floats exactly as stored (4 decimal places after rounding in the report).
* The closure audit covers modules loaded in the parent process; forked pool workers inherit the guard, but a module first imported inside a worker would not be listed in `/port/closure`.
* The equivalence of the original benchmark-replay audit path and the published `CircuitLayer` path rests on the equal R6 table of this run and the equal quick run, not on a general proof.
* `public_manifest.json` pins release r3. r8 changes no file under `degenbrain/`, so the pins hold here; a release that changes a pinned file needs a new manifest and a new pre-registered comparison.
* `make_manifest.py --verify` with git checks also require the checkout's HEAD to be the r3 commit; run it on `git checkout r3` or on an extracted tarball (no `.git`).

## 9. What this does NOT establish
That counterfactual episodes help the memory circuit, that any circuit makes better decisions, any property of real markets or of the live engine, profitability, or that the port is equivalent to the original outside the tested configurations.

## 10. Reproduce (standard library only, no network; nothing is written outside `--out`)
```bash
cd experiments/E8_memory_port
python3 memory_audit.py --quick --out /tmp/e8q                     # quick run, prints 380642dcfa7ba1cb372bb0f3f7ad0e9018119ad3f01bbd30a6366239375f0d26
python3 compare.py /tmp/e8q/report.json ref/reference_quick.json   # exit 0: 0 differing paths
python3 memory_audit.py --procs 6 --out /tmp/e8                     # registered configuration
cmp /tmp/e8/report.json report.json                                 # byte-identical to the stored registered output
python3 compare.py /tmp/e8/report.json ref/original_report.json     # exit 0: 0 differing paths outside /item /base /port
python3 -m unittest -v inner_tests                                  # 65 tests (includes a full recompute)
```
Always pass `--out`: the default output directory is this folder, and a run without `--out` would overwrite the stored `report.json` and the generated part of `REPORT.md` (with identical bytes when the run reproduces). `bash reproduce.sh` (repository root) runs the quick check. Runtime: see REPRODUCING.md.

## 11. Files
| file | role |
|---|---|
| `PREREG.md` | frozen pre-registration (public copy; internal identifiers redacted, see below) |
| `memory_audit.py` | the study (original with declared edits E1-E4) |
| `public_boot.py`, `public_manifest.json` | import guard and the 66 pinned r3 file hashes |
| `compare.py` | exact JSON comparator with the frozen allow-list |
| `make_manifest.py` | regenerates/verifies `public_manifest.json` from `releases/r3/EXPORT-MANIFEST.json` |
| `inner_tests.py` | 65 tests: ported original tests (assertions unchanged) plus reproduction, closure, AST and control tests |
| `report.json` | stored output of the registered run |
| `REPORT.md` | generated report (byte-identical to what `report_md()` produces) plus public hand-written notes after the marker line |
| `ref/original_report.json` | the original study's registered report (sha256 `15c7d3e7836f155d...`) |
| `ref/reference_quick.json` | quick report of the unmodified original code |
| `ref/memory_audit_am0002.py.txt` | the original study source, used by the AST and guard tests (one docstring line redacted) |
| `../../tests/test_e8_am0014_port.py` | outer tests: runs `inner_tests.py` in a clean interpreter, comparator CLI, import scan, wording |

## 12. Port notes and deviations (public summary of the development notes)
* **Differences to the original**: code edits E1-E4 above; output paths `/item` (AM-0014 instead of AM-0002), `/base` (the published tree instead of the original base revision) and `/port` (new). The R6 table is the only place where the original used non-public code; its table is equal in the registered run. According to the development probe (not re-checkable from this repository), the original run loaded 33 `degenbrain` modules, 9 of them absent from the release and 5 different; the port loads 22, all published (re-checked here by `closure()`).
* **Tests**: 39 original tests ported with unchanged assertions (pins, neff, counterfactual memory, metric, leakage, registered bands, engagement, determinism, scope); the original full-report test is replaced by N5 (same comparison, the `port` block checked separately); 26 tests added for M1-M3 and N1-N5.
* **Deviations logged before any result** (none changes a registered criterion, constant, seed, allow-list entry or decision rule): the root search also requires `releases/r3/EXPORT-MANIFEST.json` next to the fixture so that a development checkout is never taken as the root; `boot()` also verifies the export manifest's sha256 when present; `boot()` is idempotent for the same root and refuses a second, different root; the closure block repeats its evidence lists next to `ok`; the manifest tool pins the release and commit and flags unlisted files; the registered run used `--procs 6` (fork pool).
* **Review**: the study was built against the frozen pre-registration, then reviewed by an independent reviewer run by the project (an AI agent separate from the builder) before it was accepted; no human review.

## 13. Documented source adaptations in this release (details and hashes: PROVENANCE.md)
* `memory_audit.py`: two module-docstring passages that named an internal revision, internal file paths and an internal freeze record were rewritten. Two report strings in `report_md` (declared edit E4): the generated-by sentence now names `experiments/E8_memory_port/memory_audit.py` instead of the internal study directory, and the R6 table heading now says "through the published CircuitLayer (AuditLayer)" instead of "through BenchLayer" (the original's non-public audit layer, which the port does not use); the section comment above that function is corrected likewise. The hash that `memory_audit.py` prints covers `report.json` and the generated `REPORT.md` text, so the quick-run hash pinned in `reproduce.sh` and section 10 changes with these two strings (`6aee1d13672a39ee...` -> `380642dcfa7ba1cb...`); the quick `report.json` itself is unchanged (with the two strings reverted, the same run gives the old hash). `report.json` is unaffected (byte-identical).
* `ref/memory_audit_am0002.py.txt`: one docstring line (internal study-directory paths -> "the original study's SPEC.md / PREREG.md", `(sha256 in <internal record>)` -> `(sha256 recorded at freeze)`) and the generated-by string in its `report_md` (internal study-directory path -> "the original study's `memory_audit.py`"); no frozen-core definition is affected; original sha256 `68f704a20b7c2767...`, published `e6ae3c368cd32450...`. `inner_tests.py` pins the published value (`REF_SHA`).
* `inner_tests.py`: the outer-test file name in the docstring; a pointer to this README; the absolute-path probe regex in `test_report_json_format` is written as `"/" + r"Users/|..."` (same regex) so that the release path scan does not match the test itself; `REF_SHA` as above; the declared-edit shape test expects `report_md` statements `[1, 3, 16]` to differ from the reference (16 is the R6 heading corrected above). Two test-harness changes, found when the full inner suite was run from clean clones of this tree (they failed there before the change; the study code they test is unchanged): `test_overrides_only_near` also excludes `__firstlineno__` and `__static_attributes__`, class attributes that CPython 3.13 and later add to every class (the study ran on 3.9); and the negative control `test_closure_detects_a_planted_foreign_module` points its fake module at a path just outside the published root, because in this tree the study folder lies inside the root (in the study tree it lay outside, so `memory_audit.py` served as the outside path). The closure scan itself is unchanged.
* `REPORT.md`: the generated part is what `report_md()` produces (regenerated after the two report-string corrections above; it differs from the study's file only in those two lines); the development builder notes after the marker line (internal tooling and process narration) were replaced by the public notes in that file.
* `PREREG.md`: internal identifiers redacted in place (author role, work-item identifiers, an internal branch and revision, internal file and study-directory paths, an internal review-approval label, the description of an internal tool and the name of a local environment); every hypothesis, metric, threshold, seed, allow-list entry and decision rule is unchanged. The frozen original's sha256 is `9abff92597b4803e...`.
* `tests/test_e8_am0014_port.py`: public version of the study's outer test module. Removed because they need the private development history: W0 (pre-registration commit order and a private freeze record) and W3 `test_diff_subset_and_no_engine_files` (diff scope against the private base). Kept with unchanged assertions: W1, W2, W3 import scan and negative control, W3 no-bytecode check, W4.
* Not published: the development SPEC (internal build instructions; its scientific content is in PREREG.md and this README), PORT-NOTES.md and DEVIATIONS.md (summarised in section 12), the study's development README. `REPORT.md` still says "see PORT-NOTES.md" in its generated part: that sentence is produced by the code and points to the development notes summarised in section 12.
* The stored outputs (`report.json`, `ref/original_report.json`, `ref/reference_quick.json`) are byte-identical to the study's records. The original reports carry the base revision label `9fa85d3`, which the r3 PROVENANCE.md already names.
