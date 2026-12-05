# alphamorph-verify

> **STATUS: prepared; becomes operational only after the AlphaMorph key ceremony and publication.**
> No AlphaMorph Research root key exists yet. Until the ceremony has happened and its outputs are published, this package
> can only verify test material signed with disposable keys.
>
> AlphaMorph Research root fingerprint: `<ROOT FINGERPRINT: published after the key ceremony>`
> Recovery fingerprint: `<RECOVERY FINGERPRINT: published after the key ceremony>`
> Never take these values from this file alone. Compare them as described in [VERIFY.md](VERIFY.md) §2.

An independent, offline-capable verifier for AlphaMorph Research attestations:

- **release**: a release tarball or extracted release tree against its detached, signed attestation;
- **ledger**: the retrospective r0–r11.1 release ledger (r0–r3, r8–r11.1 incl. r10.1, r10.2) against published identifiers (git tag objects and commits from
  `git ls-remote`) and published tarballs;
- **checkpoint**: signed evolutionary-provenance checkpoints, statement-log consistency, and optional leaf openings with
  inclusion proofs;
- **paper**: a separately published paper / reproduction package (the AM-RP-001 Zenodo record: paper PDF, supplementary PDF,
  package zip, SHA256SUMS) against its signed paper statement (`paper --file <downloaded file> ...`);
- **trust**: the pinned root and recovery fingerprints, current root, delegations and revocation state.

Two implementations, written separately, give the same statuses and exit codes:

| Lineage | Files | Dependencies |
|---|---|---|
| Python | `python/alphamorph_verify.py` (CLI), `pqr_verify.py` (policy), `evoprov.py` + `rfc9162.py` (checkpoint rules), `slhdsa.py` (SLH-DSA verification) | Python ≥ 3.9 standard library; pyca/cryptography ≥ 48 (`python/requirements.txt`, hash-pinned; 51.0.0) |
| Go | `go/` → `bin/alphamorph-verify-<os>-<arch>` | Go 1.27.4 standard library (`crypto/ed25519`, `crypto/mldsa`); CIRCL v1.6.5 (`sign/slhdsa`), pinned in `go/go.sum` |

| Document | Content |
|---|---|
| [VERIFY.md](VERIFY.md) | how to verify, what to compare and where, offline use, acceptance run |
| [SECURITY-MODEL.md](SECURITY-MODEL.md) | algorithms, hybrid AND rule, what a valid signature proves and does not prove, trust bootstrap, revocation limits, review status |
| [LIMITATIONS.md](LIMITATIONS.md) | what the provenance records do not cover, and known limits of this verifier |
| [BUILD.md](BUILD.md) | reproducible build of the Go binaries, recorded hashes |

Quick start (after the ceremony; replace the pins with the values you compared out of band):

    pip install --require-hashes -r python/requirements.txt      # or use bin/alphamorph-verify-<os>-<arch>
    python3 python/alphamorph_verify.py trust   --root-keyid sha256:<ROOT> --recovery-keyid sha256:<RECOVERY> --trust-dir trust/
    python3 python/alphamorph_verify.py release --root-keyid sha256:<ROOT> --recovery-keyid sha256:<RECOVERY> --trust-dir trust/ \
        --envelope r12.attestation.dsse.json --release r12 --tarball alphamorph-research-r12.tar.gz

Exit codes: 0 `ARTIFACT_VERIFIED` (or `TRUST_RESOLVED` for `trust`), 4 `SIGNATURE_ONLY`, 3 `STALE_REVOCATION_DATA`,
1 `FAIL`, 2 usage error.

Package layout:

    python/            Python lineage + requirements.txt (hash-pinned)
    go/                Go lineage (go.mod, go.sum)
    bin/               prebuilt Go binaries (linux-amd64, linux-arm64, darwin-arm64) + bin/SHA256SUMS
    vectors/           conformance vectors (154 cases, 23 state steps); acvp/: NIST ACVP SLH-DSA-SHA2-256s sigVer subset
    acceptance.sh      post-ceremony acceptance (both lineages, tamper and downgrade negatives); acceptance.py does the work
    selftest/          make_fixtures.py (disposable-key fixtures) and run_selftest.sh (fixtures -> acceptance.sh --require-all)
    tests/             test suite (python -m unittest -v tests.test_public_verifier)
    build.sh           reproducible build (--check: build twice and compare)
    SHA256SUMS         sha256 of every file in this package except SHA256SUMS itself and bin/SHA256SUMS (regenerate: ./mksums.sh)
    THIRD-PARTY-NOTICES  licences of the third-party code linked into the Go binaries (Go standard library, x/crypto, x/sys, CIRCL)

The verifier reads no network resource and no repository state. Everything it needs is passed on the command line.

Provenance: `python/pqr_verify.py`, `python/evoprov.py`, `python/rfc9162.py`, `go/json.go`, `go/policy.go`, `go/go.sum` and
the two conformance vector files are copies of the reference verifier and PQR-4 reference sources from which this package
was derived (development repository, not published); for this publication only comments, docstrings and one vector file's
note and scenario ids were edited (no code change; the Go binaries are byte-identical, see BUILD.md and `../results/`). New in this package: the subcommand CLIs
(`python/alphamorph_verify.py`, `go/main.go`, `go/trust.go`), `python/slhdsa.py`, the Go port of the checkpoint log rules
(`go/checkpoint.go`), acceptance, fixtures, tests and documents.
