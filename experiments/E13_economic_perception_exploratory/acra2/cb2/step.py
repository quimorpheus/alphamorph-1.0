"""ACRA-2 shared decision skeleton: EVERY compared arm (routers, controllers, brains) acts through StepPolicy.act,
so actions have identical meanings, timing and costs by construction. Subclasses implement only
`decide(st) -> Decision` (a pure reading of the RoundState) and optionally `recall`, `learn`, `start_episode`.

Round transition contract (RESPONSE-D2 finding 2 + RESPONSE-D3 clarification 2):
  eval_0 on sensory evidence (one controller charge). At each evaluation, in fixed priority:
  1. a bought risk vote with veto -> stop, abstain (absolute).
  2. decision.stop -> stop with decision.action.
  3. memory not yet used and decision.mem -> gw.memory(mem_k): granted -> recall, re-evaluate (charged);
     refused -> memory marked used, NO re-evaluation, never retried; continue at 4 with the same decision.
  4. eligible pathways = risk only, until risk is bought. If risk is refused (no re-evaluation) or failed (one
     re-evaluation), the round stops with the latest action: no memory, no other pathway (checked before step 3).
     Choose the eligible pathway with the highest decision.buy score > 0 (ties: SPECS order risk, awareness,
     timing). Bought -> re-evaluate. Failed (fee charged) -> excluded, re-evaluate (absence is information).
     Refused (free) -> excluded, NO re-evaluation, continue at 4.
  5. otherwise stop with decision.action.
  Max evaluations = 1 + memory + 3 pathways = 5 = the gateway's per-round controller limit (asserted).
Online vs offline: everything a StepPolicy changes while playing (memory store, learned tables, trust) is
WITHIN-LIFETIME adaptation of a FIXED genome. Evolutionary search (search.py) is OFFLINE selection between genomes.
The two are reported separately; search gains are never described as within-lifetime learning.
"""
from degenbrain.circuits import memory as MEM

from . import env as ENV
from . import tasks as T
from .reference import Policy

SPEC_ORDER = ("risk", "awareness", "timing")
ROUNDSTATE_FIELDS = ("t", "clock", "sig", "quote", "phi", "remaining", "votes", "mem", "mem_used", "mem_refused",
                     "excluded", "failed", "n_eval", "vec")


class Decision:
    __slots__ = ("action", "stop", "mem", "buy", "trace")

    def __init__(self, action, stop=False, mem=False, buy=None, trace=None):
        if action not in ("enter", "abstain"):
            raise ValueError(action)
        self.action, self.stop, self.mem = action, bool(stop), bool(mem)
        self.buy = dict(buy or {})
        self.trace = trace


class RoundState:
    """Everything a policy may read this round (exact field allowlist ROUNDSTATE_FIELDS; tested). All public."""
    __slots__ = ROUNDSTATE_FIELDS

    def __init__(self, obs, clock):
        self.t, self.clock, self.sig = obs["t"], clock, obs["sig"]
        self.quote = dict(obs["quote"])
        self.phi = {}
        self.votes = {}
        self.mem = {}
        self.mem_used = self.mem_refused = False
        self.excluded = set()
        self.failed = set()
        self.remaining = 0
        self.n_eval = 0
        self.vec = MEM.vectorize(obs["sig"])


class SharedMemory:
    """Own entered outcomes, ONE retrieval semantics for every arm (I1-M1): records live in a
    degenbrain.circuits.memory.Episodic store (decision at clock c, closed at c + 1); retrieval is exactly
    Episodic.retrieve (visible iff closed strictly before the query clock, distance <= MAX_DIST, its tie order), and
    the nearest-neighbour list handed to routers is read from THAT result, so routers and brains see the same records.
    Brains may additionally filter the store by their memory modules (declared internal processing)."""

    def __init__(self):
        self.ep = MEM.Episodic()
        self.n = 0

    def add(self, vec, reward, votes, clock):
        self.n += 1
        self.ep.add("r%d" % clock, "tok", vec, ret_ppm=reward, cost_micro=1000, decision_obs=clock,
                    closed_obs=clock + 1, closed_ts=clock + 1, source=MEM.own_source("agent"))

    @staticmethod
    def retrieve(store, vec, clock, k, base_w_ppm=250_000):
        summ = store.retrieve(vec, query_obs=clock, query_ts=clock, k=k, cand="agent", base_w_ppm=base_w_ppm)
        nn = [(e["dist"], e["ret_ppm"], e["id"]) for e in summ["episodes"]]
        return {"summary": summ, "nn": nn}


class StepPolicy(Policy):
    name = "step"
    mem_k = 1

    # ---- framework (final: subclasses must not override act / feedback / reset / new_episode; tested)
    def reset(self, scenario, gw):
        self.scenario = scenario
        self.store = SharedMemory()
        self.clock = 0
        self.last_state = None
        self.start_block(scenario)
        self.start_episode()

    def new_episode(self, gw):
        self.start_episode()

    def _eval(self, st, gw):
        if st.n_eval >= ENV.MAX_STEPS:
            raise AssertionError("evaluation cap exceeded")
        gw.controller(1)
        st.n_eval += 1
        st.phi = gw.public_features()
        st.remaining = gw.remaining()
        d = self.decide(st)
        if not isinstance(d, Decision):
            raise TypeError("decide() must return a Decision")
        return d

    def act(self, obs, gw):
        self.clock += 1                          # causal clock across the episodes of a CARRY block
        st = RoundState(obs, self.clock)
        self.last_state = st
        a = self._round(st, gw)
        self.end_round(st)
        return a

    def _round(self, st, gw):
        d = self._eval(st, gw)
        while True:
            r = st.votes.get("risk")
            if r is not None and r.get("veto"):
                return "abstain"
            if d.stop:
                return d.action
            if "risk" in st.excluded:
                # I1-M2 / D3 clarification 2: risk refused (no re-evaluation) or failed (re-evaluated once, above):
                # the round stops with the latest evaluation's action; no memory and no other pathway afterwards.
                return d.action
            if not st.mem_used and d.mem:
                st.mem_used = True
                if gw.memory(int(self.mem_k)):
                    st.mem = self.recall(st, int(self.mem_k))
                    d = self._eval(st, gw)
                    continue
                st.mem_refused = True
            if "risk" in st.votes:
                elig = [s for s in SPEC_ORDER if s != "risk" and s not in st.votes and s not in st.excluded]
            else:
                elig = ["risk"]
            cand = [(-d.buy.get(s, 0), SPEC_ORDER.index(s), s) for s in elig if d.buy.get(s, 0) > 0]
            if not cand:
                return d.action
            s = min(cand)[2]
            v = gw.consult(s)
            if v is not None:
                st.votes[s] = v
                d = self._eval(st, gw)
            elif gw.round_failed(s):
                st.excluded.add(s)
                st.failed.add(s)
                d = self._eval(st, gw)
            else:                                   # refused: free, no re-evaluation
                st.excluded.add(s)

    def feedback(self, obs, reward, bought):
        st = self.last_state
        self.learn(st, reward, bought)
        self.store.add(st.vec, reward, bought, st.clock)

    def memory_count(self):
        return self.store.n

    # ---- subclass hooks
    def end_round(self, st):
        """Called once per round after the action is fixed (public RoundState only)."""

    def start_block(self, scenario):
        pass

    def start_episode(self):
        pass

    def recall(self, st, k):
        """Default retrieval (identical for every arm): SharedMemory.retrieve on the full own store."""
        return SharedMemory.retrieve(self.store.ep, st.vec, st.clock, k)

    def learn(self, st, reward, bought):
        pass

    def decide(self, st):
        raise NotImplementedError
