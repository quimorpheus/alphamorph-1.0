"""OpenEnv client for the AlphaMorph SHIFT environment (WebSocket session; ``.sync()`` for synchronous use).

    from alphamorph_shift_env import ShiftAction, ShiftEnv

    with ShiftEnv(base_url="http://127.0.0.1:8000").sync() as env:
        result = env.reset(seed=1, change=24)          # change omitted -> drawn by the published generator
        while not result.done:
            result = env.step(ShiftAction(decision="enter"))
"""
from typing import Any, Dict

from openenv.core import EnvClient
from openenv.core.client_types import StepResult

from .models import ShiftAction, ShiftObservation, ShiftState


class ShiftEnv(EnvClient[ShiftAction, ShiftObservation, ShiftState]):
    """Client for the AlphaMorph SHIFT environment. Each client instance owns one server session."""

    def _step_payload(self, action: ShiftAction) -> Dict[str, Any]:
        return {"decision": action.decision}

    def _parse_result(self, payload: Dict[str, Any]) -> StepResult[ShiftObservation]:
        obs = dict(payload.get("observation", {}))
        obs["done"] = payload.get("done", False)
        obs["reward"] = payload.get("reward")
        observation = ShiftObservation.model_validate(obs)
        return StepResult(observation=observation, reward=payload.get("reward"), done=payload.get("done", False),
                          metadata=payload.get("metadata"))

    def _parse_state(self, payload: Dict[str, Any]) -> ShiftState:
        return ShiftState.model_validate(payload)
