# E15 records (historical; byte-exact)

These files are kept exactly as they were on 23 Nov 2026 so that every recorded number can be tied to them. They are
**not** edited, re-licensed or re-generated. The public source is `../code/src/AlphaCircuit.sol` (MIT); see
`../LICENSE-NOTES.md` and `../evidence/relicense-2026-12-06/`.

| File | sha256 | What it is |
|---|---|---|
| `original-2026-11-23/AlphaCircuit.sol` | `853d7e6bbe3f430f76774a42eeaa2e3f18dddf811598c1249197c5e2006977a5` | The contract source used for every 23 Nov 2026 result (last modified 23 Nov 2026 22:42:59 CET). 497 lines. Its line 1 reads `// SPDX-License-Identifier: UNLICENSED` because the file was private when written; that line is preserved here only so that the hash and bytecode match the record. Licence of this copy: see `../LICENSE-NOTES.md` |
| `original-2026-11-23/AlphaCircuit.artifact.json` | `d502aea1cb4aeeb5328913cc1615a37950cd6a8e364017444131e8cd824dbc80` | The Foundry build artifact of that source from the study (`poc/out/AlphaCircuit.sol/AlphaCircuit.json`). Runtime bytecode sha256 `e6dcc8ca6ce79e1c189bb78c76fe0a670d58164792c4178c6b9d1b4438967fab` (13,644 bytes) |
| `final-edit-2026-11-23T22-42-59.diff` | see `../SHA256SUMS` | The last edit made to the contract on 23 Nov 2026 (22:42:59 CET), recovered from the authoring session's tool-call record: 2 added lines in `evaluate()` (a `require` that reverts outside the `validate_genome` bounds for `top_k` ∈ [2,5] and `iters` ∈ [1,4]). The `---` side is a reconstruction, not a stored file (see below) |

## Reconstruction of the version the internal AI reviewer saw
The contract was written and edited by the authoring agent in one session (one `write_file` at 22:07:33 and five
`patch` calls at 22:08:14, 22:08:24, 22:10:22, 22:17:06 and 22:42:59, all CET, 23 Nov 2026). Replaying the six recorded
operations in order reproduces the final file byte-exactly (sha256 `853d7e6b…77a5`). That check is what makes the
replay trustworthy. Stopping before the last operation gives the version that existed for the whole review window
(22:18:14 to 22:42:37): sha256 `7474e6857d9bc0bdb8531debfd15f984fed99e38e1f1ce566ab4e68e44c9b7e6`, 495 lines. That
version is a **reconstruction**. It was never stored as a file, so it is described here by its hash and its diff to
the record. It is not shipped as source, and it must not be presented as an original file.

Only the 2-line `require` differs. It changes the executable bytecode: the runtime is 13,477 bytes before the edit
and 13,644 bytes after it (`../evidence/relicense-2026-12-06/bytecode_comparison.json`, key `reviewed`). The gas
consequence is explained in `../ERRATA.md` E2.
