# Verification policy

Normative for verifiers of AlphaMorph Research attestations (policy v2.2; trust model v2). Both lineages in
`../verifier/` (`pqr-verify-py/2.2`, `pqr-verify-go/2.2`) implement exactly this table and agree on every conformance
vector (`../vectors/`).

## 1. Inputs

- **Pins** (out of band, never from the files being verified): the ROOT key id and the RECOVERY key id(s) with the
  threshold. Without a pin the verifier refuses to run (usage error).
- **Trust files** from any mirror: `ROOT.json` and root-signed trust envelopes.
- **The envelope** to verify, the **expected predicate type** (the subcommand: `release`, `ledger`, `paper`,
  `checkpoint`), the **release binding** (§5), and the **artifacts** the caller holds (tarball, tree, files, expected
  digests).
- Optional: `--at` (evaluation time), `--allow-stale-revocations`, `--state FILE`.

The verifier reads no network resource and no repository state.

## 2. Order of evaluation

The **first** failure is reported with its code; warnings are collected.

| # | Step | Failure code |
|---|---|---|
| 1 | Root SPKI hashes to the pinned key id; root algorithm is SLH-DSA-SHA2-256s | `E_ROOT_UNTRUSTED` / `E_UNSUPPORTED_ALGORITHM` |
| 2 | Resolve root transitions and deny-pins (ROOT-OF-TRUST.md §6). Verify every trust envelope under the current root(s). Pick the highest-serial valid revocation list, not below the persisted high-water; equal serial with different bytes is a conflict | `E_RECOVERY_UNTRUSTED`, `E_ROOT_REVOKED`, `E_ROOT_CONFLICT`, `E_REVOCATION_MISSING`, `E_REVOCATION_ROLLBACK`, `E_REVOCATION_INVALID`, `E_TRUST_CONFLICT`, `E_STATE_INVALID` |
| 3 | Revocation list fresh at evaluation time (`at ≤ next_update`) | `E_REVOCATION_STALE`, or `STALE_REVOCATION_DATA` only with explicit opt-in |
| 4 | Envelope JSON: strict parse; fields present; base64 valid; every signature has a keyid | `E_MALFORMED_ENVELOPE` |
| 5 | At least one signature; no keyid repeated | `E_NO_SIGNATURES`, `E_DUPLICATE_SIGNATURE` |
| 6 | `payloadType == application/vnd.in-toto+json` | `E_PAYLOAD_TYPE` |
| 7 | Payload strict-parses and is canonical AMC-JSON | `E_MALFORMED_PAYLOAD` |
| 8 | Statement v1 and the strict schema (RELEASE-ATTESTATION.md §3); predicate type expected by the caller | `E_STATEMENT` |
| 9 | Key set has a valid delegation (not tampered, no key reuse); serial not below the persisted delegation high-water | `E_DELEGATION_INVALID`, `E_DELEGATION_ROLLBACK` |
| 10 | Key set delegated at all | `E_NOT_DELEGATED` |
| 11 | Predicate type within the delegation scope **and** the role ceiling | `E_SCOPE` |
| 12 | For each signature whose keyid is a component of the named key set: verify over the PAE with the delegated key; any failure is fatal. Other keyids are ignored with a warning | `E_BAD_SIGNATURE`, `E_UNSUPPORTED_ALGORITHM` |
| 13 | Every component verified | `E_MISSING_SIGNATURE` (none) / `E_MISSING_COMPONENT` (`classical-only` or `pq-only`) |
| 14 | Delegation valid at evaluation time, or the payload is sealed by ROOT for this key set | `E_DELEGATION_EXPIRED`, `E_DELEGATION_NOT_YET_VALID` |
| 15 | Not revoked, unless the payload digest is listed in the entry's `still_valid_payload_sha256`; for reasons other than `compromise` a ROOT seal also suffices | `E_REVOKED` |
| 16 | Release binding (§5) | `E_RELEASE_MISMATCH`, `E_RELEASE_ROLLBACK` |
| 17 | Each supplied artifact is a named subject of the requested release and every digest matches; expected digests equal the subject's; a supplied tree recomputes to the attested `tree_sha256` | `E_SUBJECT_MISMATCH`, `E_TREE_MISMATCH` |

Any malformed untrusted input yields a FAIL with a stable code, never an exception (`E_MALFORMED_INPUT` is the
last-resort code).

## 3. Results and exit codes

