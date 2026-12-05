# Security model

> **STATUS: prepared; becomes operational only after the AlphaMorph key ceremony and publication.**
> Root fingerprint: `<ROOT FINGERPRINT: published after the key ceremony>`. No production key exists at the time of writing.

This describes what the AlphaMorph Research attestations and this verifier are designed to establish, and what they are
not. Normative sources: specifications PQR-2 (root of trust, trust model v2), PQR-3 (release attestation, policy v2) and
PQR-4/2 (evolutionary provenance).

## 1. Keys and algorithms

| Key | Algorithm | Signs | Custody (planned) |
|---|---|---|---|
| ROOT | SLH-DSA-SHA2-256s (FIPS 205, pure, empty context) | only trust statements: delegations, revocation lists, seals, root transitions, its own pre-signed revocation | offline; seed escrow |
| RECOVERY | SLH-DSA-SHA2-256s (one key by default; t-of-n possible) | only root transitions and root revocations | offline; separate seed, location and ideally custodian |
| Release key set (REL) | Ed25519 (RFC 8032) **and** ML-DSA-65 (FIPS 204, pure, empty context) | release statements and the retrospective ledger | offline; delegation ≤ 24 months |
| Operational key set (OPS) | Ed25519 **and** ML-DSA-65 | evolutionary checkpoint statements only | online on the attesting host; delegation ≤ 100 days |

- Key identifier: `sha256:` + SHA-256 of the DER SubjectPublicKeyInfo, which includes the algorithm OID. Anyone can
  recompute it: `openssl pkey -pubin -in key.pem -outform DER | sha256sum`.
- Why SLH-DSA for the root: it signs rarely, and its security rests only on hash functions, a different assumption from
  the lattice assumption of ML-DSA. A break of ML-DSA alone does not allow forging root statements.
- Envelope: DSSE v1. Every signature covers the DSSE pre-authentication encoding (payload type + payload), never the raw
  payload. Payloads are in-toto Statement v1 in a canonical JSON form (AMC-JSON: sorted keys, no whitespace, integers only);
  the verifier rejects non-canonical payloads even when validly signed.
