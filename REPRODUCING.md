# Reproducing the AlphaMorph Research releases (this tree: r11.2)

Requirements: CPython >= 3.9, standard library only. No network, no credentials, no database, no GPU. The unit tests, E0 and `reproduce.sh` write only temporary files. The commands documented below for E8, E9, E10, E11, `tools/e11_heldout_recompute.py` and `tools/e12_archival_reproduction.py` write to the output or scratch directories you pass. Other scripts in the tree have other defaults ("Where other scripts write", below). This is a description of the code, not a security boundary.

```bash
# Full suite PREREQUISITE (r10): a git checkout outside /tmp and /var/folders; see "E12 and E13 (r10)" below.
python3 -m unittest discover -s tests -t . -p 'test_*.py'
bash reproduce.sh            # runs E0-E13 (E4: seeds 1-3 of the stored 50; E7: one engine-driven unit and the public sides of the acceptance checks; E8: the quick configuration; E9: the registered command into a temporary directory; E10/E11: unit tests, MINI runs and the E11 salt commitments), compares with the stored outputs; exit 0 when everything matches
FULL_E4=1 WORKERS=4 bash reproduce.sh   # all 50 E4 seeds (about 7 min on 7 cores; output does not depend on WORKERS)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py
# E8 registered configuration (100 planted + 300 null seeds); always pass --out
(cd experiments/E8_memory_port && python3 memory_audit.py --procs 4 --out /tmp/e8 && cmp /tmp/e8/report.json report.json && python3 compare.py /tmp/e8/report.json ref/original_report.json)
# E9 registered command; never use the default --out-dir inside the study folder
python3 experiments/E9_evaluator_contract/run_study.py --registered --out-dir /tmp/e9 && cmp /tmp/e9/report.json experiments/E9_evaluator_contract/report.json
```
`reproduce.sh` accepts `PYTHON=/path/to/python`. Use a fresh interpreter (`python -I` is not required; the scripts add the checkout to `sys.path` themselves).

**Optional install.** `python3 -m pip install .` (in a virtual environment) installs the `degenbrain` package with version `0.11.2`. The package has no runtime dependencies; pip fetches only the build backend (`setuptools>=61`). The tests, `reproduce.sh` and the experiments do not need the install: they always run from the checkout.

## Research Release 11.1 (merge of r11 and r10.2)
r11.1 adds r11 (E14) to this history (PROVENANCE.md, Research Release 11.1). The commands in this file and their expected outputs are unchanged; the newest manifest is `releases/r11.1/EXPORT-MANIFEST.json`. E14's own verification procedure cannot currently be executed from the public release alone (`experiments/E14_eim_behavioural_integrity/ERRATA.md`).

r11.2 adds the E14 files that r11 omitted and an E14 verification command (PROVENANCE.md, Research Release 11.2; `experiments/E14_eim_behavioural_integrity/ERRATA-r11.2.md`). The other commands in this file and their expected outputs are unchanged; the newest manifest is `releases/r11.2/EXPORT-MANIFEST.json`. E14 label recomputation from the published raw evidence (standard library only, a few seconds, writes only to a temporary directory; `--rerun` adds the re-execution of the validation, several CPU-minutes):

```bash
python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py              # last line: ALL MATCH
python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py --rerun      # adds the re-run
```

The E14 study README's own step 1 (`tools/validate_v52.py verify ../evidence/runs`) still stops, because the P6 raw files are withheld, and it would write inside the checkout; use the command above. Its limits are listed in the erratum update.

## Research Release 10.2 (documentation only)
r10.2 changes documentation and release metadata only (PROVENANCE.md, Research Release 10.2). Every command in this file is unchanged, and so is every expected output; the newest manifest is `releases/r10.2/EXPORT-MANIFEST.json`.

