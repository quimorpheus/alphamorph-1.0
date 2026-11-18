"""Circuit engine: pure, integer-only evaluation and the bounded settle loop.

evaluate(genome, weights, ctx) is a PURE function of its arguments (no clock, no randomness, no I/O, no floats):
the same ordered observations + recorded specialist votes + stored weights always give the same decision and
message list, which is what makes circuit hash chains replayable."""
from .model import (NODES, GO, NOGO, SPECIALISTS, PPM, MAX_ITERS, MIN_ALLOC_PPM, SNIPE_BLOCKS, make_message,
                    mulppm, clamp, ekey, VERSION, HOT_TRADES_PER_100B)

SENSORY = ("thalamus", "prefrontal", "hippocampus", "amygdala", "acc", "cerebellum", "dopamine")
CONVERGE_PPM = 1000
CHANNELS = ("curve", "flow", "momentum", "provenance", "votes")
REGIONS_OF_THREAT = {"sniper": "flow", "whale": "flow", "tax": "curve", "snipe": "curve", "full": "curve",
                     "self_buy": "provenance", "first_conc": "provenance", "history": "provenance"}
MAX_MESSAGES = 40


def _b(v, d=0):
    return d if v is None else v


def settle(genome, weights, ext, polarity=None, prev=None, legacy=False):
    """Bounded competition (v2). ext: {node: ppm drive}. polarity: {node: +1|-1} applied to that node's OUTGOING
    edges (hippocampus: a bad-outcome memory INHIBITS Go). prev: persisted activations (Go/No-Go carry a decayed
    fraction into the next decision).
    Why not winner-take-all: with additive inhibition a saturated No-Go (1_000_000) subtracts >= 300_000 from Go and a
    clamp at 0 makes the loss permanent. Here inhibition is SHUNTING (divisive) and normalised by total drive:
      sensory   a' = clamp(ext + excitation - inhibition)                       (unchanged, additive)
      go/no-go  target = clamp(ext + excitation, 0, PPM) * PPM / (PPM + inhibition)
                a' = leak*a + (1-leak)*target                                   (convex => always in [0, PPM])
    Properties (tested): inhibition is monotone (more inhibition never raises the target) but a node with positive
    excitation never reaches 0 however strong the rival; a rival can lower it to at most E/(1+I). Which side wins is
    decided by the margin/floor thresholds and by the ABSOLUTE vetoes in evaluate(), not by saturation.
    sum over edges = sign * (w * (1-edge_decay)^it) * polarity(src) * a[src]; stops at genome['iters'] (<=4) or when no
    node moved more than CONVERGE_PPM. legacy=True runs the v1 winner-take-all (diagnostics only)."""
    if legacy:
        return settle_wta(genome, weights, ext, polarity, prev)
    polarity = polarity or {}
    iters = min(MAX_ITERS, genome["iters"])
    leak, carry = genome["leak_ppm"], genome["carry_ppm"]
    prev = prev or {}
    act = {}
    for n in NODES:
        e = clamp(ext.get(n, 0), 0, PPM)
        act[n] = e if n in SENSORY else clamp(mulppm(carry, prev.get(n, 0)) + e, 0, PPM)
    edges = [(e["src"], e["dst"], weights.get(ekey(e["src"], e["dst"]), e["w"]), e["sign"], e["decay"])
             for e in genome["edges"]]
    gain = {ekey(s, d): PPM for s, d, _, _, _ in edges}
    used = 0
    moved = 0
    for _ in range(iters):
        used += 1
        exc = dict.fromkeys(NODES, 0)
        inh = dict.fromkeys(NODES, 0)
        for s, d, w, sg, dec in edges:
            t = sg * mulppm(mulppm(w, gain[ekey(s, d)]), polarity.get(s, 1) * act[s])
            if t >= 0:
                exc[d] += t
            else:
                inh[d] -= t
        new = {}
        for n in NODES:
            e = clamp(ext.get(n, 0), 0, PPM)
            if n in SENSORY:
                new[n] = clamp(e + exc[n] - inh[n], 0, PPM)
            else:
                target = clamp(e + exc[n], 0, PPM) * PPM // (PPM + inh[n])
                new[n] = mulppm(leak, act[n]) + mulppm(PPM - leak, target)
        moved = max(abs(new[n] - act[n]) for n in NODES)
        act = new
        for s, d, _, _, dec in edges:
            k = ekey(s, d)
            gain[k] = mulppm(gain[k], PPM - dec)
        if moved <= CONVERGE_PPM:
            break
    contribs = []
    for s, d, w, sg, dec in edges:
        if d in (GO, NOGO):
            contribs.append([ekey(s, d), sg, polarity.get(s, 1) * act[s] if s in SENSORY else act[s]])
    return {"act": act, "iters": used, "converged": moved <= CONVERGE_PPM, "contribs": contribs}


