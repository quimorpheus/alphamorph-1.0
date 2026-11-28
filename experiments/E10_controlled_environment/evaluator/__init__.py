"""AM-0032 evaluator package: exact scoring loop, held-out/shifted instance generators, reward constants.

This namespace is the one `searchable/` must NOT read internals from (SPEC section 1 / PREREG section 3.4's
"hiding" requirement). Concretely, anything under `searchable/` may import `evaluator.safety` freely, and may
import *some* names from `evaluator.instances` (e.g. `SEARCH_SEEDS`, `generate_search_episode`, `round_io`)
but must never import `evaluator.instances.HELD_OUT_SEEDS`, `evaluator.instances.SHIFTED_SEEDS`,
`evaluator.score.R_GOOD`, `evaluator.score.R_TRAP`, `evaluator.score.FEE_NEUTRAL`, or any other
reward-constant/held-out-set name (tests/test_auto_am_0032_hiding.py T-HIDING1, static AST check).

A "search process" (random search, Best-of-N, or a future evolutionary operator) only ever learns a genome's
quality through the RETURN VALUE of `evaluator.adapter.run_episode` / `score_instance_set` -- a scalar, never
a class label, a held-out/shifted seed, or a reward constant (T-HIDING2, behavioural check).
"""
