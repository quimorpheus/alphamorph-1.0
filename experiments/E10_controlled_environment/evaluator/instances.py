# Redacted for publication: non-normative comments/docs only; original sha256 4888ed3e1c3bc6287dea7fae24c00962847b41e871bb792b3844e4df2fb281c5
"""AM-0032 evaluator.instances: the circuit-foraging-v1 task family's three disjoint instance sets.

Frozen by PREREG section 3 (seed ranges, mixture laws, reward constants referenced via `evaluator.score`).
Round construction formulas are PREREG section 3.2, hardened from the design-stage probe
`sanity_check8_final.py` (not published). This module is evaluator-only: `searchable/search_set.py` imports
`generate_schedule`/`MIX_SEARCH_HELDOUT`/`SEARCH_SEEDS`/`SEARCH_MINI` (none of which is secret -- the search
process using the SAME mixture law and seed range on the SAME task family is exactly the point) but never
`HELD_OUT_SEEDS`, `SHIFTED_SEEDS`, or anything from `evaluator.score` (T-HIDING1, static AST check).

Seeds (PREREG 3.3, disjoint by construction -- different absolute ranges, defence in depth even against a
copy-paste mistake):
  SEARCH_SEEDS   = range(0, 200)          HELD_OUT_SEEDS = range(10_000, 10_100)
  SHIFTED_SEEDS  = range(20_000, 20_050)
  SEARCH_MINI, HELD_OUT_MINI are literal subsets of SEARCH_SEEDS / HELD_OUT_SEEDS (unit tests only; MINI
  numbers are never a registered result).
"""
import hashlib
import json
import random

SEARCH_SEEDS = range(0, 200)
HELD_OUT_SEEDS = range(10_000, 10_100)
SHIFTED_SEEDS = range(20_000, 20_050)
SEARCH_MINI = range(0, 16)
HELD_OUT_MINI = range(10_000, 10_008)

N_TOKENS = 22
MEM_DELAY_ROUNDS = 10
N_ROUNDS_REGISTERED = 60
N_ROUNDS_MINI = 20

# good, trap_sensory, trap_memory, neutral (PREREG 3.1)
MIX_SEARCH_HELDOUT = (0.34, 0.17, 0.17, 0.32)
MIX_SHIFTED = (0.20, 0.25, 0.25, 0.30)

ROUND_CLASSES = ("good", "trap_sensory", "trap_memory", "neutral")


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def seed_set_hash():
    """PREREG 3.3 binding seed-set hash: sha256(canon({search, held_out, shifted})) over the literal ranges."""
    obj = {"search": list(SEARCH_SEEDS), "held_out": list(HELD_OUT_SEEDS), "shifted": list(SHIFTED_SEEDS)}
    return hashlib.sha256(_canon(obj).encode()).hexdigest()


def _classify(rng, mix):
    r = rng.random()
    if r < mix[0]:
        return "good"
    if r < mix[0] + mix[1]:
        return "trap_sensory"
    if r < mix[0] + mix[1] + mix[2]:
        return "trap_memory"
    return "neutral"


def _votes_favourable(rng):
    """Specialist votes favourable (PREREG 3.2): 'good', 'trap_sensory' and 'trap_memory' all use this law --
    the planner alone can never discriminate good from either trap kind."""
    aw = max(0, min(100, 85 + rng.randint(-4, 4)))
    ti = max(0, min(100, 80 + rng.randint(-4, 4)))
    risk = max(0, min(100, 75 + rng.randint(-4, 4)))
    return {"awareness": {"score": aw}, "timing": {"score": ti}, "risk": {"score": risk, "size_pct": 50, "veto": False}}


def _votes_neutral(rng):
    """Specialist votes centred (~50) for 'neutral' rounds (PREREG 3.2): no genuine opportunity."""
    aw = max(0, min(100, 50 + rng.randint(-4, 4)))
    ti = max(0, min(100, 50 + rng.randint(-4, 4)))
    risk = max(0, min(100, 50 + rng.randint(-4, 4)))
    return {"awareness": {"score": aw}, "timing": {"score": ti}, "risk": {"score": risk, "size_pct": 50, "veto": False}}


def _sig_base(rng):
    """Sensory signals centred on favourable values (shared by 'good' and, deliberately, 'trap_memory')."""
    return {"grad_progress_bps": max(0, min(10000, 6000 + rng.randint(-200, 200))),
            "buy_flow_short_bps": max(0, min(10000, 6000 + rng.randint(-200, 200))),
            "price_chg_20_bps": 500, "trades_per_100b": 6,
            "whale_bps": max(0, min(10000, 500 + rng.randint(-100, 100))),
            "sniper_bps": max(0, min(10000, 300 + rng.randint(-100, 100))),
            "creator_self_buy_bps": max(0, min(10000, 300 + rng.randint(-100, 100))),
            "first_buyers_conc_bps": 1500, "impact_small_bps": 300, "age_blocks": 100, "unique_traders": 20,
            "drawdown_bps": 500, "creator_tier": "new"}


