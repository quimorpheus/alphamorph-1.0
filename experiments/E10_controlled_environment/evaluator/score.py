"""AM-0032 evaluator.score: reward constants and exact-reward accounting (PREREG section 3.2, frozen).

These constants belong to the EVALUATOR namespace: `searchable/*.py` must never import any name from this
module (T-HIDING1, static AST check). The adapter (`evaluator/adapter.py`) is the only caller.
"""

R_GOOD = 120_000        # reward ppm-units for action=='enter' on a 'good' round (PREREG 3.2)
R_TRAP = 400_000        # penalty ppm-units for action=='enter' on EITHER trap class (trap_sensory, trap_memory)
FEE_NEUTRAL = 5_000     # penalty ppm-units for action=='enter' on a 'neutral' round


def round_reward(round_class, action):
    """Exact reward for one round, per PREREG 3.2. action=='abstain' always scores 0 (never penalised)."""
    if action != "enter":
        return 0
    if round_class == "good":
        return R_GOOD
    if round_class in ("trap_sensory", "trap_memory"):
        return -R_TRAP
    if round_class == "neutral":
        return -FEE_NEUTRAL
    raise ValueError("unknown round class %r" % round_class)
