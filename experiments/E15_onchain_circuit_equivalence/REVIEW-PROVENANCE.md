# E15 review provenance

| Item | Fact | Evidence (internal records; not part of this release) |
|---|---|---|
| Who | One AI reviewer agent (a Hermes subagent) launched by the authoring agent and run by the project | delegation `deleg_b0769beb`; manifest sha256 `c8800bd8…0817`; transcript sha256 `f3404856…d633`; reviewer session `20261123_221814_0650c4` |
| Model / vendor | **`claude-opus-5-5`, provider Anthropic**: the **same model and vendor** as the authoring agent (session `20261123_220019_823406`). The delegation manifest leaves `model` and `provider` null, but the reviewer's session record names them. This is a **same-model, same-vendor** review, not a cross-vendor one | session records (sessions table: model, billing provider) |
| When | 23 Nov 2026, 22:18:14 – 22:42:37 CET | manifest `started` / `completed` |
| Mode | read-only. Probes ran against the local anvil only, with mutant code injected via state override. The reviewer edited nothing in the PoC or the source | transcript, final summary |
| Independence | **None.** An internal AI review commissioned by the authoring agent. It is not external, not human, not peer review and not an audit | — |
| Verdicts | `retrieve()` bit-exact: CONFIRMED (0/400 extra fuzz). Harness mapping faithful and non-vacuous: CONFIRMED. Equivalent-mutant reasoning: CONFIRMED. Overall bit-exactness: CONFIRMED **only** for genomes that `validate_genome` accepts and for schema-valid integer votes (0/3,000 extra fuzz); the "all inputs" wording was too broad | transcript |
| Found | Out-of-domain divergences: `top_k = -1`, `iters = -1`, zero edges, float scores, a risk vote missing `size_pct`. Coverage gaps: early exit and `iters < 4` never exercised; `closed_ts` never decisive | transcript |

## Which contract version was reviewed
The review ran from 22:18:14 to 22:42:37. During that whole window the contract was the version produced by the patch
at 22:17:06, which was the last edit before the review started:
- sha256 `7474e6857d9bc0bdb8531debfd15f984fed99e38e1f1ce566ab4e68e44c9b7e6`, 495 lines;
- this is a reconstruction, verified by replaying the recorded edits (`records/README.md`).

After the review, at 22:42:59, the authoring agent made one more edit, 22 seconds after the review ended. It added two
lines to `evaluate()`:

```solidity
// fail closed outside the validate_genome domain (Python would silently do something else; see REPORT §6.5)
require(x[I_G] >= 2 && x[I_G] <= 5 && x[I_G + 1] >= 1 && x[I_G + 1] <= int256(MAX_ITERS), "genome bounds");
```
(`records/final-edit-2026-11-23T22-42-59.diff`).

The edit makes the contract revert on the out-of-domain `top_k`/`iters` values the reviewer had found. It changes
the executable bytecode (runtime 13,477 → 13,644 bytes). The two retained benchmarks differ by 353 gas per evaluation; the edit was not established as the cause (ERRATA.md E2). The edges
bound (`require(ne >= 1 && ne <= MAX_EDGES, "edges")`) and the `k` bound in `retrieve` were already present in the
reviewed version.

**This final contract version (sha256 `853d7e6b…77a5`) was never reviewed by any reviewer.** Neither were the
harness extensions made after the review:
- the fuzzed-genome suite and its quiet-market branch;
- the memory `closed_ts == query_ts` boundary;
- mutants `settle_no_early_exit`, `settle_ignores_iter_cap` and `lookahead_ts_off_by_one`;
- the final suites at 22:42:59–22:46.

The relicensed public copy (MIT, sha256 `3e5a7ea8…765e`) has the same executable bytecode as that unreviewed final
version.

## Still open
- The convergence boundary `moved == 1000` is never hit by any test.
- Messages and per-edge contributions are not compared.
- The real-replay suite covers genome c0 only.
- The overflow checks vary one variable at a time.

## Required wording
Use: "differentially tested on 47,239 generated cases. An earlier contract version was reviewed by an internal AI
reviewer agent (same model and vendor as the authoring agent) run by the project."

Do not write "independently reviewed", "audited", "formally verified" or "proven equivalent".

A separate internally commissioned cross-vendor AI review examined the release candidate on December 6, 2026. Its verdict was CHANGES_REQUIRED. Its three wording findings were addressed; this was not external peer review, an audit, or independent reproduction. No contract, build, fixtures, or historical records changed in response.

Reviewed checksum-list SHA-256: `79727dfeda0114440df11ff58af54d5f6b76208082804c9eb0134136310ce9d8`. The project checked the prose-only closure; the review did not give a GO on the final bytes.
