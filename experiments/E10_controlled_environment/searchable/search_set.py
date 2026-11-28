"""AM-0032 searchable.search_set: re-exports ONLY the SEARCH generator (SPEC section 1) under names that do
not leak HELD_OUT_SEEDS / SHIFTED_SEEDS or any reward constant. A "search process" may call
`generate_search_schedule`/`SEARCH_SEEDS`/`SEARCH_MINI` from here and nothing else to build or score
candidates on the SEARCH instance set; it never sees the held-out or shifted ranges through this module.

This module DOES import `evaluator.instances` (to reuse the one round-construction implementation rather
than duplicating it) but only touches the SEARCH-scoped names (`SEARCH_SEEDS`, `SEARCH_MINI`,
`MIX_SEARCH_HELDOUT`, `generate_schedule`) -- never `HELD_OUT_SEEDS`, `SHIFTED_SEEDS`, or anything from
`evaluator.score` (T-HIDING1, static AST check on this exact file).
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_AM0032 = os.path.abspath(os.path.join(_HERE, ".."))
if _AM0032 not in sys.path:
    sys.path.insert(0, _AM0032)

from evaluator.instances import SEARCH_SEEDS, SEARCH_MINI, MIX_SEARCH_HELDOUT, N_ROUNDS_REGISTERED  # noqa: E402
from evaluator.instances import generate_schedule as _generate_schedule  # noqa: E402

__all__ = ["SEARCH_SEEDS", "SEARCH_MINI", "search_episode_io"]


def _generate_search_schedule(seed, n_rounds=N_ROUNDS_REGISTERED):
    """PRIVATE (QA round 1, Q1): the raw schedule carries evaluator ground-truth (`class_`), so it must
    NEVER be reachable through the public `searchable` namespace -- not even indirectly via a function that
    merely wraps `evaluator.instances.generate_schedule`. This helper exists ONLY so `search_episode_io`
    below can build its label-free view in one place; it is not exported in `__all__` and is not accessible
    as `search_set.generate_search_schedule` (the previously-public name QA round 1 Q1 found leaking labels
    is removed entirely, not merely hidden, so there is no public spelling left that returns `class_`)."""
    return _generate_schedule(seed, "search", MIX_SEARCH_HELDOUT, n_rounds)


def search_episode_io(seed, n_rounds=N_ROUNDS_REGISTERED):
    """Public, LABEL-FREE view of one SEARCH episode: a sorted (by round index) list of (round_index, votes,
    sig) tuples -- never a class label (T-HIDING2 behavioural check: round-tripping this through json.dumps
    must never contain 'trap_memory', 'trap_sensory', 'HELD_OUT' or 'SHIFTED'). Provided for a future search
    operator that wants raw observations rather than a genome-conditioned score. This is the ONLY public
    function in this module that touches schedule rows; it strips every field except (t, votes, sig)."""
    sched = _generate_search_schedule(seed, n_rounds)
    rows = [(rd["t"], rd["votes"], rd["sig"]) for rd in sched]
    rows.sort(key=lambda row: row[0])
    return rows
