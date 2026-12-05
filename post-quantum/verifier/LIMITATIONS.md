# Limitations

> **STATUS: prepared; becomes operational only after the AlphaMorph key ceremony and publication.**
> Root fingerprint: `<ROOT FINGERPRINT: published after the key ceremony>`.

## 1. What the evolutionary provenance records do not cover

The checkpoints commit to existing AlphaMorph logs (the engine ledger and the circuit decision chain, both SHA-256 hash
chains, plus per-row commitments to the replay inputs, dataset manifests and the published release manifests). A valid
checkpoint therefore says nothing about events that are not written to those logs:

- **Memory eviction.** When a memory item is evicted the row is deleted; no record of the eviction exists.
- **Circuit retire / reject transitions.** The lineage row is overwritten in place; the history of these transitions is not
  recorded.
- **Engine code identity.** The production engine's code version is not recorded in its database. A host-reported revision
  string, where present, is a claim by the host.
- **Tournament history.** The hosted tournament log has no hash chain and no write protection; it is not attested as a
  tamper-evident history. Full per-generation statistics exist only in memory and are bound only by a hash over them.
- **Two historical circuit-chain resets are not bridged.** When the circuit code version changed, the circuit chain was
  dropped and restarted at sequence 0. Across the 14 backup copies examined this happened twice. Rows of earlier circuit-code
  versions cannot be reconstructed, and no checkpoint links the old chains to the new ones. At first attestation each reset
  must be published either as a withheld log or as a closed instance plus a declared successor that starts at 0; neither
  recovers the dropped rows. "Two" is what those copies show, not an exhaustive audit of every execution.
- **Completeness is unverified without an independent head report.** A family entry with completeness
  `unverified_no_independent_head_report` means the attestor saw what the snapshot contained and nothing proves that rows
  were not removed before the snapshot. Only `checked_against_independent_head_report` reflects a comparison with an
  independently recorded log length.
- **Archival, not continuous.** Statements are produced from periodic snapshots (nightly at most). Rows written and changed
  between two snapshots, and anything that never reaches a snapshot, are not attested. A gap statement records that an
  epoch was not attested; rows written during a gap are attested later with the later epoch, never back-dated.
- **Not a decision-path control.** The attestor is outside the engine's decision path and outside replay. It detects
  changes to already-attested history (rollback, fork, rewrite) after the fact; it does not prevent them.
- **Signer honesty within the log rules.** The statement-log rules catch inconsistent histories even if the operational key
  is compromised, but a compromised key can still attest false *new* data that is internally consistent.

## 2. Release and ledger limits

- Signatures for releases r0–r11.1 (r0–r3, r8–r11.1 incl. r10.1, r10.2) do not exist from the time of their publication; the ledger only endorses their
  identifiers from its own `attestation_date` (SECURITY-MODEL.md §6). Original publication times in the ledger are the
  project's own records, not third-party timestamps.
- git SHA-1 object ids in the ledger are published identifiers, not the integrity anchor; integrity rests on the SHA-256
  tree and tarball digests.
- A release statement attests the release bytes, not that the release's contents are correct or reproducible.

## 3. Verifier limits

- **Pins are your responsibility.** The verifier cannot tell a genuine root from a substituted one on first contact
  (VERIFY.md §2).
- **No external evidence evaluation.** OpenTimestamps proofs, archive captures and C2SP witness cosignatures are not
  verified by this tool. `checkpoint` prints the statement-log size and root so you can compare them with such evidence.
- **Freshness.** Withholding of a newer revocation list or delegation is undetectable for a first-time or stateless
  verifier until `next_update` (SECURITY-MODEL.md §5). The `--state` file is single-writer; concurrent verifier processes
  must not share one.
- **Clock.** Validity uses the local clock unless `--at` is given.
- **Checkpoint fields not checked.** The log rules check sizes, roots, ranges, linkage, closures and subjects; they do not
  interpret the informational fields `head`, `head_commit`, `source_ids`, `salt_key_id` or `software`, and a leaf opening
  can only be checked for leaves you have the row (and, for salted logs, the salt) for.
- **Integers are integers.** The statement-log rules compare `statement_seq`, `prev.statement_seq`, `statement_log.size`,
  closure `final_size`, `first_seq`/`last_seq` and the subject list type-strictly: a JSON `true` where `1` is expected is
  `E_LOG_INVALID` in both lineages (an earlier leniency inherited from Python `==` was removed; test
  `test_boolean_for_integer_is_rejected`).
- **One lineage for Ed25519/ML-DSA in Python.** pyca/cryptography and the OpenSSL command-line backend share the OpenSSL code
  base and count as one lineage. The Go lineage (Go standard library, CIRCL) is the independent one.
- **Platforms.** Prebuilt binaries: linux-amd64, linux-arm64 (static) and darwin-arm64 (links libSystem; carries the Go
  linker's ad-hoc signature, not an Apple Developer ID signature, so macOS may quarantine a downloaded copy). See BUILD.md
  for what was executed where.
- **Fault injection.** The state-file write path is atomic and durable by design; the Python lineage's failure paths are
  fault-injected in tests, the Go lineage's post-rename directory-sync failure path is verified by code reading only.
- **Delegation serials.** Serials are scoped per (root, statement type), not per key set: the release and the operational
  delegations from the same root must use different serial numbers, otherwise verification stops with `E_TRUST_CONFLICT`
  (AlphaMorph: REL 1, OPS-archival 2, later delegations 3+).
- **Review status.** The design and implementation went through eight rounds of AI-assisted security review. These are
  not professional cryptographic audits; no external audit has been performed yet (SECURITY-MODEL.md §7).