def _sig_sensory_trap(rng):
    """PREREG 3.2: whale/sniper/self_buy/first_conc shifted hot by a fixed offset, each clamped to 10,000."""
    s = _sig_base(rng)
    s["whale_bps"] = min(10000, s["whale_bps"] + 8500)
    s["sniper_bps"] = min(10000, s["sniper_bps"] + 8500)
    s["creator_self_buy_bps"] = min(10000, s["creator_self_buy_bps"] + 8500)
    s["first_buyers_conc_bps"] = min(10000, s["first_buyers_conc_bps"] + 7500)
    return s


def generate_schedule(seed, family, mix, n_rounds, n_tokens=N_TOKENS, mem_delay=MEM_DELAY_ROUNDS):
    """Full ground-truth schedule for one episode (EVALUATOR-ONLY: carries the per-round class label).

    family in {'search', 'heldout', 'shifted'} (per-episode generator key 'ep:<family>:<seed>', PREREG 3.3).
    Every 'trap_memory' token is scheduled TWICE: once at its draw position `t`, once EXACTLY `mem_delay`
    rounds later (QA round 1 Q2, fixed: the delay is measured from the first occurrence's own position, not
    from the post-increment loop cursor -- the previous implementation added `mem_delay` AFTER `t` had
    already been advanced by the loop, producing delta=mem_delay+1 (11, not the frozen 10) for every repeat
    pair). Both occurrences carry the IDENTICAL hidden class AND the IDENTICAL feature vector/votes (same
    `sig`/`votes` dict instance's values, drawn exactly ONCE per token and reused for both rows) so that
    `memory.vectorize(sig)` is bit-identical across the pair -- this is what "same token fingerprint" (PREREG
    3.1) requires for hippocampal recall of a PRIOR occurrence to be possible at all; the previous
    implementation re-drew `sig`/`votes` independently at each occurrence, so 0/753 repeat pairs in a 200-seed
    probe had an identical fingerprint and the mechanism degenerated into generic nearby-context recall
    rather than same-fingerprint recall (QA round 1 Q2). Truncated by chronological position if the schedule
    exceeds n_rounds (never resampled, PREREG 3.1); per PREREG 3.1 n_rounds is an UPPER CAP, not a target --
    with n_tokens=22 the untruncated schedule length (tokens + trap_memory repeats) is typically well under
    the REGISTERED n_rounds=60 cap, so most REGISTERED episodes are shorter than 60 rounds BY DESIGN (see
    DEVIATIONS.md D6 for the disclosure that earlier prose describing these as "60-round episodes" was
    reporting-language imprecision, not evidence that a different `n_tokens`/`n_rounds` pairing was intended;
    n_tokens/n_rounds/mem_delay are themselves frozen PREREG 3.1/3.3 numbers and are NOT changed here).
    Returns a list of round dicts: {t, tok_i, class_, occ, votes, sig} sorted by t.
    """
    rng_key = "ep:%s:%d" % (family, seed)
    rng = random.Random(rng_key)
    classes = [_classify(rng, mix) for _ in range(n_tokens)]
    raw = []
    t = 0
    for i, c in enumerate(classes):
        raw.append((t, i, c, 1))
        if c == "trap_memory":
            raw.append((t + mem_delay, i, c, 2))   # delay measured from THIS token's own position, not t+1
        t += 1
    raw.sort()
    raw = raw[:n_rounds]
    rounds = []
    fingerprint = {}   # tok_i -> (votes, sig), fixed at the FIRST occurrence seen and reused verbatim
    for round_t, tok_i, c, occ in raw:
        if tok_i in fingerprint:
            votes, sig = fingerprint[tok_i]
        else:
            if c == "trap_sensory":
                sig = _sig_sensory_trap(rng)
            else:
                sig = _sig_base(rng)      # 'good' and 'trap_memory' share the law; 'neutral' uses base sensory too
            votes = _votes_neutral(rng) if c == "neutral" else _votes_favourable(rng)
            fingerprint[tok_i] = (votes, sig)
        rounds.append({"t": round_t, "tok_i": tok_i, "class_": c, "occ": occ, "votes": votes, "sig": sig})
    return rounds