- Determinism: statements are byte-deterministic (canonical JSON), so independent parties derive the same bytes and
  digests. Ed25519 signatures are deterministic (RFC 8032). AlphaMorph's ML-DSA-65 and SLH-DSA signatures are produced with
  the **deterministic** FIPS 204/205 variant (the ceremony's choice: no signer randomness, so no subliminal channel), so
  signing the same statement twice with the same key yields the same bytes; verification is identical for the hedged variant,
  and this verifier accepts either. Key generation from the recorded seeds is deterministic and is re-checked at the ceremony
  (regenerate from seed, compare public keys).
- Long-term validity: the ceremony ROOT-seals the digests of every payload it signs (`seal-rel-1`, `seal-ops-archival-1`).
  A sealed payload stays valid after its delegation's `not_after` (detail `sealed`); without the seal the same check fails with
  `E_DELEGATION_EXPIRED`. A `compromise` revocation voids the seal. The revocation list must still be fresh.

## 2. Hybrid AND rule

A release, ledger or checkpoint attestation passes only if **both** the Ed25519 and the ML-DSA-65 signature verify, by keys
that the root delegated together in the **same** key set, for a role whose ceiling allows that statement type. One valid
component is `FAIL E_MISSING_COMPONENT` (`classical-only` or `pq-only`), never a pass. An invalid signature by a delegated
key is a failure, not skipped. Signatures by unknown keys are ignored with a warning (this allows co-signatures and a later
third algorithm without weakening the rule).

Consequence: forging an attestation requires breaking both Ed25519 and ML-DSA-65 (or stealing both private keys), or
breaking SLH-DSA / stealing the root to delegate new keys. A quantum computer able to break Ed25519 does not by itself
suffice.

## 3. What a valid signature proves, and what it does not

Every statement carries the sentence: *"A valid attestation proves that a trusted key asserted specific data. It does not
establish scientific validity, correct experimental execution or profitability."*

A pass proves:
- the bytes you hold (tarball, tree, identifiers, leaf) equal what a key set delegated by the pinned root asserted;
- the statement was not altered after signing;
- under the stated assumptions about the algorithms and key custody.

A pass does **not** prove:
- that the research is correct, reproducible, or that any result, strategy or model is profitable;
- that an experiment was executed as described, or that the data were not fabricated before attestation;
- when anything was created. `attestation_date` and `issued_at` are claims by the signer, not timestamps. Existence before a
  date is shown only by independent evidence (OpenTimestamps, third-party archives), which this verifier does not evaluate;
- authorship by a particular person. Keys identify "AlphaMorph Research", the operator that controls them;
- completeness: that nothing was omitted (see LIMITATIONS.md).

## 4. Trust bootstrap and root changes

- The only trust input is the root keyid (and recovery keyids) you pin. `ROOT.json` and every trust envelope are checked
  against the pin; they never create it. First contact and the comparison channels are described in VERIFY.md §2,
  including the honest limit: without an independent person who recorded the fingerprint (ceremony witness or similar),
  first contact is trust on first use plus consistency over time. The initial bootstrap of the AlphaMorph root is exactly
  that: trust-on-first-use with third-party timestamping and archiving (OpenTimestamps, Internet Archive, Software
  Heritage); independent human witnessing may be added later.
- Root transitions: a planned transition needs the old root, the new root and the RECOVERY threshold; a recovery transition
  (old root compromised or lost) needs the new root and the RECOVERY threshold. Without a pinned RECOVERY authority no
  transition is followed. Two different valid transitions at the same epoch stop verification (`E_ROOT_CONFLICT`).
- A root revocation (pre-signed by the root at the ceremony and held in escrow, or signed by the RECOVERY threshold)
  denies the root permanently (`E_ROOT_REVOKED`); with `--state` the deny-pin is remembered even if the revocation is later
  withheld.
- If both ROOT and RECOVERY are compromised or lost, recovery is only possible out of band (new ceremony, new pins).

## 5. Revocation and freshness limits

- Revocation lists are root-signed, carry a serial, `issued_at` and `next_update` (at most 125 days later; policy 120). The
  highest serial from the current root wins; equal serial with different content is a conflict.
- Past `next_update` the result is `E_REVOCATION_STALE` unless you explicitly accept stale data (`STALE_REVOCATION_DATA`,
  exit 3).
- A distributor can withhold a newer list until the older one's `next_update`. A stateless or first-time verifier cannot
  detect this. With `--state`, a verifier never accepts a list (or delegation) older than one it has itself seen
  (`E_REVOCATION_ROLLBACK`, `E_DELEGATION_ROLLBACK`), and revocation entries it has seen are never forgotten. It cannot
  learn about statements it was never shown. Short list lifetimes and third-party witnesses bound and expose withholding.
- A compromise revocation voids the key set's root seals except payloads the root explicitly lists as still valid; a
  `superseded`/`retired` revocation keeps sealed payloads valid.
- Revocation status of release artifacts is not "freshness" of the release itself: use `--latest --min-release-index` with a
  minimum from a source you trust to avoid accepting an older (still authentic) release as current.

## 6. The retrospective r0–r11.1 ledger

Releases r0–r11.1 (r0–r3 and r8–r11.1 including the point releases r10.1 and r10.2) were published, before any signing key existed, with annotated but unsigned git tags and unsigned
hash manifests. The ledger is a single statement signed after the ceremony that lists their published identifiers. Its
mandatory notice states: the signature endorses the listed identifiers from `attestation_date` onward; it is not evidence
that any identifier existed before that date; evidence of earlier existence is the operator-controlled replicated copies
(Twigpine, Hugging Face) and any separately retained third-party evidence. Twigpine and Hugging Face are replication under
one operator, not independent witnesses. The verifier requires that exact notice and `originally_signed: false`.

## 7. Implementation independence and review status

- Two verifier lineages: Python (policy written in Python; Ed25519/ML-DSA via pyca/cryptography, which wraps OpenSSL;
  SLH-DSA via a standard-library implementation written for this package) and Go (policy written separately in Go; Go
  standard library Ed25519/ML-DSA; CIRCL SLH-DSA). They agree on 154 conformance vectors, 23 multi-step state vectors,
  mutation fuzzing of envelopes and checkpoint logs, and the acceptance negatives. Independence lowers the chance of a common
  mistake; it does not prove correctness.
- Earlier cross-checks of the primitives (development record, not shipped here): Ed25519, ML-DSA-65 and SLH-DSA-SHA2-256s
  signatures across OpenSSL, Go std, CIRCL and RustCrypto implementations, and NIST ACVP vectors, with no mismatch.
- The design and implementation went through eight rounds of AI-assisted security review. These are not professional
  cryptographic audits; no external audit has been performed yet. Treat the verifier as unaudited software.
- The verifier handles only public data; it is not designed to be constant-time and does not need to be.

## 8. What an attacker can and cannot do (summary)

| Capability | Effect |
|---|---|
| Controls a mirror or distribution channel | can withhold or delay files (detected only within the limits of §5); cannot forge or alter attestations |
| Controls all project channels | can substitute the root for new verifiers on first contact (§4); cannot affect verifiers that pinned the real root |
| Steals the REL or OPS key set (both keys) | can sign false statements until revoked; detection relies on revocation reaching verifiers (§5) |
| Steals one component (only Ed25519 or only ML-DSA) | cannot produce a passing attestation |
| Breaks Ed25519 with a quantum computer | cannot produce a passing attestation (ML-DSA-65 still required) |
| Steals ROOT only | can delegate keys and sign lists until the root is revoked and a recovery transition is published; cannot move the pin of RECOVERY-aware verifiers |
| Steals ROOT and RECOVERY | full compromise; recovery only out of band |
| Controls the verifier's machine or clock | out of scope; a wrong clock can accept an expired delegation |
