"""AlphaMorph SHIFT environment for OpenEnv.

The published AlphaMorph E11 CF2 SHIFT task (the task behind https://lab.alphamorph.si/shift/) exposed through the
OpenEnv reset/step/state interface, plus reference policies, an episode driver and an adaptation-report evaluator.
"""
from .client import ShiftEnv
from .models import (ENV_NAME, ENV_VERSION, REWARD_SCALE, Feedback, ShiftAction, ShiftObservation, ShiftResetRequest,
                     ShiftState, Signals, Votes)
from .scenario import Scenario

__version__ = ENV_VERSION

__all__ = [
    "ENV_NAME", "ENV_VERSION", "REWARD_SCALE", "Feedback", "Scenario", "ShiftAction", "ShiftEnv", "ShiftObservation",
    "ShiftResetRequest", "ShiftState", "Signals", "Votes", "__version__",
]
