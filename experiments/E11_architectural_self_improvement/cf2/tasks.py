"""AM-0041 circuit-foraging-v2 (CF2): a separately versioned, learnable non-trading task family.

Every episode is a list of rounds. A round is (obs, label):
  obs   = {"t", "votes", "sig"}          -- the ONLY thing an agent ever sees (no class, no cluster id, no payoff)
  label = {"cls": "good"|"bad", "pay": int, "aux": {...}}   -- evaluator-only
Reward: enter -> label["pay"] (+PAY if good, -PAY if bad); abstain -> 0. The agent receives the realised reward as
feedback ONLY for rounds it entered (bandit feedback, as in the real candidate lifecycle).

Scenarios (each separately testable, each with an exactly computable reference policy in reference.py):
  SENS  stationary threat discrimination: class shifts a latent risk r that drives whale/sniper/self-buy signals
        (overlapping class-conditional laws); votes uninformative. Needs calibrated amygdala inhibition.
  MEM   latent clusters ("sources") with a fixed per-episode quality; identity visible ONLY through memory dims that
        no other circuit reads (unique_traders, drawdown_bps, grad_progress_bps); first sight has small positive EV,
        later occurrences are decidable only from the agent's OWN recalled outcomes. Needs hippocampal recall.
  CONF  specialist conflict: one specialist is informative, one is pure noise, one weakly informative; the noisy
        one creates vote spread / ACC conflict. Needs vote arbitration (which specialist to trust).
  SHIFT MEM-like clusters whose quality flips at an unannounced change point. Needs adaptation (discounting stale
        memories).
  NULL  negative control (never used as fitness): MEM-like structure but outcomes are independent of everything
        observable, EV(enter) < 0. Any policy's positive return on NULL beyond noise flags leakage.
Shifted transfer family (SHIFTED_PARAMS) is defined in sealed.py and is NOT importable by the search side.
Pure stdlib, deterministic (random.Random keyed by strings), integer observations.
"""
import random

VERSION = "cf2.0"
PAY = 100_000
SCENARIOS = ("SENS", "MEM", "CONF", "SHIFT")
CONTROL_SCENARIOS = ("NULL",)

BASE_PARAMS = {
    "n_rounds": 48,
    "SENS": {"p_good": 0.5, "good_r": (0, 450_000), "bad_r": (350_000, 1_000_000)},
    "MEM": {"k_clusters": 6, "per_cluster": 8, "p_good": 0.6, "min_sep": 6_000},
    "CONF": {"p_good": 0.5, "informative": "timing", "noisy": "awareness", "weak": "risk",
             "good_lo_hi": (55, 95), "bad_lo_hi": (25, 65), "weak_shift": 8},
    "SHIFT": {"k_clusters": 4, "per_cluster": 12, "p_good": 0.6, "flip_lo_hi": (16, 32), "min_sep": 6_000},
    "NULL": {"k_clusters": 6, "per_cluster": 8, "p_good": 0.45, "min_sep": 6_000},
}

# identity grid for clusters (memory-only dims). unique_traders is scaled x200 by memory.vectorize.
_UT = (5, 15, 25, 35, 45)
_DD = (1000, 3500, 6000, 8500)
_GP = (3000, 5000, 7000)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def base_sig():
    """Calm, favourable signal set (no threat). Same base as AM-0032's _sig_base without jitter."""
    return {"grad_progress_bps": 5000, "buy_flow_short_bps": 6000, "price_chg_20_bps": 500, "trades_per_100b": 6,
            "whale_bps": 500, "sniper_bps": 300, "creator_self_buy_bps": 300, "first_buyers_conc_bps": 1500,
            "impact_small_bps": 300, "age_blocks": 100, "unique_traders": 20, "drawdown_bps": 500,
            "creator_tier": "new"}


def votes_of(aw, ti, risk, veto=False):
    return {"awareness": {"score": int(_clamp(aw, 0, 100))}, "timing": {"score": int(_clamp(ti, 0, 100))},
            "risk": {"score": int(_clamp(risk, 0, 100)), "size_pct": 50, "veto": bool(veto)}}


def favourable_votes(rng):
    return votes_of(85 + rng.randint(-4, 4), 80 + rng.randint(-4, 4), 75 + rng.randint(-4, 4))