def settle_wta(genome, weights, ext, polarity=None, prev=None):
    """LEGACY (v1) winner-take-all settle, kept ONLY so the diagnostic harness can measure before/after. Measured on
    live data it locks GO at 0 (NOGO saturates at 1_000_000 and mutual inhibition clamps GO below zero). Bounded recurrent settle. ext: {node: ppm drive}. polarity: {node: +1|-1} applied to that node's OUTGOING
    edges (hippocampus uses it: a bad-outcome memory INHIBITS the Go drive). prev: persisted activations
    (the Go/No-Go nodes carry a decayed fraction into the next decision).
    Update (synchronous, so iteration order cannot matter):
      sensory   a' = clamp(ext + sum_in)
      go/no-go  a' = clamp(leak*a + ext + sum_in)        (leaky integrator; No-Go also gets its bias via ext)
    sum_in over edges = sign * (w * (1-edge_decay)^it) * polarity(src) * a[src]. Stops at genome['iters'] (<=4) or
    when no node moved more than CONVERGE_PPM."""
    polarity = polarity or {}
    iters = min(MAX_ITERS, genome["iters"])
    leak, carry = genome["leak_ppm"], genome["carry_ppm"]
    prev = prev or {}
    act = {}
    for n in NODES:
        e = clamp(ext.get(n, 0), 0, PPM)
        act[n] = e if n in SENSORY else clamp(mulppm(carry, prev.get(n, 0)) + e, 0, PPM)
    edges = [(e["src"], e["dst"], weights.get(ekey(e["src"], e["dst"]), e["w"]), e["sign"], e["decay"])
             for e in genome["edges"]]
    gain = {ekey(s, d): PPM for s, d, _, _, _ in edges}
    used = 0
    moved = 0
    for _ in range(iters):
        used += 1
        acc = dict.fromkeys(NODES, 0)
        for s, d, w, sg, dec in edges:
            k = ekey(s, d)
            eff = mulppm(w, gain[k])
            acc[d] += sg * mulppm(eff, polarity.get(s, 1) * act[s])
        new = {}
        for n in NODES:
            e = clamp(ext.get(n, 0), 0, PPM)
            if n in SENSORY:
                new[n] = clamp(e + acc[n], 0, PPM)
            else:
                new[n] = clamp(mulppm(leak, act[n]) + e + acc[n], 0, PPM)
        moved = max(abs(new[n] - act[n]) for n in NODES)
        act = new
        for s, d, _, _, dec in edges:
            k = ekey(s, d)
            gain[k] = mulppm(gain[k], PPM - dec)
        if moved <= CONVERGE_PPM:
            break
    # contributions seen by the Go/No-Go nodes at the final state (what learning will credit/blame)
    contribs = []
    for s, d, w, sg, dec in edges:
        if d in (GO, NOGO):
            contribs.append([ekey(s, d), sg, polarity.get(s, 1) * act[s] if s in SENSORY else act[s]])
    return {"act": act, "iters": used, "converged": moved <= CONVERGE_PPM, "contribs": contribs}


