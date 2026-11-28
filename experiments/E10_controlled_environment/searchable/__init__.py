"""AM-0032 searchable package: the ONLY things a "search process" (random search, Best-of-N, or a future
evolutionary operator) may import. Exposes genome generators and the SEARCH instance generator -- nothing
from `evaluator.instances.HELD_OUT_SEEDS`/`SHIFTED_SEEDS`, nothing from `evaluator.score`'s reward constants,
and no per-round ground-truth class label (SPEC section 1, "hiding the evaluator", tests
`tests/test_auto_am_0032_hiding.py`).
"""
__all__ = ["random_genome_candidate", "mutate_candidate", "search_episode_io", "SEARCH_SEEDS", "SEARCH_MINI"]

from .genomes import random_genome_candidate, mutate_candidate
from .search_set import search_episode_io, SEARCH_SEEDS, SEARCH_MINI
