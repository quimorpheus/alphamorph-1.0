# AM-0054 fair-comparison audit (pre-freeze, Founder point 3, 28 Nov)

Evidence: source at this commit, `tests/test_auto_am_0054_cb1.py` TestFairness + TestGateway + TestDecide, and the
design-key rehearsal `probe/rehearsal_rev3/` (R = 1, n_search 16; numbers below are scale illustrations, not results).

## 1. Comparable search budgets
* Every searched arm (EVO_ARCH, EVO_FIXED, RANDOM, BEST_OF_N, C_TUNED, C_CACHE_TUNED, C_EVO, C_CACHE_EVO) gets
  B = 384 DISTINCT scored candidates (root included), the same SEARCH keys, the same SELECT keys, the same champion
  rule (best SELECT score among the top-5 by SEARCH fitness) and R = 12 runs. The evolutionary routers C_EVO /
  C_CACHE_EVO use the same (μ+λ) = (8+16) scheme as EVO_ARCH. [acra._job, CArm; test_equal_scored_candidate_budget_…]
* Rehearsal check, per arm-run: evaluated 384 and SELECT evaluations 5 for all 8 arms; scored episodes 19,152 each.
* Equal scored candidates are NOT equal compute and this is reported, not hidden (H7):

| arm | proposals | duplicates | safety rejections | CPU-s | search inference cu (simulated) |
|---|---|---|---|---|---|
| EVO_ARCH | 415 | 30 | 1 | 192.0 | 24,951,691 |
| EVO_FIXED | 420 | 24 | 12 | 158.9 | 24,900,640 |
| RANDOM | 390 | 0 | 6 | 107.3 | 10,135,564 |
| BEST_OF_N | 996 | 608 | 4 | 155.7 | 26,412,863 |
| C_TUNED | 384 | 0 | 0 | 12.5 | 16,009,488 |
| C_CACHE_TUNED | 384 | 0 | 0 | 14.9 | 11,461,459 |
| C_EVO | 442 | 58 | 0 | 14.4 | 24,952,962 |
| C_CACHE_EVO | 417 | 33 | 0 | 25.8 | 22,589,248 |

  The router arms are ~10x cheaper in CPU per candidate; EVO_ARCH's simulated search spend is comparable to C_EVO's.
  Consequence fixed in advance: the study makes no "evolution wins after search cost" claim; H7 reports a break-even
  scale only, and a router tie or win at ~10x lower search CPU counts against the economic case.
* Only engine arms face safety admission (rejections do not consume budget, they are counted); routers have no
  safety-relevant genes. Neither side gets extra candidates from this.

## 2. Overhead charged to every policy (inference-time cost)
* One gateway (`cb1/env.Gateway`), identical prices, for every policy, reference and baseline. Charged: controller
  2 cu per decision call (every policy class makes ≥ 1 per task: test_every_policy_class_pays_the_controller),
  memory 1 cu per requested neighbour (capacity, not hits), each specialist call at its quote, failed calls
  price // 4, refused calls nothing. Unspent budget is worth nothing. Budget can never be exceeded (BudgetError;
  randomized-policy test across all shift laws).
* Rehearsal TRIAGE per-episode means (illustration): controller cu EVO_ARCH 133, C_EVO 144, C_CACHE_EVO 122, D 118,
  B 158; memory cu EVO_ARCH 192, C_CACHE_EVO 23, D 125, C_EVO 0. The engine's memory reads are paid in full.
* Search / training cost is reported separately from inference cost (manifest cpu_sec_by_arm, episodes_scored,
  search_inference_cu; decision H7) and never enters the inference-time score. search_inference_cu meters the
  simulated spend of the scored candidates' episodes only; it excludes the normalising reference runs, the shared
  fixed-baseline evaluations and coordinator overhead (those appear only in the external cgroup CPU of each stage).
  It is not a monetary ledger of real training spend.

## 3. Abstention or low quality cannot create a false efficiency gain
* Reward per task: correct commit +V, wrong commit −V, abstain 0. Abstain-all scores exactly 0 (gate G1, test).
  The score is normalised by the reference on the same episodes, so not spending earns nothing.
* Committing indiscriminately is penalised: AlwaysEnter and RandomAction ≤ 0.10 of the reference (gate G4, test).
* Illustration of why this matters (rehearsal TRIAGE): D_ENGINE_DEFAULT is nearly abstaining — 1.85 successes and 20
  missed good tasks per episode while spending 1,387 cu; its normalised score is ≈ 0.08. Low spending would not have
  helped it either.
* "More completed tasks" needs THROUGHPUT: LB95(Δ successes) > 0 AND UB95(Δ wrong commits) ≤ 0 versus the
  SELECT-chosen best non-searched baseline. A policy that completes more tasks by committing more wrong ones fails it.
* "Reduced spending" (C1) is descriptive and only reported if cu per VERIFIED success is lower than both D and the
  comparator AND net value is not lower by more than 0.02 (written safeguard, test at −0.021 / −0.02 / −0.019).
* Missed opportunities and unnecessary abstentions are reported per policy × scenario (missed_good, enters).
* Comparator identities (best simple heuristic, best non-searched baseline, best router) are chosen on SELECT keys at
  search time, never on FINAL, and re-validated before the opening.

## 4. Limits of fairness (stated, not fixed)
* The engine is price-blind by construction (faithful to production); routers see quotes. A router win therefore
  says the current circuit interface + its evolvable genes lose to a priced router, not that evolution cannot win.
* Router families are two hand-written cascades; "strongest conventional router" means the best of these four
  searched router arms, not the strongest router that could exist.