| Status | Exit | Meaning |
|---|---|---|
| `ARTIFACT_VERIFIED` | 0 | all steps passed with fresh revocation data **and** at least one supplied artifact matched; the result lists verified and unverified subjects |
| `TRUST_RESOLVED` | 0 | (`trust` subcommand) pins, current root, delegations and revocation state resolved |
| `SIGNATURE_ONLY` | 4 | all steps passed but no artifact was checked; produced only with an explicit `--signature-only` |
| `STALE_REVOCATION_DATA` | 3 | as above with an expired revocation list and an explicit `--allow-stale-revocations` |
| `FAIL` | 1 | with a code from §2 |
| usage error | 2 | including a missing pin and a failed state-file write |

## 4. Decision table (each row is covered by conformance vectors)

| Condition | Result |
|---|---|
| valid hybrid, fresh trust, artifact supplied / not supplied | `ARTIFACT_VERIFIED` / `SIGNATURE_ONLY` |
| no signature from the named key set | FAIL `E_MISSING_SIGNATURE` |
| empty signature list | FAIL `E_NO_SIGNATURES` |
| only Ed25519 valid (ML-DSA stripped) | FAIL `E_MISSING_COMPONENT` (classical-only) |
| only ML-DSA valid (Ed25519 stripped) | FAIL `E_MISSING_COMPONENT` (pq-only) |
| components from different key sets | FAIL (they never combine) |
| unsupported algorithm (verifier lacks ML-DSA, or an unknown OID) | FAIL `E_UNSUPPORTED_ALGORITHM`; never a downgrade |
| unknown key set | FAIL `E_NOT_DELEGATED` |
| delegation tampered or signed by a non-root; same key in two key sets | FAIL `E_DELEGATION_INVALID` |
| delegation expired / not yet valid | FAIL `E_DELEGATION_EXPIRED` / `E_DELEGATION_NOT_YET_VALID` |
| expired but ROOT-sealed | pass (detail `sealed`) |
| operational key set signs a release; release key set signs a checkpoint; delegation wider than the ceiling | FAIL `E_SCOPE` |
| revoked (compromise) | FAIL `E_REVOKED`; seals void unless listed |
| revoked (superseded or retired) | FAIL unless sealed |
| revocation list stale / missing / rolled back | FAIL `E_REVOCATION_STALE` (or `STALE_REVOCATION_DATA` on opt-in) / `E_REVOCATION_MISSING` / `E_REVOCATION_ROLLBACK` |
| duplicate or empty subject names, malformed digests, missing scope sentence, unfilled or invalid date, unknown predicate type | FAIL `E_STATEMENT` |
| checkpoint subject labelled `sha256`; release subject with only `rfc9162_sha256` | FAIL `E_STATEMENT` |
| older authentic statement substituted for the requested release | FAIL `E_RELEASE_MISMATCH` (archival) / `E_RELEASE_ROLLBACK` (latest) |
| root not the pinned root | FAIL `E_ROOT_UNTRUSTED` |
| pre-signed root revocation presented without a recovery transition | FAIL `E_ROOT_REVOKED`; with state, still `E_ROOT_REVOKED` after the revocation is withheld |
| higher-serial compromise list seen, then a lower-serial list | FAIL `E_REVOKED`, then `E_REVOCATION_ROLLBACK`; a newer list omitting the entry is still `E_REVOKED` |
| narrower high-serial delegation seen, then only an older broader one | FAIL `E_DELEGATION_ROLLBACK` |
| equal serial, different content (delegation or revocation list), also across restarts | FAIL `E_TRUST_CONFLICT` |
| root transition without the required signatures | ignored; a delegation by the new root is then FAIL `E_DELEGATION_INVALID` |
| malformed envelope (missing keyid, bad base64, missing fields) | FAIL `E_MALFORMED_ENVELOPE` |
| payload type mismatch, including relabelling after signing | FAIL `E_PAYLOAD_TYPE` / `E_BAD_SIGNATURE` |
| signature over the raw payload instead of the PAE | FAIL `E_BAD_SIGNATURE` |
| tampered payload | FAIL `E_BAD_SIGNATURE` |
| non-canonical payload, even if validly signed | FAIL `E_MALFORMED_PAYLOAD` |
| artifact does not match a subject digest, or is not a subject | FAIL `E_SUBJECT_MISMATCH` |
| invalid signature from a delegated component key | FAIL `E_BAD_SIGNATURE` (not skipped) |
| extra signature by an unknown key | ignored with a warning; pass if the rest passes |
| trust statement presented as an attestation | FAIL `E_PAYLOAD_TYPE` |

Decisions behind the table:

