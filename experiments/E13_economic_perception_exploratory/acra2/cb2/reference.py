"""ACRA-2 (cb2) copy of AM-0054 cb1/reference.py (sha256 1ba5eff6e9f3c4a21226823c75822331ae0f344ad5ae63c1d4bf37c6020f9656), with two cb2 additions (marked cb2): CARRY
support (new_episode; future demand counts the remaining episodes of the block) and the cb2 random namespace.
The reference is a normalising CEILING-LIKE heuristic, never an arm.

AM-0054 reference, ablated-reference, trivial and oracle policies.

Policy interface (every policy, every arm): reset(scenario, gw); act(obs, gw) -> "enter"|"abstain";
feedback(obs, reward, bought_votes) (only for entered rounds). gw = env.PolicyView: the only way to buy votes /
memory / controller time; gw.law is None except for policies with privileged = True (references).

Reference = a CAUSAL, law-aware policy: it knows the generative law of the scenario (gw.law: score ranges, base
rates, shift law) but never the label or an unbought vote, sees the same obs and enter-only feedback, and pays every
cost through the same gateway (1 controller call per round, +1 when it consulted; a 1-cu memory lookup per
recurring-source round; if the lookup is refused, nothing remembered about the source is used that round).
Its decision rule (documented heuristic REFERENCE, not a proven optimum and not an upper bound):
  belief  = posterior over (hypothesis, class) given the law, the bought votes and the remembered source record;
            hypotheses = the law's sub-types consistent with obs. The S_MISLEAD flip probability uses the marginal
            change-point law per source (not the joint posterior over the shared change point).
  plans   = subsets of not-yet-bought, not-known-failed specialists (risk first); gain(S) = exact expected value of
            the post-vote decision minus the current decision value (uniform score laws -> exact enumeration).
  pacing  = Lagrangian shadow price lambda (see _lambda); choose the plan maximising gain(S) - lambda*cost(S) > 0;
            buy its FIRST specialist, update, re-plan (adaptive cascade).
  decide  = enter iff P(good | everything bought and remembered) > 0.5.
Normalised score of any policy = sum R / sum R_reference on the same episodes (1 = reference, 0 = abstain-all).
"""
import random

from . import tasks as T


class Policy:
    name = "policy"

    def reset(self, scenario, gw):
        self.scenario = scenario

    def act(self, obs, gw):
        raise NotImplementedError

    def feedback(self, obs, reward, bought):
        pass

    def new_episode(self, gw):                    # cb2: CARRY block boundary (default: keep state)
        pass


class Abstain(Policy):
    name = "abstain_all"

    def act(self, obs, gw):
        gw.controller(1)
        return "abstain"


class AlwaysEnter(Policy):
    name = "always_enter"

    def act(self, obs, gw):
        gw.controller(1)
        return "enter"


class RandomAction(Policy):
    name = "random_action"

    def reset(self, scenario, gw):
        self.rng = random.Random("cb2:random:%s" % scenario)

    def act(self, obs, gw):
        gw.controller(1)
        return "enter" if self.rng.random() < 0.5 else "abstain"


class Oracle(Policy):
    """Label-aware upper bound (never a denominator): enters exactly the good rounds, buys nothing."""
    name = "oracle"
    needs_label = True

    def act_with_label(self, obs, gw, label):
        gw.controller(1)
        return "enter" if label["cls"] == "good" else "abstain"


# ------------------------------------------------------------------ exact vote likelihoods
def _intervals(laws):
    """laws: list of {'good':(a,b),'bad':(c,d)} for ONE specialist under each hypothesis. Partition 0..100 into
    maximal integer intervals on which every likelihood is constant. Returns [(count, [(Lg_h, Lb_h) per h])]."""
    cuts = {0, 101}
    for law in laws:
        for cls in ("good", "bad"):
            a, b = law[cls]
            cuts.update((a, b + 1))
    cuts = sorted(c for c in cuts if 0 <= c <= 101)
    out = []
    for lo, hi in zip(cuts, cuts[1:]):
        lk = []
        for law in laws:
            pair = []
            for cls in ("good", "bad"):
                a, b = law[cls]
                pair.append(1.0 / (b - a + 1) if a <= lo <= b else 0.0)
            lk.append(tuple(pair))
        if any(g or b for g, b in lk):
            out.append((hi - lo, lk))
    return out