## Research Release 10.1 (maintenance; no result changed)
r10.1 changes documentation, metadata, one default path, the release verifier and the claims checker (PROVENANCE.md, Research Release 10.1). The commands above and below are unchanged, with one exception:
- **E11 seal directory.** `cf2/sealed.py` no longer has a default seal directory, because the registered default pointed five directories above the file, outside the checkout. To open a sealed set by hand, set `AM0041_SEAL_DIR` to a directory that holds `seal.json` (a copy of `seal-salts.json`) before importing `cf2.sealed`. Without the variable, the module holds no seal path (`SEAL_DIR`, `SEAL_PATH` and `LEDGER_PATH` are `None`). The functions that need the seal raise `RuntimeError`, and `openings()` returns an empty list without touching the filesystem.
- `tools/e11_heldout_recompute.py` already sets the variable to its scratch directory, so its use and output are unchanged.

**E12 seal directory (unchanged registered code; limitation).** E12 `cb1/sealed4.py` still defaults its seal directory to `audit/si-v4-seal` five directories above the file, i.e. two levels above the repository root, outside the checkout (`SEAL_DIR = os.environ.get("AM0054_SEAL_DIR", ...)`). It is registered code and is not changed. Importing the module writes nothing. `create_seal` would create that directory and `seal.json` there, and `open_set` would append to `openings.jsonl` there. The unit tests, `reproduce.sh` and `tools/e12_archival_reproduction.py` do not call these functions (the archival tool removes `AM0054_SEAL_DIR` from its environment and imports the module for its set definitions only); the r10.1 validation runs confirmed that nothing was created at that location. The registered driver `acra.py` calls them in its `seal` command and its registered stages. Before calling them by hand or through `acra.py seal`, set `AM0054_SEAL_DIR` to a scratch directory. Two further limitations:
- **Registered stages refuse the override.** In registered mode `acra.py` stops with "AM0054_SEAL_DIR override refused in registered mode" when the variable is set (`acra.py`, `preflight`), so the registered stages always use the default location outside the checkout. They also require the private CPU-guard scope and are not meant to be re-run from a public tree.
- **The earlier-seal check is an `assert`.** The import-time check that the seal path does not contain `si-v2-seal` or `si-v3-seal` (`cb1/sealed4.py`) is a plain `assert` on the whole path. Python skips it under `-O` or `PYTHONOPTIMIZE`.

**How the r10.1 archival reproduction was run.** The project ran `tools/e12_archival_reproduction.py` on a disposable clone of the release, under the macOS sandbox (`sandbox-exec`) with a profile that lets the operating system refuse every file write except to the run's output and temporary directories. This restriction is enforced outside Python, by the operating system; it does not depend on any Python-level guard. The run checks that the sandbox refused no write attempt, that the clone (`git status --porcelain --ignored` and a content hash), the run's HOME and the directories beside and above the clone are unchanged, and that the E12 default seal location does not exist afterwards. A control run with a deliberately added write two directories above the clone was refused by the sandbox and failed. The records are kept with the release record, outside the tree.

**Where other scripts write.** Not exhaustive, and not a security boundary.
- E12 `acra.py`: `--out` defaults to `run/` inside the E12 directory of the checkout (a repository-local write). Its `seal` command and registered stages write to the seal directory, by default outside the checkout (above).
- E12 `probe/p0_validity.py`: writes `p0_<key namespace>.json` next to itself, inside the checkout (repository-local).
- E13 `acra2/tools/pilot.py`: writes to the output directory given as its required `out` argument.

**Run records.** A tree cannot contain the results of runs on itself without changing its own hashes. The project's runs of r10.1 are kept with the release record, outside the tree, and each record names the commit it covers. The runs are: the full unit suite and `reproduce.sh` from a clean clone on several interpreters, an install into an empty virtual environment, the default E11 held-out re-computation and the E12 archival reproduction. The r9 and r10 measurements below remain valid for the unchanged scientific code and outputs.

