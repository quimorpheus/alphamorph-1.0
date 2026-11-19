# Reproducing the AlphaMorph Research releases (this tree: r3)

Requirements: CPython >= 3.9, standard library only. No network, no credentials, no database, no GPU. The only filesystem writes are temporary files created by the tests and E0.

```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'
bash reproduce.sh            # runs E0-E7 (E4: seeds 1-3 of the stored 50; E7: one engine-driven unit and the public sides of the acceptance checks), regenerates the synthetic files and compares with experiments/*/expected_*; exit 0 when everything matches
FULL_E4=1 WORKERS=4 bash reproduce.sh   # all 50 E4 seeds (about 7 min on 7 cores; output does not depend on WORKERS)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py
```
`reproduce.sh` accepts `PYTHON=/path/to/python`. Use a fresh interpreter (`python -I` is not required; the scripts add the checkout to `sys.path` themselves).

## Measured by the project on this tree (r3, Nov 2026)
| Check | macOS arm64, CPython 3.9.6 | macOS arm64, 3.12.3 | macOS arm64, 3.14.0 |
|---|---|---|---|
| unit tests | 329 OK | 329 OK | 329 OK |
| unit-test wall time (three interpreters in parallel on one machine; two runs, depends on machine load) | 10-41 min | 8-38 min | 7-37 min |
| `reproduce.sh` (E0-E7) | all MATCH | all MATCH | all MATCH |
| E2, E6 and E7 (pilot, one engine-driven unit, public sides of the acceptance checks) outputs | byte-identical to the stored files | byte-identical | byte-identical |

The full pre-registered E7 run (`run_e7_engine.py --full`, 20 units) was reproduced byte for byte on CPython 3.14.0 and 3.9.6 (EXPERIMENTS.md). r1 and r2 were additionally run in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14). A Linux run of r3, if made, is reported with the release archive and names the tree hash it covers. All of these runs were made by the project's own tooling; none is an independent reproduction.

## If a check fails
E0/E2 hash difference: report interpreter, OS and the first differing line. E3 hash mismatch: the files were altered; fetch them again and compare with the release manifest (`releases/r3/EXPORT-MANIFEST.json`).
