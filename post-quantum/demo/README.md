# Demo: disposable keys, TEST-ONLY

**TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION.** This directory shows the post-quantum verifiers working end to end on
synthetic material signed with keys that exist only for the duration of one run.

    ./run-demo.sh                  # needs Python with pyca/cryptography >= 48, OpenSSL >= 3.5 (SLH-DSA), the Go verifier
    ./run-demo.sh --save DIR       # also keep the PUBLIC test output in DIR

| File | Role |
|---|---|
| `run-demo.sh` | the demo: generate, verify, attack, print tables, delete |
| `make_demo.py` | generates fresh disposable keys in a private temporary directory (SLH-DSA-SHA2-256s root and recovery via the OpenSSL command line; Ed25519 + ML-DSA-65 release and operational key sets in memory), signs a synthetic TEST release pair (r900, r901), a TEST ledger, a TEST checkpoint log, signer-side negatives and two `urn:alphamorph:test-only` statements, then deletes every private key |
| `demo_checks.py` | proves the demo cannot pass as an AlphaMorph attestation (below) |
| `tests/test_sample_output.py` | the same proof over the committed `sample-output/`, in both verifier lineages |
| `sample-output/` | public output of one run: public keys, envelopes, synthetic trees and tarballs, proofs, reports. No private key |

What a run shows, in both lineages (Python and Go):

- positives: TEST releases (tarball and tree), TEST ledger, TEST checkpoint log, 154 conformance vectors and 23 state steps;
- tamper and downgrade negatives (`../verifier/acceptance.sh --require-all`): payload byte flip, ML-DSA and Ed25519
  signature flips, strip ML-DSA (classical-only FAIL), strip Ed25519 (pq-only FAIL), wrong root, wrong role, wrong key
  set, expired delegation, stale revocation list, revoked key, revoked root, revocation rollback, replayed old release,
  tarball / tree / identifier / proof / opening tampering;
- isolation (`demo_checks.py`): no pin → refused; any root pin other than the demo root (all-zero, random, the demo
  recovery key, the demo key-set id) → `FAIL E_ROOT_UNTRUSTED`; a validly signed statement with predicate type
  `urn:alphamorph:test-only` → FAIL in release, paper and checkpoint modes; every signed payload carries the TEST-ONLY marker;
  no private key on disk.

## Why demo output can never be accepted as an AlphaMorph attestation

1. **Explicit pin.** The verifiers accept nothing without an explicitly pinned root key id (`--root-keyid`, or a TRUST file
   the user supplies with `--trust-file`). They contain no built-in root. The demo root is a fresh key generated at run
   time; its key id is printed in `PINS.txt` and labelled TEST-ONLY. The AlphaMorph Research root key id does not exist
   yet; it is published after the offline key ceremony (Milestone B) on several channels with third-party timestamping,
   and must be obtained out of band, never from a demo directory.
2. **Labels.** `ROOT.json` is labelled `TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION`; every signed release and ledger
   payload carries `predicate.test_only` = that marker and `predicate.issuer` = `urn:alphamorph:test-only`; checkpoint
   statements use the origin `test-only.invalid/NOT-AN-ALPHAMORPH-ATTESTATION` and `software.attestor` = the marker; the
   synthetic release trees say so in their README; tags are r900 and r901.
3. **What the verifiers do and do not check.** The verifiers do **not** reject a payload because of these marker fields:
   the predicate fields above are not part of the strict schema and are not interpreted, and the verifier policy code was
   deliberately not changed for this publication. Protection rests on (1). A statement whose *predicate type* is
   `urn:alphamorph:test-only` is rejected by every verifier mode (`E_STATEMENT`, unknown predicate type); the demo proves
   this, but the positive demo statements must use the real predicate types to exercise the verifiers.