# ------------------------------------------------------------------ evidence -> drives
def salience(sig, combined_ppm):
    """Per-channel salience in ppm (how much this evidence stands out). Unknown (None) => 0."""
    g = _b(sig.get("grad_progress_bps"))
    chg = abs(_b(sig.get("price_chg_20_bps")))
    vel = min(30, _b(sig.get("trades_per_100b")))
    prov = (min(300_000, _b(sig.get("creator_self_buy_bps")) * 30)
            + min(300_000, max(0, _b(sig.get("first_buyers_conc_bps")) - 4000) * 50)
            + (200_000 if sig.get("creator_tier") in ("unknown", "new") else 0))
    return {"curve": clamp(g * 100, 0, PPM),
            "flow": clamp(vel * 20_000 + _b(sig.get("whale_bps")) * 40 + _b(sig.get("sniper_bps")) * 40, 0, PPM),
            "momentum": clamp(chg * 200, 0, PPM),
            "provenance": clamp(prov, 0, PPM),
            "votes": clamp(abs(combined_ppm - 500_000) * 2, 0, PPM)}


def route(sal, top_k):
    """Thalamus top-k routing: the k most salient channels with sal>0 pass (ties broken by name)."""
    order = sorted(CHANNELS, key=lambda c: (-sal[c], c))
    return [c for c in order if sal[c] > 0][:top_k]


def _noisy_or(parts):
    keep = PPM
    for p in parts:
        keep = mulppm(keep, PPM - clamp(p, 0, PPM))
    return PPM - keep


