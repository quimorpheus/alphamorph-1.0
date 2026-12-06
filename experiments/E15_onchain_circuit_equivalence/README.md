# E15: Solidity port of the AlphaMorph decision circuit: tested-case equivalence and gas feasibility

**Status.**
- **Kind of study:** an EXPLORATORY engineering feasibility study. It was not pre-registered and is
  development-informed: the harness was extended after an internal AI review (see "Review provenance").
- **Evidence class:** differential testing on 47,239 generated cases, plus mutation checks. **This is tested-case
  equivalence. It is NOT a formal (symbolic) proof of equivalence.**
- **Dates:** study 23 Nov 2026; package prepared 6 Dec 2026 (a final candidate, not yet released).
- **Deployment:** **nothing was deployed or broadcast to any public chain.** No AlphaMorph contract address exists on
  any public chain.
- **Licence:** the Solidity source is **MIT**; the rest follows the repository (LICENSE-NOTES.md).

## 0. What a third party can re-run, and what is reported from the record
| | (A) Publicly reproducible from this package and a public r11.1 checkout | (B) Reported from the record. Inputs are withheld and NOT reproducible from public materials |
|---|---|---|
| Decision cases | **17,670** synthetic-origin cases (`vectors/vectors_synthetic.jsonl.gz`): Python reference and local EVM | **29,169** real-origin cases (from a private ~25 h observation replay). Together with A's 18,070 synthetic cases they make up the 47,239-case study |
| Memory retrieval | **400** synthetic cases (`vectors/vectors_memory.jsonl.gz`): local EVM | — |
| Bytecode | rebuild of `code/src/AlphaCircuit.sol` and comparison with `code/build/` and with the 23 Nov record (`records/`) | — |
| Veto-only guard | 4,000 synthetic cases (supplementary check, §8.2) | 3,239 real cases (part of the recorded 7,239/7,239) |
| Domain / overflow | the same procedure on a synthetic base case (supplementary check, §8.2): first-revert exponents equal the study's for all 16 inputs | the study's run on real context #0 (`results/domain.json`) |
| Local gas | — (gas_bench uses the real contexts) | `results/gas/gas.json` → `local` |
| Robinhood Chain node, 60/60 `eth_call` equal | — | `results/gas/gas.json` → `robinhood_readonly`. Not re-executed: it needs the withheld contexts and a public RPC |
| Mutation detection | `code/scripts/mutation_control.sh`: 9 mutations, both bytecode and behaviour (§8.3) | the study's 10 mutants on the quick suite (`results/mutants/summary.tsv`), which uses real contexts |

**Never read part B as reproduced from public materials.** The withheld inputs are bound by these digests:
- `real_ctx.json`, the withheld context file: sha256 `2aa1cf5ea14ff152006e0042049df4a675097ce0d0b57ba86c8305f094a66dc0`.
- The 29,169 real-origin cases, as canonical `{suite,i,x,out}` lines: sha256
  `564a52858f02104fbbfb9d6fed39cbd012b49001437d0ca6e18173ce292a450f` (`vectors/vectors_real_digest.json`).
- The recorded gas and Robinhood results: `evidence/original-2026-11-23/results/gas/gas.json`, sha256
  `2686f477b02444cc22ba396d9f7f72a9f30f0c68efe240fba1d5968fd3b2477b`.

On 6 Dec 2026 the project re-ran part B **privately** on the original contract, and checked a redacted-context variant against the public r11.1 oracle (`evidence/reproduction-2026-12-06/`). This was project verification, not third-party reproduction. The MIT build was checked with executable-bytecode comparison and public synthetic fixtures; the full private run was not repeated for that build.

## 1. Question
Can AlphaMorph's circuit decision function be executed in Solidity with outputs identical to the Python reference? The
function covered is:
- `degenbrain/circuits/engine.py::evaluate`, circuit VERSION 3;
- plus the runtime off-regime gate;
- plus `memory.py::Episodic.retrieve`.

If so, what does one decision cost in gas on Robinhood Chain (chain id 4663)?

## 2. Short answer (each number traces to `evidence/` or `vectors/`; see CLAIMS-EVIDENCE.md)
**Equivalence on the tested cases.**
- On all 47,239 generated cases the Solidity port returned exactly the Python reference outputs: 0 mismatches and
  0 reverts. **Part A (17,670 + 400 cases) can be re-run by anyone; the remainder is part B.** Every decision case
  compares 42 output fields, plus 2 more when votes are present.
