# Evolutionary provenance

Normative for AlphaMorph Research evolutionary-provenance checkpoints (internal designation PQR-4, statement `spec`
`PQR-4/2`). Commitment layer: [MERKLE-COMMITMENTS.md](MERKLE-COMMITMENTS.md). Envelope and signatures:
[RELEASE-ATTESTATION.md](RELEASE-ATTESTATION.md) (predicate type `urn:alphamorph:attestation:evolution-checkpoint:v1`,
signed by an operational key set: Ed25519 + ML-DSA-65, both required, delegated by the SLH-DSA root).

**Status.** Specified, implemented in a reference attestor and in both verifier lineages, and tested on synthetic data.
An **archival** statement log over local backup copies of the engine records is prepared and unsigned; it is signed after
the key ceremony (Milestone B). **Continuous** attestation (a nightly attestor on project infrastructure) is designed but
not deployed.

## 1. Purpose and threat model

In scope: independent, after-the-fact tamper evidence for AlphaMorph's recorded evolutionary history. The adversary can

- rewrite or truncate engine records and recompute their unkeyed hash chains (undetectable from outside without
  checkpoints);
- restore an old backup;
- show different histories to different audiences (equivocation);
- eventually forge classical signatures with a quantum computer or improved cryptanalysis.

Out of scope: correctness of the recorded events (a wrong decision recorded by a buggy engine is faithfully attested);
truth of the inputs; anything before the first attested snapshot; liveness of publication.

A compromised attestor can sign anything within its delegation. Mitigations: delegation expiry and revocation; the
statement chain plus consistency proofs (a forged history must still extend the published one); third-party witnesses.

## 2. Placement

The attestor runs outside the engine's decision path and outside replay: it reads an immutable copy of a snapshot, never
writes to an engine database, never runs on the engine host, and is never a replay input or an engine dependency. Its
outputs live in their own directory and never enter a hashed research tree or dataset manifest. Engine behaviour with
and without the attestor installed MUST be identical (replay equality).

## 3. Logs (families) and canonical form

One append-only RFC 9162 log per source; `log_id = <family>#<instance>`. Each family has a **mode** (`public` or
`salted`) and a **kind**:

| kind | source | leaf wraps | continuity check |
|---|---|---|---|
| `chain` | a SHA-256 hash-chained ledger (`hash = sha256(prev + canonical(entry))`, genesis `"0"*64`) | the existing row hash at its sequence number | full chain re-verification; the previously attested head is still at the previous size − 1 |
| `rowlog` | an append-only table without a chain | `rowlog_entry_hash(source_id, row_sha)`; leaf index = row position in source-id order | ids strictly increasing; the previously attested prefix is unchanged; id holes are published, never claimed as omissions |
| `state` | a mutable table | SHA-256 of the table's canonical rows, one leaf per snapshot | none possible; labelled **STATE-AS-FOUND**: it proves what the table held in that snapshot, not when rows were written or that they were never changed earlier |

Typical families: the engine ledger and the circuit decision chain (`chain`, salted); replay inputs (`rowlog`, salted);
allowlisted mutable tables (`state/<table>`, salted); dataset manifests; the published release manifests (`releases`,
public).

Statements are AMC-JSON with one extra restriction: every string is ASCII. Leaves are binary (MERKLE-COMMITMENTS.md §3).

## 4. What is public and what needs disclosure

Public: per log `log_id`, mode, kind, status, size, root, `new_leaves`, `first_seq`/`last_seq`, `consistency_from`, the head
(public logs) or a salted head commitment (salted logs), `salt_key_id`, completeness, source-id facts, withheld and closed
markers; per statement the epoch claims, the statement-log root and the chained `prev` digests; public identifiers.

Never public: row contents, raw heads of salted logs, salts and salt keys, per-type counts, snapshot file hashes, host
paths, operator names, wallet addresses and user data. Sealed evaluation salts of pre-registered studies are never
leaves; only their existing public commitments may appear, inside the release log; commit-reveal is unchanged.

A specific event becomes verifiable only when the data owner discloses the row, its per-leaf salt and an inclusion proof;
the auditor then checks the row hash, the leaf and the proof against a signed statement. A bare salted root proves
membership of opaque commitments, not of any event content.