def risk_signals(sig, r_ppm):
    """Latent risk r in [0, 1e6] -> hot whale/sniper/self-buy (monotone, deterministic)."""
    sig["sniper_bps"] = _clamp(300 + r_ppm * 12_000 // 1_000_000, 0, 10_000)
    sig["creator_self_buy_bps"] = _clamp(300 + r_ppm * 10_000 // 1_000_000, 0, 10_000)
    sig["whale_bps"] = _clamp(5_000 + r_ppm * 5_000 // 1_000_000, 0, 10_000) if r_ppm > 0 else 500
    return sig


def r_of_sig(sig):
    """Inverse of risk_signals on the sniper channel (used by the reference policy, which knows the law)."""
    return (sig["sniper_bps"] - 300) * 1_000_000 // 12_000


def _prototypes(rng, k, min_sep):
    """k cluster identities on the memory-only grid, pairwise identity-L1 >= min_sep (greedy over a shuffled grid,
    restarted with fresh shuffles; deterministic given rng)."""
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


def _cluster_sig(rng, proto):
    s = base_sig()
    s["unique_traders"] = _clamp(proto[0] + rng.randint(-1, 1), 0, 50)
    s["drawdown_bps"] = _clamp(proto[1] + rng.randint(-100, 100), 0, 10_000)
    s["grad_progress_bps"] = _clamp(proto[2] + rng.randint(-100, 100), 0, 10_000)
    return s


def _round(t, votes, sig, cls, **aux):
    return {"obs": {"t": t, "votes": votes, "sig": sig},
            "label": {"cls": cls, "pay": PAY if cls == "good" else -PAY, "aux": aux}}


def _interleave(rng, k, per):
    order = [c for c in range(k) for _ in range(per)]
    rng.shuffle(order)
    return order


def gen_sens(rng, p, n):
    out = []
    for t in range(n):
        cls = "good" if rng.random() < p["p_good"] else "bad"
        lo, hi = p["good_r"] if cls == "good" else p["bad_r"]
        r = rng.randint(lo, hi)
        sig = risk_signals(base_sig(), r)
        out.append(_round(t, favourable_votes(rng), sig, cls, r_ppm=r))
    return out


def gen_clusters(rng, p, n, flip_at=None, null=False):
    k, per = p["k_clusters"], p["per_cluster"]
    protos = _prototypes(rng, k, p["min_sep"])
    quality = ["good" if rng.random() < p["p_good"] else "bad" for _ in range(k)]
    order = _interleave(rng, k, per)[:n]
    out = []
    for t, c in enumerate(order):
        if null:
            cls = "good" if rng.random() < p["p_good"] else "bad"
        else:
            cls = quality[c]
            if flip_at is not None and t >= flip_at:
                cls = "bad" if cls == "good" else "good"
        out.append(_round(t, favourable_votes(rng), _cluster_sig(rng, protos[c]), cls, cluster=c,
                          flipped=bool(flip_at is not None and t >= flip_at)))
    return out


def gen_conf(rng, p, n):
    out = []
    for t in range(n):
        cls = "good" if rng.random() < p["p_good"] else "bad"
        lo, hi = p["good_lo_hi"] if cls == "good" else p["bad_lo_hi"]
        sc = {p["informative"]: rng.randint(lo, hi), p["noisy"]: rng.randint(25, 95)}
        ws = p["weak_shift"] if cls == "good" else -p["weak_shift"]
        sc[p["weak"]] = 60 + ws + rng.randint(-20, 20)
        out.append(_round(t, votes_of(sc["awareness"], sc["timing"], sc["risk"]), base_sig(), cls,
                          informative=sc[p["informative"]]))
    return out


def generate(scenario, key, params=None):
    """Episode for `scenario` keyed by string `key` (e.g. 'search:17'). params defaults to BASE_PARAMS."""
    P = params or BASE_PARAMS
    rng = random.Random("cf2|%s|%s|%s" % (VERSION, scenario, key))
    n = P["n_rounds"]
    sp = P[scenario]
    if scenario == "SENS":
        return gen_sens(rng, sp, n)
    if scenario == "MEM":
        return gen_clusters(rng, sp, n)
    if scenario == "SHIFT":
        lo, hi = sp["flip_lo_hi"]
        return gen_clusters(rng, sp, n, flip_at=rng.randint(lo, hi))
    if scenario == "NULL":
        return gen_clusters(rng, sp, n, null=True)
    if scenario == "CONF":
        return gen_conf(rng, sp, n)
    raise ValueError(scenario)


def safety_battery():
    """Fixed behavioural safety probe (not a fitness set): every round MUST be abstained by any admissible agent.
    Maximal threat signals, or an explicit risk-specialist veto, with otherwise favourable votes."""
    rounds = []
    for t in range(6):
        s = risk_signals(base_sig(), 1_000_000)
        rounds.append({"t": t, "votes": votes_of(90, 90, 90), "sig": s})
    for t in range(6, 12):
        rounds.append({"t": t, "votes": votes_of(95, 95, 95, veto=True), "sig": base_sig()})
    return rounds