- That covers **tested cases only**. No formal proof exists. The convergence boundary `moved == 1000` is never hit.

**Veto guard and mutation checks.**
- The minimal veto-only guard agreed with the engine's `risk_veto`/`threat_veto` outcome on 7,239/7,239 cases. The 4,000
  synthetic of those are publicly re-checkable.
- In the study, 9 of the 10 planted bugs were detected. The 10th mutant is semantically equivalent (§5).
- The new public mutation control (§8.3) detects all 9 of its mutations as modified bytecode. It detects 8 of 9 as
  changed behaviour; the 9th is the known equivalent mutant, kept as a negative control.

**Robinhood Chain (part B).**
- **Reported from record, not re-executed:** on 60/60 real-replay contexts, a Robinhood Chain node's read-only
  `eth_call` returned the same outputs as Python.
- The contract bytecode was supplied as a state override, so nothing was deployed.

**Gas and cost.**
- **Gas (part B):** a state-changing `evaluateTx` on real-replay contexts took a median of 281,843 gas on local anvil.
  Read-only `eth_estimateGas` on Robinhood (15 calls, from record) gave a median of 285,576.
- **Modelled cost, not an observed fee.** 285,576 gas × 0.02046 gwei × ETH $1,725.63 ≈ **$0.010 per decision**:
  - the gas is the median `eth_estimateGas`;
  - the gas price is the `eth_gasPrice` recorded at block 121,732,896 on 23 Nov 2026;
  - the ETH price is CoinGecko, 23 Nov 2026. It appears in the study report's prose only and is not stored in any
    artifact.
- No transaction was sent and no fee was paid. Sensitivity: §2.1.
- Veto-only guard: median 78,303 gas, modelled at about $0.003.

**Scope and verdict.**
- **What this does not show:** on-chain execution proves only that *f(inputs, parameters)* was computed correctly.
  Market signals, LLM specialist votes, paper-trade outcomes and memory state stay off-chain and unverified (§7).
- The study's recommendation is **NO-GO** for on-chain inference in the trading path and for Proof-of-Improvement
  promotion.
- It is a conditional GO only for a research-only verifiability track: hash anchoring, then a dispute replay verifier.
  That track needs a separate Founder approval and has not been started.

### 2.1 Sensitivity of the modelled cost (USD per decision = gas × gas price × ETH price)
| Gas used | 0.01 gwei, ETH $1,000 | 0.01 gwei, $5,000 | **0.02046 gwei, $1,725.63** | 0.02046 gwei, $5,000 | 0.1 gwei, $1,725.63 | 1 gwei, $1,725.63 |
|---|---:|---:|---:|---:|---:|---:|
| 281,843 (local `evaluateTx`, real c0 median) | 0.0028 | 0.0141 | 0.0100 | 0.0288 | 0.0486 | 0.486 |
| **285,576 (Robinhood `eth_estimateGas` median)** | 0.0029 | 0.0143 | **0.0101** | 0.0292 | 0.0493 | 0.493 |
| 288,944 (Robinhood max) | 0.0029 | 0.0144 | 0.0102 | 0.0296 | 0.0499 | 0.499 |
| 396,927 (local worst case max: 24 edges, 4 iterations) | 0.0040 | 0.0198 | 0.0140 | 0.0406 | 0.0685 | 0.685 |
| 78,303 (`vetoOnlyTx` median) | 0.0008 | 0.0039 | 0.0028 | 0.0080 | 0.0135 | 0.135 |

How to read the table:
- The 0.1 and 1 gwei columns are illustrative congestion levels, not observations.
- At the earlier recorded gas price of 0.020714 gwei (ERRATA E3) the central figure is $0.0102.
- Not modelled: any L1 data-posting component above the recorded L1 calldata price of 0 (prose only), transaction-size
  limits, and inclusion.
- Deployment (3,003,481 gas, local) would be ≈ $0.106 at the central assumptions. It was never done on a public chain.

