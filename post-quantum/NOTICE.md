# Licences for `post-quantum/`

Copyright 2026 AlphaMorph Research. The repository licences apply to this directory in the same way as to the rest of
the repository (root `LICENSE`, `NOTICE`, `DATA.md`). Grants are limited to the rights held or controlled by AlphaMorph
Research.

| Paths | Licence |
|---|---|
| source code: `verifier/python/`, `verifier/go/` (incl. `go.mod`, `go.sum`), `verifier/tests/`, `verifier/selftest/`, `verifier/*.sh`, `verifier/acceptance.py`, `verifier/python/requirements.txt`, `merkle/` (`*.py`), `demo/` (`*.py`, `*.sh`) | Apache License 2.0 (root `LICENSE`) |
| prebuilt binaries `verifier/bin/alphamorph-verify-*` | the AlphaMorph Research code in them: Apache License 2.0; the statically linked third-party code (Go standard library, golang.org/x/crypto, golang.org/x/sys: BSD-3-Clause; Cloudflare CIRCL: BSD-3-Clause): see `verifier/THIRD-PARTY-NOTICES` |
| Markdown documents (`../POST-QUANTUM.md`, `*.md` in this directory and its subdirectories) and `results/` | CC-BY-4.0, attribution to "AlphaMorph Research" |
| conformance vectors (`vectors/pqr3-*.json`, `verifier/vectors/pqr3-*.json`), checksum files, synthetic demo output (`demo/sample-output/`) | CC0 1.0 Universal (synthetic test data) |
| `vectors/acvp/`, `verifier/vectors/acvp/` | NIST ACVP-Server test data (extract, unchanged); NIST-produced data is not subject to copyright protection in the United States; see `acvp/PROVENANCE.txt` and the ACVP-Server repository |

Third-party software that the Python lineage uses at run time (pyca/cryptography: Apache-2.0 OR BSD-3-Clause; cffi: MIT;
pycparser: BSD-3-Clause) is not included here; it is installed by the user from `verifier/python/requirements.txt`.
`verifier/python/slhdsa.py` was written for this package from the FIPS 205 specification; it contains no third-party code.
