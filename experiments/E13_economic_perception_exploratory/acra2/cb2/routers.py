"""ACRA-2 non-brain arms, all StepPolicy subclasses (same information, actions, timing and charges as the brains).

A  FIXED_ALL    buys risk, awareness, timing whenever affordable; enter iff mean bought score >= 55, else the
                sensory rule (sens >= 450,000).
B  CHEAP_ONLY   buys risk + the cheapest other specialist at the current quote; same decision rule.
C1 CASCADE      AM-0054 FrugalGPT-style cascade + circuit breaker (12 integer params, AM-0054 bounds).
C2 CASCADE_CACHE  C1 + exact-outcome kNN cache on the shared memory (GPTCache-style).
C3 VOI          value-of-information router with an ONLINE Beta-Bernoulli posterior per (pathway, score-bin) learned
                only from its own bought votes and entered-round feedback (see VOI); constant shadow price.
C4 RH_PLANNER   receding-horizon public-belief planner: C3's belief, shadow price from a horizon of H rounds of own
                expected demand and own realised value per cu (see PacedVOI).
E_CTRL          the DEFAULT engine (decision = engine Go/No-Go through evaluate_partial, no economic input to the
                circuit) with a SIMPLE PRICE-AWARE CONTROLLER attached around it (memory / buy / stop by attention,
                confidence, price and budget-pressure thresholds; 9 integer params). Founder item 4: can a simple
                controller attached to the brain match an evolved architecture?
Router / controller params are searched by the SAME search algorithms and budgets as the brain arms (search.py).
"""
import math
import random

from degenbrain.circuits import engine as E
from degenbrain.circuits import model as M

from . import brain as BR
from . import tasks as T
from . import env as ENV
from . import step as ST
from .step import Decision, StepPolicy

PPM = 1_000_000
VOTE_THR = 55
SENS_DEFAULT = 450_000


def features(sig):
    sens, _ = E.sensory_proposal(sig)
    sal = E.salience(sig, sens)
    sal["votes"] = 0
    passed = E.route(sal, 4)
    att = sum(sal[c] for c in passed) // len(passed) if passed else 0
    return sens, att


def _mean(vs):
    return sum(v["score"] for v in vs.values()) / len(vs)


def _sensory(sig):
    return "enter" if features(sig)[0] >= SENS_DEFAULT else "abstain"


def _vote_action(st):
    return ("enter" if _mean(st.votes) >= VOTE_THR else "abstain") if st.votes else _sensory(st.sig)


class FixedAll(StepPolicy):
    name = "A_FIXED_ALL"
    params = None

    def decide(self, st):
        return Decision(_vote_action(st), buy={"risk": 3, "awareness": 2, "timing": 1})


class CheapOnly(StepPolicy):
    name = "B_CHEAP_ONLY"
    params = None

    def start_block(self, scenario):
        self.down = set()

    def decide(self, st):
        self.down |= st.failed
        others = [s for s in ("awareness", "timing") if s not in self.down]
        buy = {"risk": 2}
        if others:
            buy[min(others, key=lambda s: (st.quote[s], s))] = 1
        if any(s in st.votes for s in ("awareness", "timing")):
            buy = {}
        return Decision(_vote_action(st), buy=buy)


# ------------------------------------------------------------------ parametric families (bounds = search space)
C_DEFAULT = {"s_hi": 600_000, "s_thr": 450_000, "att_lo": 200_000, "use_aw1": 1, "u_lo": 45, "u_hi": 65,
             "p_cap": 200, "reserve": 0, "w_t": 500, "theta": 55, "cache_on": 0, "d_max": 2_000}
C_BOUNDS = {"s_hi": (300_000, 700_000), "s_thr": (300_000, 700_000), "att_lo": (100_000, 500_000),
            "use_aw1": (0, 1), "u_lo": (30, 65), "u_hi": (45, 90), "p_cap": (20, 400), "reserve": (0, 1000),
            "w_t": (0, 1000), "theta": (40, 70), "cache_on": (0, 1), "d_max": (200, 20_000)}
V_DEFAULT = {"kappa": 2, "prior_n": 2, "lam0": 300, "thr": 500, "p_enter": 500, "use_mem": 1,
             "a_mem": 200_000, "d_max": 2_000, "sens_w": 1, "H": 48, "lam_scale": 0}
