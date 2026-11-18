"""Minimum-evidence rule for model ranking / culling (selection_v2). PURE and deterministic: no I/O, no clock, no random.

A model may be PERFORMANCE_RANKED only with real evidence and PERFORMANCE_CULLED only with much stronger evidence AND a
sequential, alpha-spent test showing it is demonstrably worse than every frozen baseline. Below the thresholds it is
EVALUATING and is never culled (the 'insufficient_evidence' cull path does not exist under v2).

Unit of evidence: a valid evaluated decision (selection.dedupe: resolved, ret_ppm present, one per decision key), valued
with selection.value (cost-adjusted, same penalty as the existing fitness) and PAIRED with each frozen baseline on the
same decision row ("matched" = same decision, so the difference cancels market noise). Cluster = token.

Regimes (exact fields, see docs/MODEL-LIFECYCLE.md): terciles of `research_outcomes.trades` (the token's trade count at
decision time = activity/age proxy; the only market-state field present on every row). Cut points are computed from the
POOLED rows of all models in the same evaluation so every model is stratified identically. A row with trades NULL has no
regime and does not count towards coverage.

Sequential testing (no per-generation re-testing): the cull test is only run at pre-registered information looks
(distinct tokens). Look l has the OBF-shaped incremental level a_l = A(t_l) - A(t_{l-1}) with A(t) = 2*(1-Phi(z/sqrt(t))),
z = z_{1-alpha/2}; blocks beyond the first full-information block get alpha/2^(b+1). Sum of all levels <= alpha_total
(union bound, valid under any dependence between looks). Data between looks is never tested.
"""
import math
from statistics import NormalDist

from .selection import bound, dedupe, value, baseline_value, BASELINES, _sd, t_crit

_N = NormalDist()

DEFAULT_PARAMS = {
    # PERFORMANCE_RANKED floors (ranking is non-destructive: it only orders / prioritises)
    "rank_min_valid": 60, "rank_min_tokens": 30, "rank_min_regimes": 3, "rank_min_per_regime": 10,
    # PERFORMANCE_CULLED floors (destructive for the seat -> stricter; power-derived, see docs)
    "cull_min_valid": 150, "cull_min_tokens": 120, "cull_min_regimes": 3, "cull_min_per_regime": 20,
    # sequential schedule
    "full_info_tokens": 240, "look_fractions_milli": (500, 666, 833, 1000), "cull_alpha_milli": 50,
    "shrink_k": 10,
    # power-calculation inputs (documentation + required_clusters)
    "assumed_cluster_sd_ppm": 44500, "target_effect_ppm": 10000, "power_milli": 800,
}


# ------------------------------------------------------------------ power calculation
def required_clusters(sd_ppm, delta_ppm, alpha, power):
    """Token clusters needed for a one-sided z test of a mean shift `delta` with per-cluster SD `sd` at (alpha, power)."""
    if delta_ppm <= 0 or sd_ppm <= 0:
        raise ValueError("positive sd and delta required")
    return int(math.ceil(((_N.inv_cdf(1 - alpha) + _N.inv_cdf(power)) * sd_ppm / delta_ppm) ** 2))


def detectable_effect(sd_ppm, clusters, alpha, power):
    return (_N.inv_cdf(1 - alpha) + _N.inv_cdf(power)) * sd_ppm / math.sqrt(clusters)


