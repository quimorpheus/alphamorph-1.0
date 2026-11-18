"""Uncertainty-aware, baseline-anchored model selection on the RESEARCH_HYPOTHETICAL evidence. Pure functions.

Unit of evidence: one evaluated cohort decision (key policy:token:obs_id, deduplicated: evaluating the same decision twice
counts once). Per-decision value v = ret_ppm if the model ENTERED else 0, minus `cost_penalty_ppm_per_micro` x the decision's
inference cost (the same cost adjustment as the existing fitness). A hold in a bad market is worth 0 (not penalised beyond its
inference cost); every losing entry subtracts.

Ranking: lower confidence bound (LCB) of the mean value; the mean is shrunk toward the cohort mean (weight k pseudo-tokens),
the standard error is floored by the cohort dispersion and clustered by token (decisions on one token overlap in time).
Few decisions => wide bound => low rank, never a lucky high rank. Evidence gate: below `research_min_decisions` decisions (or
`promote_min_tokens` tokens) the LCB is capped at the LCB of "no information" (cohort mean, k pseudo-tokens), so a model
with a handful of lucky decisions cannot outrank one with real evidence. Cohort mean/dispersion come from models that pass
the gate (decision-weighted) so a lucky tiny sample cannot move its own prior.

FROZEN baselines are evaluated on the SAME rows (paired, by decision): always_hold (v=0), fixed_rule (enter iff trades>=6 and
buy_pct>=60 at decision time), paper_champion (enter iff the deterministic paper champion had already entered that token at the
decision timestamp; champion identity is a frozen reference). Baselines carry no inference cost.

A model is PROMOTABLE (finalist/funded) only if ALL hold:
  1. >= `research_min_decisions` evaluated decisions on >= `promote_min_tokens` distinct tokens;
  2. for EVERY available baseline, the LCB of the paired mean difference (model - baseline) is > 0 at level alpha/m_eff
     (Bonferroni, one-sided Student-t), i.e. it beats the BEST baseline, not the average one;
  3. mean value after costs > 0;
  4. first half vs second half of its evaluated decisions (by observation id) both have mean value > 0 (walk-forward sign
     agreement).
Nothing else promotes: if every model is losing, `promotable` is empty and `funded_empty_reason` says why. The least-bad
model is never funded.

Test count m_eff (documented rule): among models with >= `research_min_decisions` decisions, policies of the same model id
collapse to one test; then models whose per-token mean-value vectors correlate >= `corr_threshold_pct`% on >= 8 common tokens
are merged (connected components); m_eff = number of components (>= 1). Near-copies therefore do not inflate the Bonferroni
correction; independent models do (t grows with m_eff).
"""
import math
from statistics import NormalDist

from .research_eval import _cluster_var_of_mean

BASELINES = ("always_hold", "fixed_rule", "paper_champion")
RULE_MIN_TRADES, RULE_MIN_BUY_PCT = 6, 60
MIN_COMMON_TOKENS = 8
_N = NormalDist()


