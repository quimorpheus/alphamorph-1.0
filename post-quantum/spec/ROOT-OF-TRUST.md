# Root of trust, keys and key lifecycle

Normative for the AlphaMorph Research trust model v2 (internal designation PQR-2). Implemented by both verifier lineages in
`../verifier/` and pinned by the conformance vectors in `../vectors/`.

## 1. Keys and roles

| Key | Algorithm | Custody | Signs | Validity |
|---|---|---|---|---|
| **ROOT** | SLH-DSA-SHA2-256s | offline only; seed escrow plus encrypted offline copies | only trust statements: delegations, revocation lists, seals, root transitions, its own pre-signed root revocation | no expiry; replaced only by a root transition (§6) |
| **RECOVERY** | SLH-DSA-SHA2-256s (one key, or a t-of-n set) | offline only; escrowed separately from ROOT (different location, ideally a different custodian) | only root transitions and root revocations | pinned together with ROOT; replaced only by a new ceremony |
| **Release key set (REL)** | Ed25519 **and** ML-DSA-65 | offline | release statements, the retrospective release ledger, paper statements | delegation of at most 24 months |
| **Operational key set (OPS)** | Ed25519 **and** ML-DSA-65 | an archival set kept offline; a later online set on the attesting host | evolutionary-provenance checkpoint statements only | delegation of at most 100 days |

**Hybrid AND rule.** A REL or OPS attestation passes only if **both** component signatures verify, by keys that ROOT
delegated in the **same** key set. One valid component is a failure, reported as `classical-only` or `pq-only`; it is
never a pass.

**Separation of domains.**

1. One key, one role. A public key MUST appear in at most one delegated key set; a key found in two key sets makes both
   delegations invalid (`E_DELEGATION_INVALID`).
2. ROOT signs only `application/vnd.alphamorph.trust.v1+json` payloads. REL and OPS sign only
   `application/vnd.in-toto+json` payloads. A trust statement offered as an attestation fails (`E_PAYLOAD_TYPE`).
3. Research signing keys are never derived from, stored with, or certified for any other purpose: not backup encryption,
   not blockchain wallets, not repository push credentials, not SSH or TLS keys. Channel access (who can push to a
   repository or upload to a dataset) proves nothing about content.
4. Key labels, statements and ceremony records name only "AlphaMorph Research". They carry no personal names, e-mail
   addresses or personal domains.

## 2. Algorithms and parameters

| Item | Value |
|---|---|
| Ed25519 | RFC 8032 pure Ed25519; 32-byte public key (44-byte DER SPKI); 64-byte signature; deterministic |
| ML-DSA-65 | FIPS 204, **pure** ML-DSA (not HashML-DSA), **empty context string**; AlphaMorph signers use the **deterministic** variant (FIPS 204 §3.4); 1,952-byte public key (1,974-byte DER); 3,309-byte signature |
| SLH-DSA-SHA2-256s | FIPS 205, pure, empty context; AlphaMorph signers use the **deterministic** variant (FIPS 205 §9.2); 64-byte public key (82-byte DER); 29,792-byte signature |
| Hash | SHA-256 for every identifier; SHA3-512 as a secondary digest of statement subjects |
| Envelope | DSSE v1; every signature covers the DSSE pre-authentication encoding (RELEASE-ATTESTATION.md §1) |

Rationale:

- **SLH-DSA for the root.** The root signs rarely, so signing cost and signature size do not matter. Its security rests
  only on the hash function, an assumption different from the lattice assumption behind ML-DSA. A break of ML-DSA
  therefore cannot forge root statements, and root seals (§5) keep archived attestations verifiable after Ed25519 and/or
  ML-DSA are broken.
- **Ed25519 + ML-DSA-65 with an AND policy for routine signatures.** ML-DSA-65 protects against a quantum adversary; Ed25519
  keeps the long-studied classical assumption in place in case a weakness is found in the newer lattice scheme or its
  implementations. A forger must break both, or steal both private keys.
- **Empty context.** Domain separation already comes from the DSSE pre-authentication encoding (the payload type is inside
  the signed bytes), and the empty context is the default in common libraries, so third-party verifiers need no option.
