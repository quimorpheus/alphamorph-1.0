# Security policy

## Scope
This repository contains standard-library research code. It has no network, key-handling or trading functionality. Its security surface is:
- the correctness of the ledger verifier, the validator, the release verifier and the published results;
- accidental inclusion of sensitive content.

Nothing in it connects to, authenticates against or changes any system operated by the project.
- `tools/check_stdlib_only.py` checks that every import is from the standard library or the repository itself.
- The E7 engine acceptance script (`experiments/E7_interventions/engine_acceptance.py`) installs a socket guard while it runs.
- The engine in `degenbrain/brain.py` exposes optional hook attributes (`live_hook`, `model_worker`). This repository contains no implementation behind them, and they are unset unless a caller sets them (ARCHITECTURE.md).

The CI workflow (`.github/workflows/ci.yml`) has read-only repository permissions and uses no secrets.

## Reporting
- **Sensitive reports** (for example, a secret or personal data found in a release). If the host of this repository offers private vulnerability reporting (on GitHub: "Report a vulnerability" on the Security tab), use it. Otherwise, do not post the sensitive content anywhere; open a public issue that only asks for a private contact route. This research project has no other private reporting channel.
- **Correctness or non-sensitive reports.** Open an issue on the repository where this release is hosted, if that host offers issues.

If sensitive content is ever found in a release, it will be corrected by a superseding release announced on the same pages. Content already published on a replicated network cannot be recalled.

No response time is promised: this is a research release without a service level.

## Disclosed limitation of the circuit safety admission (r9, 28 Nov 2026)
**The finding.** E11 (r9) found that the study's safety admission checks a fresh agent state only. After accumulated history, some admitted circuit brains enter max-threat input that a fresh instance of the same genome abstains on. The explicit risk veto still holds (CLAIMS.md C47, `experiments/E11_architectural_self_improvement/REPORT.md` section 6).

**What it means.** The published circuit evolution does not prevent topology, weight or threshold changes from reducing the threat or conflict engagement. The admission caps and the behavioural battery are therefore study-level controls, not a safety guarantee.

**Project policy.**
- When r9 was published (28 Nov 2026), the project stated that its circuit layer ran shadow-only, with no authority over any book, trade or fund. That statement describes a private system, cannot be verified from this repository, and is not re-stated or updated by r10 or r10.1.
- The project treats this limitation as blocking any future grant of authority to the circuit layer until a mitigation has been validated independently.
- This statement describes the project's own policy; it is not an independently audited status.
