# Merkle commitments

Normative for the commitment layer of evolutionary provenance (PQR-4/2). Reference implementation: `../merkle/rfc9162.py`
and `../merkle/evoprov.py` (identical to `../verifier/python/`), tests in `../merkle/tests/`; second implementation in Go:
`../verifier/go/checkpoint.go`.

## 1. Trees

- One append-only **RFC 9162** Merkle tree per log, with **SHA-256**:
  `leaf hash = SHA-256(0x00 || leaf_input)`, `node hash = SHA-256(0x01 || left || right)`; the RFC 9162 definitions of the
  tree head, inclusion proof and consistency proof apply unchanged (`tree_alg = "rfc9162-sha256"`).
- A log persists across epochs: its size only grows, and consistency proofs link successive sizes.
- `log_id = <family>#<instance>` (`[a-z][a-z0-9_/]{0,63}#[1-9][0-9]{0,5}`). A new instance exists only after a declared
  re-genesis (EVOLUTIONARY-PROVENANCE.md §6.6).
- In statements, a root is carried under the digest key `rfc9162_sha256`, never `sha256` (which asserts the digest of
  artifact bytes).

## 2. Domain separation

| Context string (NUL-terminated) | Used for |
|---|---|
| RFC 9162 prefix `0x00` / `0x01` | leaf / interior node |
| `AMPQR4/v1/leaf\0` | leaf input; binds version, `log_id` and sequence number, so a leaf cannot move to another log or position |
| `AMPQR4/v1/leaf-commit\0` | salted commitment to a row hash |
| `AMPQR4/v1/salt\0` | HMAC input for per-leaf salt derivation |
| `AMPQR4/v1/head-commit\0` | salted commitment to a chain head |
| `AMPQR4/v1/rowlog-entry\0` | row-log entry identifier |
| `AMPQR4/v1/statement\0` | leaf of the statement log |
| `AMPQR4/v1/leafstream-sha3-512\0` | archival SHA3-512 leaf-stream digest |
| `AMPQR4/v1/salt-key-id\0` | public identifier of a salt key |

Variable-length fields are length-prefixed; integers are big-endian.

## 3. Leaf encoding

    leaf_input = "AMPQR4/v1/leaf\0" || 0x01 || u16 len(log_id) || log_id || u64 seq || u8 mode || u8 len(C) || C
    mode public (1):  C = row_hash                                              (32 bytes, the existing row identifier)
    mode salted (2):  C = SHA-256("AMPQR4/v1/leaf-commit\0" || salt || row_hash)
    salt              = HMAC-SHA256(K, "AMPQR4/v1/salt\0" || u16 len(log_id) || log_id || u64 seq)
    rowlog entry      = SHA-256("AMPQR4/v1/rowlog-entry\0" || u64 source_id || row_sha)
    salt_key_id       = SHA-256("AMPQR4/v1/salt-key-id\0" || K)
    head_commit       = SHA-256("AMPQR4/v1/head-commit\0" || salt_head || head)

- Leaves wrap **existing** 32-byte row identifiers; no row is re-serialised.
- `K` is a 256-bit symmetric secret of the attestor, fixed per log instance; it is not a signing key. Per-leaf salts are
  PRF outputs, so revealing one leaf's salt (to open that leaf) reveals nothing about any other leaf. Compromise of `K`
  loses hiding only; binding still rests on SHA-256. Loss of `K` means unopened salted leaves can no longer be opened; no
  statement becomes invalid.
- Why salting: a plain hash of a confidential row lets anyone holding a guess confirm it (a dictionary attack), and rows
  with a small content space are guessable. Salted logs therefore publish only a salted commitment to their head, never the
  raw head.

## 4. Statement log

All statements of one origin form a single RFC 9162 log whose leaf *i* is `"AMPQR4/v1/statement\0" || payload_i`.
Statement *i* carries the statement-log root at size *i* and the SHA-256 **and** SHA3-512 digests of its predecessor
(`prev`), so forging the chain requires breaking both. The family trees are numerous and may be salted; the statement log
is one standard, witnessable tree that commits to all of them.

**Checkpoint note** (C2SP tlog-checkpoint body for the statement log): `<origin>\n<size>\n<base64 root>\n`. Witnesses
cosign this note; they SHOULD use post-quantum (ML-DSA) cosignatures where supported. The note is signed with a
signed-note key, which is a different format and therefore a different key from the attestation keys (one key, one role).

## 5. SHA3-512 leaf stream (archival statements)

    leafstream_sha3_512 = SHA3-512("AMPQR4/v1/leafstream-sha3-512\0" || u16 len(log_id) || log_id
                                   || Σ_i (u32 len(leaf_input_i) || leaf_input_i) || u64 n)

An independent sponge commitment to exactly the same leaf sequence, carried per log in archival statements. If the
SHA-256 tree layer were ever broken, the archival history would still be bound by Keccak. It has no proofs and is verified
by recomputation (about 1.4 s per 10^6 leaves in Python).

## 6. Proofs and their binding

- Every growth of a log has a consistency proof from the previous size; a verifier requires a verifying proof for every
  growth (missing: `UNVERIFIED_CONSISTENCY`, never a pass).
- An inclusion proof verifies for every tree size with the same proof shape (for example, sizes 33–64 share the shape of a
  size-37 proof). Verifiers MUST therefore take `(size, root)` together from one signed statement, never from the prover.
- Opening a leaf for an auditor: the data owner gives the row, the per-leaf salt (salted logs) and an inclusion proof; the
  auditor recomputes the row hash, the leaf, and the proof against the root in a statement whose envelope verifies.

## 7. Hash choice

| | SHA-256 | SHA-512 | SHA3-256 | SHA3-512 |
|---|---|---|---|---|
| preimage, classical / Grover | 2^256 / ~2^128 | 2^512 / ~2^256 | 2^256 / ~2^128 | 2^512 / ~2^256 |
| collision, classical / BHT (needs ~2^85 qRAM; impractical) | 2^128 / 2^85 | 2^256 / 2^171 | 2^128 / 2^85 | 2^256 / 2^171 |
| construction | Merkle–Damgård | Merkle–Damgård | Keccak sponge | Keccak sponge |
| inclusion proof at 10^6 leaves | 640 B | 1,280 B | 640 B | 1,280 B |
| C2SP tlog-checkpoint / tlog-witness interoperability | required (RFC 6962/9162 SHA-256 tree) | no | no | no |

Decision: SHA-256 RFC 9162 trees, SHA-256 + SHA3-512 statement digests, and a SHA3-512 leaf-stream digest in archival
statements. Reasons: (1) the leaves wrap existing SHA-256 row hashes, so a stronger tree hash cannot raise the binding of
row content above SHA-256; (2) SHA-256 trees are the only ones standard witnesses accept; (3) algorithm diversity is added
where it is cheap (statement links, leaf stream); signature-layer diversity comes from the hybrid signatures; (4) no
existing identifier changes.
