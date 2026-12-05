# Release attestation: envelope, statements, predicates

Normative for AlphaMorph Research attestations, policy v2.2 (internal designation PQR-3). The verification procedure is in
[VERIFICATION-POLICY.md](VERIFICATION-POLICY.md); keys and trust statements are in [ROOT-OF-TRUST.md](ROOT-OF-TRUST.md).

> **Scope of assurance (normative; in every predicate and every public description):** "A valid attestation proves that a
> trusted key asserted specific data. It does not establish scientific validity, correct experimental execution or
> profitability."

## 0. Goals, non-goals, additivity

Goals: prove that a key set delegated by the AlphaMorph Research root asserted specific release identifiers (tarball,
manifest, tree hash, git ids), retrospectively the identifiers of the already published releases, and the identifiers of
separately published papers; use standard formats (DSSE v1, in-toto Statement v1) so that third parties can verify with
generic tooling plus the policy; hybrid classical + post-quantum signatures with an AND policy.

Non-goals: scientific validity, correct execution, absence of leakage, generalisation or profitability (these rest on
pre-registration, commit-reveal, reproduction and review); proof of *when* something existed (a signer-asserted date is a
claim; existence-before evidence comes from third-party timestamps and archives).

Coverage rule: every published release is attested, whatever its result, including negative, incomplete and
inconclusive results. Selective attestation must not be readable as selective reporting.

Additivity:

1. Nothing published changes. No release is rebuilt, re-tagged, re-uploaded or edited.
2. Attestations are detached sidecars (`<id>.dsse.json`) and never enter the hashed tree they attest: a release statement
   names the tarball's SHA-256 as a subject, so it cannot be inside that tarball or inside the release commit. Sidecars are
   published next to the release (Hugging Face) or in a later commit (git repositories). When a later release tree ships
   an `attestations/` directory, its files are ordinary listed files of that later release and attest an earlier one, so
   nothing is circular.
3. The existing release manifest convention is unchanged: the manifest lists every file except itself, and
   `tree_sha256 = sha256("<path> <sha256>\n" for every listed file, sorted by path)`.

## 1. Envelope (DSSE v1)

    {"payload": "<base64(SERIALIZED_BODY)>", "payloadType": "application/vnd.in-toto+json",
     "signatures": [{"keyid": "<keyid>", "sig": "<base64(SIG)>"}, ...]}

Every signature is over the DSSE pre-authentication encoding, never over the raw payload:

    PAE(type, body) = "DSSEv1" SP LEN(type) SP type SP LEN(body) SP body

`LEN` is the ASCII decimal byte length without leading zeros; `type` is the UTF-8 payload type. (DSSE test vector:
`DSSEv1 29 http://example.com/HelloWorld 11 hello world`.)

| Item | Rule |
|---|---|
| base64 | producers emit standard base64 with padding; verifiers accept standard or URL-safe, padded or not; any other character is malformed |
| keyid | required on every signature (stricter than DSSE). It is a hint: it selects one key, and the signature must then verify with that key. The algorithm comes from the delegated key's OID, never from envelope fields |
| unknown envelope fields | ignored; they are not signed and never affect a decision |
| signature encodings | Ed25519 64 B; ML-DSA-65 3,309 B (pure, empty context); SLH-DSA-SHA2-256s 29,792 B (pure, empty context) |
| hybrid binding | both component signatures are over the identical PAE bytes; the payload names the key set (`predicate.attestor.keyset_id`) and the verifier requires a valid signature from every component of that key set; components from different key sets never combine |

A signature over a raw manifest (for example an SSH signature) signs neither the payload type nor a statement and is never
a substitute for a DSSE attestation.

## 2. Canonical statement serialisation (AMC-JSON)

The payload is the RFC 8785 (JCS) serialisation of the statement, restricted to: objects with ASCII keys; strings
(UTF-8, no lone surrogates); integers with |n| ≤ 2^53−1; `true`, `false`, `null`; arrays. **No floats**: a value that would
need a float is written as a decimal string. Within this space JCS equals
`json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.

Verifier rule: parse strictly (duplicate keys, NaN/Infinity, floats and invalid UTF-8 are rejected), re-serialise, and
require byte equality with the payload; otherwise `E_MALFORMED_PAYLOAD`, even if validly signed. The verifier acts only on
the exact payload bytes whose signatures it verified. Checkpoint statements additionally restrict every string to ASCII
(EVOLUTIONARY-PROVENANCE.md §3).

## 3. Statements

Common rules (in-toto Statement v1):

- `_type` = `https://in-toto.io/Statement/v1`;
- `subject[]` non-empty; each subject has a unique, non-empty `name` and a `digest`;
- `predicate.attestor.keyset_id` (`sha256:` + 64 hex): the key set that must have signed;
- `predicate.attestation_date` (`YYYY-MM-DD`): the signer's asserted signing date, a claim; it must be a real calendar
  date, not after the verification day + 1; an unfilled template fails;
