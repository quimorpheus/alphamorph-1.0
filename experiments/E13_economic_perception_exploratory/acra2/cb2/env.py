"""ACRA-2 environment (cb2): the ONLY place where labels, hidden votes, prices and actions meet.

Gateway = budget guard + cost meter (environment code; no genome can change it). Policies only ever receive a
PolicyView (read-only, no rounds/labels/hidden votes/counters); only privileged references get `law`.
Scope: trusted in-process research code (AST tests forbid policy modules from touching private fields); not an
isolation boundary against arbitrary code.

Per-round contract (identical for every arm; enforced HERE, not by policy convention):
  * controller(): one charge (ctrl_cu) per decision evaluation. The FIRST evaluation of every round is reserved
    (always payable). A further evaluation is allowed only as the follow-up of a memory / consult attempt that was
    charged (granted or failed): each such attempt must fit price + ctrl_cu, and that ctrl_cu is pre-reserved
    ("owed"). Any other controller call raises. At most MAX_STEPS = 5 evaluations per round follow.
    (amendment A1, 29 Nov, before any search: the earlier MAX_STEPS-per-round reserve released unused thinking
    budget into purchases, so scores rose with ctrl_cu; design-key probe P4.)
  * memory(k): k in 1..8, at most ONCE per round (second call raises); charged k x mem_cu; refused (False, free) if
    k x mem_cu + ctrl_cu does not fit; a refused memory counts as used for the round.
  * consult(s): risk reviewer first (else RuntimeError). Repeated calls in a round return the cached result
    uncharged (None for failed or refused). Refused (does not fit) -> None, free, recorded refused for the round.
    Unavailable -> fee = price // fail_fee_div, None, recorded failed. Affordability test: price + ctrl_cu.
  * every charge is a non-negative int; spent never exceeds total (asserted after every charge).
Budget (one currency): total = budget_disc + n x ctrl_cu per episode (one reserved evaluation per round); every
further evaluation is paid from the same pool as purchases, so extra thinking is a real cost for every arm. The
reserve (first evaluation of every remaining round, incl. later episodes of a CARRY block, plus owed follow-ups) is
never spendable.
Regimes: HARD = one episode. CARRY = a block of BLOCK episodes sharing one total pool (BLOCK x per-episode total);
unspent pool carries to the next episode of the block; nothing carries across blocks; value at block end = 0.
Public features (phi): computed here from public information only, identical for every arm (see public_features).
"""
from . import tasks as T

MAX_STEPS = 5
MEM_K_MAX = 8
BLOCK = 6
PPM = 1_000_000
PHI = ("bp", "px_awareness", "px_timing", "px_risk", "px_mem", "av_awareness", "av_timing", "av_risk", "tl", "blk")
AV_DECAY_PPM = 250_000          # weight of the newest observation in the availability estimate


class BudgetError(AssertionError):
    pass


def _clamp(v, lo=0, hi=PPM):
    return lo if v < lo else hi if v > hi else v


