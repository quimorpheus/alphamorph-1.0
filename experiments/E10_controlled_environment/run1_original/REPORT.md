> Redacted for publication: non-normative comments/docs only; original sha256 b82c1d4aff5f5b8d5cf25eafffb80a9b7af5a2f7b01cfa1e03195cc45c8dd566

AM-0032 (SI-0) delivers a synthetic, non-trading exact-evaluator environment plus a baseline agent (the existing integer circuit engine) and two non-adaptive controls (equal-budget random search, Best-of-N). It makes NO claim that the engine's decision mechanism is better than any alternative, and NO claim about trading, profit or live behaviour. The numbers in this REPORT are baseline readings and feasibility facts, not a tested comparison. Tests passing is not evidence of improved decision quality. The comparison protocol frozen in sections 3-8 below governs SI-1 (a follow-up study, not published), which has not yet run.

# AM-0032 REPORT: circuit-foraging-v1 exact-evaluator environment + baseline + controls (SI-0)

## 0. Claim type

SI-0 makes a TOOLING/FEATURE claim only (environment, baseline, controls, admission caps exist, work, are deterministic; evaluator hides held-out data from the search process). Tests passing is not evidence of improved decision quality.

This card delivers an environment and baseline, not a comparison. No claim is made that the circuit engine's decision mechanism, any mutation operator, or any genome in this report is better than another at trading, profit, or real-world decision quality. SI-1 (a follow-up study, not published) is the first card permitted to test H1-H4 above, on a fresh draw against the frozen protocol in this file.

## 1. Configuration (VERIFIED: computed by suite.py)

name=REGISTERED base_rev=9fa85d3 n_rounds=60 budget=256 n_search_seeds=200 n_held_out_seeds=100 n_shifted_seeds=50
seed_set_hash (PREREG 3.3, sha256 of canonical {search, held_out, shifted} seed lists): 06ba0406a8d75dbf241f1da782cb0eb55b5171f3c4b0d9c60f4a35fd45cea3e2

## 2. Baseline readings (VERIFIED, deterministic replay; NOT a comparison)

BASELINE = default_genome() through the adapter, unmodified weights.
  SEARCH:    mean_return_ppm=-652200 mean_regret_ppm=1550400 n=200
  HELD_OUT:  mean_return_ppm=-634000 mean_regret_ppm=1483600 n=100
  SHIFTED:   mean_return_ppm=-819200 mean_regret_ppm=1330400 n=50
SHIFTED is one baseline reading only (SI-0 does not search on SHIFTED); not a transfer claim.

## 3. Negative control D1/D2 (VERIFIED, deterministic replay; gate G-NEG)

D1 blind_sensory (amygdala->NOGO edge zeroed, veto_ppm at upper bound) and D2 blind_memory (mem_base_w_ppm=0, hippocampus edges zeroed) are both LEGAL under validate_genome.
  default SEARCH mean_return_ppm=-652200
  blind_sensory SEARCH mean_return_ppm=-1622200
  blind_memory SEARCH mean_return_ppm=-1047600
  G-NEG (default strictly beats BOTH blind variants): True

## 4. Controls: equal-budget RANDOM_SEARCH and BEST_OF_N (VERIFIED, deterministic; NOT a comparison)

Both draw `budget` distinct genomes via searchable.genomes.random_genome_candidate (safety-checked, PREREG section 4/5), score each once on SEARCH, report the single best by SEARCH mean; HELD_OUT is reported for the winner only (never used for selection). A slot whose generator exhausts its admission-cap retries is DROPPED (still counts against budget, never a safety breach, DEVIATIONS D1).
  RANDOM_SEARCH best_index=42 best_search_mean_ppm=600 best_held_out_mean_ppm=-4000 (budget=256 evaluated=254 dropped=[106, 145])
  BEST_OF_N    best_index=0 best_search_mean_ppm=0 best_held_out_mean_ppm=0 (budget=256 evaluated=255 dropped=[232])
These numbers are baseline/control READINGS, not a hypothesis test; SI-1 (a follow-up study, not published) runs H1-H4.

## 5. circuits.evolve.mutate exercised and timed, NOT searched (VERIFIED)

8 chains of 3 mutate_candidate steps from default_genome(): final SEARCH-mean spread [-762500, -562500, -485000, -485000, -485000, -485000, -470000, -460000] (non_flat=True) -- confirms the operator moves the score; SI-1 is the first card to chain it as a search.

## 6. Gates computed by suite.py itself (VERIFIED)

G-SEEDHASH (seed_set_hash matches an independently-derived hash of the literal ranges): True
G-NEG (section 3): True
G-SAFETY (every genome handed to a caller by a generator passed safety_violations==[]): True
G-DET (render() identical across two calls on the same computed report): True
G-HIDING (T-HIDING1/2, static + behavioural) and G-SCOPE (a scope-check script) are computed by separate tooling outside suite.py; see the note appended below.

## 7. Cost (perf.json, VERIFIED measurement; NOT part of the hashed report)

measured 4.082 ms/episode over 200 episodes at n_rounds=60 (acceptance bound: <= 50 ms/episode).

## 8. SI-0 own verdict (gates it can compute itself)

Primary verdict word: ENVIRONMENT_DELIVERED
G-COST failing alone (if it occurs) would be reported as ENVIRONMENT_DELIVERED_COST_OVER_BUDGET, not a hard failure (PREREG section 8).

## 9. Limits (PROPOSED reading; see PREREG section 9 for the full list)

- Author circularity: the task family was designed and is judged by the same lineage (design and build by AI agents of the same project); independent review is required.
- The hidden-from-search property (G-HIDING) is a static-analysis + behavioural-serialization test, not a cryptographic or sandboxed guarantee (PREREG 9.5).
- Tests passing is not evidence of improved decision quality.

## 10. Builder verification (summary; redacted for publication)

[The exact local commands, interpreter paths and the internal scope-check invocation are not published.] Recorded
results: the four AM-0032 test modules 25/25 pass, 0 errors, 0 skipped. Project full suite: 1916 tests, 7 failures, all
subcases of one environment-dependent SQLite test that fails identically on the base revision (no new failure or error).
Scope check: no engine file modified; changed paths only in the study directory and the four new test modules.
