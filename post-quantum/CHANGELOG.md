# Changelog: post-quantum authentication

## 2026-12-05 — Milestone A: architecture, verifiers, test vectors

Added:

- `../POST-QUANTUM.md`: motivation, status, design, how to test, limitations, review status.
- `spec/`: public specification (curated from the internal specifications; normative content only).
- `verifier/`: alphamorph-verify 1.0 (policy 2.2). Relative to the package prepared for the key ceremony, this copy has
  documentation and comment edits only: the review-status wording in `SECURITY-MODEL.md` and `LIMITATIONS.md`; internal
  references removed from comments, docstrings, `BUILD.md`, `VERIFY.md` (one channel row), `README.md` and one
  vector file (note and scenario ids); `THIRD-PARTY-NOTICES` added; `SHA256SUMS` regenerated. No code change; the Go binaries are
  byte-identical (`build.sh --check`: REPRODUCIBLE yes, matches `bin/`).
- `vectors/`, `merkle/`, `demo/`, `results/`, `NOTICE.md`.

Not included (Milestone B, after the offline key ceremony): the AlphaMorph Research root identity and fingerprint, the
signed release, ledger and paper attestations, the signed archival provenance log, the ceremony record.
