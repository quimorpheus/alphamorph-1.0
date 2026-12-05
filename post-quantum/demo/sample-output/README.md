# TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION

Public output of one run of `post-quantum/demo/run-demo.sh` (generated 2026-12-05T21:45:12Z).
Every key that signed these files was a fresh disposable test key and was deleted during the run; only public keys,
envelopes, synthetic trees and tarballs, proofs and reports are here. The root key id in PINS.txt / DEMO.json identifies
nothing but this test output. It is not, and will never be, the AlphaMorph Research root; the real root key id is
published separately after the offline key ceremony (Milestone B), out of band, never from this directory.

- `published/`: TEST trust files (ROOT.json label TEST-ONLY), TEST releases r900/r901, TEST ledger, TEST checkpoint log
- `adversarial/`: signer-side negatives (revoked key set, pre-signed root revocation, operational key set signing a release)
- `extra/`: statements with predicateType `urn:alphamorph:test-only` (every verifier mode rejects them)
- `acceptance-report.txt`, `demo-checks-report.txt`: tables of this run (both verifier lineages)

Re-check (validity is evaluated at DEMO.json `verify_at`, so the expired TEST delegations do not matter):

    python3 post-quantum/demo/tests/test_sample_output.py -v      # needs pyca/cryptography >= 48 and the Go verifier
