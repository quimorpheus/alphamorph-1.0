# Results (Milestone A)

Recorded on 2026-12-05 on a fresh copy of this tree (before this `results/` directory was added), on one preparation
machine: macOS 27 arm64; Python 3.12.3 with pyca/cryptography 51.0.0 (Python 3.9.6 and 3.14.0 for the standard-library
suites); OpenSSL 3.6.5; Go 1.27.4. Every key used was a disposable test key, deleted during the run. Raw tables:
`acceptance-selftest.txt`, `demo-summary.txt`, `vectors.txt`, `build-check.txt`.

## Test suites

| Suite | Command (from the directory named) | Tests | Result |
|---|---|---|---|
| verifier, both lineages (`verifier/`) | `python3 -m unittest -v tests.test_public_verifier` | 26 (Acceptance 2, Binaries 2, CheckpointDifferential 3, CheckpointEnvelopeOnly 4, CliParity 6, PaperCli 5, SlhDsa 2, Vectors 2) | OK |
| Merkle / provenance reference (`merkle/`) | `python3 -m unittest discover -s tests -v` | 56 (RFC 9162: 12; provenance: 44), on Python 3.9.6, 3.12.3 and 3.14.0 | OK (0 skipped) |
| package self-test (`verifier/`) | `selftest/run_selftest.sh` (fixtures → `acceptance.sh --require-all`) | 51 rows: 9 positive, 42 negative; 11/11 required negative classes | ACCEPTANCE: PASS |
| demo (`demo/`) | `./run-demo.sh` | acceptance 51 rows + isolation 36 rows | DEMO: PASS |
| committed demo output (`demo/`) | `python3 tests/test_sample_output.py -v` | 8 | OK |
| package integrity (`verifier/`) | `shasum -a 256 -c SHA256SUMS`; `bin/SHA256SUMS` | 33 files; 3 binaries | OK |
| Go static checks (`verifier/go/`) | `go vet ./...`; `gofmt -l .` | — | no diagnostics; no unformatted file |

In the checkpoint differential test, 40 mutated, re-linked and re-signed checkpoint logs gave identical outcomes in both
lineages.

## Vector agreement across lineages

| Vector file | Python (pyca backend) | Python (OpenSSL CLI backend) | Go | Agreement |
|---|---|---|---|---|
| `pqr3-conformance-v2.json` (154 cases) | 0 mismatches | 0 mismatches | 0 mismatches | identical status and code for every case |
| `pqr3-state-scenarios-v1.json` (8 scenarios, 23 steps) | 0 mismatches | 0 mismatches | 0 mismatches | identical, including the persisted state after every step |
| NIST ACVP SLH-DSA-SHA2-256s sigVer (42 tests: pure, pre-hash, internal) | pass (`slhdsa.py`, standard library) | — | (CIRCL; covered by the cross-checks during development) | — |

The Python lineage with the pyca backend and with the OpenSSL command-line backend share the OpenSSL code base and count
as one lineage; the Go lineage (Go standard library, CIRCL) is the independent one.

## Reproducible build

`build.sh --check`: each target built twice (the second build from a copy of the sources at a different absolute path,
with a separate empty build cache), compared byte for byte and with the committed binaries.

| Binary | sha256 | Build 1 = build 2 | Equals `bin/` |
|---|---|---|---|
| `alphamorph-verify-linux-amd64` | `51e627eae647dfab4711d7a593a87a7d7e20236c2bcd5a3ae0446e2079b86493` | yes | yes |
| `alphamorph-verify-linux-arm64` | `577ea189cd2ff1b39996dc7578cd6574215d2da336b3cbb362e4fc7d0bb6afaa` | yes | yes |
| `alphamorph-verify-darwin-arm64` | `166e286ba70c30e330d9b8054f54400933979ceb9ae1c4b497a51b9a6956ea44` | yes | yes |

These are the same binaries as in the verifier package prepared for the key ceremony: the comment edits made for this
publication do not change the compiled output. Both builds ran on the same host and Go installation; reproduction on a
different machine has not been recorded here. The linux-amd64 build of an earlier policy version was executed in a Linux
x86_64 virtual machine during development; the linux binaries of this build were not executed (no Linux host was used for
this record).

## Acceptance summary (package self-test, both lineages)

| Class | Rows | Result |
|---|---|---|
| positives: vectors (2), trust, releases (tarball and tree, 2 releases), ledger, checkpoint log | 9 | PASS |
| payload byte flip / ML-DSA signature flip / Ed25519 signature flip (release, ledger, checkpoint) | 9 | FAIL as required |
| strip ML-DSA (classical-only) / strip Ed25519 (pq-only) / strip all | 9 | FAIL as required |
| wrong key set (relabel, delegation withheld), wrong root, wrong role (3 cross-predicate), wrong-role signer | 7 | FAIL as required |
| expired delegation, stale revocation list, revocation rollback, revocations withheld | 4 | FAIL as required |
| replayed old release (minimum index, state high-water), archival mismatch | 3 | FAIL as required |
| tarball byte flip, TRUST file tampered, ledger identifier mismatch, ledger tarball byte flip | 4 | FAIL as required |
| checkpoint: minimum statements, statement dropped, proof withheld, opening tampered | 4 | FAIL as required |
| revoked key, revoked root | 2 | FAIL as required |

Total 51 rows, 0 unexpected results, 0 not applicable; 11 of 11 required negative classes exercised.

## Package digests

| Item | sha256 |
|---|---|
| `verifier/SHA256SUMS` (this publication) | `25bec82737ce79b829d03c1103805d44aef68f38b2e229cbc3fe640274efc609` |
| `verifier/bin/SHA256SUMS` | unchanged (binaries above) |
| deterministic archive `alphamorph-verify-1.0-milestone-a.tar.gz` of `verifier/` (published on Hugging Face) | `05eabf74cea74d2bb8a9652822960c58aa5de30a361f2d83433eb2263cc4faec` |

`verifier/SHA256SUMS` differs from the package prepared for the key ceremony because documentation, comments and
test-vector labels changed (review-status wording, internal references removed, neutral scenario ids in
`pqr3-state-scenarios-v1.json`, `THIRD-PARTY-NOTICES` added); no code changed.

## Repository checks

`tools/claim_check.py` and `tools/check_stdlib_only.py` pass on a checkout with this addition. `tools/verify_release.py`
on such a checkout reports the added files as not in the r11.1 manifest and `README.md` as changed, as expected for an addition that is
not a release; at the tag `r11.1` it verifies unchanged.

**Review status.** The design and implementation went through eight rounds of AI-assisted security review. These are
not professional cryptographic audits; no external audit has been performed yet.