def threat(sig, tax_bps, passed):
    """Amygdala: noisy-or of bounded components. Each component belongs to a channel and is only seen if the
    thalamus routed that channel. Returns (threat_ppm, {component: ppm})."""
    comp = {}
    age = sig.get("age_blocks")
    comp["sniper"] = mulppm(_b(sig.get("sniper_bps")) * 100, 500_000)
    comp["whale"] = mulppm(max(0, _b(sig.get("whale_bps")) - 5000) * 200, 500_000)
    comp["tax"] = clamp(_b(tax_bps) * 400, 0, PPM)
    comp["snipe"] = (clamp((SNIPE_BLOCKS + 1 - age) * 500_000 // (SNIPE_BLOCKS + 1), 0, 500_000)
                     if age is not None and age <= SNIPE_BLOCKS else 0)
    comp["full"] = clamp((_b(sig.get("grad_progress_bps")) - 8000) * 500, 0, PPM)
    comp["self_buy"] = mulppm(_b(sig.get("creator_self_buy_bps")) * 100, 500_000)
    comp["first_conc"] = clamp((_b(sig.get("first_buyers_conc_bps")) - 6000) * 100, 0, 400_000)
    hist = 0
    if _b(sig.get("creator_prior_launches")) >= 3 and _b(sig.get("creator_prior_win_bps"), 10000) < 1000:
        hist += 300_000
    if sig.get("creator_tier") in ("unknown", "new"):
        hist += 60_000
    comp["history"] = hist
    seen = {k: (v if REGIONS_OF_THREAT[k] in passed else 0) for k, v in comp.items()}
    return _noisy_or(sorted(seen.values())), seen


def hippo_drive(mem, legacy=False):
    """mem: {'n', 'mean_ret_ppm', 'k', 'neff_ppm'} -> (activation ppm, polarity).
    Evidence is counted in OWN-episode equivalents (`neff_ppm`: a baseline episode only counts `mem_base_w_ppm` of one)
    and at least 2 are needed. Confidence scales with neff/k, so a thin baseline-only prior can only whisper."""
    n = mem.get("n", 0)
    neff = n * PPM if legacy else mem.get("neff_ppm", n * PPM)
    if neff < 2 * PPM:
        return 0, 1
    m = mem["mean_ret_ppm"]
    conf = clamp(neff // max(1, mem.get("k", n)), 0, PPM)
    return mulppm(clamp(abs(m) * 8, 0, PPM), conf), (1 if m >= 0 else -1)


# ------------------------------------------------------------------ sensory independence (v2)
SENS_SIZE_CAP_PCT = 30      # a sensory-only entry (no specialist votes) never uses more than 30% of the cap room


def sensory_proposal(sig):
    """Deterministic, evidence-only go-drive from the signals (no votes, no LLM, no clock). Returns (ppm, channels).
    Unknown signals contribute 0 (conservative). Weights flow 3, velocity 2, momentum 2, curve 2, provenance 1 / 10."""
    ch = {}
    bf = sig.get("buy_flow_short_bps")
    ch["flow"] = clamp((bf - 4500) * 180, 0, PPM) if bf is not None else 0
    ch["velocity"] = min(10, _b(sig.get("trades_per_100b"))) * 60_000
    chg = sig.get("price_chg_20_bps")
    ch["momentum"] = clamp(chg * 300, 0, PPM) if chg is not None else 0
    gp = sig.get("grad_progress_bps")
    if gp is None:
        ch["curve"] = 0
    else:
        base = 200_000 if gp < 300 else 600_000 - clamp((gp - 7000) * 200, 0, 600_000)
        ch["curve"] = clamp(base - _b(sig.get("impact_small_bps")) * 2000, 0, PPM)
    tier = {"proven": 700_000, "serial": 450_000, "new": 300_000}.get(sig.get("creator_tier"), 250_000)
    ch["provenance"] = clamp(tier - _b(sig.get("creator_self_buy_bps")) * 200, 0, PPM)
    score = (3 * ch["flow"] + 2 * ch["velocity"] + 2 * ch["momentum"] + 2 * ch["curve"] + ch["provenance"]) // 10
    return clamp(score, 0, PPM), ch


def regime_of(sig):
    """Coarse deterministic market state used to specialise candidates: trade velocity x price direction.
    Unknown velocity counts as cold, unknown change as flat (=> up)."""
    hot = _b(sig.get("trades_per_100b")) >= HOT_TRADES_PER_100B
    up = _b(sig.get("price_chg_20_bps")) >= 0
    return ("hot_" if hot else "cold_") + ("up" if up else "down")


def evaluate(genome, weights, ctx, legacy=False, relax=()):
    """ctx: {sig, votes, tax_bps, mem:{n,mean_ret_ppm,k,neff_ppm?}, friction_ppm, da_ppm, prev_act, vote_thr, refs,
    queried?}. Returns the full decision record (all ints / short enums) incl. messages for the circuit event stream.
    legacy=True reproduces the v1 behaviour (missing vote => specialist_failed, winner-take-all settle, n>=2 memory)
    ONLY for the diagnostic before/after comparison.
    Votes missing => the circuit decides on SENSORY evidence alone (reason 'sensory_only'); `inference` records
    present | missing (votes were wanted/queried but absent) | not_requested (attention too low to be worth asking).
    relax: DIAGNOSTIC ONLY, a set of stage names ('votes','attention','memory','threat','acc','plan','margin','settle')
    whose gate is skipped, used by circuits.diagnose to measure which single stage binds. Never set in production."""
    relax = frozenset(relax)
    sig, votes, t = ctx["sig"], ctx.get("votes") or {}, ctx.get("t", 0)
    refs = list(ctx.get("refs", []))[:8]
    alloc = genome["alloc"]
    consulted = [r for r in SPECIALISTS if alloc[r] >= MIN_ALLOC_PPM]
    out = {"v": VERSION, "consulted": consulted, "act": {}, "iters": 0, "converged": True, "contribs": [],
           "threat_ppm": 0, "components": {}, "go_ppm": 0, "nogo_ppm": 0, "combined_ppm": None, "spread_ppm": None,
           "size_pct": 0, "gate": [], "memory": ctx.get("mem", {}), "action": "abstain", "reason": "",
           "strength_ppm": 0, "polarity": 1, "inference": "present", "sens_ppm": 0, "plan_ppm": 0,
           "attention_ppm": 0, "request": None, "source": "ensemble"}
    msgs = []
    missing = [r for r in consulted if not isinstance(votes.get(r), dict)]
    if "memory" in relax and ctx.get("mem", {}).get("mean_ret_ppm", 0) < 0:
        ctx = dict(ctx, mem={"n": 0, "mean_ret_ppm": 0, "k": 5, "refs": [], "neff_ppm": 0})   # drop NEGATIVE memory only
    if legacy and missing and "votes" not in relax:
        out["reason"] = "specialist_failed:" + ",".join(missing)
        msgs.append(make_message("prefrontal", GO, t, refs, 0, "-", "veto", why="specialist_failed"))
        out["messages"] = msgs
        return out
    have_votes = not missing
    sens, sens_ch = sensory_proposal(sig)
    out["sens_ppm"] = sens
    if have_votes:
        for r in consulted:
            msgs.append(make_message(r, "prefrontal", t, refs, votes[r]["score"] * 10_000, "+", "vote"))
        wsum = sum(alloc[r] for r in consulted)
        scores = {r: votes[r]["score"] * 10_000 for r in consulted}
        combined = sum(alloc[r] * scores[r] for r in consulted) // wsum
        spread = max(scores.values()) - min(scores.values())
        vthr = ctx.get("vote_thr", 55) * 10_000
        split = len({s >= vthr for s in scores.values()}) > 1
        size_pct = votes["risk"]["size_pct"] if "risk" in consulted else genome["default_size_pct"]
        blend = 0 if legacy else genome["sens_blend_ppm"]
        plan_ppm = (combined * (PPM - blend) + sens * blend) // PPM
        plan_ok = plan_ppm >= genome["enter_ppm"]
        sal_votes = combined
    else:
        out["source"] = "sensory"
        combined = spread = None
        split = False
        scores = {}
        size_pct = min(genome["default_size_pct"], SENS_SIZE_CAP_PCT)
        plan_ppm = sens
        plan_ok = sens >= genome["sens_enter_ppm"]
        sal_votes = sens
        msgs.append(make_message("market", "prefrontal", t, refs, sens, "+", "sensory", **{k: v // 1000 for k, v in
                                                                                         sorted(sens_ch.items())}))
    # a risk specialist that DID answer keeps its absolute veto even when the other votes are missing
    risk_veto = ("risk" in consulted and isinstance(votes.get("risk"), dict) and bool(votes["risk"].get("veto")))
    out.update(combined_ppm=combined, spread_ppm=spread, size_pct=size_pct, plan_ppm=plan_ppm)
    # thalamus
    sal = salience(sig, sal_votes)
    if not have_votes:
        sal["votes"] = 0                       # no vote evidence to attend to
    passed = route(sal, genome["top_k"])
    out["gate"] = passed
    th_ext = sum(sal[c] for c in passed) // len(passed) if passed else 0
    out["attention_ppm"] = th_ext
    for c in passed:
        msgs.append(make_message("thalamus", "prefrontal" if c == "votes" else "amygdala", t, refs, sal[c], "+",
                                 "attention", channel=c))
    # amygdala
    thr_ppm, comps = threat(sig, ctx.get("tax_bps"), passed)
    out["threat_ppm"], out["components"] = thr_ppm, comps
    # inference worth requesting? (attention above threshold, not already hopeless, not vetoed); never calls anything
    if not have_votes:
        want = (th_ext >= genome["attn_request_ppm"] and thr_ppm < genome["veto_ppm"] and not risk_veto and not legacy)
        if want:
            out["request"] = {"specialists": list(consulted), "attention_ppm": th_ext}
        out["inference"] = "missing" if (want or ctx.get("queried")) else "not_requested"
        if want:
            msgs.append(make_message("thalamus", "engine", t, refs, th_ext, "+", "request", n=len(consulted)))
    # hippocampus
    mem = ctx.get("mem", {})
    h_act, pol = hippo_drive(mem, legacy)
    out["polarity"] = pol
    # ACC (pre-settle conflict; dopamine surprise arrives through its edge)
    conflict = clamp(max(0, spread - 200_000) * 2 + (100_000 if split else 0), 0, PPM) if have_votes else 0
    if pol < 0 and plan_ok:
        conflict = clamp(conflict + h_act // 2, 0, PPM)
    cere = clamp((ctx.get("friction_ppm", 0) + 100 * _b(sig.get("impact_small_bps"))) * 8, 0, PPM)
    ext = {"thalamus": th_ext, "prefrontal": plan_ppm, "hippocampus": h_act, "amygdala": thr_ppm, "acc": conflict,
           "cerebellum": cere, "dopamine": ctx.get("da_ppm", 0), NOGO: genome["nogo_bias_ppm"]}
    r = settle(genome, weights, ext, polarity={"hippocampus": pol}, prev=ctx.get("prev_act"),
               legacy=legacy and "settle" not in relax)
    act = r["act"]
    out.update(act=act, iters=r["iters"], converged=r["converged"], contribs=r["contribs"],
               go_ppm=act[GO], nogo_ppm=act[NOGO])
    if mem.get("n", 0) >= 1:
        msgs.append(make_message("hippocampus", GO, t, list(mem.get("refs", []))[:8], h_act,
                                 "+" if pol > 0 else "-", "memory", n=mem["n"], mean_ret_ppm=mem["mean_ret_ppm"]))
    if thr_ppm:
        msgs.append(make_message("amygdala", NOGO, t, refs, thr_ppm, "+", "threat"))
    if conflict:
        msgs.append(make_message("acc", NOGO, t, refs, act["acc"], "+", "conflict"))
    msgs.append(make_message("cerebellum", GO, t, refs, cere, "-", "cost"))
    msgs.append(make_message("prefrontal", GO, t, refs, plan_ppm, "+", "plan", size_pct=size_pct, horizon_blocks=200))
    margin = act[GO] - act[NOGO]
    out["strength_ppm"] = clamp(abs(margin), 0, PPM)
    # decision order is fixed so the recorded reason is unambiguous. risk_veto and threat_veto are ABSOLUTE and
    # independent of the competition: no go/no-go margin, plan strength or memory can override them.
    if risk_veto:
        why = "risk_veto"
    elif thr_ppm >= genome["veto_ppm"] and "threat" not in relax:
        why = "threat_veto"
    elif act["acc"] >= genome["acc_abstain_ppm"] and "acc" not in relax:
        why = "acc_conflict"
    elif not have_votes and th_ext < genome["req_floor_ppm"] and "attention" not in relax and not legacy:
        why = "no_attention"
    elif not plan_ok and "plan" not in relax:
        why = "no_plan"
    elif ("margin" not in relax and (margin < genome["go_margin_ppm"] or act[GO] < genome["go_floor_ppm"])):
        why = "nogo"
    else:
        why = ""
    if why in ("risk_veto", "threat_veto", "acc_conflict"):
        msgs.append(make_message("prefrontal" if why == "risk_veto" else "amygdala" if why == "threat_veto" else "acc",
                                 GO, t, refs, PPM if why != "acc_conflict" else act["acc"], "-", "veto", why=why))
    out["action"] = "enter" if not why else "abstain"
    if have_votes or why in ("risk_veto", "threat_veto", "acc_conflict"):
        out["reason"] = why or "go"
    else:
        out["reason"] = "sensory_only" if not why else "sensory_only:" + why
    msgs.append(make_message("basal_ganglia_go", "out", t, refs, out["strength_ppm"], "+" if margin >= 0 else "-",
                             "decision", action=out["action"], go=act[GO], nogo=act[NOGO]))
    out["messages"] = msgs[:MAX_MESSAGES]
    return out