## 5. Attestor procedure (all-or-nothing)

The attestor signs only after **every** step passes; any failure means refuse, emit nothing, alert the operator, leave
the private state unchanged.

1. **Epoch.** Exactly the previous epoch + 1; missed epochs need explicit gap statements first.
2. **Snapshot integrity.** A required checksum sidecar, compression integrity, database integrity check, schema present,
   opened read-only and immutable.
3. **Continuity** per chained log: full re-verification (no sequence gap, no duplicate sequence, no broken link, no row
   hash mismatch).
4. **Previous commitments:** size ≥ previous size (`rollback`); the attested head is still at the previous position
   (`fork_or_rewrite`); the recomputed prefix root equals the previous root.
5. **Ranges:** `first_seq`/`last_seq` = [previous size, new size − 1]; `new_leaves` = 0 is legitimate and stated.
6. **Completeness:** each log at least as long as any independent head report; a head report of night N must appear in
   snapshot N+1. Every chained/row family states `completeness` = `checked_against_independent_head_report` or
   `unverified_no_independent_head_report` (or `not_applicable`). The claim is limited to *extension of previously
   attested records*, not complete recording of all events.
7. **Self-checks:** the consistency proof from the previous size and sampled inclusion proofs verify; the complete
   candidate statement log passes the strict verification of §7 before anything is committed.
8. **Statement build**, canonicalise, sign with both operational keys.
9. **Atomic, durable commit** of the private state (journal, fsync ordering, crash recovery), then publication.

Partial failure (for example one broken log) refuses the whole epoch. After review an operator may re-run with that log
**withheld**: it then appears explicitly with its previous size and root and `withheld: <reason>`; it is never silently
omitted.

## 6. Checkpoint rules

1. **Missing epochs.** Every epoch from genesis has exactly one statement, `normal` or `gap` (with `gap_reason`). Rows
   written during a gap are attested later with the later epoch, never back-dated. Gap statements assert no data.
2. **Duplicates.** Duplicate or skipped sequence numbers are refused. Two statements for the same origin and epoch are
   benign only if byte-identical; otherwise equivocation (rule 5). Identical event content at different sequence numbers is
   legitimate.
3. **Rollback.** Sizes never decrease; `consistency_from` equals the previous size; the root is unchanged when the size is
   unchanged; a consistency proof exists for every growth.
4. **Fork or rewrite.** The previous head is no longer at the previous position: a restored older backup followed by new
   rows, or a full recomputation of an unkeyed chain. Both are refused.
5. **Equivocation evidence:** two validly signed statements for the same origin and epoch with different bytes; two
   statements claiming the same `(log_id, size)` with different roots; two `(size, root)` pairs without a verifying
   consistency proof. Only signature-verified statements count as evidence; an invalid or missing proof from an untrusted
   mirror shows only that this proof is invalid or missing. Response: publish both envelopes, treat as an operational
   key compromise unless explained by a documented bug; witnesses refuse to cosign either branch.
6. **Declared re-genesis.** When a log restarts (for example a chain dropped and restarted at sequence 0 after a code
   version change), the attestor refuses (`fork_or_rewrite`). Only an explicit, authorised closure closes the instance: the
   next statement lists it in `closed_logs` with its final size and root, the reason, the successor `log_id`,
   `predecessor_rows_carried: false` and the authorisation reference; the successor appears in `opened_logs` and starts at
   size 0. The verifier rejects reuse of a closed log, a closure whose final size/root differ from the last attested
   checkpoint, a successor id that was ever used, and any new instance of a family that is not a declared successor. Rows
   of a closed instance stay attested as having existed and been abandoned; they are never presented as current history.
7. **Strict statement-log verification.** With a caller-pinned policy (origin, family → mode/kind, accepted key-set ids):
   exact statement, predicate and family schemas; no duplicate families; exact range arithmetic; every active log
   accounted for in every normal epoch (normal, withheld or closed); withheld logs unchanged; closure binding; new logs
   only via `opened_logs`; subjects equal to the families' roots; integers are integers (a JSON `true` where `1` is
   expected fails). Result `PASS` requires a verifying consistency proof for every growth; missing proofs give
   `UNVERIFIED_CONSISTENCY`; any violation gives `FAIL`.
