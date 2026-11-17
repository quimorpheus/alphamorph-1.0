# Provenance

## What this repository is
A curated export assembled by a deterministic script from (a) **files taken verbatim from one pinned private source commit** and (b) **files written or derived for this release**. The file-by-file list with SHA-256 values is `releases/r0/EXPORT-MANIFEST.json` (`source_files`, `overlay_files`, `files`).

| | |
|---|---|
| Source commit (private repository, not published) | `b31e19c` |
| Its ancestry | the deployed release `9dbd613` -> remediation integration `87b3d3f` -> test and documentation commit `cdc24b6` -> `b31e19c` |
| Changes made in the private source before pinning | `degenbrain/seeds.py` (new: seed constants copied verbatim from the engine so the lab no longer imports it); `degenbrain/lab/baselines.py` (one import line) |
| Public history | Commit `r0` (one import commit) and, on top of it, one commit per later release (`r1`); all by `AlphaMorph Research <noreply@alphamorph-research.invalid>` (a non-deliverable identifier by design: `.invalid` is a reserved domain that cannot resolve); the private history is not published (it carries the owner's personal author metadata, AI-agent working notes, operational material and third-party content and cannot be cleaned by filtering) |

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

## Origin of the ideas and of the code
Produced with extensive AI-agent assistance directed by the project owner (AI_ASSISTANCE.md). No third-party code is included (standard library only); the Apache-2.0 text is the Apache Software Foundation's, unmodified.

## Checks applied to the exact tree before each release commit (private tooling, results kept with the release evidence, not part of the tree)
Allowlist equality (tree = allowlist + overlay + manifest); secret and credential patterns, private-key blocks, e-mail addresses, public IPv4 addresses, local/agent paths; non-synthetic EVM addresses and 32-byte hashes; imports of private or non-standard-library modules; binary kinds and sizes; history with the project identity only (r0: a single commit; r1: one commit on top of r0); a second, independent secret/binary/commit-metadata scanner; deterministic rebuild (same commit id twice); a negative control in which injected secrets, an e-mail, an IP, a path, an address and a private module are all rejected. Open points are stated in the limitations of CLAIMS.md.

## Verification performed
r0: fresh `git clone`, empty HOME, no PYTHONPATH: unit tests and `reproduce.sh` on CPython 3.9.6, 3.12.3 and 3.14.0 (macOS arm64); after publication, also in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14.10) on the files downloaded from both public channels. r1: see `REPRODUCING.md` for the interpreters and platforms run on this exact tree. All of these runs were made by the project's own tooling (AI agents directed by the owner); none is an independent or human review. The wording of claims C5 and C7 was not confirmed by the owners of the underlying private work; the conservative wording is used (CLAIMS.md).

**Correction to r0.** The r0 version of this file said that a signed rights declaration is kept privately by the owner. That is not accurate: the project is published pseudonymously and no signed declaration exists. The licences in `DATA.md` and `NOTICE` are granted by AlphaMorph Research to the extent of the rights it holds or controls.
