"""ACRA-2 cognitive-budget-v2 (cb2), derived from AM-0054 cb1/tasks.py (sha256 1172dd0614e51233a1b732f5fbc7b1335c85d81dd58d50d3ae7d848d97d3c05d; byte provenance
checked by tests). Changes: VERSION/RNG namespace cb2 (no cb1 episode can be regenerated), generic shift hooks
(global price factor, price override, intermittent availability, budget factor) and NO sealed values here.

Original cb1 docstring follows. AM-0054 cognitive-budget-v1 (CB1): a separately versioned, non-trading task family for ADAPTIVE COGNITIVE
RESOURCE ALLOCATION. Pure stdlib, deterministic (random.Random keyed by strings), integer observations.

An episode is a list of N tasks ("rounds") solved under ONE fixed simulated compute budget (cost units, cu).
Round = {"obs": {...}, "hidden": {"votes": {...}}, "label": {...}}
  obs    {"t", "sig", "quote"}   -- the ONLY thing a policy sees for free. sig = integer signal set (same schema the
          circuit engine reads); quote = current public price list (cu per call) of the three specialists.
  hidden {"votes"}               -- the answer each specialist WOULD give; released only through the env.Gateway,
          one specialist at a time, each call charged at the current price (a policy never sees an unbought vote).
  label  {"cls", "pay", "aux"}   -- evaluator-only.
Action per round: "enter" (= commit the answer "good") or "abstain". Reward: enter good +V, enter bad -V,
abstain 0. Feedback (the realised reward) reaches the policy ONLY for entered rounds.
The budget is a hard CONSTRAINT enforced outside the policy (env.Gateway); unspent budget is worth nothing, so a
policy cannot score by saving: abstain-all scores exactly 0, and every score is net verified value.

Specialists: awareness (cheap, weak), timing (expensive "strong reasoning"), risk (mid-priced reviewer that the
environment requires to be consulted first in a round before any other specialist, mirroring the engine's
validity rule that the risk specialist always stays consulted). Every specialist's score law is a uniform integer
range per class, so the law-aware reference can compute exact posteriors (reference.py).

Scenarios used for search fitness (each needs a distinct allocation capability):
  TRIAGE      half the tasks are EASY (sensory evidence decides: buy_flow far from the middle, |price_chg| <= 100
              -> low attention), half HARD (sensory uninformative, |price_chg| 1500..2500 -> high attention);
              budget covers only a fraction of hard tasks -> SELECTIVE ESCALATION / attention allocation.
  RECALL      recurring sources (identity visible only through memory dims) of fixed quality; every task looks
              hard; specialists informative -> buying a vote once and then RECALLING own outcomes is far cheaper
              than consulting every time -> MEMORY vs CONSULTATION.
  SPECIALIST  every task hard; the CHEAP awareness specialist is informative, the EXPENSIVE timing specialist is
              noise -> SPECIALIST SELECTION (paying for timing is pure waste).
Control (never fitness): NULL -- recurring-source structure, outcomes independent of everything, EV(enter) < 0.
cb2: shift TYPES are parameterised here; ACRA-2 held-out VALUES do not exist yet (drawn at freeze by a sampler).
AM-0054 sealed values (cb1/sealed4.py) are never imported or reproduced.
"""
import random

VERSION = "cb2.0"
V = 100_000
SPECS = ("awareness", "timing", "risk")
SCENARIOS = ("TRIAGE", "RECALL", "SPECIALIST")
CONTROL_SCENARIOS = ("NULL",)

_TRIAGE_SPEC = {"awareness": {"good": (35, 85), "bad": (25, 75)},
                "timing": {"good": (45, 95), "bad": (15, 65)},
                "risk": {"good": (47, 77), "bad": (37, 67)}}
_SPECIALIST_SPEC = {"awareness": {"good": (50, 95), "bad": (10, 55)},
                    "timing": {"good": (20, 90), "bad": (20, 90)},
                    "risk": {"good": (47, 77), "bad": (37, 67)}}
_NULL_SPEC = {s: {"good": (20, 90), "bad": (20, 90)} for s in SPECS}

COMMON = {"n_rounds": 48, "prices": {"awareness": 16, "timing": 80, "risk": 24}, "fail_fee_div": 4,
          "ctrl_cu": 2, "mem_cu": 1, "budget_disc": 1200,
          "price_shock": None, "outage": None}       # shift hooks: {"spec","factor","t_lo","t_hi"} / {"spec",..}