def t_crit(alpha_one_sided, df):
    """Student-t upper quantile (Cornish-Fisher expansion of the normal quantile). df < 3 => 12 (very uncertain)."""
    if df < 3:
        return 12.0
    z = _N.inv_cdf(1 - min(max(alpha_one_sided, 1e-12), 0.499))
    g1 = (z ** 3 + z) / 4
    g2 = (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96
    g3 = (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / 384
    return z + g1 / df + g2 / df ** 2 + g3 / df ** 3


def dedupe(rows):
    """One row per decision key; resolved rows only."""
    out = {}
    for r in rows:
        if r.get("status") == "resolved" and r.get("ret_ppm") is not None:
            out.setdefault(r["k"], r)
    return sorted(out.values(), key=lambda r: (r["obs_id"], r["k"]))


def value(r, penalty):
    v = r["ret_ppm"] if r["action"] == "enter" else 0
    return v - penalty * (r.get("cost_micro") or 0)


def baseline_value(name, r, champ=None):
    if name == "always_hold":
        return 0
    if name == "fixed_rule":
        ok = (r.get("trades") or 0) >= RULE_MIN_TRADES and (r.get("buy_pct") or 0) >= RULE_MIN_BUY_PCT
        return r["ret_ppm"] if ok else 0
    if name == "paper_champion":
        t = (champ or {}).get(r["token"])
        return r["ret_ppm"] if t is not None and r.get("ts") is not None and t <= r["ts"] else 0
    raise KeyError(name)


def _sd(xs):
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def bound(xs, toks, prior_mean, k, pooled_sd, alpha):
    """Shrunk mean and one-sided LCB. G = distinct tokens (cluster = token)."""
    n = len(xs)
    G = len(set(toks))
    if n == 0:
        se = pooled_sd / math.sqrt(max(k, 1))
        t = t_crit(alpha, max(k - 1, 0))
        return {"n": 0, "n_tokens": 0, "mean": None, "shrunk": prior_mean, "se": se, "t": t, "lcb": prior_mean - t * se}
    m = sum(xs) / n
    v = _cluster_var_of_mean(xs, toks)
    se_c = math.sqrt(v) if v is not None else 0.0
    se_iid = _sd(xs) / math.sqrt(n)
    se = max(se_c, se_iid, pooled_sd / math.sqrt(G), pooled_sd / math.sqrt(G + k))
    shrunk = (G * m + k * prior_mean) / (G + k)
    t = t_crit(alpha, max(G - 1, 0))
    return {"n": n, "n_tokens": G, "mean": m, "shrunk": shrunk, "se": se, "t": t, "lcb": shrunk - t * se}


def effective_tests(vecs, model_of, corr_threshold):
    """vecs: {policy: {token: mean value}}; model_of: {policy: model id}. -> (m_eff, groups)."""
    pols = sorted(vecs)
    parent = {p: p for p in pols}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_model = {}
    for p in pols:
        by_model.setdefault(model_of.get(p, p), []).append(p)
    for ps in by_model.values():
        for q in ps[1:]:
            parent[find(q)] = find(ps[0])
    for i, a in enumerate(pols):
        for b in pols[i + 1:]:
            if find(a) == find(b):
                continue
            common = sorted(set(vecs[a]) & set(vecs[b]))
            if len(common) < MIN_COMMON_TOKENS:
                continue
            x, y = [vecs[a][t] for t in common], [vecs[b][t] for t in common]
            sx, sy = _sd(x), _sd(y)
            if sx == 0 or sy == 0:
                if sx == sy:                    # both constant: indistinguishable
                    parent[find(a)] = find(b)
                continue
            mx, my = sum(x) / len(x), sum(y) / len(y)
            r = sum((p - mx) * (q - my) for p, q in zip(x, y)) / ((len(x) - 1) * sx * sy)
            if r >= corr_threshold:
                parent[find(a)] = find(b)
    groups = {}
    for p in pols:
        groups.setdefault(find(p), []).append(p)
    return max(1, len(groups)), sorted(groups.values())


def _token_means(rows, penalty):
    by = {}
    for r in rows:
        by.setdefault(r["token"], []).append(value(r, penalty))
    return {t: sum(v) / len(v) for t, v in by.items()}


def _r(x, nd=1):
    return None if x is None else round(x, nd)


def evaluate(rows_by_policy, cfg, model_of=None, champion_entries=None, epoch=None):
    """rows_by_policy: {policy: [research_outcomes rows]}. cfg keys: cost_penalty_ppm_per_micro, research_min_decisions,
    promote_min_tokens, promote_alpha_milli (family-wise one-sided alpha x 1000), shrink_k, corr_threshold_pct."""
    pen = cfg.get("cost_penalty_ppm_per_micro", 0)
    N = cfg.get("research_min_decisions", 30)
    min_tok = cfg.get("promote_min_tokens", 8)
    alpha_fw = cfg.get("promote_alpha_milli", 50) / 1000.0
    k = cfg.get("shrink_k", 10)
    thr = cfg.get("corr_threshold_pct", 80) / 100.0
    model_of = model_of or {}
    from .epoch import clean_research
    # clean evaluation epoch (epoch.py): only decisions with obs_id > epoch are evidence (None => every row, legacy)
    rows = {p: dedupe(clean_research(rs, epoch)) for p, rs in rows_by_policy.items()}
    # cohort mean/dispersion: decision-weighted, from models with enough evidence when any exist (a lucky tiny sample must
    # not move the prior it is shrunk toward)
    solid = [rs for rs in rows.values() if len(rs) >= N] or [rs for rs in rows.values() if rs]
    allv = [value(r, pen) for rs in solid for r in rs]
    pooled_sd = _sd(allv)
    cohort_mean = sum(allv) / len(allv) if allv else 0.0
    tested = [p for p, rs in rows.items() if len(rs) >= N]
    m_eff, groups = effective_tests({p: _token_means(rows[p], pen) for p in tested}, model_of, thr) if tested else (1, [])
    alpha_each = alpha_fw / m_eff
    pool = {}
    for rs in rows.values():
        for r in rs:
            pool.setdefault((r["token"], r["obs_id"]), r)
    pool = sorted(pool.values(), key=lambda r: (r["obs_id"], r["token"]))
    bl = {}
    for b in BASELINES:
        if b == "paper_champion" and not champion_entries:
            bl[b] = {"available": False}
            continue
        xs = [baseline_value(b, r, champion_entries) for r in pool]
        bl[b] = {"available": True, "n": len(xs), "n_tokens": len({r["token"] for r in pool}),
                 "mean_ppm": _r(sum(xs) / len(xs)) if xs else None}
    use = [b for b in BASELINES if bl[b]["available"]]
    models = {}
    prior = bound([], [], cohort_mean, k, pooled_sd, alpha_each)
    for p, rs in rows.items():
        toks = [r["token"] for r in rs]
        xs = [value(r, pen) for r in rs]
        own = bound(xs, toks, cohort_mean, k, pooled_sd, alpha_each)
        thin = len(rs) < N or own["n_tokens"] < min_tok
        if thin and own["lcb"] is not None:
            own["lcb"] = min(own["lcb"], prior["lcb"])      # evidence gate: below N a model ranks no better than "no information"
        info = {"n_evaluated": len(rs), "n_tokens": own["n_tokens"], "mean_value_ppm": _r(own["mean"]),
                "shrunk_mean_ppm": _r(own["shrunk"]), "se_ppm": _r(own["se"]), "t_crit": _r(own["t"], 3),
                "lcb_ppm": _r(own["lcb"]), "vs_baseline": {}, "halves": None, "promotable": False, "reasons": []}
        why = info["reasons"]
        if len(rs) < N:
            why.append("insufficient_evidence: %d < %d evaluated decisions" % (len(rs), N))
        if own["n_tokens"] < min_tok:
            why.append("insufficient_evidence: %d < %d distinct tokens" % (own["n_tokens"], min_tok))
        beats_all = bool(use)
        for b in use:
            d = [x - baseline_value(b, r, champion_entries) for x, r in zip(xs, rs)]
            bd = bound(d, toks, 0.0, k, _sd(d), alpha_each)
            info["vs_baseline"][b] = {"diff_mean_ppm": _r(bd["mean"]), "diff_lcb_ppm": _r(bd["lcb"])}
            if bd["lcb"] is None or not bd["lcb"] > 0:
                beats_all = False
                why.append("does_not_beat_%s (diff lcb %s ppm at alpha %.4f)" % (b, _r(bd["lcb"]), alpha_each))
        if own["mean"] is None or not own["mean"] > 0:
            why.append("mean_value_after_costs_not_positive")
        if len(rs) >= 4:
            h = len(rs) // 2
            m1, m2 = sum(xs[:h]) / h, sum(xs[h:]) / (len(xs) - h)
            info["halves"] = {"first_ppm": _r(m1), "second_ppm": _r(m2), "agree_positive": bool(m1 > 0 and m2 > 0)}
            if not (m1 > 0 and m2 > 0):
                why.append("walk_forward_halves_disagree_or_not_positive")
        else:
            why.append("walk_forward_needs_4_decisions")
        info["promotable"] = (not why) and beats_all
        models[p] = info
    promo = sorted(p for p, i in models.items() if i["promotable"])
    if promo:
        reason = None
    elif not any(rows.values()):
        reason = "no_evaluated_decisions_yet"
    elif not any(len(rs) >= N for rs in rows.values()):
        reason = "insufficient_evidence: no model has %d evaluated decisions yet" % N
    elif all((i["mean_value_ppm"] or 0) <= 0 for i in models.values() if i["n_evaluated"] >= N):
        reason = "all_models_losing_after_costs: nobody promoted (the least-bad model is never funded)"
    else:
        reason = "no_model_beats_every_frozen_baseline_with_confidence"
    return {"models": models, "baselines": bl, "m_tests": len(tested), "m_eff": m_eff, "alpha_family": alpha_fw,
            "alpha_each": round(alpha_each, 5), "test_groups": groups, "cohort_mean_ppm": round(cohort_mean, 1),
            "pooled_sd_ppm": round(pooled_sd, 1), "prior_lcb_ppm": _r(prior["lcb"]), "promotable": promo,
            "funded_empty_reason": reason,
            "rule": "promotable iff lcb(model - every frozen baseline) > 0 (Bonferroni over m_eff) and mean>0 after costs and "
                    "both walk-forward halves > 0"}
