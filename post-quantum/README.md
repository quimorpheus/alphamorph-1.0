# post-quantum/

Post-quantum authentication for AlphaMorph Research, Milestone A. Overview, status and limitations:
[../POST-QUANTUM.md](../POST-QUANTUM.md).

| Directory | Content |
|---|---|
| [`spec/`](spec/) | architecture and specification: root of trust, release attestation, verification policy, evolutionary provenance and event coverage, Merkle commitments |
| [`verifier/`](verifier/) | alphamorph-verify 1.0: Python and Go verifier lineages, prebuilt reproducible Go binaries, acceptance script, self-test, test suite, documents (VERIFY, SECURITY-MODEL, LIMITATIONS, BUILD), `SHA256SUMS`, `THIRD-PARTY-NOTICES` |
| [`vectors/`](vectors/) | conformance vectors (154 cases, 23 state steps) and the NIST ACVP SLH-DSA-SHA2-256s sigVer subset |
| [`merkle/`](merkle/) | RFC 9162 and evolutionary-provenance reference implementation with tests (synthetic fixtures only) |
| [`demo/`](demo/) | `run-demo.sh`: disposable keys, synthetic TEST release and checkpoint log, both lineages, tamper and downgrade negatives, demo isolation; `sample-output/` (TEST-ONLY) |
| [`results/`](results/) | test counts per suite, vector agreement across lineages, reproducible-build hashes, acceptance and demo summaries |
| [`NOTICE.md`](NOTICE.md) | licences per path |
| [`CHANGELOG.md`](CHANGELOG.md) | change record |

No AlphaMorph Research signing key exists yet. The root key id is published after the offline key ceremony
(Milestone B); until then the verifiers can only verify TEST material signed with disposable keys.
