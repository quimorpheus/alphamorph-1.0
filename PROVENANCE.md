# Provenance

## What this repository is
A curated export assembled by a deterministic script from (a) **files taken verbatim from one pinned private source commit** and (b) **files written or derived for this release**. The file-by-file list with SHA-256 values is `releases/r0/EXPORT-MANIFEST.json` (`source_files`, `overlay_files`, `files`).

| | |
|---|---|
| Source commit (private repository, not published) | `b31e19c` |
| Its ancestry | the deployed release `9dbd613` -> remediation integration `87b3d3f` -> test and documentation commit `cdc24b6` -> `b31e19c` |
| Changes made in the private source before pinning | `degenbrain/seeds.py` (new: seed constants copied verbatim from the engine so the lab no longer imports it); `degenbrain/lab/baselines.py` (one import line) |
| Public history | Commit `r0` (one import commit) and, on top of it, one commit per later release (`r1`, `r2`); all by `AlphaMorph Research <noreply@alphamorph-research.invalid>` (a non-deliverable identifier by design: `.invalid` is a reserved domain that cannot resolve); the private history is not published (it carries the owner's personal author metadata, AI-agent working notes, operational material and third-party content and cannot be cleaned by filtering) |

## Files that differ from the private source (all in the manifest's `overlay_files`)
* `degenbrain/config.py`: reduced to the risk-limit constants and `load_risk` (extracted by line range; network endpoints, provider and chain settings removed). A private test confirms `load_risk` returns identical values.
* `docs/execmodel-params.json`, `degenbrain/lab/latency_load_calib.json`: **synthetic replacements** written by `tools/make_synthetic_params.py`. The private originals were fitted on real project trades and are not published.
* `tests/test_lab_quality_exec.py`: derived from the source test; the single assertion on the real fitted gas value was replaced by the value implied by the synthetic parameters (documented in the file header).
* `tests/support/__init__.py`, `tests/__init__.py`: minimal replacements.
* `fixtures/phantom/synthetic_graduation.json`: generated, not derived from real data.
* `results/bench_run_N.*`: the stored runs with `LIVE_EXECUTED` nodes (aggregates of real project trades) and inference-spend fields removed; meta files record the original result hash as attribution and the hash of the published bytes.
* New documents, experiments, tools and tests written for this release.

## Research Release 1 (r1)
r1 is the r0 tree plus files written for r1; **no further file was taken from the private source**. Added: `experiments/E4_search_controls/` (many-seed search controls on the r0 lab code), `experiments/E5_benchmark_tables/` and `docs/BENCHMARK-TABLES.md` (copied from the published `results/` only), `docs/TECHNICAL-REPORT.md`, tests `tests/test_e4_search_controls.py` and `tests/test_e5_benchmark_tables.py`, and `releases/r1/EXPORT-MANIFEST.json`. Changed: documentation (README, CLAIMS C9 and C14-C18, EXPERIMENTS, REPRODUCING, DATA, RELEASE-KEYS, SECURITY, AI_ASSISTANCE, CITATION, this file), `reproduce.sh` (E4, E5), `tools/claim_check.py` (E4, E5 and report numbers), `tools/verify_release.py` (per-release manifests), `tests/test_release_manifest.py`, `pyproject.toml`, `tests/__init__.py` and one hf card line. The library code under `degenbrain/` is unchanged. The r0 manifest stays in `releases/r0/` as the record of r0.

## Research Release 2 (r2): Open Brain Core
r2 is the r1 tree plus the brain-core research modules and new files written for r2. **Source revision:** the private release `release-a-rc2` (commit `9dbd613`). Every file below is also byte-identical at the commit deployed in production when r2 was prepared (`9fa85d3`, a feed hotfix that changed no brain-core file). No file comes from an unreleased research branch. Values are SHA-256 of the file bytes.

### Source files taken from the private repository (original paths)

| path | source ref | at deployed 9fa85d3 | source sha256 | exported sha256 | kind | LOC | overlay edit |
|---|---|---|---|---|---|---|---|
| `degenbrain/circuits/__init__.py` | release-a-rc2 (9dbd613) | identical | `78280c7a486fb70cb9c92f5ecf012f5299b6e30e2f5623bf81a22595a1d82195` | `78280c7a486fb70cb9c92f5ecf012f5299b6e30e2f5623bf81a22595a1d82195` | verbatim | 3 |  |
| `degenbrain/circuits/api.py` | release-a-rc2 (9dbd613) | identical | `e264c537c14f3904c9f9c15c44c1cbb244ca479ba4569f7ea165cc5f18554863` | `e264c537c14f3904c9f9c15c44c1cbb244ca479ba4569f7ea165cc5f18554863` | verbatim | 219 |  |
| `degenbrain/circuits/engine.py` | release-a-rc2 (9dbd613) | identical | `e1b4f678abf4a3cfb7707e5bede07d5fc1e3ccd9a1527d3a1fd7c9fe112dbc49` | `e1b4f678abf4a3cfb7707e5bede07d5fc1e3ccd9a1527d3a1fd7c9fe112dbc49` | verbatim | 367 |  |
| `degenbrain/circuits/evolve.py` | release-a-rc2 (9dbd613) | identical | `ec5ba78b18bde8d5cc6c472b62410374f63ac6a953629c182ad024d23a5ca11f` | `ec5ba78b18bde8d5cc6c472b62410374f63ac6a953629c182ad024d23a5ca11f` | verbatim | 454 |  |
| `degenbrain/circuits/hook.py` | release-a-rc2 (9dbd613) | identical | `6175aa9d364b759e527f2625c42ea2b7f27292229e04d2db1aa07e76bf8cb0f2` | `6175aa9d364b759e527f2625c42ea2b7f27292229e04d2db1aa07e76bf8cb0f2` | verbatim | 116 |  |
| `degenbrain/circuits/learning.py` | release-a-rc2 (9dbd613) | identical | `c41487221be81aee98c8818c6e053fd820ab61e386bbb86f244d4d71896c6d97` | `c41487221be81aee98c8818c6e053fd820ab61e386bbb86f244d4d71896c6d97` | verbatim | 92 |  |
| `degenbrain/circuits/memory.py` | release-a-rc2 (9dbd613) | identical | `9d6c1671686be5b35682d8a14b0d0771146c5eb1af576696238ac63a06cf2bab` | `9d6c1671686be5b35682d8a14b0d0771146c5eb1af576696238ac63a06cf2bab` | verbatim | 126 |  |
| `degenbrain/circuits/model.py` | release-a-rc2 (9dbd613) | identical | `8542dd9c09134609dd348dd7846a342e443f493dd0db8b624ceb89b5ea3126b1` | `8542dd9c09134609dd348dd7846a342e443f493dd0db8b624ceb89b5ea3126b1` | verbatim | 198 |  |
| `degenbrain/circuits/research.py` | release-a-rc2 (9dbd613) | identical | `6be2779924bd91fa13ed2965ad76303ec1b9786418d2d52c4a857d04626af9db` | `6be2779924bd91fa13ed2965ad76303ec1b9786418d2d52c4a857d04626af9db` | verbatim | 51 |  |
| `degenbrain/circuits/runtime.py` | release-a-rc2 (9dbd613) | identical | `963343d3d0c25408052d36a5ad8e3cd3f3b9cc6ee08a15452d5465f87457d148` | `963343d3d0c25408052d36a5ad8e3cd3f3b9cc6ee08a15452d5465f87457d148` | verbatim | 716 |  |
| `degenbrain/circuits/store.py` | release-a-rc2 (9dbd613) | identical | `705111fe624aaf59c741d6bed2408d0a0f19f2a9beaec2c5a55ce0b5ff250313` | `f9024681be587f1beefddb803dc3f2f0db61a6dc3aabfcc2f60361d79c364911` | overlay-edit | 210 | line 169 (docstring of CircuitStore.requests): `later wire into the existing <gateway name> adapter.` -> `later wire into a hosted-inference adapter (not part of this package).` Reason: removes the hosted-model gateway label (inventory finding). No code change; 1 line changed, line count unchanged. |
| `degenbrain/ensemble.py` | release-a-rc2 (9dbd613) | identical | `718e0890018877d0e9a6e80874ca845cd574d6257dcfa4efba3c1e9cc17f2ac6` | `718e0890018877d0e9a6e80874ca845cd574d6257dcfa4efba3c1e9cc17f2ac6` | verbatim | 115 |  |
| `degenbrain/evolution.py` | release-a-rc2 (9dbd613) | identical | `6ba5340b968db71972c0da91c129ff0f6eaea7dce064b3bd99aed4b23d597f45` | `6ba5340b968db71972c0da91c129ff0f6eaea7dce064b3bd99aed4b23d597f45` | verbatim | 110 |  |
| `degenbrain/selection.py` | release-a-rc2 (9dbd613) | identical | `a8b952da51a891320fa9367d0b2d679cddd16a8b63a1c66f8cc948dc6c829ea7` | `a8b952da51a891320fa9367d0b2d679cddd16a8b63a1c66f8cc948dc6c829ea7` | verbatim | 247 |  |
| `degenbrain/epoch.py` | release-a-rc2 (9dbd613) | identical | `556a6908f39ed6ce991809c6d1692ac52302812007782bee21bd9564b2eaa975` | `556a6908f39ed6ce991809c6d1692ac52302812007782bee21bd9564b2eaa975` | verbatim | 128 |  |
| `degenbrain/research_eval.py` | release-a-rc2 (9dbd613) | identical | `0e90a878efff09196875d1233e50061efdb9980fbbf0ad4a59203250dbe36614` | `86ef7cadfa367a21c376954ae95cc4882bc300005cf13b2233bd607cd3fccdcb` | overlay-edit | 418 | line 246 (docstring of normalized_decision): the parenthetical giving a count of production model_apply rows (`(<n> of <m> live rows at the time of the fix)`) -> `(a material share of the recorded rows)`. Reason: a private real-data number (requirement 4). NOT in the pre-listed overlay categories (imports / config constants / gateway label): flagged for approval. No code change; 1 line changed, line count unchanged. |
| `degenbrain/bench_stats.py` | release-a-rc2 (9dbd613) | identical | `214cdbd06ac52dd2c107a3bf24c20a067df864aeb9f0e1c582fda899e984869a` | `214cdbd06ac52dd2c107a3bf24c20a067df864aeb9f0e1c582fda899e984869a` | verbatim | 199 |  |
| `degenbrain/evidence_rule.py` | release-a-rc2 (9dbd613) | identical | `097fd73af6f24ccd79a16cdf7cdda7298253c819215b5bcc42695dc8902b9196` | `097fd73af6f24ccd79a16cdf7cdda7298253c819215b5bcc42695dc8902b9196` | verbatim | 310 |  |
| `degenbrain/keccak.py` | release-a-rc2 (9dbd613) | identical | `7bdcf5ad8b191909237bd4465704710c44a409ad4a3ca93a186d82ee67e9c6c2` | `7bdcf5ad8b191909237bd4465704710c44a409ad4a3ca93a186d82ee67e9c6c2` | verbatim | 60 |  |
| `degenbrain/league/__init__.py` | release-a-rc2 (9dbd613) | identical | `9f28aa46605aef7ebd117879dfc35ec80e4af5cd88b8bd882d747c1a5c9421e6` | `9f28aa46605aef7ebd117879dfc35ec80e4af5cd88b8bd882d747c1a5c9421e6` | verbatim | 8 |  |
| `degenbrain/league/model.py` | release-a-rc2 (9dbd613) | identical | `03be41067b9d7f50acf13205cc26ed6c4f3639fa9c5e92ed7879862e213f6f33` | `03be41067b9d7f50acf13205cc26ed6c4f3639fa9c5e92ed7879862e213f6f33` | verbatim | 58 |  |

Not exported: brain.py (engine), circuits/benchmark.py, circuits/diagnose.py, circuits/llm_sched.py, llmcirc.py, tournament.py, evolution_ai.py, model_lifecycle.py, league product modules, fixtures/recorded_obol.jsonl, fairness.py (research branch ti-fairness-impl d0bea54, not deployed; not used). evidence_rule.py also exists at 9fa85d3 (identical).

Existing public files reused unchanged (compared with release-a-rc2): signals.py, paper.py, quality.py, execmodel.py, __init__.py are byte-identical to rc2; store.py differs (the public R1 version adds ledger verification: LedgerMismatch seq/field, check_ledger_rows, Ledger recovery checks; canon/sha/GENESIS_PREV/Store unchanged); config.py is the reduced R0 version (rc2 has Config, LABELS, check_label, RPC/endpoint constants). None of the exported modules imports config. No public file was overwritten.

Overlay edits (two docstring lines, no code): `degenbrain/circuits/store.py` line 169, a hosted-inference provider name replaced by a neutral phrase; `degenbrain/research_eval.py` line 246, a count of private production rows replaced by "a material share of the recorded rows".

### Verbatim excerpts inside new files

| new file | source (release-a-rc2) | source excerpt sha256 | excerpt in tree sha256 | at deployed |
|---|---|---|---|---|
| `degenbrain/braincore/host.py` | degenbrain/brain.py lines 103-118 (TokenState) | `4add28abf1062c92d64d410805e0550bf6291f255254c93226dc4b2a6b064ad7` | `4add28abf1062c92d64d410805e0550bf6291f255254c93226dc4b2a6b064ad7` | identical |
| `degenbrain/braincore/feed.py` | degenbrain/brain.py lines 1070-1113 (SyntheticFeed) | `f53ade6c5302f527b934eea6f9c973cd5be7db17bdfd2da2c721aa17629d642e` | `f53ade6c5302f527b934eea6f9c973cd5be7db17bdfd2da2c721aa17629d642e` | identical |
| `degenbrain/braincore/fixture.py` | degenbrain/circuits/benchmark.py lines 26-45 (FIXTURE_COST_MICRO, ENS_CFG, MIN_TRADES_TO_DECIDE, fixture_votes, _cap_room) | `05819b53f17f23a2bfe9a41faaea14b15e186dc6519a8a0c6a7d0b0df5f969d0` | `05819b53f17f23a2bfe9a41faaea14b15e186dc6519a8a0c6a7d0b0df5f969d0` | identical |

### Tests ported from the private suite (harness rewritten; test bodies and assertions unchanged)
| private test file | public file | ported | not ported |
|---|---|---|---|
| `test_circuits.py` | `tests/test_braincore_ported_circuits.py` | 28 | 13 |
| `test_circuits2.py` | `tests/test_braincore_ported_circuits2.py` | 38 | 4 |
| `test_circuits3.py` | `tests/test_braincore_ported_circuits3.py` | 33 | 4 |
| `test_bench.py` | `tests/test_braincore_ported_bench.py` | 5 | 24 |
| `test_evidence_rule.py` | `tests/test_braincore_ported_evidence_rule.py` | 13 | 0 |
| `test_research_eval.py` | `tests/test_braincore_ported_research_eval.py` | 16 | 3 |
| `test_selection.py` | `tests/test_braincore_ported_selection.py` | 13 | 5 |

Tests not ported need components that are not released (the full trading engine, hosted-model inference, the server, the recorded real-chain fixture, or private documents).

### Why the full engine (`brain.py`) is not included, and the acceptance check
`brain.py` combines the circuit glue with strategy books, model books, hosted-model inference and the live-trading hook, so it is not released. The public end-to-end path (`degenbrain/braincore/`) drives the same circuits runtime with a minimal host that keeps the engine's token state, reserves and creator table. Before release, the private engine-driven fixture runner and the public runner were run on the same synthetic inputs: 9 inputs, each in 2 configurations, including the exact E6 arms. The two outputs were byte-identical (`experiments/E6_brain_core/acceptance_private_vs_public.json`; `tests/test_braincore_provenance.py` re-runs the public side against the recorded hash). This shows equivalence on these synthetic inputs, not for every possible input.

## Origin of the ideas and of the code
Produced with extensive AI-agent assistance directed by the project owner (AI_ASSISTANCE.md). No third-party code is included (standard library only); the Apache-2.0 text is the Apache Software Foundation's, unmodified.

## Checks applied to the exact tree before each release commit (private tooling, results kept with the release evidence, not part of the tree)
Allowlist equality (tree = allowlist + overlay + manifest); secret and credential patterns, private-key blocks, e-mail addresses, public IPv4 addresses, local/agent paths; non-synthetic EVM addresses and 32-byte hashes; imports of private or non-standard-library modules; binary kinds and sizes; history with the project identity only (r0: a single commit; r1: one commit on top of r0); a second, independent secret/binary/commit-metadata scanner; deterministic rebuild (same commit id twice); a negative control in which injected secrets, an e-mail, an IP, a path, an address and a private module are all rejected. Open points are stated in the limitations of CLAIMS.md.

## Verification performed
r0: fresh `git clone`, empty HOME, no PYTHONPATH: unit tests and `reproduce.sh` on CPython 3.9.6, 3.12.3 and 3.14.0 (macOS arm64); after publication, also in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14.10) on the files downloaded from both public channels. r1: see `REPRODUCING.md` for the interpreters and platforms run on this exact tree. All of these runs were made by the project's own tooling (AI agents directed by the owner); none is an independent or human review. The wording of claims C5 and C7 was not confirmed by the owners of the underlying private work; the conservative wording is used (CLAIMS.md).

**Correction to r0.** The r0 version of this file said that a signed rights declaration is kept privately by the owner. That is not accurate: the project is published pseudonymously and no signed declaration exists. The licences in `DATA.md` and `NOTICE` are granted by AlphaMorph Research to the extent of the rights it holds or controls.