- **Deterministic signing.** Signer randomness is a covert channel: a compromised or malicious signer could leak key
  material through it. Hedged signing protects against fault attacks, which matter little on an offline signing machine.
  Verification is identical for both variants; verifiers accept either.

## 3. Key identifiers and fingerprints

    keyid     = "sha256:" || lowercase-hex( SHA-256( DER SubjectPublicKeyInfo ) )
    keyset_id = "sha256:" || hex( SHA-256( AMC-JSON({"_type":"urn:alphamorph:keyset:v1","keyids":[sorted component keyids]}) ) )

| Algorithm | SPKI OID |
|---|---|
| Ed25519 | 1.3.101.112 (RFC 8410) |
| ML-DSA-65 | 2.16.840.1.101.3.4.3.18 |
| SLH-DSA-SHA2-256s | 2.16.840.1.101.3.4.3.24 |

- The digest covers the algorithm OID as well as the key bits, so two algorithms never share an identifier. Verifiers
  re-derive the algorithm from the OID and refuse a delegation whose declared `alg` differs.
- Anyone can recompute a key id without project code: `openssl pkey -pubin -in key.pem -outform DER | sha256sum`.
- The full 256-bit digest is used; there is no truncation.
- Human fingerprint: the algorithm name, then the same digest in upper case as 16 groups of 4 hex digits. Humans MUST
  compare all groups.
- Labels (for example `AMR-ROOT-1`) are informational and never used for a security decision.

## 4. Trust bootstrap and distribution

### 4.1 Trust files

`trust/ROOT.json` (public) holds `alg`, `spki` (base64 DER), `keyid`, `fingerprint`, `label`, `created` (a claim),
`ceremony_record_sha256`, `supersedes`, and the RECOVERY keys with the threshold. `trust/` also carries every
root-signed trust envelope: delegations, revocation lists, seals, root transitions. These files are public data and are
valid only if they verify under the pinned root.

### 4.2 Pinning

1. A verifier pins the ROOT key id and the RECOVERY key id(s) with the threshold, obtained together and out of band
   (`--root-keyid`, `--recovery-keyid`, `--recovery-threshold`). `ROOT.json` is only checked against the pins; it never
   creates them. Without a pin the verifiers refuse to run.
2. Everything a server delivers is checked against the pins (`E_ROOT_UNTRUSTED`, `E_RECOVERY_UNTRUSTED`).
3. Delegations, revocations, seals, transitions and attestations are self-authenticating under the pins and can come from
   any mirror. Authenticity does not depend on the distributor; freshness and availability do (§7).
4. Two channels showing different fingerprints is an incident.

### 4.3 Channels: replication is not witnessing

The same root key id and fingerprint are published on several channels controlled by the project (the GitHub and
Twigpine repositories, the Hugging Face dataset, the project website, and a TRUST file inside every later release tree).
Agreement across them protects against the compromise of one server or one account; it does not protect against the
compromise of the operator, who controls all of them. Independent evidence comes from third parties: an OpenTimestamps
proof over `sha256(trust/ROOT.json)` (existence no later than a Bitcoin block), Internet Archive and Software Heritage
captures (an independent copy with its own capture time), and readers or witnesses who recorded the fingerprint.

**Remaining assumption, stated wherever the fingerprint is shown.** A verifier with no prior relationship to the project
and no independent person who recorded the fingerprint has trust-on-first-use plus consistency over time: an attacker who
controls every project channel could publish a fake root, timestamp it and have it archived. Timestamping proves
existence, not authorship; archiving proves observation, not endorsement. The initial bootstrap of the AlphaMorph root is
exactly this: trust-on-first-use with third-party timestamping and archiving.

## 5. Delegation, scope, expiry and seals

### 5.1 Delegation statement (`urn:alphamorph:trust:delegation:v1`, signed by ROOT)

Fields: `root_keyid`, `serial`, `issued_at`, `role` (`release` | `operational`), `keyset_id`, `keys[{alg, keyid, spki}]`,
`scope{payload_types, predicate_types}`, `not_before`, `not_after`.

