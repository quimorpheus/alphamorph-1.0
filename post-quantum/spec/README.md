# AlphaMorph Research post-quantum authentication: specification

This directory is the public architecture and specification of the AlphaMorph Research post-quantum authentication
scheme. It is curated from the project's internal specifications: normative rules are kept, internal operations detail is
not published. The verifiers in `../verifier/` implement it (two independent lineages, Python and Go) and the conformance
vectors in `../vectors/` pin its behaviour.

| Document | Content | Internal designation |
|---|---|---|
| [ROOT-OF-TRUST.md](ROOT-OF-TRUST.md) | keys, algorithms, key identifiers, trust bootstrap, delegation, expiry, seals, rotation, revocation, recovery, algorithm migration | PQR-2, trust model v2 |
| [RELEASE-ATTESTATION.md](RELEASE-ATTESTATION.md) | DSSE envelope, canonical JSON (AMC-JSON), in-toto statements, predicate types and their strict schema, trust statements, retrospective release ledger, paper statements | PQR-3, policy v2.2 |
| [VERIFICATION-POLICY.md](VERIFICATION-POLICY.md) | order of evaluation, failure codes, decision table, result statuses and exit codes, release binding, time semantics, persisted trust state | PQR-3 §8 and PQR-2 §8.1 |
| [EVOLUTIONARY-PROVENANCE.md](EVOLUTIONARY-PROVENANCE.md) | after-the-fact tamper evidence for the recorded evolutionary history: logs, leaves, salted commitments, attestor procedure, checkpoint rules, statement format, event coverage | PQR-4/2 |
| [MERKLE-COMMITMENTS.md](MERKLE-COMMITMENTS.md) | RFC 9162 trees, leaf encoding, domain separation, statement log, consistency and inclusion proofs, SHA3-512 leaf stream, checkpoint note, hash choice | PQR-4/2 §5–§7, §10 |

Conventions:

- MUST, MUST NOT, SHOULD and MAY are used in their usual normative sense.
- Every attestation and every public description carries the scope sentence: *"A valid attestation proves that a trusted
  key asserted specific data. It does not establish scientific validity, correct experimental execution or
  profitability."*
- Statement and envelope examples use synthetic values only.
- Version strings: `pqr-verify-py/2.2`, `pqr-verify-go/2.2` (policy), `PQR-4/2` (checkpoint `spec` field).

Status (December 2026): the specification is implemented and tested in both verifier lineages. No AlphaMorph Research
signing key exists yet. The permanent keys are generated at an offline key ceremony; the root key identifier and every
signed statement are published after it (Milestone B). See [../../POST-QUANTUM.md](../../POST-QUANTUM.md).