def _lik(law, cls, x):
    a, b = law[cls]
    return 1.0 / (b - a + 1) if a <= x <= b else 0.0


class Belief:
    """Unnormalised joint masses over (hypothesis h, class)."""

    def __init__(self, hyps):
        self.h = [{"spec": spec, "mg": w * pg, "mb": w * (1 - pg)} for w, spec, pg in hyps]

    def p_good(self):
        z = sum(x["mg"] + x["mb"] for x in self.h)
        return sum(x["mg"] for x in self.h) / z if z > 0 else 0.0

    def value(self):
        z = sum(x["mg"] + x["mb"] for x in self.h)
        return max(0.0, sum(x["mg"] - x["mb"] for x in self.h) / z) * T.V if z > 0 else 0.0

    def observe(self, spec, score):
        for x in self.h:
            x["mg"] *= _lik(x["spec"][spec], "good", score)
            x["mb"] *= _lik(x["spec"][spec], "bad", score)

    def value_after(self, plan):
        """Exact expected decision value after buying every specialist in `plan` (non-adaptive)."""
        z = sum(x["mg"] + x["mb"] for x in self.h)
        if z <= 0:
            return 0.0
        tables = [_intervals([x["spec"][s] for x in self.h]) for s in plan]
        combos = [(1.0, [(1.0, 1.0)] * len(self.h))]
        for tab in tables:
            nxt = []
            for w, lk in combos:
                for cnt, lk2 in tab:
                    nxt.append((w * cnt, [(a * c, b * d) for (a, b), (c, d) in zip(lk, lk2)]))
            combos = nxt
        tot = 0.0
        for cnt, lk in combos:
            d = sum(x["mg"] * g - x["mb"] * b for x, (g, b) in zip(self.h, lk))
            if d > 0:
                tot += cnt * d
        return tot / z * T.V


def _subsets(items):
    out = [[]]
    for it in items:
        out += [o + [it] for o in out]
    return [o for o in out if o]


def _identity(sig):
    return (sig["unique_traders"], sig["drawdown_bps"], sig["grad_progress_bps"])


def _same_source(a, b):
    return abs(a[0] - b[0]) <= 2 and abs(a[1] - b[1]) <= 200 and abs(a[2] - b[2]) <= 200


def is_easy(sig):
    return abs(sig["price_chg_20_bps"]) <= 100


def is_recall_look(sig):
    return sig["buy_flow_short_bps"] == 5_500 and sig["price_chg_20_bps"] == 2_000


