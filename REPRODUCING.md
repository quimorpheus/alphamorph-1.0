# Reproducing the AlphaMorph Research releases (this tree: r1)

Requirements: CPython >= 3.9, standard library only. No network, no credentials, no database, no GPU. The only filesystem writes are temporary files created by the tests and E0.

```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'
bash reproduce.sh            # runs E0-E6 (E4: seeds 1-3 of the stored 50), regenerates the synthetic files and compares with experiments/*/expected_*; exit 0 when everything matches
FULL_E4=1 WORKERS=4 bash reproduce.sh   # all 50 E4 seeds (about 7 min on 7 cores; output does not depend on WORKERS)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py
```
`reproduce.sh` accepts `PYTHON=/path/to/python`. Use a fresh interpreter (`python -I` is not required; the scripts add the checkout to `sys.path` themselves).

## Measured by the project on this tree (r2, Nov 2026)
| Check | macOS arm64, CPython 3.9.6 | macOS arm64, 3.12.3 | macOS arm64, 3.14.0 |
|---|---|---|---|
| unit tests | 284 OK | 284 OK | 284 OK |
| `reproduce.sh` (E0-E6) | all MATCH | all MATCH | all MATCH |
| E2 synth-check and E6 outputs | byte-identical to the stored files | byte-identical | byte-identical |

r1 was additionally run in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14). A Linux run of r2, if made, is reported with the release archive and names the tree hash it covers. All of these runs were made by the project's own tooling; none is an independent reproduction.

## If a check fails
E0/E2 hash difference: report interpreter, OS and the first differing line. E3 hash mismatch: the files were altered; fetch them again and compare with the release manifest (`releases/r1/EXPORT-MANIFEST.json`).