## E10 and E11 (r9)
```bash
# quick checks (also run by reproduce.sh; seconds): unit tests, E10 MINI run, E11 MINI search, salt commitments
python3 -m unittest discover -s tests -t . -p 'test_e1[01]_*.py'
python3 experiments/E10_controlled_environment/suite.py --out /tmp/e10 --mini --no-write   # writes nothing; stdout sha256 071e8623b53b4fb7...
python3 experiments/E11_architectural_self_improvement/suite.py search --out /tmp/e11 --mini && shasum -a 256 /tmp/e11/champions.json   # 9a51fb9e17f56d93...
(cd experiments/E11_architectural_self_improvement && python3 -c "import json,hashlib; from cf2 import sealed as S; s=json.load(open('seal-salts.json')); print({k: hashlib.sha256(s[k].encode()).hexdigest() == S.COMMITMENTS[k] for k in S.COMMITMENTS})")
# E11 held-out re-computation from the published salts (POST-REGISTRATION EXPLORATORY), in an empty scratch directory
S=$(mktemp -d) && python3 tools/e11_heldout_recompute.py --scratch "$S" --workers 4          # FINAL scores
S=$(mktemp -d) && python3 tools/e11_heldout_recompute.py --scratch "$S" --workers 4 --full   # + full confirm/transfer
```
The MINI runs use design keys and tiny budgets and never produce a registered result. Registered `search`, `confirm` and `transfer` refuse on this tree by design (the frozen PREREG is published as a redacted copy).

**Concrete exploratory recomputation for the published layout (E11 `REPORT.md` section 9).** `tools/e11_heldout_recompute.py` does what section 9 describes, without touching anything in the repository: it copies `seal-salts.json` to `seal.json` in the empty scratch directory, copies `run/registered/search/` to `<scratch>/out`, sets `AM0041_SEAL_DIR` to the scratch directory before `cf2/sealed.py` is imported (so the exploratory openings ledger is `<scratch>/openings.jsonl`; the registered ledger `run/registered/seal_openings_ledger.jsonl` is never written), checks the three commitments, calls `cf2.sealed.open_set(..., exploratory=True)` (label `POST-REGISTRATION EXPLORATORY`), and re-runs the statements of `suite.cmd_confirm` that produce `scores_final` and `scores_final_per_run`, comparing every value with `run/registered/search/confirm.json`: it reports whether the values are exactly equal and the largest absolute difference per arm and per run, and passes when every difference is at most 1e-12 (the tolerance printed by the tool; floating-point sums can differ in the last bit between interpreters and platforms). With `--full` it also runs `suite.cmd_confirm` and `suite.cmd_transfer` (exploratory) on `<scratch>/out` with `suite.registered_guard` replaced by a no-op and compares every field except `label` and `wall_sec` (numbers within the same tolerance, everything else exactly). It refuses a scratch directory inside the repository or a non-empty one. Exit 0 means every comparison holds. Cost: the default mode took about 130 s of wall time and 0.11 CPU-hours with 4 workers on a macOS arm64 machine (project pre-measurement on a pre-build of this tree); the registered confirmation (FINAL and ABL with every bootstrap) took 410.8 s with 8 workers on the registered host (`wall_sec` in `confirm.json`). On macOS the tool keeps the E11 folder first on `sys.path` so that worker processes load the E11 `suite.py`, not the E10 one.

