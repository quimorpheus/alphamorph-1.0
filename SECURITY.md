# Security policy

This repository contains standard-library research code with no network, key-handling or trading functionality. Its security surface is limited to the correctness of the ledger verifier, the validator and the published results, and to accidental inclusion of sensitive content.

**There is no private vulnerability-reporting channel for these research releases.** Please do not post secrets or personal data anywhere. For correctness or non-sensitive reports, open an issue on the repository where this release is hosted, if that host offers issues; otherwise no response can be promised. If sensitive content is ever found in a release, it will be corrected by a superseding release announced on the same pages; content already published on a replicated network cannot be recalled.

No response time is promised: this is a research release without a service level.

## Disclosed limitation of the circuit safety admission (28 Nov 2026)
E11 (r9) found that the study's safety admission checks a fresh agent state only: after accumulated history, some admitted circuit brains enter max-threat input that a fresh instance of the same genome abstains on, while the explicit risk veto still holds (CLAIMS.md C47, `experiments/E11_architectural_self_improvement/REPORT.md` section 6). The published circuit evolution does not prevent topology, weight or threshold changes from reducing the threat or conflict engagement, so the admission caps and the behavioural battery are study-level controls, not a safety guarantee. As of 28 Nov 2026 the project's circuit layer runs shadow-only: it has no authority over any book, trade or fund. The project treats this limitation as blocking any future grant of authority to the circuit layer until a mitigation has been validated independently. This statement describes the project's own policy; it is not an independently audited status.