- **Extra unknown signatures are ignored.** This allows algorithm migration (a third component during a transition),
  co-signatures and witnesses without breaking old verifiers. It cannot weaken the decision, because a pass needs every
  component of the named, delegated key set.
- **An invalid signature by a delegated key is fatal.** DSSE would skip it, but it signals tampering or a signer fault.
  Anyone relaying the envelope can cause a denial this way; they could equally delete signatures, so authenticity is not
  affected.
- **Duplicate keyids are fatal:** ambiguous producer output.

## 5. Release binding: archival vs latest

Algorithm-downgrade resistance is not release freshness: an authentic older statement remains authentic. Callers state
what they want:

- **archival** (`--release rN [--expected-tarball-sha256 H]`): the statement must attest exactly `rN` (for the ledger: `rN`
  must be one of its releases); supplied artifacts must be subjects of `rN`; anything else is `E_RELEASE_MISMATCH`;
- **latest** (`--latest [--min-release-index N] [--state F]`): a release statement whose index (the major number N of `rN`
  or `rN.M`) is at least the caller's minimum and at least the persisted high-water mark, which is then raised; otherwise
  `E_RELEASE_ROLLBACK`. The minimum must come from a source the caller trusts for "current". Point releases share their
  major's index; pin a point release with archival mode;
- `--any-release` (reference CLI) / `paper` and `checkpoint` subcommands: no release binding.

## 6. Time semantics

- `attestation_date` and `issued_at` are statements by the signer, not timestamps.
- Validity is evaluated at the verifier's clock or an explicit `--at`. A wrong local clock can wrongly accept an expired
  delegation; production verifiers SHOULD use a trusted time source.
- Existence before a time is shown only by independent evidence (OpenTimestamps, archives, third-party copies). The
  verifier does not evaluate it.
- After expiry or supersession, continued validity comes only from ROOT seals, evaluated without trusting the signer's
  date.

## 7. Persisted trust state

With `--state FILE` (state v3) the verifier keeps two kinds of state:

- **authenticated trust state**: current root and epoch, retired and denied roots (with the source statement's digest),
  carried-forward set, per-root revocation serial high-water and its payload digest, remembered revocation entries,
  per-(root, key set) delegation serial and digest high-water. It is learned only from statements whose signatures
  verified, and committed before and independently of the verdict on the target (a FAIL still persists every deny-pin,
  transition and high-water it authenticated);
- **target state**: the latest-release index, advanced only on success.

The file is written on success and on a FAIL whose trust state advanced; writes are atomic and durable (temporary file in
the same directory, fsync, rename, directory fsync). A failed write exits 2 and leaves the previous file intact. A learned
deny-pin is never rolled back. The file is single-writer.

## 8. Checkpoint verification

The `checkpoint` subcommand verifies (a) every statement envelope under the steps above with predicate type
`evolution-checkpoint`, (b) the statement log strictly against a caller-pinned policy (origin, family modes and kinds,
accepted key-set ids) with the rules of [EVOLUTIONARY-PROVENANCE.md](EVOLUTIONARY-PROVENANCE.md) §7, and (c) optional leaf
openings with inclusion proofs. Missing consistency proofs give `E_LOG_UNVERIFIED_CONSISTENCY` (never a pass); rule
violations give `E_LOG_INVALID`; fewer statements than a caller minimum give `E_LOG_ROLLBACK`; an invalid opening gives
`E_OPENING_INVALID`. `checkpoint --envelope F` checks one operational envelope (a checkpoint statement or a discontinuity
declaration) for signature, trust chain, role ceiling and statement schema only.

## 9. Implementation independence

- Python lineage: policy in Python; Ed25519 and ML-DSA via pyca/cryptography (OpenSSL); SLH-DSA via a standard-library
  implementation written for the package. Go lineage: policy written separately in Go; Go standard library Ed25519 and
  ML-DSA; CIRCL SLH-DSA. pyca/cryptography and the OpenSSL command line share one code base and count as one lineage.
- Both agree on 154 conformance vectors and 23 multi-step state steps, on mutation fuzzing of envelopes and checkpoint
  logs, and on the acceptance negatives. The primitives were cross-checked during development across OpenSSL, Go std,
  CIRCL and RustCrypto implementations and against NIST ACVP vectors, with no mismatch; a NIST ACVP SLH-DSA-SHA2-256s
  sigVer subset ships with the verifier.
- Independence lowers the chance of a common mistake; it does not prove correctness. Verification handles public data
  only and is not designed to be constant-time.
