# Reproducing Research Release 0

Requirements: CPython >= 3.9, standard library only. No network, no credentials, no database, no GPU. The only filesystem writes are temporary files created by the tests and E0.

```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'
bash reproduce.sh            # runs E0-E3, regenerates the synthetic files and compares with experiments/*/expected_*; exit 0 when everything matches
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py
```
`reproduce.sh` accepts `PYTHON=/path/to/python`. Use a fresh interpreter (`python -I` is not required; the scripts add the checkout to `sys.path` themselves).

## Measured by the authors (macOS arm64, Nov 2026)
| Check | CPython 3.9.6 | 3.12 | 3.14.0 |
|---|---|---|---|
| unit tests | 94 OK (about 1.5-3.5 min) | 94 OK (about 1.5-2 min) | 94 OK (about 1.5-2 min) |
| E0 ledger head | `c30798f1...` | identical | identical |
| E2 synth-check (seed 1) | byte-identical to the stored file | byte-identical | byte-identical |
| E2 wall time | about 8 s | about 8 s | about 8 s |
Linux was not tested by the authors. Independent reproductions, if any, are published separately and name the tree hash they cover.

## If a check fails
E0/E2 hash difference: report interpreter, OS and the first differing line. E3 hash mismatch: the files were altered; fetch them again from the release manifest (`releases/r0/EXPORT-MANIFEST.json`).
