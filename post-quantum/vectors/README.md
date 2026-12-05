# Test vectors

Conformance vectors for the AlphaMorph Research verification policy ([../spec/VERIFICATION-POLICY.md](../spec/VERIFICATION-POLICY.md)).
These files are identical to `../verifier/vectors/` (the verifier package carries its own copy so that it is
self-contained). All keys used to make them were disposable and deleted after generation; only public keys, signatures
and synthetic data are present. They are not trust material.

| File | Content |
|---|---|
| `pqr3-conformance-v2.json` | 154 independent cases: expected status and failure code for envelopes, statements, trust sets, release binding, ledger, paper and checkpoint predicates (9 `ARTIFACT_VERIFIED`, 25 `SIGNATURE_ONLY`, 1 `STALE_REVOCATION_DATA`, 119 `FAIL`) |
| `pqr3-state-scenarios-v1.json` | 8 multi-step scenarios, 23 steps, sharing one persisted verifier state per scenario (restart between steps): deny-pins, revocation and delegation high-water marks, rollback and conflict detection |
| `acvp/SLH-DSA-sigVer-FIPS205.internalProjection.json` | NIST ACVP SLH-DSA-SHA2-256s sigVer groups (external/pure, external/preHash, internal; 14 tests each), extracted verbatim; source in `acvp/PROVENANCE.txt`. The `sk` fields are NIST's public test keys |

Run them (from `../verifier/`):

    python3 python/alphamorph_verify.py vectors vectors/pqr3-conformance-v2.json
    python3 python/alphamorph_verify.py vectors vectors/pqr3-state-scenarios-v1.json
    bin/alphamorph-verify-<os>-<arch> vectors vectors/pqr3-conformance-v2.json
    bin/alphamorph-verify-<os>-<arch> vectors vectors/pqr3-state-scenarios-v1.json

Each prints the number of cases and mismatches and exits 0 only if every case matches. Both lineages give 0 mismatches
(`../results/`). Checksums: `SHA256SUMS` in this directory.
