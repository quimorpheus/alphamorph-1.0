"""AlphaMorph SHIFT environment: an OpenEnv adapter around the published E11 CF2 SHIFT task.

The adapter only sequences the published task: it generates the episode with the published generator
(``scenario.Scenario.generate`` -> ``cf2.tasks.generate``), shows the agent the published observation of the current
round, takes one action and applies the published reward rule of ``cf2.runner.run_episode``:

    r = label["pay"] if action == "enter" else 0          # feedback (the realised outcome) only after "enter"

Labels (source class, source id, reversal flags, payoffs) stay inside this object and are never serialised.
"""
from typing import Any, Optional
from uuid import uuid4

from openenv.core.env_server.interfaces import Environment
from openenv.core.env_server.types import EnvironmentMetadata

try:
    from ..models import (ENV_NAME, ENV_VERSION, REWARD_SCALE, Feedback, ShiftAction, ShiftObservation, ShiftState,
                          Signals, Votes)
    from ..scenario import scenario_from_reset
    from ..published import N_ROUNDS
except ImportError:   # pragma: no cover - server started from inside the package folder
    from alphamorph_shift_env.models import (ENV_NAME, ENV_VERSION, REWARD_SCALE, Feedback, ShiftAction,
                                             ShiftObservation, ShiftState, Signals, Votes)
    from alphamorph_shift_env.scenario import scenario_from_reset
    from alphamorph_shift_env.published import N_ROUNDS

ACTIONS = ("enter", "abstain")


class EpisodeError(RuntimeError):
    """Out-of-order use (step before reset, step after the episode ended). Messages carry no episode data."""


class ShiftEnvironment(Environment):
    SUPPORTS_CONCURRENT_SESSIONS: bool = True    # one instance per session; no shared mutable state

    def __init__(self):
        super().__init__()
        self._episode = None          # evaluator-side rounds {"obs", "label"}; never leaves this object
        self._t = 0
        self._done = False
        self._episode_id = None

    # ------------------------------------------------------------------ OpenEnv API
    def reset(self, seed: Optional[int] = None, episode_id: Optional[str] = None, change: Optional[int] = None,
              **kwargs: Any) -> ShiftObservation:
        if kwargs:
            raise ValueError("unsupported reset parameter(s): %s; supported: seed, change, episode_id"
                             % ", ".join(sorted(str(k) for k in kwargs)))
        if episode_id is not None and (not isinstance(episode_id, str) or len(episode_id) > 255):
            raise ValueError("episode_id must be a string of at most 255 characters")
        scenario = scenario_from_reset(seed=seed, change=change)    # validates; raises ScenarioError (ValueError)
        episode = scenario.generate()
        # commit only after the new episode exists: a rejected reset leaves the previous session state untouched
        self._episode = episode
        self._t = 0
        self._done = False
        self._episode_id = episode_id or str(uuid4())
        return self._observation(feedback=None, reward=None)

    def step(self, action: ShiftAction, timeout_s: Optional[float] = None, **kwargs: Any) -> ShiftObservation:
        if not isinstance(action, ShiftAction) or action.decision not in ACTIONS:
            raise ValueError("action must be ShiftAction(decision='enter'|'abstain')")
        if self._episode is None:
            raise EpisodeError("call reset() before step()")
        if self._done:
            raise EpisodeError("the episode is over; call reset() to start a new one")
        t = self._t
        rd = self._episode[t]
        a = action.decision
        r = rd["label"]["pay"] if a == "enter" else 0           # cf2.runner.run_episode reward rule
        fb = Feedback(t=t, decision=a, raw_reward=r, outcome_revealed=(a == "enter"))
        self._t = t + 1
        self._done = self._t >= len(self._episode)
        return self._observation(feedback=fb, reward=r / REWARD_SCALE)

    @property
    def state(self) -> ShiftState:
        return ShiftState(episode_id=self._episode_id, step_count=self._t, rounds_completed=self._t,
                          rounds_total=N_ROUNDS, done=self._done, started=self._episode is not None)

    def get_metadata(self) -> EnvironmentMetadata:
        return EnvironmentMetadata(
            name=ENV_NAME,
            description=("AlphaMorph SHIFT: 48 enter/abstain decisions over four recurring synthetic sources whose "
                         "quality reverses at an unannounced round (published E11 CF2 SHIFT task, bandit feedback)."),
            version=ENV_VERSION,
            author="AlphaMorph Research",
            documentation_url="https://github.com/quimorpheus/alphamorph-1.0",
        )

    # ------------------------------------------------------------------ internals
    def _observation(self, feedback, reward):
        if self._done:
            return ShiftObservation(done=True, reward=reward, feedback=feedback)
        obs = self._episode[self._t]["obs"]
        return ShiftObservation(t=obs["t"], votes=Votes.model_validate(obs["votes"]),
                                sig=Signals.model_validate(obs["sig"]), feedback=feedback, done=False,
                                reward=reward)
