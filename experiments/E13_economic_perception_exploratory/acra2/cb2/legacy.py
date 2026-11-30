"""cb2 D0 LEGACY ENGINE (unchanged diagnostic baseline): COPY of research/auto/AM-0054/cb1/engine_policy.py
(sha256 2bc8a1d57452c7cffe2d3a54624a354521acc567595947184575e4d0bba93c86) with only the import of the AM-0041 agent redirected to cb2.legacy_agent. It drives the UNCHANGED
engine.evaluate with the AM-0054 two-stage lifecycle (<= 2 controller calls; never a StepPolicy). Evaluated in the HARD
regime only (its episodic memory is keyed by episode-local t, as in AM-0054).

AM-0054 engine policy (arms D and E): drives the EXISTING integer circuit engine through the AM-0041 engine
agent (cf2.agent.EngineAgent, imported read-only, including its module library mem_window / trust / surprise_reset)
under the budgeted two-stage protocol the production circuit already uses:

  1. memory: retrieve mem_k neighbours (charged mem_k x mem_cu; refused by the gateway -> empty recall).
  2. stage 1: engine.evaluate WITHOUT votes (1 controller call). The engine itself decides whether inference is
     worth requesting: out["request"] is set iff thalamic attention >= attn_request_ppm, threat < veto_ppm and no
     risk veto (engine.py evaluate). The consulted specialist set is the genome's allocation (alloc >= MIN_ALLOC_PPM
     -> consulted and paid; below -> not consulted, not paid; risk always consulted by the engine's validity rule).
  3. if requested AND stage 1 did not enter (production runtime.py:434 queues a request only then): buy risk first,
     then the other consulted specialists (gateway prices, budget guard). If at least one vote was bought: stage 2
     engine.evaluate WITH the bought votes (1 more controller call; stage-1 activations carried as prev_act;
     partial votes passed as they are, so a bought risk veto stays absolute). Nothing bought: stage 1 stands.
Protocol status (QA-GPT finding 4): a synchronous approximation of the production lifecycle, not a byte-faithful
replay of it (production receives votes asynchronously and re-reads memory at vote time).
Nothing in this file changes the engine, the genome schema or any safety constant. The ONLY resource-allocation
mechanisms available to D/E are the engine's existing ones: attention gating of the inference request
(attn_request_ppm, req_floor_ppm, top_k, salience), the specialist allocation (alloc incl. un-consulting), memory
breadth (mem_k, mem_base_w_ppm), sensory independence (sens_enter_ppm, sens_blend_ppm) and the AM-0041 modules.
The engine never sees prices or the remaining budget (faithful to production: circuits/llm_sched.py owns the
budget, not the circuit).
"""
from . import legacy_agent as AG                  # noqa: E402  (cb2 copy of AM-0041 cf2/agent.py)
from degenbrain.circuits import engine as E       # noqa: E402
from degenbrain.circuits import memory as MEM     # noqa: E402
from degenbrain.circuits import model as M        # noqa: E402

from .reference import Policy                     # noqa: E402

EMPTY_MEM = {"n": 0, "mean_ret_ppm": 0, "neff_ppm": 0, "n_own": 0, "n_base": 0, "refs": [], "episodes": []}


def consulted_set(genome):
    al = genome["engine"]["alloc"]
    return [s for s in M.SPECIALISTS if al[s] >= M.MIN_ALLOC_PPM]


class EnginePolicy(Policy):
    name = "engine"

    def __init__(self, genome, tag="engine", carry_stage1=True):
        self.agent = AG.EngineAgent(genome)
        self.name = tag
        self.carry_stage1 = carry_stage1      # False ONLY in the narrow AM-0041 equivalence test
        self.stats = {"requests": 0, "stage2": 0, "incomplete": 0}

    def reset(self, scenario, gw):
        self.agent.reset(scenario, None)
        self.bought = {}

    def _recall(self, obs, gw):
        a, t = self.agent, obs["t"]
        k = a.eng["mem_k"]
        if not gw.memory(k):
            return dict(EMPTY_MEM, k=k)
        vec = MEM.vectorize(obs["sig"])
        store = a.ep
        W = a.arch["mem_window"]
        lo = max(t - W if W else -1, a.boundary)
        if lo >= 0:
            store = MEM.Episodic()
            store.eps = [e for e in a.ep.eps if e["closed_obs"] > lo]
        return store.retrieve(vec, query_obs=t, query_ts=t, k=k, cand=AG.CAND, base_w_ppm=a.eng["mem_base_w_ppm"])

    def act(self, obs, gw):
        a = self.agent
        t = obs["t"]
        mem = self._recall(obs, gw)
        a.pred = (mem["mean_ret_ppm"], mem.get("n_own", 0))
        g = a._genome_for_round()
        ctx = {"sig": obs["sig"], "votes": {}, "t": t, "tax_bps": 0, "mem": mem, "friction_ppm": 0, "da_ppm": 0,
               "prev_act": a.prev_act}
        gw.controller(1)
        out = E.evaluate(g, a.w, ctx)
        off = a.eng["regime"] != "any" and E.regime_of(obs["sig"]) != a.eng["regime"]
        self.bought = {}
        self.trace = {"stage1": out["action"], "requested": bool(out.get("request")), "bought": [], "stage2": None}
        # production lifecycle (runtime.py:432-434, :340-344): a request is queued only if stage 1 did not enter;
        # once a candidate acted on sensory evidence, later votes for that task are ignored.
        if out.get("request") and not off and out["action"] != "enter":
            self.stats["requests"] += 1
            want = list(out["request"]["specialists"])
            order = (["risk"] if "risk" in want else []) + [s for s in want if s != "risk"]
            for s in order:
                v = gw.consult(s)
                if v is None:
                    break
                self.bought[s] = v
            self.trace["bought"] = sorted(self.bought)
            if self.bought:
                # stage 2 = the vote-time evaluation; production carries the stage-1 activations (runtime c.act)
                # into it. Partial votes are passed as they are, so a bought risk veto stays absolute even when a
                # later specialist was refused or failed (engine.py:288-289, :340-345). Synchronous approximation:
                # production receives votes asynchronously and re-reads memory at vote time; here the same round's
                # retrieval is reused (no second memory charge).
                if all(s in self.bought for s in want):
                    self.stats["stage2"] += 1
                else:
                    self.stats["incomplete"] += 1
                gw.controller(1)
                out = E.evaluate(g, a.w, dict(ctx, votes=dict(self.bought), queried=True,
                                              prev_act=out["act"] if self.carry_stage1 else ctx["prev_act"]))
                self.trace["stage2"] = out["action"]
            else:
                self.stats["incomplete"] += 1
        if off:
            out = dict(out, action="abstain", reason="off_regime")
        a.prev_act = out["act"]
        a.last = out
        return out["action"]

    def feedback(self, obs, reward, bought):
        self.agent.feedback(dict(obs, votes=dict(bought)), reward)
