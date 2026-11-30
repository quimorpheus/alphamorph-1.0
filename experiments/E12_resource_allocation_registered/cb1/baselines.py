"""AM-0054 baseline allocation policies A-C (non-evolving controllers), using the SAME gateway, obs, prices and
quality criterion as every other arm. They read only public information: obs (sig, quote), gw.remaining(), the
votes they bought and their own enter-only feedback. They never read gw.law (None for them) or anything hidden; they receive an env.PolicyView.

Shared deterministic features (re-used from the existing engine, read-only import):
  sens  = degenbrain.circuits.engine.sensory_proposal(sig)            (evidence-only go-drive, ppm)
  att   = mean salience of the top-4 channels (engine.salience/route, no vote channel), i.e. the engine's
          own thalamic attention with its default top_k
A  FixedAll    "same model configuration every time": buys risk + awareness + timing on every task while the
               budget allows; enter iff mean bought score >= 55 (the engine's vote threshold); nothing bought ->
               sensory rule (enter iff sens >= 450,000 = the engine default sens_enter_ppm).
B  CheapOnly   deterministic cost saver: buys only the cheapest admissible set (risk + the cheapest other
               specialist at the current quote); same decision rule and fallback.
C  Cascade     conventional cost-aware escalation router (FrugalGPT-style cascade + circuit breaker), price- and
               budget-aware, 11 numeric parameters; CascadeCache adds an exact-outcome kNN cache (GPTCache-style) on
               the engine's memory vector. Both are TUNED by random search on SEARCH keys with the same evaluation
               budget as each evolutionary arm (suite: arm C_TUNED / C_CACHE_TUNED), so they are not strawmen.
"""
import os
import random
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from degenbrain.circuits import engine as E      # noqa: E402
from degenbrain.circuits import memory as MEM    # noqa: E402

from . import tasks as T                         # noqa: E402
from .reference import Policy                    # noqa: E402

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


class _Simple(Policy):
    def reset(self, scenario, gw):
        self.down = set()

    def _buy(self, gw, specs):
        got = {}
        for s in specs:
            if s in self.down:
                continue
            f0 = gw.failed(s)
            v = gw.consult(s)
            if v is None:
                if gw.failed(s) > f0:
                    self.down.add(s)
                if s == "risk":
                    return got
                continue
            got[s] = v
        return got

    def _specs(self, gw):
        raise NotImplementedError

    def act(self, obs, gw):
        gw.controller(1)
        got = self._buy(gw, self._specs(gw))
        if got:
            gw.controller(1)
            return "enter" if _mean(got) >= VOTE_THR else "abstain"
        sens, _ = features(obs["sig"])
        return "enter" if sens >= SENS_DEFAULT else "abstain"


class FixedAll(_Simple):
    name = "A_FIXED_ALL"

    def _specs(self, gw):
        return ["risk", "awareness", "timing"]


class CheapOnly(_Simple):
    name = "B_CHEAP_ONLY"

    def _specs(self, gw):
        q = gw.quote()
        other = min((s for s in ("awareness", "timing") if s not in self.down), key=lambda s: (q[s], s), default=None)
        return ["risk"] + ([other] if other else [])


# ------------------------------------------------------------------ conventional cascade router (parametric)
C_DEFAULT = {"s_hi": 600_000, "s_thr": 450_000, "att_lo": 200_000, "use_aw1": 1, "u_lo": 45, "u_hi": 65,
             "p_cap": 200, "reserve": 0, "w_t": 500, "theta": 55, "cache_on": 0, "d_max": 2_000}
C_BOUNDS = {"s_hi": (300_000, 700_000), "s_thr": (300_000, 700_000), "att_lo": (100_000, 500_000),
            "use_aw1": (0, 1), "u_lo": (30, 65), "u_hi": (45, 90), "p_cap": (20, 400), "reserve": (0, 1000),
            "w_t": (0, 1000), "theta": (40, 70), "cache_on": (0, 1), "d_max": (200, 20_000)}
C_KEYS_NO_CACHE = tuple(k for k in C_BOUNDS if k not in ("cache_on", "d_max"))


def validate_c(c, cache):
    if set(c) != set(C_DEFAULT):
        raise ValueError("cascade keys")
    for k, (lo, hi) in C_BOUNDS.items():
        if type(c[k]) is not int or not lo <= c[k] <= hi:
            raise ValueError("cascade %s out of bounds" % k)
    if c["u_hi"] < c["u_lo"]:
        raise ValueError("u_hi < u_lo")
    if not cache and (c["cache_on"], c["d_max"]) != (C_DEFAULT["cache_on"], C_DEFAULT["d_max"]):
        raise ValueError("cache genes are inert in C_TUNED and must stay at default")
    return True


def random_c(key, cache):
    rng = random.Random("cb1:crand:%s" % key)
    c = {k: rng.randint(lo, hi) for k, (lo, hi) in C_BOUNDS.items()}
    c["u_hi"] = rng.randint(max(c["u_lo"], C_BOUNDS["u_hi"][0]), C_BOUNDS["u_hi"][1])
    if not cache:
        c["cache_on"], c["d_max"] = C_DEFAULT["cache_on"], C_DEFAULT["d_max"]
    validate_c(c, cache)
    return c


