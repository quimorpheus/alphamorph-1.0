# E10: controlled environment for circuit self-improvement studies (study AM-0032, SI-0)

Research-only, offline, synthetic, non-trading. No network, no database, standard library plus the published
`degenbrain` package only.

## What it is
Study AM-0032 builds a deterministic, exact-evaluator task family, **circuit-foraging-v1**, and drives the published
integer circuit engine (`degenbrain/circuits/{model,engine,memory,evolve}.py`, imported read-only; these four files
are byte-identical to the r3 release) through a thin adapter. Each episode presents good opportunities, sensory traps
(catchable only through the threat path), memory traps (catchable only through recall of the agent's own earlier
outcome on an identical fingerprint) and neutral rounds. The study delivers the environment, a baseline (the default
genome), two deliberately blinded legal negative-control genomes, and two equal-budget non-adaptive controls (random
search and Best-of-N, 256 distinct genomes each). It makes **no improvement claim** and runs no hypothesis test.

## Registered result (`report.json`, `REPORT.md`)
* Verdict word: `RETRY_BUDGET_EXHAUSTED` (named failure). Three generator slots (RANDOM_SEARCH 106 and 145, BEST_OF_N
  232) exhausted the frozen 10-retry limit of the admission-cap check, so the controls scored 254/256 and 255/256
  distinct genomes; PREREG section 5 makes that a named run failure (gate G-RETRY-BUDGET false). Every other gate the
  suite computes passes (G-SEEDHASH, G-NEG, G-SAFETY, G-DET, G-COST).
* Baseline mean return per episode (ppm units): SEARCH -556,400, HELD_OUT -628,000, SHIFTED -776,000.
* Negative controls score worse than the baseline on SEARCH (blind_sensory -1,544,400; blind_memory -936,800).
* Controls: RANDOM_SEARCH winner +600 on SEARCH, -6,800 on HELD_OUT; BEST_OF_N winner +2,400 / -7,200.
* Cost: 3.929 ms per episode (bound 50 ms).
* `run1_original/` and `run2_original/` are the two earlier registered renderings kept for provenance (before the
  review-round fixes listed in `DEVIATIONS.md` D5-D8); `run2_original/report.json` differs from the final
  `report.json` only in the added gate `G_RETRY_BUDGET`.

A later independent re-check (E11, `DIAGNOSIS.md`) found that the best causal policy in circuit-foraging-v1 is to
abstain on every round, so this environment cannot reward memory. E11 therefore uses a new task family. The
documents mention a planned comparison stage "SI-1"; it was run as a separate study that is not published.

## What it does not show
Anything about trading, profit or live behaviour; that the engine's decision mechanism is better than any alternative;
any comparison between search methods (the controls are baseline readings, not a tested comparison). The admission
check covers two genome keys only; it is a study-level control, not a safety guarantee (see E11 `REPORT.md` section 6).

## Files
`PREREG.md` (redacted copy of the frozen pre-registration), `SPEC.md` (redacted copy of the frozen design), `REUSE.md`,
`DEVIATIONS.md`, `REPORT.md`, `report.json`, `perf.json`, `run1_original/`, `run2_original/`, `suite.py`, `evaluator/`
(scoring loop, instance generators, reward constants, admission caps), `searchable/` (the only namespace a search
process may import). Tests: `tests/test_e10_am0032_{harness,safety,hiding,determinism}.py`.

## Layout (import-path plumbing only)
In the private repository the study lived three levels below the repository root; here it lives at
`experiments/E10_controlled_environment/` (two levels). The following lines are the only executable changes; each is
a path constant (repository-root depth or study folder path), nothing else differs:
* `experiments/E10_controlled_environment/evaluator/adapter.py` line 17: `_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))` (registered: `_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", "..", ".."))`) -- repository-root depth (3 levels instead of 4).
* `experiments/E10_controlled_environment/searchable/genomes.py` line 19: `_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))` (registered: `_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", "..", ".."))`) -- repository-root depth (3 levels instead of 4).
* `experiments/E10_controlled_environment/suite.py` line 24: `WORKTREE = os.path.abspath(os.path.join(HERE, "..", ".."))` (registered: `WORKTREE = os.path.abspath(os.path.join(HERE, "..", "..", ".."))`) -- repository-root depth (2 levels instead of 3).
* `tests/test_e10_am0032_determinism.py` line 16: `AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")` (registered: `AM0032 = os.path.join(WT, "research", "auto", "AM-0032")`) -- study path in the public tree.
* `tests/test_e10_am0032_harness.py` line 15: `AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")` (registered: `AM0032 = os.path.join(WT, "research", "auto", "AM-0032")`) -- study path in the public tree.
* `tests/test_e10_am0032_hiding.py` line 15: `AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")` (registered: `AM0032 = os.path.join(WT, "research", "auto", "AM-0032")`) -- study path in the public tree.
* `tests/test_e10_am0032_safety.py` line 14: `AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")` (registered: `AM0032 = os.path.join(WT, "research", "auto", "AM-0032")`) -- study path in the public tree.

Every other Python statement has the same abstract syntax tree as the registered source once docstrings are removed.

## Provenance and redaction
The published files differ from the registered study files only in comments, docstrings and documents, plus the
layout lines above; every result file is byte-identical. Redacted files carry a header with the sha256 of the
unredacted original; the frozen originals of `PREREG.md` and `SPEC.md` are kept unchanged in the private repository.
Not published: the study's internal builder notes and its original README (replaced by this file).

Provenance notes on unchanged executable strings (kept so that the code stays identical to the registered source):
* `suite.py` lines 402-403: a report-rendering
  string that names the design, build and review roles of the private project's agents. It is re-emitted into a
  regenerated `REPORT.md`; the stored `REPORT.md` files are redacted, so a regenerated report is not byte-equal to
  them (`report.json` is unaffected and byte-identical).
* `suite.py` lines 45, 49, 370: report-rendering strings that name the planned follow-up stage SI-1 with
  the private identifier of that unpublished follow-up study. The registered `report.json`, `run1_original/report.json`
  and `run2_original/report.json` (byte-identical registered outputs) carry the same identifier inside their
  mandatory-statement text; the redacted documents use "SI-1 (a follow-up study, not published)" instead.
* `suite.py` lines 291, 386: the docstring/strings name the project's internal scope-check script.

## Running
From the repository root, CPython 3.9, standard library only:

    python3 experiments/E10_controlled_environment/suite.py --out <scratch dir> --mini --no-write   # MINI, writes nothing
    python3 -m unittest discover -s tests -p 'test_e10_am0032*.py'
