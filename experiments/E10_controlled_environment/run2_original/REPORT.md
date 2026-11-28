> Redacted for publication: non-normative comments/docs only; original sha256 62492ea42af825d94374534a06d3c51ea2461cb6902f8229d3ac5373bf8d62d9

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
  SEARCH:    mean_return_ppm=-556400 mean_regret_ppm=1454600 n=200
  HELD_OUT:  mean_return_ppm=-628000 mean_regret_ppm=1477600 n=100
  SHIFTED:   mean_return_ppm=-776000 mean_regret_ppm=1287200 n=50
SHIFTED is one baseline reading only (SI-0 does not search on SHIFTED); not a transfer claim.

## 3. Negative control D1/D2 (VERIFIED, deterministic replay; gate G-NEG)

D1 blind_sensory (amygdala->NOGO edge zeroed, veto_ppm at upper bound) and D2 blind_memory (mem_base_w_ppm=0, hippocampus edges zeroed) are both LEGAL under validate_genome.
  default SEARCH mean_return_ppm=-556400
  blind_sensory SEARCH mean_return_ppm=-1544400
  blind_memory SEARCH mean_return_ppm=-936800
  G-NEG (default strictly beats BOTH blind variants): True

## 4. Controls: equal-budget RANDOM_SEARCH and BEST_OF_N (VERIFIED, deterministic; NOT a comparison)

Both draw `budget` distinct genomes via searchable.genomes.random_genome_candidate (safety-checked, PREREG section 4/5), score each once on SEARCH, report the single best by SEARCH mean; HELD_OUT is reported for the winner only (never used for selection). A slot whose generator exhausts its admission-cap retries is DROPPED (still counts against budget, never a safety breach, DEVIATIONS D1). A slot that draws a genome byte-identical to one already scored in the same arm is a DUPLICATE (not re-scored, QA round 1 Q3 fix; PREREG section 4 budget counts DISTINCT genomes scored).
  RANDOM_SEARCH best_index=42 best_search_mean_ppm=600 best_held_out_mean_ppm=-6800 (budget=256 evaluated=254 dropped=[106, 145] duplicates=[])
  BEST_OF_N    best_index=230 best_search_mean_ppm=2400 best_held_out_mean_ppm=-7200 (budget=256 evaluated=255 dropped=[232] duplicates=[])
These numbers are baseline/control READINGS, not a hypothesis test; SI-1 (a follow-up study, not published) runs H1-H4.

## 5. circuits.evolve.mutate exercised and timed, NOT searched (VERIFIED)

8 chains of 3 mutate_candidate steps from default_genome(): final SEARCH-mean spread [-697500, -465000, -427500, -402500, -402500, -402500, -387500, -377500] (non_flat=True) -- confirms the operator moves the score; SI-1 is the first card to chain it as a search.

## 6. Gates computed by suite.py itself (VERIFIED)

G-SEEDHASH (seed_set_hash matches an independently-frozen literal copy of PREREG 3.3's ranges, not re-derived from the same live module constants being checked): True
G-NEG (section 3): True
G-SAFETY (every genome handed to a caller by a generator passed safety_violations==[]): True
G-DET (render() identical across two calls on the same computed report): True
G-COST (measured ms/episode <= 50ms bound, single measurement reused for gate/report/perf.json): True
G-HIDING (T-HIDING1/2, static + behavioural) and G-SCOPE (a scope-check script) are computed by separate tooling outside suite.py; see the note appended below.

## 7. Cost (perf.json, VERIFIED measurement; NOT part of the hashed report)

measured 3.834 ms/episode over 200 episodes at n_rounds=60 (acceptance bound: <= 50 ms/episode); this is the SAME single measurement used for the G-COST gate above and perf.json (QA round 1 Q4 fix: timing is measured exactly once per run, never twice with differing results).

## 8. SI-0 own verdict (gates it can compute itself)

Primary verdict word: ENVIRONMENT_DELIVERED
G-COST is now part of this verdict (PREREG section 8 row 6): failing it ALONE (all other gates pass) renders ENVIRONMENT_DELIVERED_COST_OVER_BUDGET, not a hard failure of SI-0's acceptance (PREREG section 8).

## 9. Limits (PROPOSED reading; see PREREG section 9 for the full list)

- Author circularity: the task family was designed and is judged by the same lineage (design and build by AI agents of the same project); independent review is required.
- The hidden-from-search property (G-HIDING) is a static-analysis + behavioural-serialization test, not a cryptographic or sandboxed guarantee (PREREG 9.5).
- Tests passing is not evidence of improved decision quality.

## 10. Builder verification: QA round 1 corrected run (VERIFIED: exact commands + results)

This is a CORRECTED registered run following independent review round 1 (Q1-Q4, see `DEVIATIONS.md` D5-D7). The
original registered run is preserved verbatim at `run1_original/` and is superseded by
the numbers above, which reflect the corrected harness (exact same-fingerprint delayed memory mechanism,
no public label leak, distinct-genome counting, independently-anchored G-SEEDHASH, G-COST included in the
verdict, single timing measurement). No seed range, mixture law, reward constant, budget or safety cap
changed; see DEVIATIONS.md for the full disclosure and disposition.

FINDING (schedule length, disclosed in DEVIATIONS D6, not a deviation from any frozen number): REGISTERED
episodes (n_tokens=22, n_rounds=60) realize roughly 22-30 rounds each, not 60 -- n_rounds is an upper CAP
(PREREG 3.1 truncates down, never pads up), and the untruncated schedule (22 tokens + however many
trap_memory repeats a seed's mixture draw produces) is almost always shorter than the n_rounds=60 cap. This
is a property of the already-frozen n_tokens/mem_delay/mixture numbers, not something this corrected run
changed.

[The exact local test command and interpreter path are not published.] Recorded result: the four AM-0032 test
modules 32/32 pass, 0 errors, 0 skipped (7 new regression tests for review round 1 Q1-Q4: `T5MemoryFingerprintDelay`,
`test_no_public_function_returns_raw_schedule_rows_with_class_labels`, `T4DistinctGenomeCounting`,
`T5GSeedhashIndependentOfLiveConstants`, `T6GCostInVerdict` x2, `T7SingleTimingMeasurementUsedEverywhere`).