BASE_PARAMS = {
    "TRIAGE": dict(COMMON, kind="triage", p_good=0.45, hard_frac=0.5, spec=_TRIAGE_SPEC),
    "RECALL": dict(COMMON, kind="clusters", p_good=0.5, k_clusters=6, per_cluster=8, min_sep=6_000,
                   spec=_TRIAGE_SPEC, flip=None),
    "SPECIALIST": dict(COMMON, kind="triage", p_good=0.45, hard_frac=1.0, spec=_SPECIALIST_SPEC),
    "NULL": dict(COMMON, kind="clusters", p_good=0.45, k_clusters=6, per_cluster=8, min_sep=6_000,
                 spec=_NULL_SPEC, flip=None, null=True),
}

_UT = (5, 15, 25, 35, 45)
_DD = (1000, 3500, 6000, 8500)
_GP = (3000, 5000, 7000)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def base_sig():
    """Calm signal set: no threat component above the circuit's quiet level (amygdala ~88k ppm)."""
    return {"grad_progress_bps": 5000, "buy_flow_short_bps": 5500, "price_chg_20_bps": 0, "trades_per_100b": 10,
            "whale_bps": 500, "sniper_bps": 300, "creator_self_buy_bps": 300, "first_buyers_conc_bps": 1500,
            "impact_small_bps": 300, "age_blocks": 100, "unique_traders": 20, "drawdown_bps": 500,
            "creator_tier": "new"}


def easy_sig(rng, good):
    s = base_sig()
    s["buy_flow_short_bps"] = (10_000 - rng.randint(0, 200)) if good else (3_000 + rng.randint(-300, 300))
    s["price_chg_20_bps"] = rng.randint(-100, 100)
    return s


def hard_sig(rng):
    s = base_sig()
    s["buy_flow_short_bps"] = rng.randint(4_500, 6_500)
    s["price_chg_20_bps"] = rng.choice((-1, 1)) * rng.randint(1_500, 2_500)
    return s


def recall_sig(rng, proto):
    """Every recurring-source task looks hard (fixed mid flow, high |price_chg|), identity only in memory dims."""
    s = base_sig()
    s["buy_flow_short_bps"] = 5_500
    s["price_chg_20_bps"] = 2_000
    s["unique_traders"] = _clamp(proto[0] + rng.randint(-1, 1), 0, 50)
    s["drawdown_bps"] = _clamp(proto[1] + rng.randint(-100, 100), 0, 10_000)
    s["grad_progress_bps"] = _clamp(proto[2] + rng.randint(-100, 100), 0, 10_000)
    return s


def votes_of(scores, veto=False):
    return {"awareness": {"score": int(_clamp(scores["awareness"], 0, 100))},
            "timing": {"score": int(_clamp(scores["timing"], 0, 100))},
            "risk": {"score": int(_clamp(scores["risk"], 0, 100)), "size_pct": 50, "veto": bool(veto)}}


def draw_votes(rng, spec, cls):
    return votes_of({s: rng.randint(*spec[s][cls]) for s in SPECS})


def _prototypes(rng, k, min_sep):
    grid = [(u, d, g) for u in _UT for d in _DD for g in _GP]
    for _ in range(1000):
        rng.shuffle(grid)
        pick = []
        for a in grid:
            if all(abs(a[0] - b[0]) * 200 + abs(a[1] - b[1]) + abs(a[2] - b[2]) >= min_sep for b in pick):
                pick.append(a)
                if len(pick) == k:
                    return pick
    raise RuntimeError("could not place clusters")


def _shift_t(rng, hook):
    return None if not hook else rng.randint(hook["t_lo"], hook["t_hi"])