**Measured by the project (r9, Nov 2026, pre-build of this tree in a scratch copy, CPython 3.9.6, macOS arm64, empty environment):** the E10/E11 unit tests (66 study tests) OK in about 12 s; E10 MINI 2 s (stdout sha256 `071e8623b53b4fb7...`, the value recorded by the study); E11 MINI search 6 s (`champions.json` sha256 `9a51fb9e17f56d93...`, the value recorded by the study); the default held-out re-computation reproduced every stored FINAL score exactly (all ten `scores_final` blocks and the 40 per-run primaries; 396 CPU-seconds with 4 workers). The release tarball of an earlier, unpublished candidate of this tree (`7fd71a6`, whose files differ from this one only in documentation text and in the release manifest that lists their hashes) was re-computed on Linux (Ubuntu 24.04, x86_64, CPython 3.12.3, 4 workers, under a 1 CPU-hour budget; 268 CPU-seconds, 80 s): every FINAL primary score agreed with the stored value to within 1.2e-16 (overall largest difference 1.11e-16). Per arm (`scores_final`): 1.1e-16 for BEST_OF_N and EVO_ARCH and 5.6e-17 for the original brain; the other seven arms and policies exactly equal. Per run (the 40 champion primaries): 1.1e-16 in all 8 BEST_OF_N runs, 3 EVO_FIXED runs, 2 EVO_ARCH runs and 2 RANDOM runs, and 5.6e-17 in 4 EVO_SHUFFLED runs; the other 21 runs exactly equal. These are last-bit floating-point summation differences; no number of the registered results changes. **What was re-computed and what was not:** only the FINAL set (the scores of the original brain, the 40 champions and the four trivial policies). Not re-computed by the project: the ABL set (H2, H3), the SHIFTED set (H4), and the p-values and bootstrap spans of every hypothesis; `--full` re-computes all of them. Its cost was not measured; the registered confirmation (FINAL and ABL with every bootstrap) took 410.8 s of wall time with 8 workers on the registered host, at most about 0.9 CPU-hours, plus the smaller transfer step (one set, three policies). The released tree itself was run from a clean clone of the tag on CPython 3.9.6 (macOS: full unit suite and `reproduce.sh`). On Linux (Ubuntu 24.04, CPython 3.12.3, from release tarballs) the full unit suite and `reproduce.sh` were run on the earlier, unpublished candidate `daa2647` (whose files differ from this one only in the comparison step of `tools/e11_heldout_recompute.py`, its test, documentation text and the release manifest), and the held-out re-computation on `7fd71a6`; those results are reported with the release archive and name the commit they cover. CPython 3.12 and 3.14 on macOS and the Alpine VM were not run on r9. All of these runs were made by the project's own tooling; none is an independent reproduction.