V_BOUNDS = {"kappa": (1, 20), "prior_n": (1, 50), "lam0": (0, 3000), "thr": (0, 20_000),
            "p_enter": (300, 700), "use_mem": (0, 1), "a_mem": (0, 900_000), "d_max": (200, 20_000), "sens_w": (0, 1),
            "H": (4, 288), "lam_scale": (0, 3000)}
X_DEFAULT = {"a_mem": 0, "a_req": 200_000, "pc_awareness": 500_000, "pc_timing": 500_000, "pc_risk": 500_000,
             "bp_cut": PPM, "m_stop": PPM, "aw_first": 1, "max_buy": 3}
X_BOUNDS = {"a_mem": (0, PPM), "a_req": (0, PPM), "pc_awareness": (0, PPM), "pc_timing": (0, PPM),
            "pc_risk": (0, PPM), "bp_cut": (0, PPM), "m_stop": (0, PPM), "aw_first": (0, 1), "max_buy": (1, 3)}
FAMILIES = {"C1": (C_DEFAULT, C_BOUNDS), "C2": (dict(C_DEFAULT, cache_on=1), C_BOUNDS),
            "C3": (V_DEFAULT, V_BOUNDS), "C4": (dict(V_DEFAULT, lam0=0, lam_scale=1000), V_BOUNDS),
            "E_CTRL": (X_DEFAULT, X_BOUNDS)}
INERT = {"C1": ("cache_on", "d_max"), "C3": ("H", "lam_scale"), "C2": (), "C4": (), "E_CTRL": ()}


def validate_params(fam, c):
    d, b = FAMILIES[fam]
    if set(c) != set(d):
        raise ValueError("%s keys" % fam)
    for k, (lo, hi) in b.items():
        if type(c[k]) is not int or not lo <= c[k] <= hi:
            raise ValueError("%s %s out of bounds" % (fam, k))
    for k in INERT[fam]:
        if c[k] != d[k]:
            raise ValueError("%s: inert gene %s must stay at default" % (fam, k))
    if fam in ("C1", "C2") and c["u_hi"] < c["u_lo"]:
        raise ValueError("u_hi < u_lo")
    return True


def _fix(fam, c):
    d, _ = FAMILIES[fam]
    for k in INERT[fam]:
        c[k] = d[k]
    if fam in ("C1", "C2") and c["u_hi"] < c["u_lo"]:
        c["u_lo"], c["u_hi"] = c["u_hi"], c["u_lo"]
        c["u_hi"] = max(c["u_hi"], C_BOUNDS["u_hi"][0])
        c["u_lo"] = min(c["u_lo"], c["u_hi"])
    return c


def random_params(fam, key):
    rng = random.Random("cb2:prand:%s:%s" % (fam, key))
    _, b = FAMILIES[fam]
    c = _fix(fam, {k: rng.randint(lo, hi) for k, (lo, hi) in b.items()})
    validate_params(fam, c)
    return c


def mutate_params(fam, c, key):
    rng = random.Random("cb2:pmut:%s:%s" % (fam, key))
    _, b = FAMILIES[fam]
    keys = sorted(k for k in b if k not in INERT[fam])
    g = keys[rng.randrange(len(keys))]
    lo, hi = b[g]
    child = dict(c)
    if hi - lo == 1:
        child[g] = hi if c[g] == lo else lo
    else:
        s = int(round(rng.gauss(0, 0.15 * (hi - lo))))
        child[g] = min(hi, max(lo, c[g] + (s or rng.choice((-1, 1)))))
    child = _fix(fam, child)
    validate_params(fam, child)
    return child, {"kind": "param", "gene": g, "from": c[g], "to": child[g]}