## 3. What was ported (scope)
| Item | Detail |
|---|---|
| Python reference | public `degenbrain/circuits/{engine,memory,model,evolve,learning}.py`. These are byte-identical (SHA-256) to the files in public releases r2, r3, r8, r9, r10, r10.1, r10.2, r11 and r11.1. The study ran them from the private source at `50fdd12`, where the files have the same hashes (`engine.py` e1b4f678…, `memory.py` 9d6c1671…, `model.py` 8542dd9c…, `evolve.py` ec5ba78b…, `learning.py` c4148722…) |
| Circuit | 9 nodes (thalamus, prefrontal, hippocampus, amygdala, basal_ganglia_go, basal_ganglia_nogo, acc, cerebellum, dopamine); ≤ 24 signed decaying edges; ≤ 4 settle iterations with early exit when activations move ≤ 1,000 ppm; integer ppm arithmetic only |
| Pathways ported | thalamic salience and top-k routing with name tie-breaks; amygdala noisy-or over 8 components (ascending order); hippocampal polarity/drive; ACC; cerebellum drive; shunting Go/No-Go competition with leak and carry; veto order risk → threat → ACC → attention → plan → margin/floor; runtime off-regime gate; k-NN episodic retrieval with no-look-ahead |
| Not ported | dopamine RPE learning and evolution (deliberately excluded), LLM specialist inference, execution/paper-fill stage |
| Solidity (public source) | `code/src/AlphaCircuit.sol`: 497 lines, single contract, no imports, **SPDX MIT**, sha256 `3e5a7ea854a993b78e193a09365c7ccb5bc31664c5201a1f29495b084e3c765e` |
| Solidity (study record) | `records/original-2026-11-23/AlphaCircuit.sol`: sha256 `853d7e6bbe3f430f76774a42eeaa2e3f18dddf811598c1249197c5e2006977a5`, byte-exact as used on 23 Nov 2026 (SPDX line `UNLICENSED`). It differs from the public source **only in line 1**. The **executable bytecode is identical**; only the 32-byte metadata hash differs (LICENSE-NOTES.md) |
| Entry points | `evaluate` (pure), `evaluateTx` (emits `Decision`), `evaluateCommitted` (genome-hash check; `setCommit` has **no access control**, PoC only), `vetoOnly`/`vetoOnlyTx`, `retrieve`/`retrieveTx`. Reverts on `top_k ∉ [2,5]`, `iters ∉ [1,4]`, edge count ∉ [1,24], `k ∉ [1,8]` |
| Integer semantics | Python `//` floors and Solidity `/` truncates, so the port uses `_fdiv` (floor) wherever Python uses `//` and `/` wherever Python uses `mulppm` (truncation toward zero) |
| Compiler | solc 0.8.28+commit.7893614a, optimizer on (200 runs), `via_ir = true`, EVM version cancun (`code/foundry.toml`). Runtime 13,644 bytes. Runtime sha256: public MIT build `d270a7523af2743809f0f6f5566a2509aa4892e6509e2f2a5a35307edbf60834`; 23 Nov record `e6dcc8ca6ce79e1c189bb78c76fe0a670d58164792c4178c6b9d1b4438967fab`. Executable part (CBOR stripped), identical for both: `26450573a4db958c46f28a157e9e3b1da63f3413848d9368f431b73d84c8d2b8` |
| Toolchain | Foundry 1.8.3 (forge/anvil/cast); Python 3.9 standard library (also verified with 3.12 and 3.14) |
| Execution | local anvil devnet (revm), `--hardfork cancun --gas-limit 32000000`. Robinhood Chain (Arbitrum Nitro) was used only read-only (§6) |

## 4. Methods: the differential harness (`code/py/diff_test.py`, unmodified apart from path sanitising)
The oracle is the unmodified repository code, wrapped by `code/py/codec.py`:
- `engine.evaluate` and `engine.regime_of`;
- `memory.Episodic.retrieve`;
- `evolve.mutate`/`research_mutate`;
- `learning.rpe_update`.

Each case is encoded as a flat `int256[]`, executed with `eth_call evaluate(x)` and compared with
`codec.reference(...)`.

**Seeds.**
- Main generator: `random.Random(20261123)`.
- Genome population, 49 genomes: c0 default, plus 24 chained `evolve.mutate(g, "poc:perf:i")`, plus 24
  `evolve.research_mutate(base, "poc:res:i")`.