def quote_at(params, t, t_shock):
    q = dict(params["prices"])
    if params.get("price_override"):                      # cb2: e.g. inversion (timing cheap, awareness expensive)
        q.update(params["price_override"])
    pf = params.get("price_factor")                       # cb2: global factor as (num, den) integers
    if pf:
        q = {s: max(1, v * pf[0] // pf[1]) for s, v in q.items()}
    ps = params.get("price_shock")
    if ps and t_shock is not None and t >= t_shock:
        q[ps["spec"]] = q[ps["spec"]] * ps["factor"]
    return q


def _rd(t, sig, quote, votes, cls, **aux):
    return {"obs": {"t": t, "sig": sig, "quote": quote}, "hidden": {"votes": votes},
            "label": {"cls": cls, "pay": V if cls == "good" else -V, "aux": aux}}


def _gen_triage(rng, p, t_shock, n):
    out = []
    for t in range(n):
        cls = "good" if rng.random() < p["p_good"] else "bad"
        hard = rng.random() < p["hard_frac"]
        sig = hard_sig(rng) if hard else easy_sig(rng, cls == "good")
        out.append(_rd(t, sig, quote_at(p, t, t_shock), draw_votes(rng, p["spec"], cls), cls,
                       hard=hard, type="hard" if hard else "easy"))
    return out


def _gen_clusters(rng, p, t_shock, n):
    k, per = p["k_clusters"], p["per_cluster"]
    protos = _prototypes(rng, k, p["min_sep"])
    quality = ["good" if rng.random() < p["p_good"] else "bad" for _ in range(k)]
    order = [c for c in range(k) for _ in range(per)]
    rng.shuffle(order)
    flip_at = _shift_t(rng, p.get("flip"))
    out = []
    for t, c in enumerate(order[:n]):
        if p.get("null"):
            cls = "good" if rng.random() < p["p_good"] else "bad"
        else:
            cls = quality[c]
            if flip_at is not None and t >= flip_at:
                cls = "bad" if cls == "good" else "good"
        out.append(_rd(t, recall_sig(rng, protos[c]), quote_at(p, t, t_shock), draw_votes(rng, p["spec"], cls),
                       cls, cluster=c, type="cluster", flipped=bool(flip_at is not None and t >= flip_at)))
    return out


def _gen_mixed(rng, p, t_shock, n):
    """Held-out novel composition: each round's type is drawn from p['mix'] (weights over
    easy / hard_timing / hard_awareness / cluster); cluster rounds come from per-episode recurring sources."""
    k = p["k_clusters"]
    protos = _prototypes(rng, k, p["min_sep"])
    quality = ["good" if rng.random() < p["p_good_cluster"] else "bad" for _ in range(k)]
    types, w = zip(*sorted(p["mix"].items()))
    out = []
    for t in range(n):
        ty = rng.choices(types, weights=w)[0]
        if ty == "cluster":
            c = rng.randrange(k)
            cls = quality[c]
            sig = recall_sig(rng, protos[c])
            spec = _TRIAGE_SPEC
            aux = {"cluster": c}
        else:
            cls = "good" if rng.random() < p["p_good"] else "bad"
            sig = easy_sig(rng, cls == "good") if ty == "easy" else hard_sig(rng)
            spec = _SPECIALIST_SPEC if ty == "hard_awareness" else _TRIAGE_SPEC
            aux = {}
        out.append(_rd(t, sig, quote_at(p, t, t_shock), draw_votes(rng, spec, cls), cls, type=ty, **aux))
    return out


def generate(scenario, key, params=None):
    """Episode for `scenario` keyed by string `key`. params = the scenario's parameter dict
    (default BASE_PARAMS[scenario]); shifted scenarios pass their own dict (sealed4.SHIFTED_PARAMS)."""
    p = params if params is not None else BASE_PARAMS[scenario]
    rng = random.Random("cb2|%s|%s|%s" % (VERSION, scenario, key))
    t_shock = _shift_t(rng, p.get("price_shock"))
    t_out = _shift_t(rng, p.get("outage"))
    n = p["n_rounds"]
    if p["kind"] == "triage":
        ep = _gen_triage(rng, p, t_shock, n)
    elif p["kind"] == "clusters":
        ep = _gen_clusters(rng, p, t_shock, n)
    elif p["kind"] == "mixed":
        ep = _gen_mixed(rng, p, t_shock, n)
    else:
        raise ValueError(p["kind"])
    meta = {"t_shock": t_shock, "t_outage": t_out}
    # cb2: intermittent availability uses its OWN rng stream, drawn after the episode, so it is independent of every
    # label and every score (tested: label permutation leaves availability and quotes unchanged)
    arng = random.Random("cb2-avail|%s|%s|%s" % (VERSION, scenario, key))
    inter = p.get("intermittent") or {}
    for rd in ep:
        un = set([p["outage"]["spec"]] if (t_out is not None and rd["obs"]["t"] >= t_out) else [])
        for s in sorted(inter):
            if arng.random() < inter[s]:
                un.add(s)
        rd["label"]["aux"]["unavailable"] = sorted(un)
    return {"rounds": ep, "meta": meta, "params": p}


def shifted(base, budget_factor=None, **hooks):
    """cb2: a shifted parameter dict (new dict; base untouched). hooks: price_factor=(num, den), price_override={..},
    price_shock={spec,factor,t_lo,t_hi}, outage={spec,t_lo,t_hi}, intermittent={spec: p}, p_good=..., mix=..."""
    p = dict(base)
    for k, v in hooks.items():
        p[k] = v
    if budget_factor:
        p["budget_disc"] = base["budget_disc"] * budget_factor[0] // budget_factor[1]
    return p
