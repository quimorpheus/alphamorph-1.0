> Redacted for publication: non-normative comments/docs only; original sha256 139caf4519c0518b52af90e90fd7013b54cb4999fdd51b8ee59fd50fdcaea2d2

# AM-0041 Stage-1 audit: is the AM-0032 environment rewarding inaction? (independent re-check)

Written by the study author (an AI agent of the project), 26 Nov 2026. Read-only use of the registered AM-0032 code
(published as E10) and of the design of an unpublished earlier study that ran a first search comparison on it.
Nothing in either study is modified; the AM-0032 registered verdict stands (`RETRY_BUDGET_EXHAUSTED`). The earlier
study's results and verdict are not published and are not used as evidence here.

Probe: `probe/diagnose_am0032.py` (5,000 search-family episodes, 128,773 rounds).

## Finding D1 — CONFIRMED, and stronger than stated: the best causal policy in circuit-foraging-v1 is "abstain on every round"
* Code: `instances.generate_schedule` draws `good` and first-occurrence `trap_memory` rounds from the same functions
  (`_votes_favourable`, `_sig_base`). Empirical check: total-variation distance between their bucketed observation
  marginals 0.014 (sampling noise).
* Every other class is perfectly identifiable from observables: `neutral` (votes ~50), `trap_sensory`
  (whale_bps +8500), second occurrence of a `trap_memory` token (identical fingerprint; only traps repeat).
  Confusion matrix over 128,773 rounds: zero misclassifications of those three classes.
* The only round type with positive payoff (`good`) is observationally identical to first-sight `trap_memory`.
  P(good | ambiguous) = 0.34/0.51 = 0.667 (empirical 0.6665), EV(enter) = 0.667·120,000 − 0.333·400,000 =
  **−53,333 ppm** (empirical −53,398). Every identifiable class has EV ≤ 0.
* Therefore the Bayes-optimal causal policy enters nothing and scores **0**; always-enter scores −3.62M/episode,
  entering only the ambiguous rounds −0.60M/episode.
* Memory has **zero decision value** in v1: recall can only identify a repeat trap, which abstaining already avoids.
  The "memory scenario" cannot reward memory.
* The reported optimum (`n_good·R_GOOD`, ≈ 0.90M/episode) is unreachable by any causal policy, so "regret vs
  optimum" is dominated by an unachievable constant.

Corroboration from the registered AM-0032 run: its random-search winners score ≈ 0 (+600/−6,800), i.e. close to
the "do nothing" optimum. Any search comparison on circuit-foraging-v1 therefore measures how quickly a method
reaches abstention, not decision quality; this applies to the comparison of the unpublished earlier study.

## Finding D2 — budget/control-design defects in the earlier study's comparison design (confirmed)
* Realised budgets can be unequal across arms: a random-search slot can be dropped by AM-0032's 10-retry
  admission-cap generator (as in AM-0032's own registered run).
* RANDOM_SEARCH and BEST_OF_N were the same algorithm (best of N uniform random genomes by SEARCH score) with
  different seed prefixes, so the design had one non-adaptive control, not two.
* No fixed-architecture control, so even a positive H1 could not have separated architecture from parameters
  (that study's pre-registration states this limitation itself).
* Single search run per arm: search-process randomness was not part of the uncertainty.

## Consequence
The bottleneck is the objective/evaluator, not the number of mutations or generations. A new, separately versioned
task family is required (AM-0041 CF2), with an achievable reference denominator, positive value for correct
action, and separately testable scenarios in which memory, conflict resolution and adaptation each have strictly
positive decision value.