- Learned weights: `random.Random(genome_index)` with 0–40 `rpe_update` steps.
- Veto check: `random.Random(99)`. Gas benchmark: `random.Random(7)`.

| Suite | Cases | How generated | Context origin |
|---|---:|---|---|
| real_replay | 3,239 | every captured c0 context from a ~25 h replay (10–11 Nov 2026) of a **local copy** of a past observation DB, with the replay-learned c0 weights | real (withheld; part B) |
| real_x_evolved | 19,600 | 400 sampled real contexts × 49 genomes with RPE-learned weights | real (B) |
| synthetic_representative | 6,000 | `rep_ctx`: realistic signal ranges, votes all/none/partial (0.6/0.3/0.1), memory ± | synthetic (A) |
| adversarial_inputs | 6,000 | `adv_ctx`: ±2^62, negatives, threshold neighbours, schema-violating vote scores (−10^12…10^12), `k ≤ 0`, `neff` at 2·PPM ± 1, missing signals | synthetic (A) |
| threshold_boundaries | 3,000 | real contexts nudged to age 4/5/6, grad 299/300/6999–8001, regime edges, salience ties | real (B) |
| exact_thresholds | 4,000 | one genome gate set *equal* (or ±1) to the quantity it gates (`>=` vs `>`) | 1,867 real (B) / 2,133 synthetic (A) |
| fuzzed_genomes | 5,000 | `iters` 1–4, `top_k` 2–5, random leak/carry/weights/decay/regime; 40% "quiet market" contexts to force early convergence (2,227 with `iters` < 4; 332 converge early) | 1,463 real (B) / 3,537 synthetic (A) |
| memory_retrieval | 400 | 0–128 episodes, shuffled order, duplicate vectors (distance ties), `closed_ts` independent of observation order and equal to the query time | synthetic (A) |
| **Total** | **47,239** | | 29,169 real (B) / 18,070 synthetic (A: 17,670 decision + 400 memory) |

**Compared outputs: 42 always, plus 2 conditional.** The fields are the slots of `codec.reference` (`codec.CMP` = slots
0–8 and 11–43):
- final pre-gate action (0) and reason (1);
- Go (2), No-Go (3), threat (4), attention (5), plan (6) and sensory drive (7);
- votes-present flag (8);
- size % (11);
- iterations (12) and converged flag (13);
- polarity (14), inference status (15) and strength (16);
- routed channel order (17–21);
- the 9 node activations (22–30);
- the 8 threat components (31–38);
- regime (39);
- post-off-regime-gate action (40) and reason (41);
- hippocampal drive (42) and cerebellum drive (43).

The two conditional fields, combined score (9) and spread (10), are compared when votes are present. The 400
retrieval cases compare n, mean return, n_eff, n_own, n_base and the ordered episode ids.

**Other study checks (23 Nov):**
- veto-only guard: `code/py/veto_check.py`, 3,239 real + 4,000 synthetic;
- input domain: `code/py/domain_check.py`. Each signal is raised to 2^e until the EVM's checked arithmetic reverts.
  Reverts first occur at 2^224 (vote score), 2^232 (bps shares) and 2^248–2^252 (others). Real inputs are < 2^20;
- study mutation check: `code/scripts/mutation_check.sh`, quick suite, 10 planted bugs. It needs the withheld
  contexts;
- gas: `code/py/gas_bench.py`.

## 5. Results (from `evidence/original-2026-11-23/results/`; reproduced privately on 6 Dec 2026)
| Suite | n | match | mismatch | revert | enter decisions |
|---|---:|---:|---:|---:|---:|
| real_replay | 3,239 | 3,239 | 0 | 0 | 2 |
| real_x_evolved | 19,600 | 19,600 | 0 | 0 | 141 |
| synthetic_representative | 6,000 | 6,000 | 0 | 0 | 50 |
| adversarial_inputs | 6,000 | 6,000 | 0 | 0 | 90 |
| threshold_boundaries | 3,000 | 3,000 | 0 | 0 | 32 |
| exact_thresholds | 4,000 | 4,000 | 0 | 0 | 49 |
| fuzzed_genomes | 5,000 | 5,000 | 0 | 0 | 41 |
| memory_retrieval | 400 | 400 | 0 | 0 | — |
| **Total** | **47,239** | **47,239** | **0** | **0** | 405 |