## E12 and E13 (r10)
```bash
# Quick checks (also run by reproduce.sh), from the repository root.
# PREREQUISITE for the two unit-test commands: a git checkout located outside /tmp and /var/folders (see below);
# from the Hugging Face tarball first run, in the extracted folder (moved out of /tmp):
#   git init -q && git add -A && git -c user.name=r -c user.email=r@r.invalid commit -qm r
python3 -m unittest discover -s tests -t . -p 'test_e12_*.py'          # E12 study tests + archival-tool tests (66)
PYTHONPATH=experiments/E13_economic_perception_exploratory/acra2:. python3 -m unittest experiments/E13_economic_perception_exploratory/acra2/tests/test_cb2.py   # E13 tests (60)
# No prerequisite for the following:
(cd experiments/E12_resource_allocation_registered && PYTHONPATH=../E11_architectural_self_improvement:../.. python3 -c "import json; from cb1 import decide as D; r='results/registered/'; d=D.decide(json.load(open(r+'search_manifest.json')), json.load(open(r+'confirm.json')), None); print(d == json.load(open(r+'decision.json')), d['study_verdict'])")   # True INCOMPLETE
(cd experiments/E12_resource_allocation_registered && python3 -c "import json,hashlib; from cb1.commitments import COMMITMENTS as C; s=json.load(open('seal-salts-FINAL-ABL.json')); print({k: hashlib.sha256(v.encode()).hexdigest() == C[k] for k, v in s.items()})")
S=$(mktemp -d) && cp -R experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/. "$S/" && rm "$S/analysis-declared.json" \
  && python3 experiments/E13_economic_perception_exploratory/acra2/tools/pilot.py analyze "$S" >/dev/null \
  && python3 tools/compare_json.py "$S/analysis-declared.json" experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/analysis-declared.json --rtol 1e-12
# E12 archival reproduction of the registered confirm stage (FINAL + ABL; about 1,100 CPU-s with 4 processes); never SHIFTED
S=$(mktemp -d) && python3 tools/e12_archival_reproduction.py experiments/E12_resource_allocation_registered/seal-salts-FINAL-ABL.json "$S/out" && cat "$S/out/archival_report.json"
```
**Environment for the E12 and E13 study tests.** Run them from a git checkout (`git clone` of the AlphaMorph Research git repository on Twigpine, see RELEASE-KEYS.md; for the
Hugging Face tarball: `git init -q && git add -A && git -c user.name=r -c user.email=r@r.invalid commit -qm r` in the
extracted folder), located outside the system temporary directories (`/tmp`, `/var/folders`). The E12 tests run MINI
searches whose identity envelope records the git HEAD, and the E13 isolation-guard test treats the temporary
directories as permitted locations. In a tarball extracted under `/tmp` the full suite therefore reports 2 E12 errors
("search.identity.head malformed") and 1 E13 failure ("open-ok"); `reproduce.sh` reports these two groups as SKIP.
The E13 pilot analysis agrees with the stored file within a relative tolerance of 1e-12 on every CPython build tried; it
is byte-identical on CPython 3.9.6 (macOS arm64), and on the Linux x86_64 builds measured by the project some values
differ in the last digit (CPython 3.12.3: 19 values; CPython 3.9.25: 7 values; largest absolute difference 5.6e-17).
The count depends on the build; compare with `tools/compare_json.py --rtol 1e-12`, not byte for byte.

The archival reproduction runs the unchanged evaluation code of the registered confirm stage on the stored champions with
the published FINAL and ABL keys, outside the registered driver (no ledger, no registered identity, nothing written in
the study folder), and reports MATCH or MISMATCH against the stored values. It is labelled "ARCHIVAL REPRODUCTION — not a
registered stage; cannot alter AM-0054's results, hypothesis decisions or official INCOMPLETE verdict". Registered
`acra.py` stages refuse on this tree by design.

**Measured by the project (r10, Nov 2026):** The test runs for this exact tree (commit, tree and tarball hashes, interpreter version and path, operating system, and the full suite and `reproduce.sh` results on macOS arm64 CPython 3.9 and Linux x86_64 CPython 3.12) are recorded in the release record kept with the release, outside the tree: a tree cannot contain the results of tests run on itself.

## Measured by the project (r8, Nov 2026; kept for the record)
The runs below were made from clean clones (empty environment, `env -i`) of release candidate `42bf591`, and from its tarball in a Linux virtual machine. The released r8 tree differs from that candidate only in text: documentation, docstrings and comments, two report strings of E8 (the generated-by sentence and the R6 table heading of `REPORT.md`; `report.json` does not contain them), the pinned hash of the E8 reference copy, one test expectation and the quick-run hash pinned in `reproduce.sh`, both following from the corrected strings, and one added negative-control test of the claims checker (so 367 tests instead of 366). Every scientific code statement, input, fixture and stored result is byte-identical or AST-identical apart from those strings (PROVENANCE.md, Research Release 8). The results are therefore carried over; the run records are kept with the release evidence (sha256 of the records: 3.9.6 `573731461aa15509...`, 3.12.3 `ebfff8428e45c240...`, 3.14.0 `9c52b89c31361809...`, Linux `073b76df00af67bb...`).

