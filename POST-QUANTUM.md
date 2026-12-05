# Post-quantum authentication

AlphaMorph Research is preparing to sign its research releases, papers and evolutionary history with post-quantum
signatures. This document describes the architecture, what is implemented today, how to inspect and test it, and what it
does not cover. It accompanies the directory [`post-quantum/`](post-quantum/).

Publication is split into two milestones:

- **Milestone A (this addition):** the authentication architecture and specification, two independent verifier
  implementations, conformance vectors, the Merkle-log reference implementation, a test-only demo and test results.
- **Milestone B (after the offline key ceremony):** the permanent AlphaMorph Research root identity, its fingerprint, the
  signed attestations for the published releases r0–r11.1 and the published paper, and the signed archival provenance
  log.

**No AlphaMorph Research signing key exists yet.** Nothing in this repository is signed by AlphaMorph Research. The demo
output in `post-quantum/demo/` is TEST-ONLY and is not, and can never be verified as, an AlphaMorph attestation.

## 1. Why

Research claims are meant to stay checkable for decades: which data, code and results were published, in which version,
and whether a later copy is the same. Digital signatures can provide this, but a signature is only as durable as its
algorithm.

- A large quantum computer running Shor's algorithm would break the elliptic-curve and RSA signatures in common use today
  (Ed25519, ECDSA). Signatures made now could then be **forged later**: an attacker could produce a "signed" statement
  about an old release that the original signer never made, and nobody could tell it apart from a genuine one.
- Cryptanalysis also improves without quantum computers, including AI-assisted cryptanalysis. Newer algorithms, including
  the post-quantum ones, have less public analysis behind them than the classical ones.
- Archival claims therefore need signatures that are expected to resist quantum attacks, a design that does not depend on
  a single algorithm family, and a way to keep old signatures valid after the keys that made them have expired or the
  algorithms have weakened.

## 2. Status

