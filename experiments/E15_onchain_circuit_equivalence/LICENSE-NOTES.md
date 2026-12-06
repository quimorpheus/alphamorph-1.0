# E15 licence notes

## Decision (Founder, 6 Dec 2026)
The public Solidity source `code/src/AlphaCircuit.sol` is licensed under the **MIT License** (SPDX `MIT`).

**Recommendation: MIT only, not dual MIT OR Apache-2.0.** Reasons:
- MIT is the SPDX identifier Solidity users expect, and the Founder prefers it.
- A single identifier keeps the metadata and verification story simple: one SPDX line, one metadata hash.
- Adding `OR Apache-2.0` would add little, because the surrounding repository code is Apache-2.0 already.

Trade-off: MIT contains **no express patent licence**. Apache-2.0 §3 has one. Choose dual licensing only if a patent
grant for the contract matters.

## Compatibility
- **With the repository licensing** (code Apache-2.0; documentation and results CC-BY-4.0; synthetic fixtures CC0;
  per-path table in the repository's `DATA.md`). MIT is a permissive licence compatible with Apache-2.0. A single
  MIT-licensed file inside an Apache-2.0 tree is common and needs only a per-path entry.
- **Release-level integration.** The coordinator integrates these at release time; they are not written here.
  Suggested rows for `DATA.md` and `NOTICE`:
  - `experiments/E15_onchain_circuit_equivalence/code/src/AlphaCircuit.sol` and
    `experiments/E15_onchain_circuit_equivalence/records/original-2026-11-23/AlphaCircuit.sol`: **MIT**. The MIT text
    must accompany the code. Use the standard MIT text with "Copyright (c) 2026 AlphaMorph Research".
  - Other `code/` files (Python harness, tools, shell scripts): Apache-2.0 (repository `LICENSE`).
  - `vectors/` (synthetic test vectors): CC0 1.0, following the repository's synthetic-fixtures convention.
  - Documents and `evidence/`: CC-BY-4.0.
- **Dependencies.** The contract has **no imports**: no forge-std, OpenZeppelin, PRBMath, solmate or any other library.
  Foundry's `lib/` is empty (`foundry.toml`: `libs = []`). The Python code uses the standard library and the
  repository's own `degenbrain/circuits` modules (Apache-2.0).
  - Toolchain: solc 0.8.28 (GPL-3.0) and Foundry (MIT/Apache-2.0) are used as tools only.
  - Compiler output is not a derivative work of the compiler, and nothing from either is redistributed.
- **Contributor rights and provenance.** The contract was written in one AlphaMorph authoring session on 23 Nov 2026:
  one `write_file` at 22:07:33 and five patches up to 22:42:59 CET (`records/README.md`). The session was directed by
  the project owner and run by an AI coding agent (`claude-opus-5-5`, Anthropic).
  - Contributors: no third-party contributor exists.
  - Third-party code: none. No snippet was copied from a third-party source.
  - The helper routines are written from scratch for the port: floor division, clamp, insertion sort and bounded
    k-nearest insertion.
  - The algorithm follows AlphaMorph's own Python (`degenbrain/circuits`, Apache-2.0, owned by AlphaMorph Research).
  - The reference paper (Alhaidari, Palanisamy, Krishnamurthy, AFT 2025, LIPIcs 354, 35, CC-BY 4.0) is cited only.
    It contains no code that was used, and its PDF/HTML are not redistributed.
- **AI-generated material.** The repository states this in `DATA.md`/`AI_ASSISTANCE.md`: most code was produced with AI
  assistance, no claim is made that AI-generated material is protected by copyright, and the licence applies to
  whatever rights exist. The MIT grant is subject to the same statement.

## How the relicensing was done without rewriting history
- **The record is kept byte-exact.** `records/original-2026-11-23/AlphaCircuit.sol` (sha256 `853d7e6b…77a5`) and its
  study build artifact are kept unchanged. Its line 1 still reads `UNLICENSED` because that is what the file said.
  AlphaMorph Research licenses this record copy under MIT too; the in-file line is kept only so the hash matches.
- **The public copy differs only in line 1.** `code/src/AlphaCircuit.sol` (sha256 `3e5a7ea8…765e`) differs from the
  record in line 1 only, `UNLICENSED` → `MIT` (`evidence/relicense-2026-12-06/source.diff`).
- **Effect on the bytecode** (`evidence/relicense-2026-12-06/bytecode_comparison.json`). solc embeds a metadata hash,
  and the metadata contains the source keccak and the licence string.
  - **Runtime.** Both have 13,644 bytes. The **executable part (13,591 bytes) is identical**. The two runtimes differ
    only in 32 bytes, at positions 13,601–13,632, which is the IPFS hash inside the CBOR metadata tail. Runtime sha256:
    record `e6dcc8ca…7fab`, public copy `d270a752…0834`.
  - **Creation code.** Both have 13,670 bytes. They differ in the same 32 metadata bytes only, and have the same number
    of zero bytes, so the deployment calldata cost is the same.
  - **Without metadata.** With `bytecode_hash = "none"` and `cbor_metadata = false`, both sources compile to
    byte-identical runtime and creation code (runtime sha256 `7882dbe4…679a`).
- **Verification of the relicensed contract.** The public verifier passed on the synthetic fixtures, including
  after restoration in the mutation control. The historical 47,239-case differential run is evidence for the
  original contract. The historical inputs remain private; the full run was not repeated on the MIT build. The historical build was rerun privately; the public-chain comparison was not repeated.
  The executable-bytecode comparison above and the public tests are the verification of the relicensed build.
- **Automated checks.** `verify_public.sh` step 1b re-checks the one-line source difference and the identical
  executable bytecode.

## Other notes
- The name "Proof-of-Improvement" is used by unrelated projects. Do not use it as a product name.
