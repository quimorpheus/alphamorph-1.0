"""Run one policy through the environment, via the OpenEnv client or in-process, and record what the agent saw.

The driver is the agent-side loop. It mirrors cf2.runner.run_episode exactly:
    observation -> policy.act -> env.step -> policy.feedback(obs, raw_reward) only if the policy entered -> next round
The run record holds only agent-side facts (decision, reward, whether an outcome was revealed, a hash of each
observation). Evaluator facts (change point, source ids, outcomes of skipped rounds) are added later by report.py.
"""
import time

from openenv.core.client_types import StepResult

from .models import ENV_VERSION, ShiftAction
from .published import SCENARIO, SOURCE, TASK_VERSION, canon, public_law_params, sha256_hex
from .scenario import Scenario
from .server.shift_environment import ShiftEnvironment

RUN_SCHEMA = "alphamorph-shift-openenv-run/1"


class InProcessEnv:
    """Same reset/step/state surface as the synchronous OpenEnv client, without a server (fast local runs, tests)."""

    def __init__(self):
        self._env = ShiftEnvironment()

    def reset(self, **kwargs):
        o = self._env.reset(**kwargs)
        return StepResult(observation=o, reward=o.reward, done=o.done)

    def step(self, action):
        o = self._env.step(action)
        return StepResult(observation=o, reward=o.reward, done=o.done)

    def state(self):
        return self._env.state

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def observation_digest(obs):
    """sha256 of the canonical JSON of a published observation (lets the evaluator verify what the agent saw)."""
    return sha256_hex(canon(obs).encode())


def _as_scenario(s):
    if isinstance(s, Scenario):
        return s
    if isinstance(s, dict):
        return Scenario(seed=s["seed"], change=s.get("change"))
    raise TypeError("scenario must be a Scenario or {'seed': .., 'change': ..}")


def run_episode(env, policy, scenario, policy_id=None, record_reasons=True):
    """Play one episode. ``env`` = ``ShiftEnv(...).sync()`` or ``InProcessEnv()``; ``policy`` has the published
    interface (reset/act/feedback). Returns the run record (JSON-serialisable)."""
    sc = _as_scenario(scenario)
    t0 = time.perf_counter()
    kwargs = {"seed": sc.seed}
    if sc.change is not None:
        kwargs["change"] = sc.change
    res = env.reset(**kwargs)
    policy.reset(SCENARIO, public_law_params())
    rounds = []
    while not res.done:
        o = res.observation
        obs = o.published_obs()
        obs_hash = observation_digest(obs)
        a = policy.act(obs)
        if a not in ("enter", "abstain"):
            raise ValueError("policy returned an illegal action %r" % (a,))
        res = env.step(ShiftAction(decision=a))
        fb = res.observation.feedback
        if fb is None or fb.t != obs["t"] or fb.decision != a:
            raise RuntimeError("environment feedback does not match the decision just taken")
        if fb.outcome_revealed:
            policy.feedback(obs, fb.raw_reward)
        row = {"t": obs["t"], "decision": a, "raw_reward": fb.raw_reward, "reward": res.reward,
               "outcome_revealed": fb.outcome_revealed, "obs_sha256": obs_hash}
        last = getattr(policy, "last", None)
        if record_reasons and isinstance(last, dict) and "reason" in last:
            row["reason"] = str(last["reason"])       # AlphaMorph circuits record their own decision reason
        rounds.append(row)
    total = sum(r["raw_reward"] for r in rounds)
    return {
        "schema": RUN_SCHEMA,
        "env": {"name": "alphamorph_shift_env", "version": ENV_VERSION, "task": "%s/%s" % (TASK_VERSION, SCENARIO),
                "published_source": dict(SOURCE)},
        "scenario": sc.to_dict(),
        "scenario_id": sc.scenario_id,
        "policy_id": policy_id or getattr(policy, "name", type(policy).__name__),
        "rounds": rounds,
        "total_raw": total,
        "n_rounds": len(rounds),
        "elapsed_s": round(time.perf_counter() - t0, 4),
    }