class Cascade(Policy):
    """stage 0 (free): sens >= s_hi -> enter; att < att_lo -> sensory rule (sens >= s_thr), no purchase.
    [cache: nearest own outcome within d_max (1 cu lookup) -> follow its sign, no purchase]
    stage 1: buy risk (+ the cheapest other specialist if use_aw1); mean m1 outside [u_lo, u_hi] -> decide
             (enter iff m1 > u_hi).
    stage 2: buy timing iff available, its quote <= p_cap and remaining - quote >= reserve; final score
             (w_t * timing + (1000 - w_t) * m1) / 1000 >= theta -> enter. Unaffordable stage -> decide on what is
             known (m1 >= theta, or the sensory rule if nothing was bought). Circuit breaker: a specialist that
             failed once is never called again in the episode."""
    name = "C_CASCADE"

    def __init__(self, c=None, cache=False):
        self.c = dict(C_DEFAULT if c is None else c)
        self.cache = cache
        validate_c(self.c, cache)
        self.name = "C_CASCADE_CACHE" if cache else "C_CASCADE"

    def reset(self, scenario, gw):
        self.down = set()
        self.mem = []           # (vec, reward) own entered outcomes
        self.vec = None

    def _get(self, gw, s):
        if s in self.down:
            return None
        f0 = gw.failed(s)
        v = gw.consult(s)
        if v is None and gw.failed(s) > f0:
            self.down.add(s)
        return v

    def act(self, obs, gw):
        c = self.c
        gw.controller(1)
        sens, att = features(obs["sig"])
        self.vec = MEM.vectorize(obs["sig"])
        if sens >= c["s_hi"]:
            return "enter"
        if att < c["att_lo"]:
            return "enter" if sens >= c["s_thr"] else "abstain"
        if self.cache and c["cache_on"] and self.mem and gw.memory(1):
            d, r = min((MEM.distance(self.vec, v), -i, r) for i, (v, r) in enumerate(self.mem))[0::2]
            if d <= c["d_max"]:
                return "enter" if r > 0 else "abstain"
        q = gw.quote()
        r = self._get(gw, "risk")
        if r is None:
            return "enter" if sens >= c["s_thr"] else "abstain"
        got = {"risk": r}
        if c["use_aw1"]:
            other = min((s for s in ("awareness", "timing") if s not in self.down), key=lambda s: (q[s], s),
                        default=None)
            if other:
                v = self._get(gw, other)
                if v is not None:
                    got[other] = v
        gw.controller(1)
        m1 = _mean(got)
        if m1 < c["u_lo"]:
            return "abstain"
        if m1 > c["u_hi"]:
            return "enter"
        if "timing" not in got and "timing" not in self.down and q["timing"] <= c["p_cap"] \
                and gw.remaining() - q["timing"] >= c["reserve"]:
            v = self._get(gw, "timing")
            if v is not None:
                m1_wo = _mean({k: x for k, x in got.items() if k != "timing"})
                fin = (c["w_t"] * v["score"] + (1000 - c["w_t"]) * m1_wo) / 1000
                return "enter" if fin >= c["theta"] else "abstain"
        return "enter" if m1 >= c["theta"] else "abstain"

    def feedback(self, obs, reward, bought):
        if self.cache:
            self.mem.append((self.vec, reward))


def mutate_c(c, key, cache):
    """One-gene integer mutation for router EVOLUTION arms (C_EVO / C_CACHE_EVO; QA-GPT finding 10: the engine gets
    inherited local improvement, so the router gets the same (mu+lambda) algorithm). Step ~ N(0, 0.15 x range),
    at least 1, clipped to bounds; u_hi >= u_lo restored by clipping; cache genes untouched unless cache."""
    rng = random.Random("cb1:cmut:%s" % key)
    keys = sorted(C_BOUNDS) if cache else sorted(C_KEYS_NO_CACHE)
    g = keys[rng.randrange(len(keys))]
    lo, hi = C_BOUNDS[g]
    child = dict(c)
    if hi - lo == 1:
        child[g] = 1 - c[g] if (lo, hi) == (0, 1) else (hi if c[g] == lo else lo)
    else:
        step = int(round(rng.gauss(0, 0.15 * (hi - lo))))
        if step == 0:
            step = rng.choice((-1, 1))
        child[g] = min(hi, max(lo, c[g] + step))
    if child["u_hi"] < child["u_lo"]:
        if g == "u_lo":
            child["u_lo"] = child["u_hi"]
        else:
            child["u_hi"] = max(child["u_lo"], C_BOUNDS["u_hi"][0])
            child["u_lo"] = min(child["u_lo"], child["u_hi"])
    validate_c(child, cache)
    return child, {"kind": "router_gene", "gene": g, "from": c[g], "to": child[g]}