8. **Size binding.** `(size, root)` are taken together from one signed statement, never from the prover
   (MERKLE-COMMITMENTS.md §6).

### 6.1 Discontinuity declarations

A closure is authorised by a **discontinuity declaration**: an `evolution-checkpoint` statement with
`predicate.kind = "discontinuity-declaration"`, signed by the operational key set. It is factual only: the observed
snapshot (label, epoch, salted snapshot commitment), the refusal code and first divergent sequence number, the closed
instance's last attested size, root, salted head commitment and epoch, the successor id with `starts_at_seq: 0`, and
`bridged: false`, `predecessor_rows_carried: false`, `history_inferred: false`. Its subject is the closed instance's final
root. The attestor accepts it only after re-observing the discontinuity itself and checking every bound field; the
closure references it by SHA-256 and SHA3-512. Because a declaration lacks the checkpoint schema, statement-log
verification rejects it as a checkpoint, so it cannot be mistaken for one. A dedicated predicate type for declarations
under the offline release key set is proposed for continuous operation (§9).

## 7. Statement format

In-toto Statement v1; `predicateType` = `urn:alphamorph:attestation:evolution-checkpoint:v1`. Subjects: one per non-empty
log, named `<origin>/<log_id>@<size>`, digest `{"rfc9162_sha256": <root hex>}`; if every log is empty, the single subject is
the statement log (`<origin>/statement-log@<size>`).

Predicate keys (exactly): `spec` (`PQR-4/2`), `origin`, `statement_seq`, `prev` (`{statement_seq, sha256, sha3_512}` or
null), `epoch` (`{id, kind: normal|gap, …claims}`), `attestation_date`, `attestor.keyset_id`, `scope_of_assurance`,
`statement_log` (`{size, root}`), `tree_alg` (`rfc9162-sha256`), `leaf_format` (`AMPQR4/v1`), `families`, `closed_logs`,
`opened_logs`, `software`.

Family keys: required `log_id`, `family`, `mode`, `kind`, `status` (`normal` | `withheld`), `size`, `root`, `new_leaves`,
`first_seq`, `last_seq`, `consistency_from`, `completeness`, `source_ids`, `head`, `head_commit`; optional `withheld`,
`leafstream_sha3_512`, `withheld_observed`, `withheld_authorisation`, `salt_key_id`. Closed-log keys: `log_id`,
`final_size`, `final_root`, `reason`, `successor`, `predecessor_rows_carried`, `authorisation` (optional `observed`).
Opened-log keys: `log_id`, `reason`, `predecessor`.

Synthetic example (pretty-printed; real payloads are canonical):

```json
{"_type":"https://in-toto.io/Statement/v1",
 "predicateType":"urn:alphamorph:attestation:evolution-checkpoint:v1",
 "subject":[{"name":"example.invalid/evoprov/v1/engine_ledger#1@13","digest":{"rfc9162_sha256":"b2d5cc38…"}}, …],
 "predicate":{"spec":"PQR-4/2","origin":"example.invalid/evoprov/v1","statement_seq":1,
  "prev":{"statement_seq":0,"sha256":"abfcd422…","sha3_512":"11a6be74…"},
  "epoch":{"id":20426,"kind":"normal"},
  "attestation_date":"2026-12-03","attestor":{"keyset_id":"sha256:…"},
  "scope_of_assurance":"A valid attestation proves that a trusted key asserted specific data. It does not establish scientific validity, correct experimental execution or profitability.",
  "statement_log":{"size":1,"root":"137c1c37…"},"tree_alg":"rfc9162-sha256","leaf_format":"AMPQR4/v1",
  "families":[{"log_id":"engine_ledger#1","family":"engine_ledger","mode":"salted","kind":"chain","status":"normal",
               "size":13,"root":"b2d5cc38…","new_leaves":3,"first_seq":10,"last_seq":12,"consistency_from":10,
               "completeness":"unverified_no_independent_head_report","source_ids":null,
               "head":null,"head_commit":"3495548f…","salt_key_id":"…"}, …],
  "closed_logs":[],"opened_logs":[],"software":{"attestor":"…"}}}
```

