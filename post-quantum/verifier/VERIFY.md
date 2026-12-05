# How to verify AlphaMorph Research attestations

> **STATUS: prepared; becomes operational only after the AlphaMorph key ceremony and publication.**
> Root fingerprint: `<ROOT FINGERPRINT: published after the key ceremony>` · Recovery fingerprint:
> `<RECOVERY FINGERPRINT: published after the key ceremony>`. These placeholders are not pins. Use §2.

Commands below use the Python lineage (`python3 python/alphamorph_verify.py`). The Go binary
(`bin/alphamorph-verify-<os>-<arch>`) takes the same subcommands and flags (except `--backend`, which is Python-only)
and must give the same status and exit code. Running both is the recommended check.

## 1. What you need

- This package. Check it first: `sha256sum -c SHA256SUMS` (or `shasum -a 256 -c SHA256SUMS`), and compare the sha256 of
  the package archive with the value published on at least two of the channels in §2.
- Python ≥ 3.9 with pyca/cryptography: `python3 -m venv v && v/bin/pip install --require-hashes -r python/requirements.txt`.
  Or the Go binary for your platform (verify it against `bin/SHA256SUMS`, or rebuild it: [BUILD.md](BUILD.md)).
- The public trust directory `trust/`: `ROOT.json` and the root-signed `*.dsse.json` files (delegations, revocation lists,
  seals, root transitions). Any mirror will do: every file in it is checked against your pin.
- The attestation envelope(s) and the artifacts you want to check.

No network access is needed once the files are on disk (§7).

## 2. The root pin: what to compare, and where (first contact)

