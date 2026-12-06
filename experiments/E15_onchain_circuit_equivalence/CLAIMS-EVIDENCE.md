# E15 claim → evidence map

Paths are relative to this folder. The labels mean:
- **A**: publicly reproducible from this package plus a public r11.1 checkout.
- **B**: reported from the record. The inputs are withheld; the claim is NOT reproducible from public materials and
  is bound by the digests in README §0. The project re-ran these privately on 6 Dec 2026.
- **code**: verifiable by reading code.

| # | Claim (exact wording permitted) | Evidence | Class |
|---|---|---|---|
| C1 | "On 47,239 generated test cases the Solidity port returned exactly the Python reference outputs (0 mismatches, 0 reverts). This is tested-case equivalence, not a formal proof." | `evidence/original-2026-11-23/results/full/diff_results.json` (summary); `vectors/diff_results.json`; project checks on the historical build in `evidence/reproduction-2026-12-06/` | 17,670 + 400 **A**; 29,169 **B** |
| C2 | "Each decision case compares 42 output fields (+2 when votes are present)." | `code/py/codec.py` lines 27–28 (`CMP`) and 84–116; `code/py/diff_test.py` line 372 | code |
| C3 | "17,670 synthetic decision vectors and 400 memory vectors are public and re-check against the public Python reference and a local EVM." | `vectors/*.jsonl.gz`, `code/scripts/verify_public.sh`, `evidence/final-clean-run-2026-12-06/` | **A** |
| C4 | "29,169 cases derive from a private replay and are published only as a digest." | `vectors/vectors_real_digest.json` (`564a5285…450f`); withheld input file sha256 `2aa1cf5e…6dc0` | **B** (digest) |
| C5 | "Veto-only guard agrees on 7,239/7,239 cases (1,776 vetoes)." | `results/veto.json`; synthetic 4,000/4,000 (1,303 vetoes) re-checked by `verify_public.sh` step 5 | 4,000 **A**; 3,239 **B** |
| C6 | "In the study, 9 of 10 planted mutants were detected; the 10th is semantically equivalent." | `results/mutants/summary.tsv` (quick suite, uses real contexts) | **B** |
| C6a | "Public mutation control: 9 of 9 source mutations are detected as modified bytecode; 8 of 9 change behaviour on targeted inputs that reach the mutated code, and the 9th is the known equivalent mutant." | `code/scripts/mutation_control.sh`, `code/tools/mutations.json`, `evidence/final-clean-run-2026-12-06/mutation-control/summary.tsv` | **A** |
| C7 | "In the tested single-field sweeps, first reverts depended on the field: vote score first reverted at 2^224; some fields first reverted at 2^252 and others did not revert in the sweep. No combined-input guarantee was tested." | `results/domain.json` (real base, **B**); the same exponents on a synthetic base (supplementary, **A**: `verify_public.sh` step 5) | A + B |
| C8 | "A Robinhood Chain node (chain 4663, block 121,732,896) returned the same outputs on 60/60 contexts via read-only eth_call with a state override." | `results/gas/gas.json` → `robinhood_readonly` (sha256 `2686f477…477b`) | **B** (not re-run; needs the withheld contexts and a public RPC) |
| C9 | "evaluateTx ≈ 282k gas locally (median 281,843); ≈ 286k on Robinhood estimateGas (median 285,576)." | `evidence/original-2026-11-23/results/gas/gas.json`; retained estimates, not fees | **B** |
| C10 | "≈ $0.01 per decision, **modelled**: 285,576 gas × 0.02046 gwei × ETH $1,725.63 (23 Nov 2026). Not an observed fee; nothing was sent." | gas and gas price from `gas.json`; **ETH price only in the internal report's prose**; sensitivity README §2.1 | **B**, assumption-dependent |
| C11 | "Nothing was deployed or broadcast to a public chain." | `code/py/gas_bench.py` lines 136–171 (state override, `eth_call`/`eth_estimateGas` only); `results/deploy.json` is a local anvil address and tx | code + record |
| C12 | "The bytecode is reproducible; the MIT copy differs from the study record only in the SPDX line and in the 32-byte metadata hash, and its executable bytecode is identical." | `verify_public.sh` steps 1 and 1b; `evidence/relicense-2026-12-06/` | **A** |
| C13 | "The Python reference is public." | `degenbrain/circuits/{engine,memory,model,evolve,learning}.py` byte-identical in public r2–r11.1 | **A** |
| C14 | "The internal AI review (same model and vendor as the author) covered an earlier contract version; the final 2-line edit was not reviewed." | REVIEW-PROVENANCE.md; `records/final-edit-2026-11-23T22-42-59.diff` | record |

## Claims NOT supported (do not make them)
- **"Formally verified" / "proven equivalent for all inputs".** Only tested cases were checked. Out-of-domain genomes
  diverged (internal review), and the contract now reverts on those genomes.
- **"Independently reviewed" / "externally reviewed" / "audited".** The November reviewer covered an earlier version. The December reviewer checked a release candidate’s claims and evidence. Both AI reviews were run by the project; neither was an audit.
- **"The 47,239 cases (or the 60/60 Robinhood check) can be reproduced from the public release".** Only part A can.
- **"On-chain brain is live / deployed".** Nothing was deployed.
- **"On-chain execution verifies AlphaMorph's decisions/trading".** The inputs stay off-chain (README §7).
- **"$0.01 per decision" as an observed or stable figure.** It is a modelled estimate at one moment's gas and ETH
  prices.
