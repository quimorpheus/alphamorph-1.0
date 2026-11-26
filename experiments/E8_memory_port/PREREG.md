# AM-0014 PREREG: public-reproducible port of AM-0002 (reproduction claim only)

[Public copy. Removed from this line: the draft label, the author role and two internal work-item identifiers.] Freeze = sha256 of this file recorded before any code was written.
The builder commits it verbatim FIRST (own commit) as `PREREG.md` in the original study directory; any interpretation goes to `DEVIATIONS.md` before results exist, never into this file.
Original study: AM-0002, [internal branch and revision removed] (accepted after independent review), dev base `9fa85d3`.
Published release: r3, commit `c952f36668d4420868f11e09d446bd0d3d6dd088`. Labels: VERIFIED / PROPOSED / SPECULATIVE.
Scope string in every output: `SHADOW_CIRCUIT_SYNTHETIC`: "These results concern shadow circuits on synthetic data; they say nothing about production decisions."

## 0. What kind of claim this is

NO claim about circuits, decisions or improvement. One narrow REPRODUCTION claim about a code path: "the AM-0002 study, run through published code only, yields
the same registered output as the original run". It is deterministic (seeded) and compared mechanically. AM-0002's own verdict is not re-judged: the port must
reproduce `no evidence of improvement` and its four FAILED bands exactly as they are; a "better" port outcome (e.g. a FAILED band turning PASS) is a
DIFFERENCE, not a success. Passing tests is not evidence of improved decision quality; none is claimed.

## 1. Hypotheses