- `predicate.scope_of_assurance`: the scope sentence, verbatim;
- git identifiers are carried in the predicate; git SHA-1 ids are published identifiers, not the integrity anchor.

| predicateType | Role ceiling | Content | Subject digests |
|---|---|---|---|
| `urn:alphamorph:attestation:release:v1` | release | one release | `sha256` required, `sha3_512` allowed |
| `urn:alphamorph:attestation:release-ledger:v1` | release | retrospective list of published releases (§5) | `sha256` required, `sha3_512` allowed |
| `urn:alphamorph:attestation:paper:v1` | release | a separately published paper / reproduction package (§6) | `sha256` required, `sha3_512` allowed |
| `urn:alphamorph:attestation:evolution-checkpoint:v1` | operational | evolutionary-provenance checkpoint statements and discontinuity declarations (EVOLUTIONARY-PROVENANCE.md) | `rfc9162_sha256` only |

A Merkle root is never labelled `sha256`, because `sha256` asserts the digest of artifact bytes. Any other digest key or a
malformed value fails (`E_STATEMENT`). Any other predicate type fails (`E_STATEMENT`). Predicate fields that the schema
does not name are not interpreted.

### 3.1 Release predicate (`release:v1`)

    "predicate": {
      "attestor": {"keyset_id": "sha256:…"}, "attestation_date": "YYYY-MM-DD", "scope_of_assurance": "<sentence>",
      "release": {
        "tag": "rN", "tag_object": "<git sha1>", "commit": "<git sha1>", "git_tree": "<git sha1>",
        "tree_sha256": "<manifest tree definition>", "manifest_path": "releases/rN/EXPORT-MANIFEST.json",
        "tarball": {"name": "alphamorph-research-rN.tar.gz",
                    "recipe": "git archive --format=tar.gz --prefix=alphamorph-research/ rN"},
        "previous_releases": [{"tag": "…", "tree_sha256": "…", "tarball_sha256": "…"}],
        "published_on": {…}, "not_published_on": […], "signed_at_original_publication": false},
      "retrospective": {"originally_signed": false, "notice": "<§5.2 sentence>", …}     // releases published before signing existed
    }

Strict schema: `release.tag` matches `r<N>` or a point release `r<N>.<M>` (M ≥ 1, no leading zeros); `release.commit` is 40
hex; `release.tree_sha256` is 64 hex; `release.manifest_path` = `releases/<tag>/EXPORT-MANIFEST.json` and
`release.tarball.name` = `alphamorph-research-<tag>.tar.gz`, and both are also subject names. Subjects: the tarball bytes,
the in-tree manifest, optionally `SHA256SUMS`.

## 4. Trust statements (ROOT-signed; payload type `application/vnd.alphamorph.trust.v1+json`)

| `_type` | Fields |
|---|---|
| `urn:alphamorph:trust:delegation:v1` | `root_keyid`, `serial`, `issued_at`, `role`, `keyset_id`, `keys[{alg, keyid, spki}]`, `scope{payload_types, predicate_types}`, `not_before`, `not_after` |
| `urn:alphamorph:trust:revocations:v1` | `root_keyid`, `serial`, `issued_at`, `next_update`, `entries[{keyid or keyset_id, reason: compromise \| superseded \| retired, revoked_at, still_valid_payload_sha256?}]` |
| `urn:alphamorph:trust:seal:v1` | `root_keyid`, `keyset_id`, `issued_at`, `payload_sha256[]` |
| `urn:alphamorph:trust:root-transition:v1` | `epoch`, `kind` (`planned` \| `recovery`), `old_root_keyid`, `new_root{alg, keyid, spki}`, `issued_at`, `carry_forward_sha256[]` |
| `urn:alphamorph:trust:root-revocation:v1` | `revoked_root_keyid`, `reason`, `issued_at` |