# ------------------------------------------------------------------ regimes
def regime_cuts(pool_rows):
    """Tercile cut points of `trades` over the pooled rows -> (c1, c2) or None when fewer than 3 distinct usable rows."""
    xs = sorted(r["trades"] for r in pool_rows if r.get("trades") is not None)
    if len(xs) < 3:
        return None
    return (xs[len(xs) // 3], xs[(2 * len(xs)) // 3])


def regime_of(row, cuts):
    t = row.get("trades")
    if t is None or cuts is None:
        return None
    return "R1_low_activity" if t < cuts[0] else ("R2_mid_activity" if t < cuts[1] else "R3_high_activity")


REGIMES = ("R1_low_activity", "R2_mid_activity", "R3_high_activity")


# ------------------------------------------------------------------ sequential looks
def _alpha_cum(t, alpha_total):
    if t <= 0:
        return 0.0
    z = _N.inv_cdf(1 - alpha_total / 2)
    return min(alpha_total, 2 * (1 - _N.cdf(z / math.sqrt(t))))


def look_schedule(n_looks, params=None):
    """First n_looks looks as [(tokens_threshold, alpha_level)], 0-based list index = look index."""
    p = dict(DEFAULT_PARAMS, **(params or {}))
    fr = [f / 1000.0 for f in p["look_fractions_milli"]]
    per = len(fr)
    out = []
    for l in range(n_looks):
        b, j = divmod(l, per)
        a_block = (p["cull_alpha_milli"] / 1000.0) / (2 ** (b + 1))
        prev = _alpha_cum(fr[j - 1], a_block) if j else 0.0
        a = _alpha_cum(fr[j], a_block) - prev
        thr = b * p["full_info_tokens"] + int(math.ceil(fr[j] * p["full_info_tokens"]))
        out.append((thr, a))
    return out


def pending_look(n_tokens, looks_done, params=None):
    """-> (look_index_after, alpha_level) when a NEW look is due at this information level, else None. When several
    thresholds were crossed since the last look the highest crossed one is used (its level only; skipped levels stay
    unspent, so the guarantee is conservative)."""
    sched = look_schedule(looks_done + 40, params)
    crossed = [i for i, (thr, _) in enumerate(sched) if i >= looks_done and n_tokens >= thr]
    if not crossed:
        return None
    i = crossed[-1]
    return i + 1, sched[i][1]


# ------------------------------------------------------------------ assessment
def _regime_counts(rows, cuts):
    c = {r: 0 for r in REGIMES}
    for r in rows:
        g = regime_of(r, cuts)
        if g:
            c[g] += 1
    return c


def _floors(n, g, regs, min_valid, min_tokens, min_regimes, per_regime):
    why = []
    if n < min_valid:
        why.append("valid_decisions %d < %d" % (n, min_valid))
    if g < min_tokens:
        why.append("distinct_tokens %d < %d" % (g, min_tokens))
    cov = sum(1 for v in regs.values() if v >= per_regime)
    if cov < min_regimes:
        why.append("regimes_covered %d < %d (need >=%d valid decisions in each)" % (cov, min_regimes, per_regime))
    return why


def ucb_of(b):
    return None if b.get("mean") is None and b["n"] == 0 else b["shrunk"] + b["t"] * b["se"]


def assess(rows, cuts, penalty, looks_done=0, champion_entries=None, params=None, pool=None, epoch=None):
    """Pure assessment of ONE model's evidence (rows = research_outcomes rows of the model's policies in its CURRENT
    epoch). -> dict(status in EVALUATING|RANKABLE|CULLABLE, ...). Status CULLABLE means: cull floors met AND a look was
    due AND the UCB of the cost-adjusted paired difference vs EVERY available baseline is < 0 at the look's level.
    `looks_done_after` is what the caller must persist (a due look is consumed whether or not it culls).
    `pool` (optional) = pooled rows of the cohort, used only for the per-baseline availability (champion)."""
    p = dict(DEFAULT_PARAMS, **(params or {}))
    from .epoch import clean_research
    rs = dedupe(clean_research(rows, epoch))       # clean evaluation epoch: obs_id > epoch only (None => all rows, legacy)
    toks = [r["token"] for r in rs]
    n, g = len(rs), len(set(toks))
    regs = _regime_counts(rs, cuts)
    xs = [value(r, penalty) for r in rs]
    info = {"n_valid": n, "n_tokens": g, "regimes": regs, "mean_ppm": round(sum(xs) / n, 1) if n else None,
            "status": "EVALUATING", "thresholds_met": False, "cull_ok": False, "look": None,
            "looks_done_after": looks_done, "ucb_vs_baseline": {}, "reasons": []}
    why = info["reasons"]
    rank_why = _floors(n, g, regs, p["rank_min_valid"], p["rank_min_tokens"], p["rank_min_regimes"], p["rank_min_per_regime"])
    cull_why = _floors(n, g, regs, p["cull_min_valid"], p["cull_min_tokens"], p["cull_min_regimes"], p["cull_min_per_regime"])
    if rank_why:
        why.extend("below_rank_floor: " + w for w in rank_why)
        return info
    info["status"], info["thresholds_met"] = "RANKABLE", True      # ranking evidence floors met
    if cull_why:
        why.extend("below_cull_floor: " + w for w in cull_why)
        return info
    lk = pending_look(g, looks_done, p)
    if lk is None:
        why.append("no_look_due (looks_done=%d; next at %d tokens)" % (looks_done, look_schedule(looks_done + 1, p)[looks_done][0]))
        return info
    info["look"] = {"index": lk[0], "alpha": round(lk[1], 6)}
    info["looks_done_after"] = lk[0]                       # consumed even when the result is 'not culled'
    use = [b for b in BASELINES if b != "paper_champion" or champion_entries]
    ucbs = {}
    for b in use:
        d = [x - baseline_value(b, r, champion_entries) for x, r in zip(xs, rs)]
        bd = bound(d, toks, 0.0, p["shrink_k"], _sd(d), lk[1])
        ucbs[b] = round(bd["shrunk"] + bd["t"] * bd["se"], 1)
    info["ucb_vs_baseline"] = ucbs
    if ucbs and all(u < 0 for u in ucbs.values()):
        info["status"], info["cull_ok"] = "CULLABLE", True
    else:
        why.append("not_demonstrably_worse_than_every_baseline (ucb %s at alpha %.5f)" % (ucbs, lk[1]))
    return info


def worst_ucb(info):
    """Sort key for 'worst first': the largest (least negative) UCB over baselines; more negative = clearer loss."""
    v = list((info.get("ucb_vs_baseline") or {}).values())
    return max(v) if v else 0.0


# ------------------------------------------------------------------ evidence validity (selection_v2 only)
# A decision is AUTHORITATIVE evidence only if its decision obs_id AND (when present) exit_obs_id are > the declared clean epoch E
# and neither observation is in obs_quarantine. E comes from the write-once `quality_version` control row {"version":1,"epoch":E}
# (degenbrain/quality.py: parsed and compared with ITS helpers, so there is one definition of E). The config key
# `evidence_epoch_obs_id` is NOT a second marker: it is accepted but ignored (status note `ignored_config_epoch`). No clean epoch =>
# NO authoritative evidence (fail closed): status `evidence_epoch_required`; unreadable row => `evidence_epoch_malformed`. Rows outside the epoch / in quarantine are kept (audit) and counted as
# contaminated, but contribute nothing to n, tokens, strata, mean or UCB. Pure given its inputs; the only I/O is read_context().
EPOCH_REQUIRED = "evidence_epoch_required"
QUARANTINE_UNKNOWN = "evidence_quarantine_unknown"
from . import quality as _Q                   # integration: ONE definition of the control row / version / "enforced" predicate
CONTROL_ACTION, QUALITY_VERSION = _Q.ACTION, _Q.QUALITY_VERSION


def _is_obs(v):
    return type(v) is int and v >= 0


def _parse_control(arg):
    """-> epoch int, or None when malformed (strict, never guess). ONE definition of E: quality.parse_epoch (TI) is the only parser
    of the control row; this wrapper only converts its loud failure into 'unknown' (fail closed)."""
    from . import quality as Q
    try:
        return Q.parse_epoch(arg)
    except (ValueError, TypeError):
        return None


EPOCH_MALFORMED = "evidence_epoch_malformed"


def make_context(epoch, quarantine, source, floor=None, notes=(), malformed=False):
    """Pure constructor. epoch None => fail closed. quarantine: frozenset of obs ids, or None = unknown (table absent) => fail closed.
    `floor` = highest epoch ever recorded by the lifecycle (E can only move forward: a lowered marker never re-admits old rows).
    `malformed` = a quality_version row exists but cannot be parsed: loud status `evidence_epoch_malformed`, never an epoch."""
    if epoch is not None and floor is not None:
        epoch = max(epoch, floor)
    status = (EPOCH_MALFORMED if malformed else EPOCH_REQUIRED) if epoch is None else (QUARANTINE_UNKNOWN if quarantine is None else "ok")
    return {"epoch": epoch, "quarantine": quarantine, "source": source, "status": status,
            "authoritative": status == "ok", "notes": list(notes)}


def epoch_marker(db, engine=None, cfg_epoch=None, floor=None):
    """THE single reader of the evaluation-epoch marker for the model layer (ONE authoritative marker: the first `quality_version`
    controls row; the config key `evidence_epoch_obs_id` is accepted but IGNORED). Never raises (any SQL error / malformed row =>
    fail closed). Returns the evidence context (see make_context) plus:
      epoch_row        E from the row as stored (before the lifecycle floor), None when absent or malformed
      engine_reached   None without an engine; else whether the ENGINE has reached E (epoch.selection_epoch); the model layer is
                       stricter: it treats a DB row as authoritative even before the engine reached it, and says so in `notes`
      authoritative    True only with a readable row AND a readable obs_quarantine table
      malformed        a row exists but is unreadable (status evidence_epoch_malformed)
      ignored_config_epoch   the config value when it was set (reported, never used)."""
    import sqlite3
    notes, row, malformed = [], None, False
    try:
        for r in db.execute("SELECT arg FROM controls WHERE action=? ORDER BY id", (CONTROL_ACTION,)):
            row = _parse_control(r[0])                 # write-once: the FIRST row is the declaration
            if row is None:
                malformed = True
                notes.append("malformed_quality_version_control")
            break
    except sqlite3.Error:
        notes.append("controls_table_absent")
    q = None
    try:
        q = frozenset(r[0] for r in db.execute("SELECT obs_id FROM obs_quarantine"))
    except sqlite3.Error:
        notes.append("obs_quarantine_table_absent")
    ctx = make_context(row, q, "quality_version_control" if row is not None else None, floor, notes, malformed)
    reached = None
    if engine is not None:
        try:
            from . import epoch as _EP
            reached = _EP.selection_epoch(engine) is not None
            eng_e = getattr(engine, "quality_epoch", None)
            if eng_e is not None and row is not None and eng_e != row:
                ctx["notes"].append("engine_epoch_differs_from_row")
        except Exception:                               # reporting only: never an exception out of the evidence layer
            reached = None
    if row is not None and reached is False:
        ctx["notes"].append("engine_not_reached_epoch_model_layer_stricter")
    ctx.update(epoch_row=row, engine_reached=reached, malformed=malformed, ignored_config_epoch=cfg_epoch)
    if cfg_epoch is not None:
        ctx["notes"].append("ignored_config_epoch")
    return ctx


def read_context(db, cfg_epoch=None, floor=None, engine=None):
    """Defensive evidence context for rows/status: see epoch_marker (cfg_epoch is reported as ignored, never used)."""
    return epoch_marker(db, engine, cfg_epoch, floor)


def row_validity(row, ctx):
    """-> (True, None) or (False, reason). Fail closed: any non-authoritative context invalidates every row."""
    if not ctx["authoritative"]:
        return False, ctx["status"]
    e, q = ctx["epoch"], ctx["quarantine"]
    o, x = row.get("obs_id"), row.get("exit_obs_id")
    if not _is_obs(o) or not _Q.enforced(e, o):         # the SAME predicate as epoch.is_clean (quality.enforced)
        return False, "decision_obs_not_after_epoch"
    if o in q:
        return False, "decision_obs_quarantined"
    if x is not None:                                   # exit unknown (max_hold, no exit observation) => the decision observation alone decides
        if not _is_obs(x) or not _Q.enforced(e, x):
            return False, "exit_obs_not_after_epoch"
        if x in q:
            return False, "exit_obs_quarantined"
    return True, None


def partition(rows, ctx):
    """-> (valid_rows, summary). summary = {'valid': n, 'contaminated': n, 'by_reason': {...}} (contaminated rows are only counted)."""
    ok, why = [], {}
    for r in rows:
        v, reason = row_validity(r, ctx)
        if v:
            ok.append(r)
        else:
            why[reason] = why.get(reason, 0) + 1
    return ok, {"valid": len(ok), "contaminated": sum(why.values()), "by_reason": dict(sorted(why.items()))}


def snapshot(ctx, epoch_id=None):
    """Evidence-epoch block stored in assessments / state-log evidence (no quarantine id list)."""
    return {"epoch_id": epoch_id, "clean_epoch_obs_id": ctx["epoch"], "source": ctx["source"], "status": ctx["status"],
            "authoritative": ctx["authoritative"], "quarantined_obs": None if ctx["quarantine"] is None else len(ctx["quarantine"])}