| Component | Status |
|---|---|
| Trust model (SLH-DSA root, recovery authority, delegations with expiry, revocation lists, root seals, root transitions, deny-pins, anti-rollback state) in two independent verifiers (Python, Go) | **Implemented and tested** |
| Hybrid AND policy (Ed25519 + ML-DSA-65), strict DSSE / in-toto / canonical-JSON parsing, release / ledger / paper / checkpoint verification modes | **Implemented and tested** |
| RFC 9162 Merkle logs and evolutionary-provenance statement-log rules (Python reference, Go port) | **Implemented and tested** |
| Conformance vectors: 154 cases and 23 multi-step state steps, identical results in both lineages; NIST ACVP SLH-DSA-SHA2-256s sigVer subset | **Implemented and tested** |
| Reproducible Go binaries (linux-amd64, linux-arm64, darwin-arm64) | **Implemented and tested** |
| Test-only demo with disposable keys (tamper and downgrade negatives, demo isolation) | **Implemented and tested** |
| Hash-based integrity of the published releases (SHA-256 manifests, tree hashes, tarball hashes; unsigned) | **Operational in production** (since r0) |
| Offline key ceremony (root, recovery, release and archival operational key sets) | **Prepared for permanent signing** (Milestone B) |
| Retrospective attestations of releases r0–r11.1 (one ledger statement plus one statement per release) and of the published paper AM-RP-001 | **Prepared for permanent signing** (unsigned statements; Milestone B) |
| Archival evolutionary-provenance log (15 checkpoints, 2 discontinuity declarations) with root seals for long-term validity | **Prepared for permanent signing** (unsigned; Milestone B) |
| Publication of the root fingerprint on several channels with third-party timestamping and archiving | **Prepared for permanent signing** (Milestone B) |
| Continuous (nightly) provenance attestation on project infrastructure | **Planned or deferred** (designed; not deployed) |
| Engine changes for events not recorded today (memory eviction, circuit status transitions, engine code identity, tournament history) | **Planned or deferred** |
| Witness cosigning (C2SP tlog-witness) and machine verification of timestamps in the verifier | **Planned or deferred** |
| Three-component key sets / algorithm migration in the verifiers | **Planned or deferred** (today's verifiers fail closed) |
| External professional cryptographic audit | **Planned or deferred** (none performed yet) |

## 3. Design

| Element | Choice | Rationale |
|---|---|---|
| Root of trust | **SLH-DSA-SHA2-256s** (FIPS 205), offline, deterministic signing | hash-based and conservative: its security rests only on the hash function, an assumption independent of the lattice assumption behind ML-DSA. It signs rarely, so its large signatures (29,792 bytes) and slow signing do not matter |
| Recovery authority | SLH-DSA-SHA2-256s, escrowed separately | a compromised root alone cannot move a verifier's pin; root transitions need the recovery authority |
| Routine signatures | **Ed25519 + ML-DSA-65 (FIPS 204), hybrid AND policy** | a release, ledger, paper or checkpoint statement passes only if **both** signatures verify, from keys the root delegated together. A quantum break of Ed25519 alone, or a break of the newer ML-DSA alone, does not suffice; one valid component is a failure (`classical-only` / `pq-only`) |
| Signing mode | deterministic (Ed25519 by definition; ML-DSA and SLH-DSA deterministic variants); pure, empty context | no signer randomness, so no covert channel through which a compromised signer could leak key material; verifiers accept hedged signatures too |
| Envelope | **DSSE v1** | signatures cover the pre-authentication encoding (payload type + payload), never raw bytes |
| Statements | **in-toto Statement v1**, canonical JSON (RFC 8785 restricted: sorted keys, integers only, no floats) | standard, tool-independent; non-canonical payloads are rejected even if validly signed, which closes parser-differential attacks |
| Subjects | **SHA-256 + SHA3-512** digests | two hash constructions (Merkle–Damgård and Keccak) for every attested artifact |
| Logs | **RFC 9162 Merkle logs** (SHA-256), SHA3-512 statement links and leaf streams | append-only history with consistency and inclusion proofs; standard witnesses accept SHA-256 trees; Keccak commitments add diversity where cheap |
| Long-term validity | **root seals** | the root signs the digests of payloads; a sealed payload stays valid after its delegation expires or its algorithms are retired, resting on the hash-based root |
| Delegation | role-scoped key sets with **expiry** (release ≤ 24 months, operational ≤ 100 days) and hard-coded role ceilings | a stolen operational key cannot sign a release; expiry bounds exposure |
| Revocation | root-signed **revocation lists** with serials and `next_update` (≤ 125 days); monotonic, anti-rollback verifier state | stale or rolled-back lists are detected; a compromise revocation voids seals except explicitly listed payloads |
| Key ids | `sha256:` + SHA-256 of the DER SubjectPublicKeyInfo (algorithm OID included) | reproducible with standard tools; no algorithm confusion |

Specification: [`post-quantum/spec/`](post-quantum/spec/) (root of trust, release attestation, verification policy,
evolutionary provenance with event coverage, Merkle commitments).

## 4. How to inspect and test

    cd post-quantum/verifier
    pip install --require-hashes -r python/requirements.txt          # pyca/cryptography 51.0.0 (Ed25519, ML-DSA)
    python3 -m unittest -v tests.test_public_verifier                # verifier test suite, both lineages
    python3 python/alphamorph_verify.py vectors vectors/pqr3-conformance-v2.json      # 154 cases, 0 mismatches
    bin/alphamorph-verify-<os>-<arch> vectors vectors/pqr3-state-scenarios-v1.json    # 23 steps, 0 mismatches
    ./build.sh --check                                               # Go 1.27.4: rebuild twice, compare with bin/
    cd ../merkle && python3 -m unittest discover -s tests -v         # RFC 9162 + provenance reference, stdlib only
    cd ../demo && ./run-demo.sh                                      # disposable keys, TEST-ONLY (OpenSSL >= 3.5 for SLH-DSA)
    python3 tests/test_sample_output.py -v                           # committed demo output: isolation proofs

Package integrity: `post-quantum/verifier/SHA256SUMS` (regenerate with `./mksums.sh`), `bin/SHA256SUMS` for the binaries,
`post-quantum/vectors/SHA256SUMS`. Recorded results: [`post-quantum/results/`](post-quantum/results/).

After Milestone B, the verifiers check real attestations against the AlphaMorph Research root. They contain no built-in
root: you must pin the root key id yourself (`--root-keyid`), obtained out of band and compared across the channels
described in `post-quantum/verifier/VERIFY.md` §2. The real root fingerprint will be published in Milestone B. Demo
roots are fresh disposable keys labelled `TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION`; any envelope from the demo fails
under any pin other than its own disposable root (`post-quantum/demo/README.md`).

This addition is not a research release and changes no code, test or result of the research releases. The release
verifier `tools/verify_release.py` checks a release against its manifest **at its tag** (for example
`git checkout r11.1 && python3 tools/verify_release.py`); on a checkout that contains this addition it reports the new files as "not
in manifest" and `README.md` as changed, because they are not part of the r11.1 manifest.

## 5. Limitations and dependencies

- **No permanent signatures yet.** No AlphaMorph Research key exists; releases r0–r11.1 remain unsigned until Milestone B.
  Their retrospective attestations will endorse the published identifiers from the signing date onward; they are not
  evidence that anything existed earlier.
- **Continuous provenance is not deployed.** Only an archival log over backup copies is prepared. Events between
  snapshots, events that never reach a snapshot, and events the engine does not record are not attested
  (`post-quantum/spec/EVOLUTIONARY-PROVENANCE.md` §10). Completeness of the recorded history is not established.
- **Not fully quantum-proof.** The attestation layer is designed to resist quantum attacks; the surrounding systems are
  not:
  - blockchain and wallet signatures remain classical by protocol (Robinhood Chain / EVM: ECDSA over secp256k1);
  - git object ids on GitHub and in the published repositories are SHA-1; they are published identifiers, not the
    integrity anchor (that is SHA-256 / SHA3-512);
  - TLS and the WebPKI that deliver downloads, and the platforms' account authentication (GitHub, Hugging Face,
    Twigpine), are classical and outside the project's control;
  - the hash functions bound everything: SHA-256 gives about 128-bit security against quantum collision and preimage
    search under standard estimates.