All trust statements are AMC-JSON. Validity rules: [ROOT-OF-TRUST.md](ROOT-OF-TRUST.md) §5–§7.

## 5. Retrospective release ledger (`release-ledger:v1`)

### 5.1 What it is

The releases r0–r11.1 (r0–r3, r8–r11.1 including the point releases r10.1 and r10.2) were published before any signing key
existed, with annotated, unsigned git tags and unsigned hash manifests. After the key ceremony, the release key set signs
**one** ledger statement listing all of them, plus **one** `release:v1` statement per published release. For each release
the ledger predicate carries the tag name, tag object id, commit, git tree, `tree_sha256`, manifest path / sha256 / file
count, tarball name / sha256 / byte length, where it is published and where not (`published_on`, `not_published_on`),
the nearest previous published releases, the original publication times as recorded, and
`signed_at_original_publication: false`. Its subjects are each release's tarball and in-tree manifest (sha256 + sha3_512),
named `<tag>/…`. Every value is re-derived from each channel's own published objects.

### 5.2 Mandatory wording (`predicate.retrospective.notice`; verifiers require it exactly)

> "This statement was created and signed on attestation_date. No cryptographic signature existed for any listed release
> when it was originally published: all listed releases were published with annotated, unsigned git tags and unsigned
> hash manifests. The signature endorses the listed published identifiers from attestation_date onward. It is not
> evidence that any identifier existed before attestation_date; evidence of earlier existence is the operator-controlled
> replicated copies (Twigpine, Hugging Face) and any separately retained third-party evidence."

### 5.3 Rules

- Strict schema: `retrospective.originally_signed` = false; `retrospective.notice` = the sentence above;
  `retrospective.preservation` non-empty; `releases[]` non-empty with unique tags, each with
  `signed_at_original_publication` = false, `tree_sha256` 64 hex, and `<tag>/<manifest.path>` and `<tag>/<tarball.name>`
  present as subjects with the same sha256.
- `attestation_date` is the actual signing date, filled in at signing; no back-dating.
- The SHA3-512 secondary digests were computed at preparation time from bytes whose SHA-256 equals the published value.
- Names r4–r7 are reserved and never published; a prepared but unpublished maintenance candidate is excluded.
- Only original publication identifiers are used. Later releases go into a new ledger statement, never by editing a signed
  one.

## 6. Paper statements (`paper:v1`)

For a separately published paper or reproduction package (for example a Zenodo record):
`retrospective.originally_signed` = false and `retrospective.notice` non-empty; `paper.id`, `paper.version`, `paper.title`,
`paper.publisher`, `paper.authorship` non-empty strings; `paper.doi` a DOI name (`10.<4–9 digits>/<suffix>`;
`paper.concept_doi` likewise if present); a publication date (`YYYY-MM-DD`); `paper.signed_at_original_publication` =
false; `paper.files[]` non-empty, each `{name, bytes, sha256}` with `name` a subject carrying the same sha256, and every
subject listed in `paper.files` (subject names are the published file names, so a verifier matches downloaded files by
base name). A paper statement has no release binding. An OPS-signed paper fails (`E_SCOPE`).

## 7. Signing procedure (release key set, offline)

1. On an online machine the statement and its canonical payload are built deterministically from the frozen published
   bytes; the payload sha256 is recorded.
2. On the offline signing machine the operator checks the payload sha256, fills exactly two fields (`attestor.keyset_id`,
   `attestation_date`; a check proves that nothing else differs from the reviewed template), computes the PAE, signs it
   with both release keys, verifies both signatures and writes the envelope.
3. Back online, both verifier lineages must pass before publication.

## 8. Sizes (measured, arm64)

| Item | Value |
|---|---|
| release statement (1 subject): payload / hybrid envelope | 736 B / 5,756 B |
| root-signed delegation envelope (SLH-DSA-SHA2-256s) | 44,503 B |
| r0–r11 ledger: payload / hybrid envelope | 18,181 B / 29,016 B |
| Ed25519 sign / verify (pyca) | 0.027 / 0.079 ms |
| ML-DSA-65 sign / verify (pyca) | 0.277 / 0.076 ms |
| SLH-DSA-SHA2-256s sign / verify (OpenSSL command line, including process start) | ~355 / ~8.5 ms |
| full policy verification (2 SLH-DSA trust checks + hybrid) | ~19 ms |