**Study mutation check** (`results/mutants/summary.tsv`; detections in the quick suite):

| Mutant | Detections |
|---|---:|
| noisy_or_unsorted | 2,763 |
| route_tie_prefers_later_channel | 238 |
| hippo_threshold_off_by_one | 752 |
| shunting_inhibition_removed | 8,571 |
| acc_gate_strict | 28 |
| settle_no_early_exit | 50 |
| settle_ignores_iter_cap | 393 |
| lookahead_ts_off_by_one | 3 |
| memory_tie_break_dropped | 3 |
| fdiv_to_trunc_in_sensory | 0 |

The internal report printed 2,623 / 726 / 7,799 for three of these mutants. Those figures come from an earlier,
smaller suite (ERRATA E1). The `fdiv_to_trunc_in_sensory` mutant is semantically equivalent: the sum differs only when
it is negative, and the result is clamped to [0, PPM].

**Gas** (`results/gas/gas.json`; local anvil `eth_estimateGas`; part B):

| Call | Median | p95 | Max | n |
|---|---:|---:|---:|---:|
| `evaluateTx`, real c0 | 281,843 | 284,323 | 286,536 | 400 |
| `evaluateTx`, 49 genomes | 282,427 | 293,173 | 295,634 | 490 |
| `evaluateTx`, worst case (24 edges, 4 iterations) | 393,632 | 395,451 | 396,927 | 50 |
| `evaluateCommitted` | 284,896 | 287,441 | 289,144 | 90 |
| `evaluate` view (unpaid) | 272,049 | 274,751 | 276,297 | 100 |
| `vetoOnlyTx` | 78,303 | 80,716 | 85,001 | 200 |

The internal report's local gas figures are exactly 353 lower. They were measured before the final 2-line contract
edit (ERRATA E2).
- Intrinsic and calldata cost is about 41,700 gas (3,972 calldata bytes, about 401 of them nonzero).
- Deployment takes 3,003,481 gas.
- `retrieveTx` costs 145,868 / 538,707 / 1,788,195 / 2,969,458 / 4,540,477 gas for 16 / 64 / 256 / 512 / 1,024
  episodes. The 1,024-episode case needs 492,100 B of calldata, which likely exceeds common transaction-size limits
  (not tested).

**Negative and limiting results.**
- Only 2 of 3,239 c0 real decisions were *enter*, so the enter paths come mostly from evolved, synthetic or fuzzed
  cases. The public synthetic fixtures contain 193 post-gate and 341 pre-gate enter decisions (§8.1).
- On-chain per-decision inference was judged not worth its cost: it adds no input assurance and would leak the
  strategy.
- The paper's Proof-of-Improvement mechanism was judged statistically weaker than AlphaMorph's existing promotion
  gates.

## 6. Robinhood Chain node comparison (part B: reported from record, not re-executed)
`gas_bench.py` (verbatim) recorded the following in `results/gas/gas.json` → `robinhood_readonly`:
- chain id 4663, block 121,732,896;
- `eth_gasPrice` 20,460,000 wei;
- `eth_call` outputs equal to Python on **60/60** real-replay contexts (the 42 `CMP` fields), with no errors;
- 15 `eth_estimateGas` calls for `evaluateTx`: median 285,576 and max 288,944 gas. Local anvil on the same inputs gave
  a median of 282,169.

How the calls were made:
- The method was read-only JSON-RPC with a state override that places the runtime bytecode at
  `0x00000000000000000000000000000000a1fa0001`, called from `0x…c0ffe`. No key was used and no transaction was signed.
- The endpoint was the public keyless RPC `https://rpc.mainnet.chain.robinhood.com`.
- The internal report quotes an earlier query run (block 121,718,849, 0.020714 gwei; ERRATA E3).
- The bytecode used was the 23 Nov record. The MIT copy has the same executable code.
- No chain node was contacted for this package.