A delegation is valid only if: it is signed by the root it names and that root is the pinned root or reached through
valid transitions; every `keyid` equals SHA-256(`spki`) and every `alg` equals the algorithm of the SPKI OID; `keyset_id`
recomputes; the role's algorithm set is exactly {Ed25519, ML-DSA-65}; no key appears in another key set;
`not_before < not_after`; the lifetime is at most 762 days (release) or 101 days (operational); it is not issued in the
future (5-minute clock tolerance).

### 5.2 Role ceilings (hard-coded in the verifiers)

- **release:** `urn:alphamorph:attestation:release:v1`, `urn:alphamorph:attestation:release-ledger:v1`,
  `urn:alphamorph:attestation:paper:v1`;
- **operational:** `urn:alphamorph:attestation:evolution-checkpoint:v1`.

A delegation can narrow its scope but never widen it beyond the ceiling. There is no sub-delegation.

### 5.3 Expiry

Verifiers evaluate validity against their own clock or an explicit `--at`, never against a date asserted inside a signed
payload (that date is the signer's claim, not a timestamp).

### 5.4 Seals (`urn:alphamorph:trust:seal:v1 {root_keyid, keyset_id, issued_at, payload_sha256[]}`)

A sealed payload stays valid after its key set expires or is superseded. Seals are SLH-DSA root signatures, so archival
validity then rests on the hash-based root, not on Ed25519 or ML-DSA. A `compromise` revocation voids a key set's seals
except for payloads the root explicitly lists as still valid. A fresh revocation list is still required. The ceremony
seals every payload it signs, so the retrospective release statements and the archival provenance log stay verifiable
indefinitely without re-signing.

### 5.5 Delegation serials

Serials are one namespace per (root, statement type). Two different statements with the same scope and serial are a
conflict (`E_TRUST_CONFLICT`); release and operational delegations from the same root therefore use different serials.

## 6. Root transitions, recovery and root revocation

- A root change is a `urn:alphamorph:trust:root-transition:v1` statement `{epoch, kind, old_root_keyid,
  new_root{alg, keyid, spki}, issued_at, carry_forward_sha256[]}`.
  - `kind = planned`: signed by the old root **and** the new root (proof of possession) **and** the RECOVERY threshold. The
    old root becomes *retired*.
  - `kind = recovery` (root compromised or lost): signed by the new root **and** the RECOVERY threshold. The old root's
    signature is neither needed nor sufficient. The old root becomes *denied*.
  - Without a pinned RECOVERY authority no transition is followed, so one compromised ROOT key cannot move the pin.
  - With a 1-of-1 RECOVERY authority, the RECOVERY key together with any new root satisfies a recovery transition. RECOVERY
    is therefore stored and handled exactly like ROOT; a t-of-n RECOVERY set raises this bar.
- `epoch` increases by exactly 1 per transition. Two different valid transitions from the same root at the same epoch stop
  verification (`E_ROOT_CONFLICT`).
- **Root revocation / deny-pin** `urn:alphamorph:trust:root-revocation:v1 {revoked_root_keyid, reason, issued_at}`: valid
  if signed by the revoked root itself (the pre-signed revocation made at the ceremony and held in escrow) or by the
  RECOVERY threshold. A denied root contributes nothing; if it is the current root the result is `E_ROOT_REVOKED` until a
  recovery transition is presented.
- After a planned transition, old-root statements stay valid only if their payload digest is listed in the transition's
  `carry_forward_sha256`. After a recovery transition nothing from the old root counts; the new root re-delegates and
  re-seals what has independent pre-compromise evidence.
- If ROOT and RECOVERY are both compromised or lost, recovery is only possible out of band (new ceremony, new pins).

## 7. Revocation and anti-rollback

The revocation list (`urn:alphamorph:trust:revocations:v1`) is signed by ROOT and carries `serial`, `issued_at`,
`next_update` and `entries` (each with exactly one of `keyid` / `keyset_id`, `reason` ∈ {compromise, superseded, retired},
`revoked_at`, optional `still_valid_payload_sha256`). Verifier rules:

1. Only the current root issues fresh authority. Delegations, lists and seals count only if signed by the current root, or
   by a retired root and listed in a planned transition's `carry_forward_sha256`. Denied roots count for nothing.
2. Serial namespaces are per (root, statement type); equal serial with different content is `E_TRUST_CONFLICT`, also
   against a serial remembered in the verifier state.
3. The current list is the highest serial among the current root's lists (none: `E_REVOCATION_MISSING`). Entries of
   carried-forward lists are merged, so a compromise entry survives rotation. Revocation is monotonic: with state, an
   entry once seen is never forgotten, even if a later list omits it.
4. Bounds: `issued_at < next_update ≤ issued_at + 125 days` (policy: 120 days); `issued_at` not more than 5 minutes after
   the verification time.
5. Deterministic selection: per key set the highest-serial valid delegation wins, independent of input order. With state,
   a later best delegation with a lower serial than one already seen fails (`E_DELEGATION_ROLLBACK`).
6. Persisted trust state (`--state FILE`, state v3): deny-pins, transitions, revocation and delegation high-water marks with
   payload digests, and remembered revocation entries are learned only from statements whose signatures verified, and are
   committed before and independently of the verdict on the attestation, so a run that ends in FAIL still keeps what it
   authenticated. A lower revocation serial later is `E_REVOCATION_ROLLBACK`. Writes are atomic and durable.
7. Freshness: past `next_update` the result is `E_REVOCATION_STALE`, or `STALE_REVOCATION_DATA` (exit 3) only with an
   explicit opt-in. Every result reports the revocation coverage used.
8. Stated limitation: a first-time or stateless verifier can be shown an older, still unexpired list (or an older,
   broader delegation) by a withholding distributor. Persisted state protects only what that verifier has itself observed.
   Short list lifetimes and third-party witnesses bound and expose withholding. The state file is single-writer.

## 8. Compromise and loss

| Event | Response |
|---|---|
| REL or OPS key set suspected or confirmed compromised | stop signing; root revokes it with reason `compromise` and `revoked_at` = earliest possible exposure; its seals are void except payloads with independent pre-compromise evidence listed in `still_valid_payload_sha256`; a new key set is delegated and affected statements are re-attested with their own actual date; releases themselves are unchanged |
| ROOT compromised | publish the pre-signed root revocation on every channel; recovery transition to a new root (RECOVERY-aware verifiers follow it automatically); the new root re-seals what has independent pre-compromise evidence |
| REL or OPS key material lost | treat as `retired`; delegate a new set; old attestations stay valid only if sealed |
| ROOT lost | recovery transition (with RECOVERY), or a new ceremony and out-of-band re-pinning (without it) |

Any seed, private key or passphrase that appears in a log, a backup, an online system or an automated tool's context is
treated as compromised.

## 9. Key generation requirements (summary)

- Permanent keys are generated on an offline machine, outside any automated or networked environment; only public keys,
  key ids, fingerprints and root-signed public trust statements leave it.
- Keys are generated from recorded seeds so that regeneration is exact; the public key regenerated from each seed is
  compared byte for byte before use.
- Each signing operation is self-checked with the public key only, and with the reference verifiers, before publication.
- Seeds are escrowed in at least two physical locations; encrypted copies are kept offline; nothing is stored in cloud
  storage, e-mail, chat or general backups.
- The ceremony record lists key ids, fingerprints, software hashes and deviations; it contains no secret. It is published
  with the root fingerprint (Milestone B).

## 10. Algorithm migration

1. New component algorithm for REL or OPS (for example ML-DSA-87 or a standardised composite): add it as a component of a
   new key set and run a dual-format transition. Older verifiers ignore signatures by keys that are not components of the
   named key set, so extra signatures do not break them. **Not yet implemented:** today's verifiers require exactly
   {Ed25519, ML-DSA-65} per key set and reject a three-component set (fail-closed). A migration needs a verifier release
   first.
2. New root algorithm: cross-signed planned transition; the new root re-seals existing attestations with new, dated seals.
3. Break of a component algorithm: the root revokes all key sets that use it; the AND rule means the remaining component
   never suffices alone for new signatures; historical validity rests on SLH-DSA seals.
4. Break of SLH-DSA-SHA2 or SHA-256 (not expected): rotate to a root from a different family before deprecation;
   third-party timestamps remain hash-based existence evidence.
5. Nothing already published is re-signed in place or rewritten. Every new attestation states its own signing date.