class Cascade(StepPolicy):
    """AM-0054 cascade logic expressed as gates over the shared skeleton (C1; C2 with cache_on=1)."""

    def __init__(self, c=None, fam="C1"):
        self.fam = fam
        self.c = dict(FAMILIES[fam][0] if c is None else c)
        validate_params(fam, self.c)
        self.name = fam
        self.mem_k = 1

    def start_block(self, scenario):
        self.down = set()

    def decide(self, st):
        c = self.c
        self.down |= st.failed
        sens, att = features(st.sig)
        sens_act = "enter" if sens >= c["s_thr"] else "abstain"
        if not st.votes:
            if sens >= c["s_hi"]:
                return Decision("enter", stop=True)
            if att < c["att_lo"]:
                return Decision(sens_act, stop=True)
            if self.fam == "C2" and c["cache_on"]:
                nn = (st.mem or {}).get("nn")
                if nn and nn[0][0] <= c["d_max"]:
                    return Decision("enter" if nn[0][1] > 0 else "abstain", stop=True)
                if not st.mem_used and self.memory_count():
                    return Decision(sens_act, mem=True)
            if "risk" in st.excluded or "risk" in self.down:
                return Decision(sens_act, stop=True)
            return Decision(sens_act, buy={"risk": 1})
        other = None
        if c["use_aw1"]:
            cand = [s for s in ("awareness", "timing") if s not in self.down]
            other = min(cand, key=lambda s: (st.quote[s], s)) if cand else None
        stage1 = ["risk"] + ([other] if other else [])
        if other and other not in st.votes and other not in st.excluded:
            return Decision(_vote_action(st), buy={other: 1})
        got1 = {s: st.votes[s] for s in stage1 if s in st.votes}
        m1 = _mean(got1)
        if "timing" in st.votes and "timing" not in stage1:
            wo = _mean({s: v for s, v in st.votes.items() if s != "timing"})
            fin = (c["w_t"] * st.votes["timing"]["score"] + (1000 - c["w_t"]) * wo) / 1000
            return Decision("enter" if fin >= c["theta"] else "abstain", stop=True)
        if m1 < c["u_lo"]:
            return Decision("abstain", stop=True)
        if m1 > c["u_hi"]:
            return Decision("enter", stop=True)
        if "timing" not in st.votes and "timing" not in st.excluded and "timing" not in self.down \
                and st.quote["timing"] <= c["p_cap"] and st.remaining - st.quote["timing"] >= c["reserve"]:
            return Decision("enter" if m1 >= c["theta"] else "abstain", buy={"timing": 1})
        return Decision("enter" if m1 >= c["theta"] else "abstain", stop=True)


NB = 5          # score / sensory bins