- **Archival coverage gaps.** Two historical restarts of the circuit decision chain are declared, not bridged; earlier
  rows are not reconstructable. Several event types are not recorded by the engine today.
- **Trust bootstrap is trust-on-first-use.** The root fingerprint will be published on several project-controlled
  channels with third-party timestamping (OpenTimestamps) and archiving (Internet Archive, Software Heritage). That shows
  that a fingerprint was public before a date and makes later substitution detectable; it does not authenticate the
  first contact. Anyone who controls all project channels before first contact could substitute a root.
- **Freshness.** A distributor can withhold a newer revocation list until the older one's `next_update`; persisted
  verifier state protects only what a verifier has itself seen.
- **Signed dates are claims.** `attestation_date` and `issued_at` are asserted by the signer, not timestamps.
- **Dependencies.** Python lineage: Python ≥ 3.9 and pyca/cryptography ≥ 48 (OpenSSL); SLH-DSA verification is in the
  standard library implementation shipped with the package. Go lineage: Go 1.27.4 standard library and Cloudflare
  CIRCL v1.6.5. Demo and key generation: OpenSSL ≥ 3.5.

**Review status.** The design and implementation went through eight rounds of AI-assisted security review. These are
not professional cryptographic audits; no external audit has been performed yet.

## 6. Licences

Code: Apache License 2.0; documents and results: CC-BY-4.0; synthetic test data: CC0 1.0 (root `LICENSE`, `NOTICE`,
`DATA.md`). Per-path table and third-party notices: [`post-quantum/NOTICE.md`](post-quantum/NOTICE.md),
`post-quantum/verifier/THIRD-PARTY-NOTICES`.

## 7. Changelog

The repository has no changelog file; this section is the change record for post-quantum authentication
(also in [`post-quantum/CHANGELOG.md`](post-quantum/CHANGELOG.md)).

- **2026-12-05 — Milestone A: post-quantum authentication architecture, verifiers and test vectors.** Added
  `POST-QUANTUM.md` and `post-quantum/` (specification, verifier package alphamorph-verify 1.0 with Python and Go lineages
  and prebuilt reproducible binaries, conformance vectors, Merkle reference implementation, TEST-ONLY demo, results) and a
  short section in `README.md`. No research release, result, tag or existing file other than `README.md` changed. No
  signing key exists yet; Milestone B follows the offline key ceremony.
