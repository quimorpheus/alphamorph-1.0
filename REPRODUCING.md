# Reproducing the AlphaMorph Research releases (this tree: r8)

Requirements: CPython >= 3.9, standard library only. No network, no credentials, no database, no GPU. The only filesystem writes are temporary files created by the tests and E0, and the output directories you pass to E8 and E9.

```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'
bash reproduce.sh            # runs E0-E9 (E4: seeds 1-3 of the stored 50; E7: one engine-driven unit and the public sides of the acceptance checks; E8: the quick configuration; E9: the registered command into a temporary directory), compares with the stored outputs; exit 0 when everything matches
FULL_E4=1 WORKERS=4 bash reproduce.sh   # all 50 E4 seeds (about 7 min on 7 cores; output does not depend on WORKERS)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py
# E8 registered configuration (100 planted + 300 null seeds); always pass --out
(cd experiments/E8_memory_port && python3 memory_audit.py --procs 4 --out /tmp/e8 && cmp /tmp/e8/report.json report.json && python3 compare.py /tmp/e8/report.json ref/original_report.json)
# E9 registered command; never use the default --out-dir inside the study folder
python3 experiments/E9_evaluator_contract/run_study.py --registered --out-dir /tmp/e9 && cmp /tmp/e9/report.json experiments/E9_evaluator_contract/report.json
```
`reproduce.sh` accepts `PYTHON=/path/to/python`. Use a fresh interpreter (`python -I` is not required; the scripts add the checkout to `sys.path` themselves).

## Measured by the project (r8, Nov 2026)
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
E0/E2 hash difference: report interpreter, OS and the first differing line. E3 hash mismatch: the files were altered; fetch them again and compare with the release manifest (`releases/r8/EXPORT-MANIFEST.json`).