class Gateway:
    def __init__(self, params, rounds, pool=None, block=None, av=None):
        """pool: TOTAL cu available from now on (CARRY: the block pool left); default = one episode's total.
        block: (episode index in block, block length) or None for HARD."""
        self.p = params
        self.rounds = rounds
        self.n = len(rounds)
        self.ctrl = params["ctrl_cu"]
        self.total = params["budget_disc"] + self.n * self.ctrl if pool is None else pool
        self.block = block
        self.future_rounds = 0 if block is None else (block[1] - 1 - block[0]) * self.n
        self.spent = 0
        self.t = -1
        self.log = {"ctrl_cu": 0, "mem_cu": 0, "spec_cu": {s: 0 for s in T.SPECS}, "fail_cu": 0,
                    "calls": {s: 0 for s in T.SPECS}, "fails": {s: 0 for s in T.SPECS}, "refused": 0,
                    "mem_refused": 0, "ctrl_calls": 0, "mem_calls": 0, "max_ctrl_round": 0}
        # decayed observed failure rate (ppm), public; CARRY: carried across the episodes of a block (I1-M3)
        self._av = dict(av) if av is not None else {s: 0 for s in T.SPECS}
        self._begin_state()

    def _begin_state(self):
        self._bought = {}
        self._refused = set()
        self._ctrl_this_round = 0
        self._owed = 0
        self._mem_used = False

    # -- round lifecycle (env only)
    def _begin(self, t):
        self.t = t
        self._begin_state()

    def _reserve(self):
        later = self.n - 1 - self.t + self.future_rounds
        return (later + (1 if self._ctrl_this_round == 0 else 0) + self._owed) * self.ctrl

    def _charge(self, cu):
        if type(cu) is not int or cu < 0:
            raise BudgetError("charge must be a non-negative int, got %r" % (cu,))
        self.spent += cu
        if self.spent > self.total:
            raise BudgetError("spent %d > total %d" % (self.spent, self.total))

    # -- policy-facing API (through PolicyView only)
    def remaining(self):
        return self.total - self.spent - self._reserve()

    def quote(self):
        return dict(self.rounds[self.t]["obs"]["quote"])

    def controller(self, n=1):
        if type(n) is not int or n < 1:
            raise ValueError("controller(n): n must be an int >= 1")
        for _ in range(n):
            if self._ctrl_this_round >= MAX_STEPS:
                raise RuntimeError("at most %d controller calls per round" % MAX_STEPS)
            if self._ctrl_this_round > 0:
                if self._owed <= 0:
                    raise RuntimeError("a further evaluation needs a preceding charged memory/consult attempt")
                self._owed -= 1
            self._ctrl_this_round += 1
            self.log["ctrl_calls"] += 1
            self.log["ctrl_cu"] += self.ctrl
            self.log["max_ctrl_round"] = max(self.log["max_ctrl_round"], self._ctrl_this_round)
            self._charge(self.ctrl)

    def memory(self, k):
        if type(k) is not int or not 1 <= k <= MEM_K_MAX:
            raise ValueError("memory(k): k must be an int in 1..%d" % MEM_K_MAX)
        if self._mem_used:
            raise RuntimeError("memory may be used at most once per round")
        self._mem_used = True
        cu = k * self.p["mem_cu"]
        if cu + self.ctrl > self.remaining():
            self.log["mem_refused"] += 1
            return False
        self.log["mem_calls"] += 1
        self.log["mem_cu"] += cu
        self._charge(cu)
        self._owed += 1
        return True

    def _observe_av(self, spec, failed):
        a = self._av[spec]
        self._av[spec] = (a * (PPM - AV_DECAY_PPM) + (PPM if failed else 0) * AV_DECAY_PPM) // PPM

    def consult(self, spec):
        if spec not in T.SPECS:
            raise ValueError(spec)
        if spec in self._bought:
            return None if self._bought[spec] is None else dict(self._bought[spec])
        if spec in self._refused:
            return None
        if spec != "risk" and "risk" not in self._bought:
            raise RuntimeError("risk reviewer must be consulted first in a round")
        price = self.rounds[self.t]["obs"]["quote"][spec]
        if price + self.ctrl > self.remaining():
            self.log["refused"] += 1
            self._refused.add(spec)
            return None
        if spec in self.rounds[self.t]["label"]["aux"].get("unavailable", ()):
            fee = price // self.p["fail_fee_div"]
            self.log["fails"][spec] += 1
            self.log["fail_cu"] += fee
            self._charge(fee)
            self._owed += 1
            self._bought[spec] = None
            self._observe_av(spec, True)
            return None
        self.log["calls"][spec] += 1
        self.log["spec_cu"][spec] += price
        self._charge(price)
        self._owed += 1
        self._observe_av(spec, False)
        v = dict(self.rounds[self.t]["hidden"]["votes"][spec])
        self._bought[spec] = v
        return dict(v)

    def failed(self, spec):
        return self.log["fails"][spec]

    def round_failed(self, spec):
        return spec in self._bought and self._bought[spec] is None

    def round_refused(self, spec):
        return spec in self._refused

    def bought(self):
        return {s: dict(v) for s, v in self._bought.items() if v is not None}

    def public_features(self):
        """phi (ppm ints) from public information only: remaining budget, quotes, base prices (public constants of
        the task family), own observed failures, time. Never labels, hidden votes or law parameters.
          bp   budget pressure = 1 - remaining / (base per-round discretionary x rounds left in the block, incl. now)
          px_s quote_s / (8 x base price_s)        (base price -> 125,000; saturates only above 8x, so the
               registered inversion (awareness 5x) and 3x shocks are not clipped; tested)
          px_mem mem_cu / (8 x base mem_cu)
          av_s 1 - decayed observed failure rate of s
          tl   rounds left in this episode / n
          blk  CARRY: episodes left in the block after this one / (BLOCK - 1); HARD: 0"""
        base = T.COMMON
        n = self.n
        per_round = max(1, base["budget_disc"] // n)
        eps_after = 0 if self.block is None else self.block[1] - 1 - self.block[0]
        rounds_left = (n - self.t) + eps_after * n
        demand = per_round * rounds_left
        q = self.quote()
        phi = {"bp": _clamp(PPM - self.remaining() * PPM // max(1, demand))}
        for s in T.SPECS:
            phi["px_" + s] = _clamp(q[s] * PPM // (8 * base["prices"][s]))
            phi["av_" + s] = PPM - self._av[s]
        phi["px_mem"] = _clamp(self.p["mem_cu"] * PPM // (8 * base["mem_cu"]))
        phi["tl"] = (n - self.t) * PPM // n
        phi["blk"] = 0 if self.block is None or self.block[1] <= 1 else eps_after * PPM // (self.block[1] - 1)
        return {k: phi[k] for k in PHI}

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

    def round_failed(self, spec):
        return self._g.round_failed(spec)

    def round_refused(self, spec):
        return self._g.round_refused(spec)

    def public_features(self):
        return self._g.public_features()


def _new_metrics(n):
    return {"R": 0, "n": n, "enter": 0, "success": 0, "wrong": 0, "missed_good": 0, "abstain_bad": 0, "actions": []}


def _play(policy, gw, view, rounds, m, post, post_from):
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


def run_episode(policy, scenario, episode, post_from=None):
    """HARD regime: one episode, fresh policy state. Returns metrics."""
    rounds, p = episode["rounds"], episode["params"]
    gw = Gateway(p, rounds)
    view = gw.view(privileged=getattr(policy, "privileged", False))
    policy.reset(scenario, view)
    m = _new_metrics(len(rounds))
    post = {"R": 0, "success": 0, "wrong": 0, "n": 0}
    _play(policy, gw, view, rounds, m, post, post_from)
    m["actions"] = "".join(m["actions"])
    m["spent"] = gw.spent
    m["budget_total"] = gw.total
    m["cost"] = gw.log
    if post_from is not None:
        m["post"] = post
    return m


def run_block(policy, scenario, episodes):
    """CARRY regime: `episodes` (list of tasks.generate outputs, same scenario) share one discretionary pool.
    policy.reset once at block start; policy.new_episode(view) before every later episode (state persists).
    Returns block metrics (sums) + per-episode list."""
    p0 = episodes[0]["params"]
    pool = sum(ep["params"]["budget_disc"] + len(ep["rounds"]) * ep["params"]["ctrl_cu"] for ep in episodes)
    tot = _new_metrics(0)
    tot.update(spent=0, budget_total=pool, per_episode=[], cost={"ctrl_cu": 0, "mem_cu": 0, "fail_cu": 0,
                                                                  "refused": 0, "spec_cu": 0})
    av = None
    for i, ep in enumerate(episodes):
        gw = Gateway(ep["params"], ep["rounds"], pool=pool, block=(i, len(episodes)), av=av)
        view = gw.view(privileged=getattr(policy, "privileged", False))
        if i == 0:
            policy.reset(scenario, view)
        else:
            policy.new_episode(view)
        m = _new_metrics(len(ep["rounds"]))
        _play(policy, gw, view, ep["rounds"], m, {"R": 0, "success": 0, "wrong": 0, "n": 0}, None)
        pool -= gw.spent
        av = gw._av
        if pool < 0:
            raise BudgetError("block pool negative")
        for k in ("R", "n", "enter", "success", "wrong", "missed_good", "abstain_bad"):
            tot[k] += m[k]
        tot["spent"] += gw.spent
        for k in ("ctrl_cu", "mem_cu", "fail_cu", "refused"):
            tot["cost"][k] += gw.log[k]
        tot["cost"]["spec_cu"] += sum(gw.log["spec_cu"].values())
        tot["per_episode"].append({"R": m["R"], "spent": gw.spent, "pool_after": pool})
        tot["actions"].append("".join(m["actions"]))
    tot["actions"] = "|".join(tot["actions"])
    return tot
