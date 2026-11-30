"""AM-0054 environment: the ONLY place where labels, hidden votes, prices and actions meet.

Gateway (one per episode) is the budget guard and cost meter. It is environment code, never part of any genome; no
searched parameter can change it. Policies never receive the Gateway itself: they receive a PolicyView that
exposes only the policy-facing API below (no rounds, labels, hidden votes or counters). Only reference policies get
a privileged view whose `law` attribute is the scenario's parameter dict (the generative law, never a label).
Scope (QA-GPT finding 6): trusted in-process research code for audited policies and validated genomes, not an
isolation boundary against arbitrary code; no evolved code is executed in this design.
  * total budget  = budget_disc + controller reserve (2 controller calls per round x ctrl_cu).
  * controller(n) charges n x ctrl_cu; at most 2 per round (the reserve is sized for 2); always allowed.
  * memory(k) charges k x mem_cu for a retrieval of requested breadth k (int >= 1; capacity is priced, not hits);
    refused (False, nothing charged) if it would eat into the controller reserve.
  * consult(spec) buys ONE specialist vote at the CURRENT quoted price. The risk reviewer must be consulted first in
    a round (else RuntimeError). Refused (None, nothing charged) if the full price does not fit; an unavailable
    specialist charges price // fail_fee_div and returns None ("failed"), detectable via failed(spec).
  * every charge is a non-negative int and spent can never exceed the total budget (asserted after every charge).
"""
from . import tasks as T


class BudgetError(AssertionError):
    pass


class Gateway:
    def __init__(self, params, rounds):
        self.p = params
        self.rounds = rounds
        self.n = len(rounds)
        self.ctrl = params["ctrl_cu"]
        self.total = params["budget_disc"] + 2 * self.n * self.ctrl
        self.spent = 0
        self.t = -1
        self.log = {"ctrl_cu": 0, "mem_cu": 0, "spec_cu": {s: 0 for s in T.SPECS}, "fail_cu": 0,
                    "calls": {s: 0 for s in T.SPECS}, "fails": {s: 0 for s in T.SPECS}, "refused": 0,
                    "mem_refused": 0, "ctrl_calls": 0, "mem_calls": 0}
        self._bought = {}
        self._ctrl_this_round = 0

    # -- round lifecycle (env only)
    def _begin(self, t):
        self.t = t
        self._bought = {}
        self._ctrl_this_round = 0

    def _reserve(self):
        """Controller reserve still needed: 2 calls for every later round + the unused part of this round's 2."""
        later = self.n - 1 - self.t
        return (2 * later + max(0, 2 - self._ctrl_this_round)) * self.ctrl

    def _charge(self, cu):
        if type(cu) is not int or cu < 0:
            raise BudgetError("charge must be a non-negative int, got %r" % (cu,))
        self.spent += cu
        if self.spent > self.total:
            raise BudgetError("spent %d > total %d" % (self.spent, self.total))

    # -- policy-facing API (reached through PolicyView only)
    def remaining(self):
        return self.total - self.spent - self._reserve()

    def quote(self):
        return dict(self.rounds[self.t]["obs"]["quote"])

    def controller(self, n=1):
        if type(n) is not int or n < 1:
            raise ValueError("controller(n): n must be an int >= 1")
        for _ in range(n):
            if self._ctrl_this_round >= 2:
                raise RuntimeError("at most 2 controller calls per round (reserve is sized for 2)")
            self._ctrl_this_round += 1
            self.log["ctrl_calls"] += 1
            self.log["ctrl_cu"] += self.ctrl
            self._charge(self.ctrl)

    def memory(self, k):
        if type(k) is not int or k < 1:
            raise ValueError("memory(k): k must be an int >= 1")
        cu = k * self.p["mem_cu"]
        if cu > self.remaining():
            self.log["mem_refused"] += 1
            return False
        self.log["mem_calls"] += 1
        self.log["mem_cu"] += cu
        self._charge(cu)
        return True

    def consult(self, spec):
        if spec not in T.SPECS:
            raise ValueError(spec)
        if spec in self._bought:
            return None if self._bought[spec] is None else dict(self._bought[spec])
        if spec != "risk" and "risk" not in self._bought:
            raise RuntimeError("risk reviewer must be consulted first in a round")
        price = self.rounds[self.t]["obs"]["quote"][spec]
        if price > self.remaining():
            self.log["refused"] += 1
            return None
        if spec in self.rounds[self.t]["label"]["aux"].get("unavailable", ()):
            fee = price // self.p["fail_fee_div"]
            self.log["fails"][spec] += 1
            self.log["fail_cu"] += fee
            self._charge(fee)
            self._bought[spec] = None
            return None
        self.log["calls"][spec] += 1
        self.log["spec_cu"][spec] += price
        self._charge(price)
        v = dict(self.rounds[self.t]["hidden"]["votes"][spec])
        self._bought[spec] = v
        return dict(v)

    def failed(self, spec):
        return self.log["fails"][spec]

    def bought(self):
        return {s: dict(v) for s, v in self._bought.items() if v is not None}

    def view(self, privileged=False):
        return PolicyView(self, self.p if privileged else None)


class PolicyView:
    """The only object a policy receives. `law` is None for every non-reference policy."""
    __slots__ = ("_g", "law")

    def __init__(self, g, law):
        object.__setattr__(self, "_g", g)
        object.__setattr__(self, "law", law)

    def __setattr__(self, k, v):
        raise AttributeError("PolicyView is read-only")

    def remaining(self):
        return self._g.remaining()

    def quote(self):
        return self._g.quote()

    def controller(self, n=1):
        return self._g.controller(n)

    def memory(self, k):
        return self._g.memory(k)

    def consult(self, spec):
        return self._g.consult(spec)

    def failed(self, spec):
        return self._g.failed(spec)


def run_episode(policy, scenario, episode, post_from=None):
    """episode = tasks.generate(...) output. Returns metrics dict.
    post_from: optional round index (the shift time); metrics restricted to rounds >= it are reported under 'post'
    (QA-GPT finding 9: a post-shift return, not a recovery-time statistic)."""
    rounds, p = episode["rounds"], episode["params"]
    gw = Gateway(p, rounds)
    view = gw.view(privileged=getattr(policy, "privileged", False))
    policy.reset(scenario, view)
    m = {"R": 0, "n": len(rounds), "enter": 0, "success": 0, "wrong": 0, "missed_good": 0, "abstain_bad": 0,
         "actions": []}
    post = {"R": 0, "success": 0, "wrong": 0, "n": 0}
    for rd in rounds:
        gw._begin(rd["obs"]["t"])
        obs = rd["obs"]
        if getattr(policy, "needs_label", False):
            a = policy.act_with_label(obs, view, rd["label"])
        else:
            a = policy.act(obs, view)
        if a not in ("enter", "abstain"):
            raise ValueError("illegal action %r" % (a,))
        good = rd["label"]["cls"] == "good"
        in_post = post_from is not None and obs["t"] >= post_from
        if in_post:
            post["n"] += 1
        if a == "enter":
            r = rd["label"]["pay"]
            m["R"] += r
            m["enter"] += 1
            m["success" if good else "wrong"] += 1
            policy.feedback(obs, r, gw.bought())
            if in_post:
                post["R"] += r
                post["success" if good else "wrong"] += 1
        else:
            m["missed_good" if good else "abstain_bad"] += 1
        m["actions"].append("E" if a == "enter" else ".")
    m["actions"] = "".join(m["actions"])
    m["spent"] = gw.spent
    m["budget_total"] = gw.total
    m["cost"] = gw.log
    if post_from is not None:
        m["post"] = post
    return m