H_repro (primary): the port (`memory_audit.py` of this study, run on the published tree c952f36 with the registered configuration = CLI default, 100 planted
seeds 5000-5099, 300 null seeds 6000-6299, 2,000 property sets, SyntheticFeed seed 7 x 400 tokens, secondary descriptive runs included) produces a `report.json` equal to the
original AM-0002 `report.json` (file sha256 `15c7d3e7836f155d13c215cdd3eb9ebbe4b853fcbe3edf86b305c87cd8e22569`, VERIFIED at the original study's final revision) after removing the allow-list of section 3.
H_closed: during that run every `degenbrain.*` module that is loaded is byte-identical to the published release file and lives under the published root.
H_core: the scientific core of the port (every definition listed in SPEC section 4 "frozen core") is AST-identical to the original `memory_audit.py` (sha256 `68f704a20b7c276772cb8bde580a15cd0431f0f242c1e23e671363aae909221e`).

## 2. Primary metrics and estimator (no statistics, exact equality)

M1 (primary, binary) `repro_exact`: leaf-by-leaf comparison of port `report.json` against the committed original, canonical JSON, floats as stored. The comparator returns the list of
differing JSON paths; empty list (after the allow-list) = exact. Verdict words, every band row (14 bands, PASS/FAILED + value + threshold) and every number are inside this comparison.
M1q (binary, same comparator) `repro_exact_quick`: the same on the QUICK configuration (`build_report(n_planted=6, n_null=6, procs=1, n_props=200, secondary=False, tab_tokens=120)`) against `reference_quick.json`,
produced by running the UNMODIFIED original `memory_audit.py` (original revision) in an overlay of the dev base before the port is run (SPEC step 2). It is a second, independent parameter set; it is not tuned.
M2 (binary) `closure_public`: after the full run, for every name in `sys.modules` starting with `degenbrain`: file under the published root, sha256 equal to the pinned manifest entry (derived from
`releases/r3/EXPORT-MANIFEST.json`, cross-checked with `git hash-object` against `c952f36:<path>` when the published repo is present), module path is in the manifest, none of the forbidden set
{`degenbrain.bench_replay`, `degenbrain.circuits.benchmark`, `degenbrain.brain`, `degenbrain.bridge`} was imported; and the scan sees >= 20 `degenbrain` modules (a scan that finds ~zero is vacuous = FAIL). (VERIFIED at design: the probe run loaded 22.)
M3 (binary) `core_unchanged`: AST comparison per top-level definition of port vs original (SPEC 4): frozen-core definitions identical; changed definitions are a subset of the declared edit list.
M4 (descriptive, never decides): number of differing paths, per-section list, wall time, interpreter.

## 3. Frozen comparison allow-list (the ONLY paths allowed to differ)

    /item     original "AM-0002"; port "AM-0014"
    /base     original "9fa85d3";  port "r3@c952f36668d4420868f11e09d446bd0d3d6dd088 (published tree)"
    /port     key exists only in the port report (published commit, manifest sha256, module count, forbidden-set result)
Any other differing path is a difference. Interpreter: Python 3.9.6 is the reference; another interpreter is a labelled sensitivity run and never decides.
`REPORT.md` text is not compared (titles name the item); its numbers are generated from the same dict.

## 4. Baseline and controls (they test the test)

Baseline = the original report.json (read-only) and, for the code-level control, the original `memory_audit.py` source.
N1 (comparator must FAIL on a wrong pipeline; end-to-end): run the port QUICK pipeline with exactly one seeded corruption each, compare against `reference_quick.json`: (a) planted seed range 5001 instead of 5000;
   (b) R6 engagement table with SyntheticFeed seed 8 instead of 7; (c) UNL genome `mem_base_w_ppm` 450000 instead of 500000. Each must give a NON-empty differing-path list (3/3). If any gives "exact" the comparator
   or the quick reference is vacuous for that component: VOID.
N1b (comparator unit control): five in-memory perturbations of the committed port report: flip one band result; change one float in a seed aggregate by one unit in its last printed digit; change the verdict word; delete one key of the R6 table; change `n_decisions` by 1.
   5/5 must be detected; and an identical copy must be reported exact (otherwise VOID).
N2 (closure/guard must FAIL on non-public code; negative control on the unported logic): (a) the ORIGINAL `engagement_table_synthetic` (from the committed reference text of the original source) executed under the port's import guard must raise `NonPublicModuleError`
   (it imports `bench_replay`, `benchmark`, `brain`): the unported logic fails the closure test. (b) A temp package root placed first on `sys.path` containing `degenbrain/circuits/engine.py` with one byte appended: guard/boot must raise and name the module.
   (c) A fabricated import of `degenbrain.bench_replay` and of `degenbrain.circuits.benchmark` must raise. 4/4.
N3 (positive control of the scan): the unmodified run passes M2 with >= 20 modules (guards against a scan that sees nothing).
N4 (determinism): quick report sha256 identical in-process twice and in subprocesses with PYTHONHASHSEED 1 and 2.
N5 (anti-copy): the committed port `report.json` minus `secondary_descriptive` is recomputed from scratch in the clean interpreter by the test suite and must equal the commit (so the port report cannot be a copy of the original file); the secondary section is covered by M1 only.

## 5. Data and split

Synthetic only, no database, no network, no production copy. There is NO discovery/held-out split and nothing is tuned: the registered configuration is the original one (its internal discovery/held-out waves 0-35 / 36-59 and seed ranges are reproduced unchanged).
Sample: one full registered run, one quick run, N1 x3 quick runs, controls N1b/N2/N3/N4/N5. The only randomness is seeded: no sampling error, no test statistic, no multiplicity correction.

## 6. Decision rule (registered words)

    REPRODUCED          M1, M1q, M2, M3 all true and N1, N1b, N2, N3, N4, N5 all as stated.
    NOT REPRODUCED      M1 or M1q false, or M2 false, or M3 false. REPORT states every differing path; PORT-NOTES.md gives its cause (diagnosis allowed AFTER the verdict) and states which numbers in the
                        port REPORT come from the port. Thresholds, seeds, allow-list and constants are not edited to obtain a match.
    VOID                any of N1-N5 fails (the instrument is not trustworthy): report INCONCLUSIVE, repair the tool, re-run only the controls; the primary comparison is evaluated once, after the controls pass, and reported either way.
"No evidence of reproduction" = every outcome other than REPRODUCED. REPRODUCED says only that the AM-0002 study code and its numbers do not depend on non-public code; it says nothing about the real circuit.
A port that fixes or "improves" a number is NOT REPRODUCED.

## 7. Reference outcome being reproduced (VERIFIED by reading the committed original)

Result word `no evidence of improvement (at least one registered band FAILED, or quick run)`. Bands: A1_pins PASS, A2_property PASS, A4_ratio 0.8982 PASS, A4_n_held 600 PASS, A4_power 1.0 PASS, A5_cover_def 0.93 PASS,
A5_false_improvement_def 0.0 PASS, A5_cover_unl 0.89 FAILED, A5_false_improvement_unl 0.01 PASS, A6_peek_raises 1.0 PASS, A6_noguard_false_improvement 0.1867 FAILED, A6_shuf_cover 0.8867 FAILED, A6_shuf_planted_lcb 0.34 FAILED,
A7_engagement_table PASS (7,923 decisions, 0 own-zero locked drive>0). (The values are copied for readability; M1 compares the file, not this table.)

## 8. Known confounds and risks (PROPOSED unless marked)

* The original R6 table ran `brain.SyntheticFeed` + `bench_replay.BenchLayer` + `benchmark.run_fixture`; the port runs `braincore.feed.SyntheticFeed` + `runtime.CircuitLayer` (+ an audit subclass, same recording) + `braincore.fixture.run_fixture`.
  The release claims an identical circuit hash chain (docs/BRAIN-CORE.md). VERIFIED at design: the R6 table of the 400-token run is identical in the probe (0 differing paths, internal design-stage probe), and the whole QUICK report of the public-tree probe equals the quick report of the unmodified original run in a 9fa85d3 overlay (0 differing paths, internal design-stage probe). If the full run differs, that is a real finding.
* The reference outcome is known before the port is built, so M1 is a consistency check, not a blind prediction; the guards against a motivated match are M3 (core AST-frozen), N1 (comparator sensitivity), N2 (closure), N5 (no copying).
* `degenbrain/config.py`, `brain.py`, `store.py`, `circuits/store.py`, `research_eval.py` differ between dev base and the published tree; the port never loads the dev copies (guard + clean interpreter). A static import scan used during development resolves imports against the development tree and cannot see public-only modules; that is a process confound for publication eligibility, not for M1-M3.
* Interpreter / float formatting differences across Python versions could change rounded floats: reference-interpreter rule, other interpreters are sensitivity only.
* Load: the full run takes ~13 min wall at load (AM-0002 notes); no result depends on wall time.

## 9. Stopping and freeze

No stopping rule: one registered run. Deviations are logged in `DEVIATIONS.md` before any result run and are never edits of this file.
