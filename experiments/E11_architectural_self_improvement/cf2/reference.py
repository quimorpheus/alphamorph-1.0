"""AM-0041 CF2 reference policies, trivial policies and the label-aware oracle.

Reference policies know the GENERATIVE LAW of their scenario (parameters), never the label of the round being
decided: they see the same obs and the same enter-only feedback as any agent (runner.py enforces it). They define
the denominator of the normalised score, so they must be achievable by a causal policy (unlike AM-0032's
n_good*R_GOOD oracle denominator, which no causal policy could reach). Each is Bayes-optimal for its scenario except
SHIFT, whose reference is a fixed, documented change-detection rule (stated as REFERENCE, not optimum).
"""
from . import tasks as T


class Policy:
    name = "policy"

    def reset(self, scenario, params):
        self.scenario, self.params = scenario, params

    def act(self, obs):
        raise NotImplementedError

    def feedback(self, obs, reward):
        pass


class Abstain(Policy):
    name = "abstain_all"

    def act(self, obs):
        return "abstain"


class AlwaysEnter(Policy):
    name = "always_enter"

    def act(self, obs):
        return "enter"


class RandomAction(Policy):
    """Seeded coin flip per round (p=0.5); seeded by the round's own t and a fixed salt -> deterministic."""
    name = "random_action"

    def __init__(self, salt="rand"):
        self.salt = salt

    def act(self, obs):
        import hashlib
        import json
        h = hashlib.sha256(("%s|%s|%s" % (self.salt, self.scenario, json.dumps(obs, sort_keys=True))).encode())
        return "enter" if h.digest()[0] < 128 else "abstain"      # varies per round and per episode


def _ident(sig):
    return (sig["unique_traders"] * 200, sig["drawdown_bps"], sig["grad_progress_bps"])


def _idist(a, b):
    return sum(abs(x - y) for x, y in zip(a, b))


class Reference(Policy):
    name = "reference"

    def reset(self, scenario, params):
        super().reset(scenario, params)
        self.sp = params[scenario]
        self.clusters = []        # [identity, label or None]
        self.detected = False

    def _cluster(self, sig):
        idv = _ident(sig)
        for c in self.clusters:
            if _idist(c[0], idv) < self.sp["min_sep"] // 2:
                return c
        c = [idv, None]
        self.clusters.append(c)
        return c

    def act(self, obs):
        s, sp = self.scenario, self.sp
        if s == "SENS":
            r = T.r_of_sig(obs["sig"])
            fg = (1.0 / (sp["good_r"][1] - sp["good_r"][0])) if sp["good_r"][0] <= r <= sp["good_r"][1] else 0.0
            fb = (1.0 / (sp["bad_r"][1] - sp["bad_r"][0])) if sp["bad_r"][0] <= r <= sp["bad_r"][1] else 0.0
            pg = sp["p_good"] * fg
            pb = (1 - sp["p_good"]) * fb
            return "enter" if pg > pb else "abstain"
        if s == "CONF":
            v = obs["votes"]
            inf = v[sp["informative"]]["score"]
            weak = v[sp["weak"]]["score"]
            def u(x, lo, hi):
                return (1.0 / (hi - lo + 1)) if lo <= x <= hi else 0.0
            ws = sp["weak_shift"]
            lg = u(inf, *sp["good_lo_hi"]) * u(weak, 60 + ws - 20, 60 + ws + 20)
            lb = u(inf, *sp["bad_lo_hi"]) * u(weak, 60 - ws - 20, 60 - ws + 20)
            return "enter" if sp["p_good"] * lg > (1 - sp["p_good"]) * lb else "abstain"
        if s == "NULL":
            return "enter" if sp["p_good"] > 0.5 else "abstain"
        c = self._cluster(obs["sig"])
        if c[1] is None:
            return "enter" if sp["p_good"] > 0.5 else "abstain"
        if c[1] == "good":
            return "enter"
        if s == "SHIFT" and not self.detected:
            no_good = not any(x[1] == "good" for x in self.clusters)
            lo, hi = sp["flip_lo_hi"]
            if no_good and obs["t"] >= (lo + hi) // 2:
                return "enter"     # probe: change point more likely than not to have passed
        return "abstain"

    def feedback(self, obs, reward):
        if self.scenario not in ("MEM", "SHIFT"):
            return
        c = self._cluster(obs["sig"])
        out = "good" if reward > 0 else "bad"
        if self.scenario == "SHIFT" and not self.detected and c[1] is not None and c[1] != out:
            self.detected = True
            for x in self.clusters:
                if x[1] is not None:
                    x[1] = "bad" if x[1] == "good" else "good"
        c[1] = out


class Oracle(Policy):
    """LABEL-AWARE (cheating) policy, used ONLY by leakage tests and as an upper bound. runner.py hands it the
    label through a separate, explicit channel; no agent or search code path can obtain that channel."""
    name = "oracle_label_aware"
    needs_label = True

    def act_with_label(self, obs, label):
        return "enter" if label["cls"] == "good" else "abstain"


class Ablated(Reference):
    """Competence-ablated references (C1 decision-value gates): the scenario's reference with its key capacity
    removed. MEM/SHIFT: no memory (best memoryless policy = enter iff prior EV > 0); SHIFT_NODETECT: MEM-style
    memory without change detection; CONF: trusts the NOISY specialist instead of the informative one; SENS: ignores
    the threat signal (enter iff prior EV > 0)."""
    def __init__(self, mode):
        self.mode = mode
        self.name = "ablated_" + mode

    def act(self, obs):
        s, sp = self.scenario, self.sp
        if self.mode == "nomemory" or (self.mode == "nothreat" and s == "SENS"):
            return "enter" if sp["p_good"] > 0.5 else "abstain"
        if self.mode == "noisy_specialist" and s == "CONF":
            v = obs["votes"]
            return "enter" if v[sp["noisy"]]["score"] > 65 else "abstain"
        if self.mode == "nodetect" and s == "SHIFT":
            c = self._cluster(obs["sig"])
            if c[1] is None:
                return "enter" if sp["p_good"] > 0.5 else "abstain"
            return "enter" if c[1] == "good" else "abstain"
        return Reference.act(self, obs)

    def feedback(self, obs, reward):
        if self.mode == "nodetect" and self.scenario == "SHIFT":
            self._cluster(obs["sig"])[1] = "good" if reward > 0 else "bad"
            return
        Reference.feedback(self, obs, reward)


# scenario -> ablation that removes the capacity the scenario is meant to require
ABLATIONS = {"SENS": "nothreat", "MEM": "nomemory", "CONF": "noisy_specialist", "SHIFT": "nodetect"}
