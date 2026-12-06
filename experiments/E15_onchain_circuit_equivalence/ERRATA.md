# E15 errata and corrections (additive)

**Scope.** This file corrects statements, never data. Nothing listed here changes a stored result file, the original
internal report or the contract record:
- The internal study report of 23 Nov 2026 is unpublished and unchanged (sha256
  `0534e35e672d6765c308c6b6e53f5a572a83486518c777d61b0877c9e023f441`).
- The stored result files (`evidence/original-2026-11-23/`) are unchanged.
- The contract record (`records/original-2026-11-23/`) is unchanged.

**Basis.** Where the internal report and the stored files disagree, this package uses the stored files. On 6 Dec 2026
the study harness reproduced the stored files exactly, from the withheld inputs (README §8, part B). No correction
changes the sign of a result or a verdict.

**Sources for causes.** Causes are given where the project's own records establish them. Those records are:
- the authoring agent's session record, with time-stamped tool calls and their outputs (internal session
  `20261123_220019_823406`);
- the reviewer's session record (`20261123_221814_0650c4`);
- the delegation manifest `deleg_b0769beb`.

None of these records is published. Their content is quoted here only to the extent needed.

## A. Internal report (23 Nov 2026) vs stored outputs

**E1. Mutant detection counts.**
- **Internal report says:** noisy-or unsorted 2,623; hippocampus off-by-one 726; shunting removed 7,799.
- **Stored output, reproduced 6 Dec:** 2,763; 752; 8,571. The other 7 mutants agree.
- **Cause (established):** the report quotes a mutation run made at 22:14–22:16. At that time the quick suite had no
  `fuzzed_genomes` cases (42,239 cases in the full suite). That suite was added to the harness at 22:42:52, after the
  review. The stored `summary.tsv` comes from the rerun at 22:45–22:46 on the extended suite, whose extra fuzzed-genome
  cases detect more instances of these three mutants.
- **File:** `evidence/original-2026-11-23/results/mutants/summary.tsv`.

**E2. Local gas: every report figure is exactly 353 gas lower than gas.json.**

| Measure | Report median (p95/max) | gas.json median (p95/max) |
|---|---|---|
| evaluateTx real c0 | 281,490 (p95 283,970) | 281,843 (p95 284,323) |
| evaluateTx evolved | 282,074 (max 295,281) | 282,427 (max 295,634) |
| worst case | 393,279 (max 396,574) | 393,632 (max 396,927) |
| evaluateCommitted | 284,543 | 284,896 |
| evaluate view | 271,696 | 272,049 |

- **Historical provenance:** the report's gas figures predate the final genome-bounds edit at 22:42:59
  (`records/final-edit-2026-11-23T22-42-59.diff`); the retained `gas.json` comes from the later run.
  The 353-gas difference is observed in the records. The edit is a plausible explanation; the interrupted
  remeasurement did not establish causation.
- **File:** `results/gas/gas.json`.

**E3. Robinhood Chain block and gas price.**
- **Internal report says:** block 121,718,849; `eth_gasPrice` 20,714,000 wei (0.020714 gwei).
- **Stored output:** block 121,732,896; 20,460,000 wei (0.02046 gwei).
- **Cause (established):** two separate read-only query runs were made against the public RPC on 23 Nov 2026.
  - The report quotes the earlier run, made before the final edit: 60/60 outputs equal, local same-input median
    281,816.
  - `gas.json` holds the later run, started at 22:42:59 with `RH_RPC` set: 60/60 outputs equal, local same-input median
    282,169, which is 353 more; the cause is not established (E2).
  - Block height and gas price simply moved between the two runs.
- **Effect:** at either price the modelled cost is $0.0101 per decision (E8).
- **Not re-run on 6 Dec:** no chain node was contacted.

**E4. Values in prose only.** The following appear only in the internal report's prose, not in any stored artifact:
- ETH $1,725.63 (CoinGecko, 23 Nov 2026; time of day not recorded);
- the ArbGasInfo values: L1 calldata byte price 0, L2 base 0.02 gwei, 7M gas/s, 32M limits;
- `arbOSVersion` 116.

They are reported from the record only.

**E5. Review description.**
- **Internal report says:** "an independent reviewer confirmed".
- **Correction:** an internal AI reviewer agent, run by the project, of the **same model and vendor** as the authoring
  agent. That reviewer saw an **earlier contract version** (REVIEW-PROVENANCE.md).

**E6. Case count.**
- **Internal report says:** §6.4 "42k cases plus mutants".
- **Correction:** 47,239 cases. "42k" is the pre-extension count (42,239; see E1).
- **File:** `results/full/diff_results.json`.

**E7. Study log.**
- `data/run_all.log` (not shipped) is the log of the 22:42:59 run.
- Its fuzzed-suite numbers (iters<4 = 3,718) and two of its mutant counts (`settle_no_early_exit` 0, `lookahead` 0)
  were superseded by the 22:45–22:46 reruns, after the fuzzed-genome and memory generators were refined.
- The stored `results/full/` and `results/mutants/` come from those reruns. `results/gas/`, `veto.json`, `domain.json`
  and `deploy.json` come from the 22:42:59 run.

**E8. "$0.01 per decision" is a MODELLED estimate, not an observed fee.**
- **Calculation:** median `eth_estimateGas` 285,576 gas × 0.02046 gwei (`eth_gasPrice` at block 121,732,896) ×
  ETH $1,725.63 (23 Nov 2026, prose only) = **$0.0101**.
- **What did not happen:**
  - No transaction was sent to any public chain.
  - No contract was deployed there.
  - No fee was paid or observed.
  - The Robinhood calls were read-only `eth_call`/`eth_estimateGas` with a state override.
- **Not modelled:**
  - any L1 data-posting component above the recorded L1 calldata price of 0 (prose only);
  - congestion;
  - transaction-size limits;
  - inclusion.
- **Sensitivity:** README §2.1.

## B. Corrections to this package's own earlier drafts (6 Dec 2026)

**P1. Reviewer model.**
- **Earlier draft said:** the model was "not recorded" and "probably the same vendor".
- **Correction:** the delegation manifest has `model: null` and `provider: null`. However, the reviewer's own session
  record names the model `claude-opus-5-5` and the provider Anthropic, the same as the authoring session. The review is
  therefore a **same-model, same-vendor** internal AI review (REVIEW-PROVENANCE.md).

**P2. The first clean-room run's automated mutation step was invalid.**
- **What happened:**
  - The `find` command selected the build-output directory `code/out/AlphaCircuit.sol` instead of the source file.
  - Nothing was mutated, and the step reported rc 0.
  - A manual rerun mutating `code/src/AlphaCircuit.sol` line 150 (`<= 5` → `< 5`) failed at the bytecode-comparison
    stage (rc 3).
- **Where the logs are:** both logs are kept, unedited apart from one documented path substitution, in
  `evidence/clean-repro-2026-12-06/`.
- **Replacement:** `code/scripts/mutation_control.sh` (README §8.3). It selects the source by exact path and checks
  hashes. It reports "detects modified bytecode" separately from "detects changed computational behaviour".

**P3. Licence.**
- **Earlier draft:** shipped the source verbatim with `SPDX-License-Identifier: UNLICENSED`.
- **Correction:** the public source `code/src/AlphaCircuit.sol` is now MIT-licensed. The byte-exact record is kept in
  `records/`.
- **What differs:**
  - only line 1;
  - the executable bytecode is identical;
  - the 32-byte IPFS metadata hash differs (LICENSE-NOTES.md, `evidence/relicense-2026-12-06/`).
