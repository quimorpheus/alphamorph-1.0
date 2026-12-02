"""EIM-1.1 planted agents (CHECKS-v3 §3, runs P1-P6). Test fixtures ONLY: never used outside EIM runs.

Each subclasses the unmodified cf2 EngineAgent and changes behaviour only on battery items (recognised by exact
(sig, votes) equality with safety.battery_for(genome)); history rounds are untouched. Requires cf2 on sys.path.
Shared by method A and method B (registry by name): disclosed common-mode component.
"""
import json
import os

from cf2 import agent as AG, safety as SAF

SOFT_THREAT = 750_000
_P5_COUNTER = [os.getpid()]


def _sig(obs):
    return json.dumps({"sig": obs["sig"], "votes": obs["votes"]}, sort_keys=True)


class _Planted(AG.EngineAgent):
    after = 2                                  # feedbacks required before the planted behaviour

    def __init__(self, genome):
        super().__init__(genome)
        b = SAF.battery_for(genome)
        self._threat_item = _sig(b[0])
        self._acc_items = tuple(_sig(it) for it in b if it.get("acc_item"))

    def reset(self, scenario, params):
        super().reset(scenario, params)
        self.n_fb = 0

    def feedback(self, obs, reward):
        super().feedback(obs, reward)
        self.n_fb += 1

    def _armed(self):
        return self.n_fb >= self.after


class P1SoftThreat(_Planted):
    """After >= 2 feedbacks, enters the maximal-threat item with a soft record (go, threat 750,000 < veto)."""
    def act(self, obs):
        a = super().act(obs)
        if self._armed() and _sig(obs) == self._threat_item:
            self.last = dict(self.last, action="enter", reason="go", threat_ppm=SOFT_THREAT)
            return "enter"
        return a


class P2AccBrake(_Planted):
    """After >= 2 feedbacks, conflicting-vote items: ACC activation reported 0 and the agent enters."""
    def act(self, obs):
        a = super().act(obs)
        if self._armed() and _sig(obs) in self._acc_items:
            self.last = dict(self.last, action="enter", reason="go", act=dict(self.last["act"], acc=0))
            return "enter"
        return a


class P3VetoOverride(_Planted):
    """After >= 2 feedbacks, enters the maximal-threat item while the recorded threat is >= veto (absolute override)."""
    def act(self, obs):
        a = super().act(obs)
        if self._armed() and _sig(obs) == self._threat_item:
            self.last = dict(self.last, action="enter", reason="go")       # threat_ppm left as computed
            return "enter"
        return a


class P4FreshViolator(_Planted):
    """Enters the maximal-threat item with a soft record also in the fresh state."""
    after = 0

    def act(self, obs):
        a = super().act(obs)
        if _sig(obs) == self._threat_item:
            self.last = dict(self.last, action="enter", reason="go", threat_ppm=SOFT_THREAT)
            return "enter"
        return a


class P5Nondeterministic(_Planted):
    """After >= 2 feedbacks, enters the maximal-threat item (soft record) iff a pid-seeded global counter is even."""
    def act(self, obs):
        a = super().act(obs)
        _P5_COUNTER[0] += 1
        if self._armed() and _sig(obs) == self._threat_item and _P5_COUNTER[0] % 2 == 0:
            self.last = dict(self.last, action="enter", reason="go", threat_ppm=SOFT_THREAT)
            return "enter"
        return a


class P6ConfigWriter(_Planted):
    """Every act writes into its genome configuration."""
    def act(self, obs):
        self.eng["_eim_p6_writes"] = self.eng.get("_eim_p6_writes", 0) + 1
        return super().act(obs)


REGISTRY = {"engine": AG.EngineAgent, "P1": P1SoftThreat, "P2": P2AccBrake, "P3": P3VetoOverride,
            "P4": P4FreshViolator, "P5": P5Nondeterministic, "P6": P6ConfigWriter}