def _bin(score):
    return min(NB - 1, max(0, score * NB // 101))


def _logit(q):
    q = min(1 - 1e-9, max(1e-9, q))
    return math.log(q / (1 - q))


class VOI(StepPolicy):
    """C3 (approved design, RESPONSE-D1 finding 5): ONLINE Beta-Bernoulli posterior per (pathway, score-bin),
    learned only from the arm's own bought votes and entered-round feedback (no law, no offline labels).
      q[s][b] = Beta(alpha, beta) posterior mean of P(good | pathway s reported bin b); declared monotone prior
               alpha0 = kappa (b + 1), beta0 = kappa (NB - b). Free evidence uses the same model: the sensory bin
               ("sens", if sens_w) and the sign of the nearest remembered outcome within d_max ("nn", 2 bins).
      base rate pi = Beta(prior_n, prior_n) posterior of own entered outcomes.
      combination (declared): logit P = logit pi + sum_e (logit q_e - logit pi)  (independent-evidence odds form).
      predictive bin law of an unbought pathway: Dirichlet(kappa) over its own observed bins.
      VOI(S) = E[value after S] - value now, value = max(0, 2P - 1) x V; buy the best plan (risk first; {risk} or
      {risk, s}; later single pathways) iff VOI x V - lambda x price > thr; constant lambda = lam0."""

    def __init__(self, c=None, fam="C3"):
        self.fam = fam
        self.c = dict(FAMILIES[fam][0] if c is None else c)
        validate_params(fam, self.c)
        self.name = fam
        self.mem_k = 1

    def start_block(self, scenario):
        k = self.c["kappa"]
        self.A = {s: [[k * (b + 1), k * (NB - b)] for b in range(NB)] for s in T.SPECS + ("sens",)}
        self.A["nn"] = [[k, 2 * k], [2 * k, k]]          # bin 0 = negative neighbour, 1 = positive neighbour
        self.D = {s: [k] * NB for s in T.SPECS}           # predictive bin counts per pathway
        self.pi = [self.c["prior_n"], self.c["prior_n"]]
        self.down = set()
        self.spend = []                                    # C4: own discretionary spend per round
        self.ratio = []                                    # C4: realised VOI per cu of own purchases

    def _q(self, s, b):
        a, bb = self.A[s][b]
        return a / (a + bb)

    def _evidence(self, st):
        ev = [(s, _bin(v["score"])) for s, v in st.votes.items()]
        if self.c["sens_w"]:
            ev.append(("sens", _bin(features(st.sig)[0] * 100 // PPM)))
        nn = (st.mem or {}).get("nn")
        if nn and nn[0][0] <= self.c["d_max"]:
            ev.append(("nn", 1 if nn[0][1] > 0 else 0))
        return ev

    def _p(self, ev):
        base = self.pi[0] / sum(self.pi)
        lb = _logit(base)
        z = lb + sum(_logit(self._q(s, b)) - lb for s, b in ev)
        return 1 / (1 + math.exp(-z))

    @staticmethod
    def _val(p):
        return max(0.0, 2 * p - 1)

    def _voi_set(self, S, ev):
        combos = [([], 1.0)]
        for s in S:
            tot = sum(self.D[s])
            combos = [(c + [(s, b)], w * self.D[s][b] / tot) for c, w in combos for b in range(NB)]
        return sum(w * self._val(self._p(ev + c)) for c, w in combos) - self._val(self._p(ev))

    def _lambda(self, st):
        return self.c["lam0"] / 1000.0

    def _plans(self, st, ev, lam, V):
        cand = []
        avail = [s for s in T.SPECS if s not in st.votes and s not in st.excluded and s not in self.down]
        if "risk" not in st.votes:
            if "risk" not in avail:
                return {}
            for S in (["risk"], ["risk", "awareness"], ["risk", "timing"]):
                if all(s in avail for s in S):
                    cand.append((self._voi_set(S, ev) * V - lam * sum(st.quote[s] for s in S), S))
        else:
            for s in avail:
                cand.append((self._voi_set([s], ev) * V - lam * st.quote[s], [s]))
        best, self._planinfo = {}, {}
        for net, S in cand:
            if net * 1000 > self.c["thr"]:
                first = S[0]
                if int(net * 1000) > best.get(first, 0):
                    best[first] = int(net * 1000)
                    # expected value per cu of the plan this purchase would START (C4 credits it only if executed)
                    self._planinfo[first] = self._voi_set(S, ev) * V / max(1, sum(st.quote[s] for s in S))
        return best

    def decide(self, st):
        self.down |= st.failed
        ev = self._evidence(st)
        p = self._p(ev)
        act = "enter" if p * 1000 > self.c["p_enter"] else "abstain"
        _, att = features(st.sig)
        if self.c["use_mem"] and not st.mem_used and self.memory_count() and att >= self.c["a_mem"]:
            return Decision(act, mem=True)
        V = T.V / 1000.0
        buy = self._plans(st, ev, self._lambda(st), V)
        self._last = (st.quote, ev)
        return Decision(act, stop=not buy, buy=buy)

    def learn(self, st, reward, bought):
        good = reward > 0
        self.pi[0 if good else 1] += 1
        for s, b in self._evidence(st):
            self.A[s][b][0 if good else 1] += 1

    def end_round(self, st):
        for s, v in st.votes.items():
            self.D[s][_bin(v["score"])] += 1


class PacedVOI(VOI):
    """C4 (approved design): receding-horizon public-belief planner. Same Beta-Bernoulli belief and plans as C3,
    priced by a shadow price from a horizon of H rounds (within the episode / CARRY block):
      rounds_left = n - t in this episode + n x episodes left in the block (exact public counts)
      demand_H    = min(H, rounds_left) x own mean discretionary spend per round over completed rounds
                    (baseline budget_disc / n before any history)
      r_hat       = own mean expected value per cu of the plans whose first purchase was ACTUALLY EXECUTED in
                    completed rounds (credited at round end; refused / failed / vetoed / merely-scored candidates are
                    never credited; no same-round feedback); 1.0 before any history
      lambda      = lam0 + r_hat x max(0, 1 - remaining / demand_H) x lam_scale / 1000"""

    def start_block(self, scenario):
        super().start_block(scenario)
        self._round_plans = {}

    def _rounds_left(self, st):
        n = T.COMMON["n_rounds"]
        blk = st.phi["blk"]
        eps_after = (blk * (ENV.BLOCK - 1) + PPM - 1) // PPM if blk else 0
        return (n - st.t) + eps_after * n

    def _lambda(self, st):
        c = self.c
        n = T.COMMON["n_rounds"]
        per = (sum(self.spend[-48:]) / len(self.spend[-48:])) if self.spend else T.COMMON["budget_disc"] / n
        demand = min(c["H"], max(1, self._rounds_left(st))) * max(per, 1e-6)
        r_hat = (sum(self.ratio[-48:]) / len(self.ratio[-48:])) if self.ratio else 1.0
        return c["lam0"] / 1000.0 + r_hat * max(0.0, 1.0 - st.remaining / demand) * c["lam_scale"] / 1000.0

    def decide(self, st):
        if st.n_eval == 1:
            self._r0 = st.remaining
            self._round_plans = {}
        d = super().decide(st)
        # I3: the skeleton may execute ANY positive candidate of this Decision (fallback after a refusal happens
        # without re-evaluation), so record the decision-time plan value of every candidate; only purchases that
        # actually execute are credited at round end.
        # I4: refresh at EVERY Decision. Values attached to pathways already purchased this round are kept; every
        # still-unpurchased pathway gets the value computed at THIS Decision (or is dropped if no longer a
        # candidate), so an executed purchase is always credited with the plan value of the Decision it came from.
        kept = {s: v for s, v in self._round_plans.items() if s in st.votes}
        for s in d.buy:
            if d.buy[s] > 0 and s not in st.votes:
                kept[s] = self._planinfo.get(s)
        self._round_plans = kept
        return d

    def end_round(self, st):
        super().end_round(st)
        self.spend.append(max(0, self._r0 - st.remaining))
        for s in ST.SPEC_ORDER:
            if s in st.votes and self._round_plans.get(s) is not None:     # executed and paid
                self.ratio.append(self._round_plans[s])


class BrainCtrl(BR.BrainPolicy):
    """E_CTRL: the default engine (perception=0 root, readouts unused) + a simple price-aware controller."""

    def __init__(self, c=None):
        self.c = dict(X_DEFAULT if c is None else c)
        validate_params("E_CTRL", self.c)
        super().__init__(BR.root_genome(perception=False), tag="E_CTRL")
        self.fam = "E_CTRL"

    def decide(self, st):
        mem = (st.mem or {}).get("summary") or BR.EMPTY_MEM
        ctx = {"sig": st.sig, "votes": dict(st.votes), "t": st.clock, "tax_bps": 0, "mem": mem, "friction_ppm": 0,
               "da_ppm": 0, "prev_act": self.prev_act}
        out = BR.evaluate_partial(self.eng, self.w, ctx)
        self.prev_act = out["act"]
        c = self.c
        att = out["attention_ppm"]
        margin = abs(out["act"].get(M.GO, 0) - out["act"].get(M.NOGO, 0))
        if out["action"] == "enter" or out.get("reason") in BR.VETOES or margin >= c["m_stop"]:
            return Decision(out["action"], stop=True)
        if not st.mem_used and att >= c["a_mem"]:
            return Decision(out["action"], mem=True)
        if att < c["a_req"] or st.phi["bp"] >= c["bp_cut"] or len(st.votes) >= c["max_buy"]:
            return Decision(out["action"], stop=True)
        buy = {}
        order = ("awareness", "timing") if c["aw_first"] else ("timing", "awareness")
        for i, s in enumerate(("risk",) + order):
            if st.phi["px_" + s] <= c["pc_" + s]:
                buy[s] = 3 - i
        return Decision(out["action"], buy=buy)


def make(fam, c=None):
    if fam in ("C1", "C2"):
        return Cascade(c, fam)
    if fam == "C3":
        return VOI(c, "C3")
    if fam == "C4":
        return PacedVOI(c, "C4")
    if fam == "E_CTRL":
        return BrainCtrl(c)
    raise ValueError(fam)
