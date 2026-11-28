> Redacted for publication: non-normative comments/docs only; original sha256 f5fdb3440f41f1b39ce5e760c9ff5b050691cea0111e5032c0545ac4a10774b6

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
G-RETRY-BUDGET (neither control arm dropped a retry-exhausted slot; a dropped slot is a named run failure per PREREG section 5, not a silently-accepted smaller budget): False
G-DET (render() identical across two calls on the same computed report): True
G-COST (measured ms/episode <= 50ms bound, single measurement reused for gate/report/perf.json): True
G-HIDING (T-HIDING1/2, static + behavioural) and G-SCOPE (a scope-check script) are computed by separate tooling outside suite.py; see the note appended below.

## 7. Cost (perf.json, VERIFIED measurement; NOT part of the hashed report)

measured 3.929 ms/episode over 200 episodes at n_rounds=60 (acceptance bound: <= 50 ms/episode); this is the SAME single measurement used for the G-COST gate above and perf.json (QA round 1 Q4 fix: timing is measured exactly once per run, never twice with differing results).

## 8. SI-0 own verdict (gates it can compute itself)

Primary verdict word: RETRY_BUDGET_EXHAUSTED  (named: G_RETRY_BUDGET)
G-COST is now part of this verdict (PREREG section 8 row 6): failing it ALONE (all other gates pass) renders ENVIRONMENT_DELIVERED_COST_OVER_BUDGET, not a hard failure of SI-0's acceptance (PREREG section 8).

## 9. Limits (PROPOSED reading; see PREREG section 9 for the full list)

- Author circularity: the task family was designed and is judged by the same lineage (design and build by AI agents of the same project); independent review is required.
- The hidden-from-search property (G-HIDING) is a static-analysis + behavioural-serialization test, not a cryptographic or sandboxed guarantee (PREREG 9.5).
- Tests passing is not evidence of improved decision quality.

## 10. QA round 2 (Q3) disposition: this run's own verdict is RETRY_BUDGET_EXHAUSTED, not ENVIRONMENT_DELIVERED

Independent review round 2 found that `suite.py` caught `SafetyFloorExhausted` for a dropped slot
(section 4 above: RANDOM_SEARCH dropped slot 106 and 145 of budget 256; BEST_OF_N dropped slot 232) and
still rendered `ENVIRONMENT_DELIVERED`, even though PREREG section 5 states "else the run FAILS with a
named error" for a slot that exhausts its retries. The data-level bookkeeping was already correct per
PREREG's OTHER clause in the same sentence ("never silently dropped from the budget count -- a dropped
slot after exhausting retries still counts against B and is reported"): `dropped_slots`/`n_evaluated` in
section 4 above are unchanged by this fix and remain a true record of what the REGISTERED run actually did
(254/256 and 255/256 distinct genomes scored). What was missing was the VERDICT WORD: a new gate
`G-RETRY-BUDGET` (section 6) is now False whenever either control arm dropped a slot, and `verdict_of`
(suite.py) now renders `RETRY_BUDGET_EXHAUSTED` in that case, checked immediately after G-SAFETY and before
G-NEG/G-COST, matching where PREREG section 5's text sits relative to section 3.4's negative control. This
run (base_rev 9fa85d3, same code path that produced `run1_original/` and `run2_original/` before this fix,
re-executed only to pick up the new gate/verdict computation, NOT to re-tune MAX_RETRIES, replace a dropped
slot with a fresh draw, or change any frozen seed/mixture/reward/budget/safety-cap number) therefore reports
its own primary verdict as `RETRY_BUDGET_EXHAUSTED`, NOT `ENVIRONMENT_DELIVERED`. The prior two runs are
preserved verbatim at `run1_original/` (pre-Q1-Q4-fix numbers) and `run2_original/` (post-Q1-Q4-fix,
pre-Q3-fix numbers, the exact run reviewed in round 2) for provenance; this REPORT and `report.json`
now reflect the corrected gate/verdict computation over the SAME underlying scores (the diff between this
`report.json` and `run2_original/report.json` is exactly one new field, `gates.G_RETRY_BUDGET`; every other
number -- baseline, negative control, control-arm means, best indices, mutate probe, seed hash, cost -- is
byte-identical, confirming this is a verdict-logic fix, not a re-run of the substantive measurement).
Disposition note: SI-0's own acceptance (study AM-0032) is a TOOLING/FEATURE deliverable whose acceptance
criteria (admission caps enforced, held-out hidden, deterministic, environment exists and is exercisable) do
not require `ENVIRONMENT_DELIVERED` as the literal verdict word of one specific registered run; this study's
own harness correctly identifying and naming its own retry-budget shortfall (rather than silently reporting
a smaller, unequal budget as success) is the CORRECT and INTENDED behaviour the independent review asked
for. SI-1 (a follow-up study, not published) should treat budget=256 with a frozen 10-retry cap as a configuration that is EXPECTED
to occasionally need a larger retry cap, a smaller budget, or an explicit disposition for a partially-filled
control arm -- a decision for SI-1's own PREREG, not something SI-0 may decide unilaterally by retuning
MAX_RETRIES now.