Everything depends on one value that you must obtain yourself: the ROOT keyid
`sha256:<64 hex>` (= SHA-256 of the root's DER SubjectPublicKeyInfo), together with the RECOVERY keyid(s) and threshold.
The human fingerprint is the algorithm name followed by the same digest as 16 groups of 4 upper-case hex digits, for
example `SLH-DSA-SHA2-256S 7A3F 09C1 …`. Compare **all 16 groups**.

Two ways to give the pin to the verifier:

1. `--root-keyid sha256:<ROOT> --recovery-keyid sha256:<RECOVERY> [--recovery-threshold N]`: values you copied from
   sources you trust.
2. `--trust-file ROOT.json`: the verifier derives the pins from the file (it recomputes the keyid from the key and refuses a
   self-inconsistent file with `E_ROOT_UNTRUSTED`). This is trust on first use of that file. The output says
   `pin_source: trust-file` and prints the file's sha256. Run `trust` and compare the printed fingerprints with the channels
   below before relying on any result.

Where the values are published (after the ceremony):

| Channel | Controlled by | What agreement shows |
|---|---|---|
| C1 Twigpine repository `alphamorph-research` (`trust/ROOT.json`, `RELEASE-KEYS.md`) | AlphaMorph Research | replication |
| C2 Hugging Face dataset card and `trust/` files | AlphaMorph Research | replication |
| C3 project website `alphamorph.si/docs` | AlphaMorph Research | replication |
| C4 GitHub repository `quimorpheus/alphamorph-1.0` (public since 3 Dec 2026) | AlphaMorph Research | replication |
| C5 `TRUST` file inside every later release tree (covered by that release's hashes) | AlphaMorph Research | replication |
| W1 OpenTimestamps proof over `sha256(trust/ROOT.json)` | third party (Bitcoin) | the file existed no later than the anchoring block |
| W2 Internet Archive / Software Heritage captures | third parties | an independent copy with its own capture time |
| W3 the ceremony witness's handwritten record, published under the witness's own name; readers who recorded the values | third parties | independent first-contact authentication, if you trust that person |

How to read this:

- C1–C5 are operated by the same operator. If they agree, a single compromised server or account is unlikely. They do **not**
  protect against a compromise of the operator: whoever controls all project channels can publish a different key
  consistently.
- W1 and W2 show when a fingerprint was public, so a later silent substitution is detectable. They do not show who
  created the key. Timestamping and archiving are not authentication.
- Only a W3-type source (a person outside the operator who recorded the fingerprint at the ceremony) authenticates the key
  independently. **The initial bootstrap of this root is trust-on-first-use with third-party timestamping and archiving
  (OpenTimestamps, Internet Archive, Software Heritage): W1 and W2 exist, W3 does not yet.** Independent human witnessing
  (a W3 record) may be added later; until then you are relying on trust on first use plus the consistency of C1–C5 and
  W1–W2 over time.
- Two channels showing different fingerprints is an incident. Do not choose one. Report it and stop.

After a root rotation, a verifier with `--state` follows a transition only if it is co-signed by the pinned RECOVERY
authority (SECURITY-MODEL.md §4). A new root that arrives without such a transition must be re-pinned as in first contact.

## 3. Verify a release

    alphamorph_verify.py release --root-keyid sha256:<ROOT> --recovery-keyid sha256:<RECOVERY> --trust-dir trust/ \
        --envelope r12.attestation.dsse.json --release r12 --tarball alphamorph-research-r12.tar.gz

- `--release rN` (archival): the statement must attest exactly `rN`. Any authentic older statement remains authentic, so
  name the release you mean. `--expected-tarball-sha256 H` additionally binds a digest you obtained elsewhere.
- `--latest [--min-release-index N] --state FILE`: accept only a release statement whose index is at least `N` and at least
  the highest index this state file has seen (`E_RELEASE_ROLLBACK` otherwise). `N` must come from a source you trust for
  "what is current".
- Artifacts: `--tarball F`, `--tree DIR` (an extracted release tree: every file must match its manifest hash, no unlisted
  file, and the recomputed tree sha256 must equal the attested one), `--artifact NAME=F`. Without any artifact the command
  refuses unless you pass `--signature-only` (result `SIGNATURE_ONLY`, exit 4: the signature is valid, nothing you hold was
  compared).
- `--state FILE` keeps anti-rollback state (root, deny-pins, revocation and delegation high-water, latest release). Keep
  one state file per verifier; it is not safe for concurrent writers.
- `--at YYYY-MM-DDTHH:MM:SSZ` evaluates validity at a fixed time (reproducible audits). Without it the local clock is used;
  a wrong clock can accept an expired delegation.
- `--json` prints status, code, release, verified and unverified subjects, revocation coverage, root and pin source.

`ARTIFACT_VERIFIED` lists exactly which subjects were compared (`verified_subjects`) and which were not.

## 4. Verify the retrospective r0–r11.1 ledger

The ledger is one statement, signed after the ceremony, that lists identifiers already published for r0–r11.1 (r0–r3 and
r8–r11.1 including the point releases r10.1 and r10.2; r4–r7 were never published). Collect the published identifiers yourself, anonymously:

    env -i HOME="$(mktemp -d)" git ls-remote --tags https://node.twigpine.com/z6Mkq8iCmFCJCGdroHB5SFpwJzUPR8KBTNgEQV7Hbqus3nch/alphamorph-research.git > twigpine.txt
    env -i HOME="$(mktemp -d)" git ls-remote --tags https://huggingface.co/datasets/alphamorph/alphamorph-research-r0 > hf.txt

then:

    alphamorph_verify.py ledger --root-keyid ... --trust-dir trust/ --envelope ledger-r0-r11.1.attestation.dsse.json \
        --ls-remote git=twigpine.txt --ls-remote huggingface=hf.txt --tarball-dir downloaded-tarballs/

- `--ls-remote git=F` compares `refs/tags/rN` with `git.tag_object` and `refs/tags/rN^{}` with `git.commit`;
  `huggingface=F` compares them with `published_on.huggingface.tag_object` and `published_on.huggingface.tag_resolves_to_commit`. Tags that are not
  ledger releases are ignored with a warning.
- `--identifiers F` compares any other identifier: `{"r11": {"tree_sha256": "…", "tarball.bytes": 3581839}}` (keys are the
  dotted paths of the release entry).
- `--tarball F` / `--tarball-dir D` hash files named `alphamorph-research-rN.tar.gz` (or `rN.M` for point releases) against the ledger subjects.
  `--release rN` restricts the check to one release (and `--tree DIR` then checks its extracted tree).
- Any difference is `FAIL E_IDENTIFIER_MISMATCH` or `E_SUBJECT_MISMATCH`.

What a pass means: the release key set asserted these identifiers on the ledger's `attestation_date`. It does not show
that any identifier existed before that date (SECURITY-MODEL.md §6).

## 4a. Verify a separately published paper / reproduction package

AM-RP-001 v1.0 ("Attributing Held-Out Gains in an Evolved Decision Circuit…") is published on Zenodo (record 24838408, DOI
`10.5281/zenodo.24838408`) as four files. Download them from the record yourself, then:

    alphamorph_verify.py paper --root-keyid ... --trust-dir trust/ --envelope am-rp-001-v1.0.attestation.dsse.json \
        --file AM-RP-001_v1.0_paper.pdf --file AM-RP-001_v1.0_supplementary.pdf --file AM-RP-001_v1.0_package.zip \
        --file SHA256SUMS-upload.txt

- every `--file` is matched to a subject by its base name and hashed (sha256 and sha3-512) against the statement;
  `ARTIFACT_VERIFIED` only covers the files you gave (the others are listed as unverified subjects);
- the statement's identifiers (DOI, concept DOI, record id, publication date, title, the reproduction release r11) are
  printed, not fetched: compare them with the Zenodo record yourself;
- `--release`/`--latest` do not apply (a paper has no release binding); a paper envelope given to `release` fails with
  `E_STATEMENT`, and vice versa.

What a pass means: the release key set asserted these published bytes and identifiers on the statement's `attestation_date`.
The paper was published unsigned (the statement says so); the signature is not evidence that the files existed before that
date, and nothing about the paper's scientific validity.

## 5. Verify evolutionary checkpoints

Published layout: `statements/NNNNNN.dsse.json` (one signed statement per epoch, numbered from 000000), `proofs/NNNNNN.json`
(consistency proofs), and a policy you pin:

    {"origin": "alphamorph.si/evoprov/v1", "families": {"engine_ledger": {"mode": "salted", "kind": "chain"}, ...},
     "keyset_ids": ["sha256:<operational key set>"]}

Take the policy from the specification or publication record and compare it like the root pin; do not let the log
directory define it. Then:

    alphamorph_verify.py checkpoint --root-keyid ... --trust-dir trust/ --log-dir evoprov/ --policy policy.json \
        --opening opening.json [--min-statements N]

- Every statement must verify under the operational key set (hybrid, delegated, not revoked) and the whole sequence must
  satisfy the PQR-4 log rules: contiguous statement numbers and epochs, `prev` digests, statement-log roots, family sizes
  never decreasing, closures and re-geneses declared, and a verifying consistency proof for every growth. A missing proof is
  `FAIL E_LOG_UNVERIFIED_CONSISTENCY`, never a pass.
- `--opening F` checks one leaf: `{log_id, seq, size, row_hash, salt, proof[, row]}`. The `(size, root)` pair is taken
  from a signed statement, never from the opening. With `row` (`{prev, body}` for chained logs, `{source_id, row_sha}` for
  row logs) the row itself is bound to the leaf.
- `--min-statements N`: refuse a log shorter than one you have already seen (`E_LOG_ROLLBACK`).

**One envelope only (discontinuity declarations).** The two PQR-4 discontinuity declarations (`AMPQR4-ARCHIVAL-DD-1`,
`-DD-2`) are operational-key statements outside the numbered statement log. Verify one such envelope -- or any single
checkpoint envelope -- for signature, trust chain, role ceiling and schema without a log:

    alphamorph_verify.py checkpoint --root-keyid ... --trust-dir trust/ --envelope evo-archival-discontinuity-1.dsse.json

The result is `SIGNATURE_ONLY` at best (no leaf is opened); the output line `statement kind: discontinuity-declaration {...}`
repeats the closed instance (`log_id`, `final_size`, `final_root`), the successor and the three flags `bridged`,
`predecessor_rows_carried`, `history_inferred`, which the verifier requires to be present and false (`E_STATEMENT`
otherwise). `--envelope` cannot be combined with `--log-dir`/`--policy`/`--opening`. Both lineages implement it; the
conformance vectors `ops-discontinuity-declaration-*` and `checkpoint-unknown-kind` cover the schema.
- The output reports `statement_log {size, root}`: compare it with witness cosignatures or other observers to detect a split
  view. This tool does not verify witness cosignatures or OpenTimestamps proofs itself.
- Without `--opening` you must pass `--signature-only`: the statements and the log are verified, but no data you hold was
  compared.

## 6. Post-ceremony acceptance (third parties and AlphaMorph)

`acceptance.sh` runs both lineages over everything published and then tries to break it. Lay out the downloaded
outputs as:

    PUBLISHED/trust/                       ROOT.json + *.dsse.json
    PUBLISHED/releases/<tag>/              <anything>.dsse.json [+ alphamorph-research-<tag>.tar.gz] [+ tree/]
    PUBLISHED/ledger/                      <ledger>.dsse.json [+ tarballs/] [+ ls-remote-git.txt] [+ ls-remote-huggingface.txt]
                                           [+ identifiers.json]
    PUBLISHED/checkpoints/                 statements/ proofs/ policy.json [openings/*.json]
    PUBLISHED/papers/<id>/                 <paper>.dsse.json [+ files/<every published file, e.g. downloaded from the Zenodo record>]

and run, with pins you compared yourself (§2):

    PYTHON=v/bin/python ./acceptance.sh --root-keyid sha256:<ROOT> --recovery-keyid sha256:<RECOVERY> --published PUBLISHED \
        --report acceptance-report.txt

It checks the package against `SHA256SUMS`, runs the conformance vectors in both lineages, verifies every envelope in both,
then creates modified copies and requires each to `FAIL` in both lineages with the same, expected code: payload byte flip,
ML-DSA and Ed25519 signature byte flips, ML-DSA stripped (classical-only), Ed25519 stripped (pq-only), all signatures
stripped, signatures relabelled to another key set, delegation withheld, wrong pinned root, a release presented as a
checkpoint/ledger and vice versa, clock moved past the delegation expiry, clock past the revocation list's `next_update`,
newest revocation list withheld after the state saw it, all revocation lists withheld, an older release replayed in latest
mode, tarball and ledger tarball byte flips, a changed published identifier, a tampered TRUST file, and for checkpoints a
dropped statement, a withheld consistency proof, a tampered inclusion proof and a shortened log. A row is `N/A` when the
published material cannot exercise it (for example a revoked key needs a root-signed revocation of a published key set);
the note says where that case is covered instead. Exit 0 means every applicable row passed; `--require-all` also demands
that every required negative class ran.

Before the ceremony the same script was run against disposable fixtures (`selftest/make_fixtures.py`, keys deleted after
generation): see the package's test evidence.

## 7. Offline use

Copy this package, your Python environment or the Go binary, `trust/`, the envelopes and the artifacts to the offline
machine; check `SHA256SUMS` there. The verifier opens only the files named on its command line. Use `--at` with a time
read from a clock you trust. Revocation freshness is still judged against the list you carried: a list whose `next_update`
has passed gives `E_REVOCATION_STALE` (or `STALE_REVOCATION_DATA`, exit 3, with `--allow-stale-revocations`); fetch a
newer list from any mirror before relying on the result.

## 8. Statuses and codes

| Status | Exit | Meaning |
|---|---|---|
| `ARTIFACT_VERIFIED` | 0 | signatures, trust chain and schema verified, fresh revocation data, and at least one supplied artifact / identifier / leaf matched |
| `TRUST_RESOLVED` | 0 | (`trust` only) the trust directory resolves under the pin and the revocation list is fresh |
| `SIGNATURE_ONLY` | 4 | everything verified except that nothing you hold was compared (explicit `--signature-only`) |
| `STALE_REVOCATION_DATA` | 3 | as above, but the revocation list is past `next_update` (explicit `--allow-stale-revocations`, or `trust`) |
| `FAIL` | 1 | the first failing rule, with a stable code |
| usage error | 2 | bad or missing arguments, unreadable files |

Frequent codes: `E_BAD_SIGNATURE`, `E_MISSING_COMPONENT` (detail `classical-only` / `pq-only`), `E_MISSING_SIGNATURE`,
`E_NO_SIGNATURES`, `E_NOT_DELEGATED`, `E_DELEGATION_INVALID`, `E_DELEGATION_EXPIRED`, `E_DELEGATION_ROLLBACK`, `E_SCOPE`,
`E_REVOKED`, `E_REVOCATION_STALE`, `E_REVOCATION_MISSING`, `E_REVOCATION_ROLLBACK`, `E_ROOT_UNTRUSTED`, `E_ROOT_REVOKED`,
`E_ROOT_CONFLICT`, `E_TRUST_CONFLICT`, `E_STATEMENT`, `E_MALFORMED_PAYLOAD`, `E_MALFORMED_ENVELOPE`, `E_PAYLOAD_TYPE`,
`E_RELEASE_MISMATCH`, `E_RELEASE_ROLLBACK`, `E_SUBJECT_MISMATCH`, `E_TREE_MISMATCH`, `E_IDENTIFIER_MISMATCH`,
`E_LOG_INVALID`, `E_LOG_UNVERIFIED_CONSISTENCY`, `E_LOG_ROLLBACK`, `E_OPENING_INVALID`, `E_STATE_INVALID`.

## 9. Checking the verifier itself

- Two separately written lineages (Python; Go) must agree. Each passes the 154 conformance vectors and 23 state steps
  (`… vectors vectors/pqr3-conformance-v2.json`).
- The Python SLH-DSA verifier is tested against NIST ACVP sigVer vectors (`vectors/acvp/`) and OpenSSL signatures.
- The Go binaries are reproducible: `./build.sh --check` rebuilds them and compares the bytes with `bin/` ([BUILD.md](BUILD.md)).
- `python -m unittest -v tests.test_public_verifier` runs the full suite (needs OpenSSL ≥ 3.5 for the disposable fixtures).