class Reference(Policy):
    name = "reference"
    privileged = True           # receives gw.law (the generative law), never labels or unbought votes
    use_memory = True           # ablation switches (class attributes, overridden by subclasses)
    use_sensory = True
    cascade = True
    price_aware = True
    fixed_plan = None           # e.g. ["risk","awareness","timing"]: always this full set
    escalate_on_known = False

    def reset(self, scenario, gw):
        self.scenario = scenario
        if gw.law is None:
            raise RuntimeError("reference needs a privileged view")
        self.p = gw.law
        self.sources = []        # [identity, {"cls": good|bad|None, "t": int, "votes": [(spec, score)...]}]
        self.down = set()
        self.cur = None

    # ---- law-derived prior hypotheses for the current round
    def _source(self, sig):
        ident = _identity(sig)
        for s in self.sources:
            if _same_source(s[0], ident):
                return s
        rec = [ident, {"cls": None, "t": None, "votes": []}]
        self.sources.append(rec)
        return rec

    def _flip_prob(self, s_t, t):
        fl = self.p.get("flip")
        if not fl or s_t is None:
            return 0.0
        lo, hi = fl["t_lo"], fl["t_hi"]
        a, b = max(s_t + 1, lo), min(t, hi)
        return max(0, b - a + 1) / (hi - lo + 1)

    def _hyps(self, obs, gw):
        p, sig, t = self.p, obs["sig"], obs["t"]
        kind = p["kind"]
        if kind in ("triage", "mixed") and is_easy(sig) and self.use_sensory:
            pg = 1.0 if sig["buy_flow_short_bps"] >= 9_000 else 0.0
            return [(1.0, T._TRIAGE_SPEC, pg)], None
        if kind == "clusters" or (kind == "mixed" and is_recall_look(sig)):
            spec = p["spec"] if kind == "clusters" else T._TRIAGE_SPEC
            if p.get("null"):
                return [(1.0, spec, p["p_good"])], None
            base = p["p_good"] if kind == "clusters" else p["p_good_cluster"]
            if not self.use_memory:
                return [(1.0, spec, base)], None
            if not gw.memory(1):                       # refused lookup: nothing remembered is usable this round
                return [(1.0, spec, base)], None
            rec = self._source(sig)[1]
            if rec["cls"] is not None:
                q = 1.0 if rec["cls"] == "good" else 0.0
                f = self._flip_prob(rec["t"], t)
                q = q * (1 - f) + (1 - q) * f
            else:
                b = Belief([(1.0, spec, base)])
                for sp, sc in rec["votes"]:
                    b.observe(sp, sc)
                q = b.p_good()
            return [(1.0, spec, q)], rec
        if kind == "mixed":
            w = p["mix"]
            wt, wa = w["hard_timing"], w["hard_awareness"]
            return [(wt / (wt + wa), T._TRIAGE_SPEC, p["p_good"]), (wa / (wt + wa), T._SPECIALIST_SPEC, p["p_good"])], None
        return [(1.0, p["spec"], p["p_good"])], None

    def new_episode(self, gw):                    # cb2: CARRY block, next episode (new sources, same law)
        self.reset(self.scenario, gw)

    def _eps_after(self, gw):                     # cb2: episodes left in the CARRY block after this one
        blk = gw.public_features()["blk"]
        return int(round(blk * 5 / 1_000_000)) if blk else 0

    def _future_ambiguous(self, t, gw=None):
        p = self.p
        left = p["n_rounds"] - 1 - t
        if gw is not None:                        # cb2: a later episode has n_rounds ambiguous-candidate rounds
            more = self._eps_after(gw)
            if more:
                return self._future_ambiguous(-1) * more + self._future_ambiguous(t)
        if p["kind"] == "triage":
            return p["hard_frac"] * left
        if p["kind"] == "clusters":
            if p.get("null") or not self.use_memory:
                return float(left)
            unknown = max(0, p["k_clusters"] - sum(1 for s in self.sources if s[1]["cls"] is not None))
            return left * unknown / p["k_clusters"]
        mix = p["mix"]
        tot = sum(mix.values())
        return left * (mix["hard_timing"] + mix["hard_awareness"] + mix["cluster"] * 0.5) / tot

    def _price(self, gw, s):
        return gw.quote()[s] if self.price_aware else self.p["prices"][s]

    def _fresh_belief(self):
        """Belief for a typical future ambiguous task (law prior, nothing bought)."""
        p = self.p
        if p["kind"] == "mixed":
            w = p["mix"]
            wt, wa = w["hard_timing"], w["hard_awareness"]
            return Belief([(wt / (wt + wa), T._TRIAGE_SPEC, p["p_good"]),
                           (wa / (wt + wa), T._SPECIALIST_SPEC, p["p_good"])])
        return Belief([(1.0, p["spec"], p["p_good"])])

    def _lambda(self, gw, t, avail):
        """Shadow price of budget (value per cu): lambda = r* x max(0, 1 - remaining / demand), where r* is the best
        gain-per-cu plan for a typical future ambiguous round at the current prices and demand = expected future
        ambiguous rounds x that plan's cost (0 when the budget covers the demand; -> r* as the budget runs out)."""
        fb = self._fresh_belief()
        cur = fb.value()
        best_r, best_c = 0.0, None
        for S in _subsets([s for s in T.SPECS if s not in self.down]):
            if "risk" not in S:
                continue
            c = sum(self._price(gw, s) for s in S)
            g = fb.value_after(S) - cur
            if c > 0 and g / c > best_r:
                best_r, best_c = g / c, c
        if best_c is None:
            return 0.0
        demand = self._future_ambiguous(t, gw) * best_c
        if demand <= 0:
            return 0.0
        return best_r * max(0.0, 1.0 - gw.remaining() / demand)

    def _plan(self, eb, bought, obs, gw):
        """Best next plan under belief eb, or None: maximise gain(S) - lambda * cost(S) > 0."""
        avail = [s for s in T.SPECS if s not in bought and s not in self.down]
        if "risk" not in bought and "risk" not in avail:
            return None
        cur = eb.value()
        rem = gw.remaining()
        lam = self._lambda(gw, obs["t"], avail)
        best = None
        for S in ([self.fixed_plan] if self.fixed_plan else _subsets(avail)):
            S = [s for s in S if s in avail]
            if not S or ("risk" not in bought and "risk" not in S):
                continue
            if sum(gw.quote()[s] for s in S) > rem:          # real affordability (the gateway would refuse)
                continue
            cost = sum(self._price(gw, s) for s in S)
            net = eb.value_after(S) - cur - lam * cost
            if net <= 1e-9:
                continue
            key = (-net, cost, S)
            if best is None or key < best:
                best = key
        return None if best is None else best[2]

    def act(self, obs, gw):
        gw.controller(1)
        hyps, rec = self._hyps(obs, gw)
        b = Belief(hyps)
        known = rec is not None and rec["cls"] is not None
        if known and self.escalate_on_known:          # escalation decided as if the source were unknown
            eb = Belief([(1.0, hyps[0][1], self.p["p_good"])])
        else:
            eb = b
        bought, consulted = set(), False
        while 0.0 < eb.p_good() < 1.0:
            S = self._plan(eb, bought, obs, gw)
            if S is None:
                break
            order = (["risk"] if ("risk" in S and "risk" not in bought) else []) + \
                sorted((s for s in S if s != "risk"), key=lambda s: (self._price(gw, s), s))
            steps = order if (self.fixed_plan or not self.cascade) else order[:1]
            stop = False
            for s in steps:
                f0 = gw.failed(s)
                v = gw.consult(s)
                bought.add(s)
                if v is None:
                    if gw.failed(s) > f0:
                        self.down.add(s)          # outage discovered (permanent within the episode, by law)
                    if s == "risk":
                        stop = True               # no reviewer vote -> no other specialist may be consulted
                        break
                    continue
                consulted = True
                for bel in {id(b): b, id(eb): eb}.values():
                    bel.observe(s, v["score"])
                if rec is not None:
                    rec["votes"].append((s, v["score"]))
            if stop or self.fixed_plan or not self.cascade:
                break
        if consulted:
            gw.controller(1)
        self.cur = rec
        return "enter" if b.p_good() > 0.5 else "abstain"

    def feedback(self, obs, reward, bought):
        if self.cur is not None:
            self.cur["cls"] = "good" if reward > 0 else "bad"
            self.cur["t"] = obs["t"]
            self.cur["votes"] = []


class RefNoMemory(Reference):
    name = "ref_no_memory"
    use_memory = False


class RefNoTriage(Reference):
    """No attention allocation: ignores the sensory clarity of easy tasks (treats every task as ambiguous)."""
    name = "ref_no_triage"
    use_sensory = False


class RefStatic(Reference):
    """No adaptive cascade: buys the whole chosen plan at once."""
    name = "ref_static"
    cascade = False


class RefPriceBlind(Reference):
    name = "ref_price_blind"
    price_aware = False


class RefAllSpecs(Reference):
    """Same decision rule, but whenever it consults it must buy the fixed full specialist set."""
    name = "ref_all_specs"
    fixed_plan = ["risk", "awareness", "timing"]


class RefEscalateBlindToMemory(Reference):
    """Escalation decision ignores memory (consults known sources as if they were unknown); the decision itself
    still uses memory. Quantifies the engine's structural property that the inference request is computed before,
    and independently of, the hippocampus (degenbrain/circuits/engine.py evaluate: `want` uses attention, threat
    and risk veto only)."""
    name = "ref_escalate_blind_to_memory"
    escalate_on_known = True