| Check | macOS arm64, CPython 3.9.6 | macOS arm64, 3.12.3 | macOS arm64, 3.14.0 | Linux VM (Alpine 3.24, aarch64, musl), CPython 3.14.10, from the tarball |
|---|---|---|---|---|
| unit tests (candidate 42bf591) | 366 OK | 366 OK | 366 OK | 366 OK (1 expected skip: a test that needs git metadata, absent in a tarball) |
| unit-test wall time (three macOS interpreters in parallel on one loaded machine; one run each) | 49 min | 43 min | 41 min | 14 min |
| `reproduce.sh` (E0-E9) | all MATCH, 12 min | all MATCH, 7 min | all MATCH, 6 min | all MATCH, 4 min |
| E2, E6, E7 (pilot, one engine-driven unit, public sides of the acceptance checks), E8 quick and E9 outputs | byte-identical to the stored files | byte-identical | byte-identical | byte-identical |
| E8 registered run (`--procs 4`) | `report.json` byte-identical to the stored registered output, 0 differing paths against the original outside `/item /base /port`; 16 min | same; 17 min | same; 15 min | `report.json` byte-identical; 10 min |
| E9 registered command | output byte-identical to `report.json` (exploratory); 71 s | same; 65 s | same; 78 s | same |

Wall times depend strongly on machine load; the macOS runs shared one machine with other work. The released tree itself was run once more on CPython 3.9.6 (macOS, clean clone: full unit suite including the changed tests and the new negative control, and `reproduce.sh`); that result is reported with the release archive and names the commit it covers.

**E8 `REPORT.md`.** Its generated part is what `memory_audit.report_md()` produces from `report.json`. In candidate 42bf591 the regenerated part was byte-identical to the stored one on all three macOS interpreters; in this tree two of its report strings were corrected (PROVENANCE.md), the stored `REPORT.md` was regenerated from the code, and `report.json` is unchanged. The hash printed by `memory_audit.py` covers `report.json` plus that text, so the quick-run hash checked by `reproduce.sh` changed with the two strings (from `6aee1d13672a39ee...` in candidate 42bf591 to `380642dcfa7ba1cb...`); restoring the two old strings in the new output gives the old hash.

**E9: registered versus exploratory file.** The registered result is `report_v1_defective_q1q2q3q4.json`, produced once by the code revision current at registration. The released code is the corrected revision (Q1-Q4, experiments/E9_evaluator_contract/README.md); it reproduces `report.json`, the post-outcome exploratory file, byte for byte, but not the registered file, whose schema predates the Q1 correction. The S1 gate values of both files are identical, and `tools/claim_check.py` checks that. The registered revision was re-run by the project on the published r3 `degenbrain/` and reproduced the registered file byte for byte; that check cannot be repeated from this repository.

All of these runs were made by the project's own tooling; none is an independent reproduction.

## Measured by the project on r3 (Nov 2026; kept for the record)
| Check | macOS arm64, CPython 3.9.6 | macOS arm64, 3.12.3 | macOS arm64, 3.14.0 |
|---|---|---|---|
| unit tests | 329 OK | 329 OK | 329 OK |
| unit-test wall time (three interpreters in parallel on one machine; two runs, depends on machine load) | 10-41 min | 8-38 min | 7-37 min |
| `reproduce.sh` (E0-E7) | all MATCH | all MATCH | all MATCH |
| E2, E6 and E7 (pilot, one engine-driven unit, public sides of the acceptance checks) outputs | byte-identical to the stored files | byte-identical | byte-identical |

The full pre-registered E7 run (`run_e7_engine.py --full`, 20 units) was reproduced byte for byte on CPython 3.14.0 and 3.9.6 (EXPERIMENTS.md). r1 and r2 were additionally run in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14).

## If a check fails
E0/E2 hash difference: report interpreter, OS and the first differing line. E3 hash mismatch: the files were altered; fetch them again and compare with the release manifest (`releases/r11.2/EXPORT-MANIFEST.json`).

## E15 (r12)

Run `bash experiments/E15_onchain_circuit_equivalence/code/scripts/verify_public.sh` from the repository root with the documented tools and versions in the E15 README. This checks the public synthetic subset, not the withheld historical inputs.