## 8. Publication, replication, timestamping, witnessing

- Statements, consistency-proof bundles and the statement-log checkpoint note are published as write-once files; nothing
  is ever overwritten (a correction is a new statement). Replication to the project's dataset and repositories gives
  availability; it is not independent (one operator controls every copy; platform commit times are platform claims).
- Independent timestamping: OpenTimestamps over each statement's SHA-256 (hash-based, so not affected by a quantum attack
  on signatures as long as SHA-256 and the Bitcoin chain hold).
- Independent witnessing: C2SP tlog-witness cosigners over the statement-log checkpoint note (split-view protection).
- Third-party captures (Internet Archive, Software Heritage): dated independent copies, not continuous.

## 9. The archival statement log (prepared; signed in Milestone B)

An archival statement log has been built from the authorised local backup copies of the engine records, in chronological
order, plus the public release manifests r0–r11.1: 15 checkpoint statements (one per archival epoch; the epoch id is an
archival ordinal, not a date) and 2 discontinuity declarations, for the two restarts of the circuit decision chain that
these copies show ("two" is what the copies show, not an exhaustive audit of every historical execution). Every log
carries completeness `unverified_no_independent_head_report`; the claim is that each epoch extends the previously
attested records, not that every event was recorded. The statements are deterministic and unsigned. They are signed at
the key ceremony by a dedicated offline operational key set, item by item (both Ed25519 and ML-DSA-65), and their payload
digests are ROOT-sealed in the same session so that they remain verifiable after the delegation expires.

A signature over the archival log will prove that the delegated key set asserted those sizes, roots, leaf-stream digests,
closures, successors and coverage statement; combined with the consistency proofs, that each log only grew between
epochs and that successors did not continue closed instances. It will not prove that the recorded events are correct,
that every event was recorded, when rows were written, anything before the first copy, or the history of earlier
circuit code versions beyond the closed instances.

## 10. Event coverage

What the logs can attest is limited to what the engine records today.

| Category | Covered by the archival log | Not covered today (needs an additive engine or operations change) | Not reconstructable / out of scope |
|---|---|---|---|
| genome identity, parentage, mutation | births, reseeds, region births, eliminations (engine ledger); circuit evolution records | circuit retire / reject / demote transitions (status overwritten in place); hosted-policy lineage history | circuit chains of earlier code versions (dropped on version change); seed genomes as events (they are code) |
| selection and generation transitions | generation and elimination records; circuit generation and promotion records | tamper-evident hosted tournament stage log | full per-generation statistics (in memory only, bound by a hash; replay only) |
| memory | acquisition records; retrieval references inside decisions; weight updates | **memory eviction** (the row is deleted; no record) | content of evicted episodes |
| decision, learning, counterfactual | engine decisions, fills, halts, controls; circuit decision, learning, counterfactual and baseline-close records (labels kept) | hosted-model decisions and votes as a chain (today STATE-AS-FOUND only) | live execution (not in the snapshot); transient UI events |
| persistent state and checkpoints | replay inputs as row commitments; circuit code version; dataset manifests; STATE-AS-FOUND for allowlisted tables | archive of a chain before a code-version reset; ledgers that are not part of the snapshot | in-memory state except through checkpoint bodies |
| evaluation and registered experiments | release manifests r0–r11.1 (public); commit-reveal commitments | append-only research outcomes | registration *time* before the first public copy; sealed salts before reveal (must stay out) |
| software, configuration, dataset identity | code version as recorded, behaviour-version control rows, risk pin, dataset manifests, attestor version | engine-written code identity at service start | the engine's code identity is not recorded in its database today |

Planned additive changes (each needs its own approval and a replay-equality test, and must not alter any existing hash):
a separate append-only record of memory evictions; a chain record per circuit status transition; archiving circuit chains
on a code-version change instead of dropping them; an append-only engine-run record of code identity; chaining or
append-only protection for hosted-model history; head reports written by the backup job; extending the snapshot scope.