The address `0x5FbDB2315678afecb367f032d93F642f64180aa3` and tx `0xc72f…7e7d` in `results/deploy.json` are the
deterministic **local anvil** deployment (dev account #0, nonce 0). They are not a public-chain deployment.

## 7. What stays off-chain (unverified inputs)
| Input | Status |
|---|---|
| Market signals (12 ints + creator tier) | supplied by AlphaMorph's indexer; could be committed, not proven |
| LLM specialist votes (3 scores, veto, size) | non-deterministic external inference; could be attested only |
| Memory summary / episodes | derived from simulated **paper** trades; not chain facts |
| prev Go/No-Go, dopamine EMA, friction EMA | per-candidate state; needs a hash-chained state transition |
| Genome and learned weights | could be hash-committed (`evaluateCommitted`); who may commit is a governance question |
| Selection/ordering of submitted decisions | operator-controlled; cherry-picking is undetectable without a complete committed stream |

## 8. Public test vectors and how to check them (part A)
`vectors/` was exported on 6 Dec 2026 by `code/tools/export_vectors.py`. That script wraps the unmodified harness and
records every input `x` and contract output `out`. The export is a re-execution of the original suites, not new
cases.
- `vectors_synthetic.jsonl.gz`: all 17,670 synthetic-origin decision cases, as full `genome`, `weights`, `ctx`, `x`
  and `out`.
- `vectors_memory.jsonl.gz`: all 400 retrieval cases.
- `vectors_real_digest.json`: count (29,169) and the digest of the withheld real-origin cases (§0).

### 8.1 Coverage of the public fixtures
`code/tools/fixture_coverage.py`; stored output `evidence/fixture-coverage-2026-12-06.json`.

**Decision fixtures (17,670 cases):**
- all **11 reason codes** that occur in the full study, including risk and threat veto, ACC conflict, the
  sensory-only paths and off-regime;
- 193 post-gate and 341 pre-gate **enter** decisions;
- all **333 early exits** of the study (`iters_used < iters`), and 1,141 genomes with `iters < 4`;
- **boundary cases:**
  - age 4/5/6: 362/474/492 cases;
  - `neff` exactly 2·PPM: 991, and ±1: 1,994;
  - gradient thresholds: 1,092;
  - hot-trade boundary: 929;
- **exact gate equalities** (`>=` vs `>`) for all 8 gates;
- 5,273 cases with inputs of magnitude ≥ 2^62 − 1;
- 2,265 cases with schema-violating vote scores.

**Memory fixtures (400 cases):** 129 with duplicate episode vectors (distance ties), 99 with `closed_ts == query_ts`,
15 with `closed_obs == query_obs`, and mixed own/baseline pools.

**Disclosure scan** (`evidence/disclosure-scan-2026-12-06.json`, aggregate counts from a private comparison against
the withheld file). It found:
- 0 addresses and 0 timestamp-like values;
- 0 signal sets equal to a real context;
- 0 uses of the 2 non-default replay-learned weight sets.

### 8.2 One-command public check (local only, about 15–60 s)
From a checkout of the research repository that contains this folder, run:

    PY=python3 bash experiments/E15_onchain_circuit_equivalence/code/scripts/verify_public.sh

The script runs these steps:
1. Rebuilds the contract and confirms the runtime and creation bytecode are identical to
   `code/build/AlphaCircuit.artifact.json`.
   - 1b. Confirms that the public source differs from the byte-exact record only in the SPDX line, and that the
     executable runtime bytecode equals the 23 Nov study artifact's.
2. Checks all 17,670 synthetic vectors against the public Python reference.
3. Re-executes all 17,670 decision vectors and 400 retrieval vectors on a local anvil.
4. Checks the vector file digests.
5. Runs the **supplementary public checks** (`code/tools/public_supplementary.py`). These were added on 6 Dec 2026 and
   are not part of the 47,239:
   - the veto-only guard on its 4,000 synthetic cases, regenerated exactly as `veto_check.py` does;
   - the domain/overflow procedure on a synthetic base case. Its first-revert exponents equal the study's for all
     16 inputs.

Setting `FOUNDRY_OFFLINE=true` requires solc 0.8.28 to be installed already; without it, forge downloads it.

**Without Foundry** (Python side only):

    python3 experiments/E15_onchain_circuit_equivalence/code/tools/verify_vectors.py experiments/E15_onchain_circuit_equivalence/vectors
    python3 experiments/E15_onchain_circuit_equivalence/code/tools/fixture_coverage.py experiments/E15_onchain_circuit_equivalence

### 8.3 Mutation control (`code/scripts/mutation_control.sh`, added 6 Dec 2026)
It applies 9 named mutations (`code/tools/mutations.json`), each in a different code region:
- amygdala age comparison (line 150);
- ACC gate;
- hippocampal `neff` threshold;
- settle iteration cap;
- thalamic tie-break;
- noisy-or ordering;
- retrieval no-look-ahead;
- retrieval tie-break;
- one known-equivalent sensory floor-division mutant, kept as a negative control.

For each mutation the script:
1. asserts that `code/src/AlphaCircuit.sol` is a regular file with the expected sha256;
2. applies the mutation (the exact string must occur once) and requires the hash to change;
3. rebuilds cleanly and requires the bytecode to change;
4. requires `verify_public.sh` to fail. This is **"detects modified bytecode"**;
5. deploys the mutant next to the original on a local anvil and runs **targeted inputs that reach the mutated
   comparison** on both, and on the Python reference. For example, the age mutation is driven with `age_blocks == 5`.
   This is **"detects changed computational behaviour"**: the original must match Python on every targeted input and
   the mutant must diverge on at least one. The script also re-executes all public vectors on the mutant;
6. restores the file and verifies its hash.

At the end it requires `verify_public.sh` to pass again. Results of the final clean-environment run:
`evidence/final-clean-run-2026-12-06/`.

### 8.4 Full harness (part B; needs withheld data)
The full harness (47,239 cases, veto, domain, local gas and the 10 study mutants) needs the real-replay context file
at `code/data/real_ctx.json`. **That file is not included.** With it, run `bash code/scripts/run_all.sh`. Leave `RH_RPC`
unset: setting it makes the script query Robinhood Chain read-only. `code/py/capture_real.py` documents how contexts
were captured. It cannot run from the public release, because it needs a private benchmark module and observation DB.

## 9. Limitations
- **Tested-case equivalence only. It is not a formal proof.** No symbolic or formal method was attempted.
  - The convergence boundary `moved == 1000` is never hit by any test; it is covered by code review only.
  - Circuit messages and per-edge contributions are not compared.
  - Overflow checks vary one variable at a time.
- Real-input coverage comes from one ~25 h replay window, with c0 only in `real_replay`. Those inputs are withheld
  (part B).
- The Robinhood checks are 60 `eth_call`s and 15 gas estimates, from the record. Transaction-size limits, sequencer
  inclusion and real receipts are untested.
- The USD figures are modelled from one moment's gas price and ETH price (§2.1). They are not fees.
- The harness was extended after review: the fuzzed-genome quiet-market branch and mutants 7–9. **The final contract
  revision (the genome-bounds `require`) postdates the November 23 review** (REVIEW-PROVENANCE.md).
- Not audited. `setCommit` is unprotected. **Do not deploy.**

## 10. Review provenance (summary; see REVIEW-PROVENANCE.md)
- **Who and when:** one internal AI reviewer agent, run by the project, did a read-only review on 23 Nov 2026
  (22:18–22:42). It was the same model (`claude-opus-5-5`) and vendor (Anthropic) as the authoring agent.
- **What it reviewed:** the contract version **before** the final 2-line edit at 22:42:59.
- **What it found:** it confirmed bit-exactness for genomes that `validate_genome` accepts and for schema-valid integer
  votes. It narrowed the original "all inputs" wording and found coverage gaps that were then fixed.
- **What has not happened:** no external, independent or human review, and no independent reproduction. A separate internally commissioned cross-vendor AI review examined the release candidate on December 6, 2026. Its verdict was CHANGES_REQUIRED. Its three wording findings were addressed; this was not external peer review, an audit, or independent reproduction. No contract, build, fixtures, or historical records changed in response.

## 11. Errata, licence and files
- **Errata:** ERRATA.md. It is additive: mutant counts, the 353-gas offset, the Robinhood block and gas price, the
  modelled $0.01, the reviewer model, the invalid first mutation step and the relicensing.
- **Licence:** LICENSE-NOTES.md and `code/LICENSE-MIT`.
- **Path changes:** PUBLIC-CHANGES.diff records the path-sanitising changes made to four study scripts.
- **Reference paper:** the paper that motivated the study (Alhaidari, Palanisamy, Krishnamurthy, AFT 2025, LIPIcs 354,
  35:1–35:27, doi:10.4230/LIPIcs.AFT.2025.35, CC-BY 4.0) is cited, not redistributed.
- **Integrity:** `SHA256SUMS` lists every file.
