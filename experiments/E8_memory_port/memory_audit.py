"""AM-0014 public-reproducible port of the AM-0002 hippocampus engagement audit + counterfactual-episode (CF) memory arm.
OFFLINE, SYNTHETIC ONLY.

Library + CLI. Pure python 3.9, no numpy, no network, no database, no writes outside --out. IMPORT-ONLY use of
degenbrain, and only of files of the PUBLISHED release r3 (c952f36): `public_boot.boot()` verifies the pinned hashes and
blocks every other degenbrain module at import time. Nothing in degenbrain is changed and nothing here is called from
production code.

This file is the AM-0002 study's memory_audit.py (kept in ref/memory_audit_am0002.py.txt; its internal file paths redacted there)
with FOUR declared edits and nothing else: E1 this header and the import block (public_boot instead of a repo-relative
sys.path); E2 `engagement_table_synthetic` (published braincore.fixture / feed / runtime.CircuitLayer instead of the
non-public bench_replay / benchmark / brain); E3 `build_report` (item, base, one added "port" key); E4 `report_md` / `main`
strings. The scientific core is AST-identical to the original (tested). See PORT-NOTES.md.

Design: an internal specification, summarised in README.md (original design: AM-0002). Frozen pre-registration: PREREG.md
(sha256 recorded at freeze). Interpretations needed to implement it were logged BEFORE any result (README.md, Deviations).

Scope: SHADOW_CIRCUIT_SYNTHETIC: "These results concern shadow circuits on synthetic data; they say nothing about production decisions."
"""
import argparse
import hashlib
import json
import math
import multiprocessing
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import public_boot  # noqa: E402
INFO = public_boot.boot()
from degenbrain import bench_stats as BS  # noqa: E402
from degenbrain.circuits import engine as E, memory as M  # noqa: E402

SCOPE_ID = "SHADOW_CIRCUIT_SYNTHETIC"
SCOPE_TEXT = "These results concern shadow circuits on synthetic data; they say nothing about production decisions."
SCOPE = '%s: "%s"' % (SCOPE_ID, SCOPE_TEXT)
PPM = 1_000_000
NEFF_UNLOCK = 2 * PPM                 # engine.hippo_drive: evidence below 2 own-episode equivalents -> drive 0
MARKER = "<!-- builder-notes below: hand-written, not part of the deterministic report hash -->"

# ----- frozen constants (PREREG sections 2-5)
G, MC, Z = 60, 25, 12                 # waves, cells per wave, context types
N_DISC = 36                           # waves 0..35 discovery / warm-up; 36..59 held-out (600 cells)
UNIT = 20_000                         # ret_ppm per unit of N(0,1) outcome
CF_SRC = "cf:c0"
CF_RATE = 0.3
REGIMES = {"L0": (0.0, 0.003), "L1": (0.02, 0.02), "L2": (0.3, 0.3)}      # (p_own, p_base) per cell
GENOMES = {"def": (5, 250_000), "unl": (8, 500_000)}                      # (mem_k, mem_base_w_ppm)
EMIN = 0.20                           # minimum engagement for IMPROVEMENT
ALPHA = 0.05
SEEDS = {"planted": (5000, 100), "null": (6000, 300)}                     # (first seed, count) registered
BANDS = {"r3_ratio": 0.80, "r3_n_held": 500, "r3_power": 0.80, "r4_cover": 0.93, "r4_false_imp": 0.07,
         "r5_peek_raise": 1.0, "r5_noguard_false_imp": 0.50, "r5_shuf_cover": 0.93, "r5_shuf_planted_lcb": 0.10}
SECONDARY = {"L1": (7000, 20, 1.0), "L2": (7100, 10, 1.0), "L0weak": (7200, 50, 0.3)}   # descriptive only


# =====================================================================================================================
# a. neff reconstruction, engagement
# =====================================================================================================================
def neff_from_counts(n_own, n_base, k, w_ppm):
    """neff exactly as memory.Episodic.retrieve (memory.py:107-111). k is accepted for symmetry with the genome; it only
    bounds n_own + n_base upstream (retrieve takes at most k episodes) and does not enter the formula."""
    w = max(0, min(M.MAX_BASE_W_PPM, w_ppm))
    if n_own and n_base and w * n_base > PPM * n_own:
        w = PPM * n_own // n_base
    return PPM * n_own + w * n_base


def drive_from_counts(n_own, n_base, k, w_ppm, mean_ret_ppm):
    """(activation_ppm, polarity) via the REAL engine.hippo_drive on the reconstructed neff."""
    return E.hippo_drive({"n": n_own + n_base, "neff_ppm": neff_from_counts(n_own, n_base, k, w_ppm),
                          "mean_ret_ppm": mean_ret_ppm, "k": k})


def _share(a, b):
    return None if not b else BS.rd(a / b, 6)


def engagement(decisions, genome_by_cid):
    """decisions: iterable of (cid, body) with body keys mem_own, mem_base, mem_n, mem_ret, action (the benchmark audit
    'decision' body). Engagement = share of decisions whose reconstructed hippo_drive activation is > 0, stratified by
    mem_own > 0. Returns plain counts and shares."""
    z = lambda: {"n": 0, "engaged": 0, "entries": 0}      # noqa: E731
    tot, own_pos, own_zero, recall = z(), z(), z(), {"n": 0, "engaged": 0}
    for cid, b in decisions:
        g = genome_by_cid[cid]
        act, _ = drive_from_counts(b.get("mem_own") or 0, b.get("mem_base") or 0, g["mem_k"], g["mem_base_w_ppm"],
                                   b.get("mem_ret") or 0)
        on = 1 if act > 0 else 0
        ent = 1 if b.get("action") == "enter" else 0
        strata = [tot, own_pos if (b.get("mem_own") or 0) > 0 else own_zero]
        for s in strata:
            s["n"] += 1
            s["engaged"] += on
            s["entries"] += ent
        if (b.get("mem_n") or 0) > 0:
            recall["n"] += 1
            recall["engaged"] += on
    out = {"n": tot["n"], "engaged": tot["engaged"], "share": _share(tot["engaged"], tot["n"]), "entries": tot["entries"]}
    out["own_pos"] = dict(own_pos, share=_share(own_pos["engaged"], own_pos["n"]))
    out["own_zero"] = dict(own_zero, share=_share(own_zero["engaged"], own_zero["n"]))
    out["recall_pos"] = dict(recall, share=_share(recall["engaged"], recall["n"]))
    return out


# =====================================================================================================================
# b. drive map on the REAL Episodic + engine.hippo_drive
# =====================================================================================================================
def build_episodic(n_own, n_base, own_ret=80_000, base_ret=-150_000, cls=None):
    """Episodic with n_own own episodes (candidate 'c') and n_base baseline episodes, all at distinct but near vectors."""
    m = (cls or M.Episodic)()
    i = 0
    for _ in range(n_own):
        i += 1
        m.add("o%d" % i, "T", [1000 + i] * len(M.DIMS), own_ret, 1, 1, i, i, source=M.own_source("c"))
    for _ in range(n_base):
        i += 1
        m.add("b%d" % i, "T", [1000 + i] * len(M.DIMS), base_ret, 1, 1, i, i, source=M.BASELINE)
    return m


def drive_case(n_own, n_base, k, w, own_ret=80_000, base_ret=-150_000):
    """Real retrieve + real hippo_drive for a constructed episode set. Returns (retrieval, (activation, polarity))."""
    r = build_episodic(n_own, n_base, own_ret, base_ret).retrieve([1000] * len(M.DIMS), 10 ** 6, 10 ** 6, k=k,
                                                                   cand="c", base_w_ppm=w)
    return r, E.hippo_drive(r)


def drive_map(ks, ws, own_range, base_range, own_ret=80_000, base_ret=-150_000):
    """Threshold sweep table: one row per (k, w, n_own, n_base) with the real neff, activation, polarity."""
    rows = []
    for k in ks:
        for w in ws:
            for n_own in own_range:
                for n_base in base_range:
                    r, (act, pol) = drive_case(n_own, n_base, k, w, own_ret, base_ret)
                    rows.append({"k": k, "w": w, "n_own": n_own, "n_base": n_base, "neff_ppm": r["neff_ppm"],
                                 "activation": act, "polarity": pol})
    return rows


def baseline_only_grid():
    """A4: baseline-only memory (0 own, 12 base) over k 1..8 x w 0..500000 step 25000. Returns (n_on, n_all, unlock_iff_kw)."""
    n_on = n_all = 0
    iff = True
    for k in range(1, 9):
        for w in range(0, 500_001, 25_000):
            on = drive_case(0, 12, k, w)[1][0] > 0
            n_all += 1
            n_on += on
            iff = iff and (on == (k * w >= NEFF_UNLOCK))
    return n_on, n_all, iff


# =====================================================================================================================
# c. CFEpisodic
# =====================================================================================================================
class CFEpisodic(M.Episodic):
    """Counterfactual (walk-labelled) episodes carry source `cf:c0` and are pooled with the baseline source: same weight
    base_w, same cap. Overrides `_near` only; `retrieve` is reused unchanged."""

    def _near(self, vec, query_obs, query_ts, match):
        return super()._near(vec, query_obs, query_ts, lambda s: match(s) or (s == CF_SRC and match(M.BASELINE)))


# =====================================================================================================================
# e. leakage audit
# =====================================================================================================================
class LeakageError(Exception):
    def __init__(self, violations):
        Exception.__init__(self, "%d retrieved episode(s) resolved at or after the query obs" % len(violations))
        self.violations = violations


def leakage_audit(retrievals, truth_resolve_obs):
    """retrievals: iterable of (query_obs, [episode token, ...]); truth_resolve_obs: token -> obs at which that episode's
    outcome was truly resolved. Raises LeakageError (listing every violation) if any retrieved episode resolved at or after
    the query obs. Returns the number of retrievals checked."""
    bad, n = [], 0
    for q, toks in retrievals:
        n += 1
        for t in toks:
            if truth_resolve_obs[t] >= q:
                bad.append((q, t, truth_resolve_obs[t]))
    if bad:
        raise LeakageError(bad)
    return n


# =====================================================================================================================
# worlds / arms / metrics (PREREG sections 2-4)
# =====================================================================================================================
def make_world(kind, seed, p_own, p_base, tau=1.0, sigma=1.0, icc=0.4, cf_rate=CF_RATE):
    rng = random.Random("am0002:%s:%d" % (kind, seed))
    a = math.sqrt(icc / (1 - icc))
    protos = [[rng.randint(1500, 8500) for _ in M.DIMS] for _ in range(Z)]
    mu = [rng.gauss(0, tau) if kind == "planted" else 0.0 for _ in range(Z)]
    cells = []
    for w in range(G):
        aw = rng.gauss(0, a)
        for j in range(MC):
            i = w * MC + j
            z = rng.randrange(Z)
            vec = [min(10_000, max(0, p + int(round(rng.gauss(0, 250))))) for p in protos[z]]
            d = 100 * i
            r = d + rng.randint(100, 2000)
            ret = aw + mu[z] + sigma * rng.gauss(0, 1)
            cells.append({"i": i, "wave": w, "z": z, "vec": vec, "d": d, "r": r, "ret": int(round(UNIT * ret)),
                          "oracle": int(round(UNIT * mu[z])), "own": rng.random() < p_own, "base": rng.random() < p_base,
                          "cf": rng.random() < cf_rate})
    return cells


def run_arm(cells, arm, rng_seed, k=5, base_w=250_000):
    """arm in prod | cf | shuf | peek. Returns ({cell: (mean_ret_ppm, signed_drive, engaged, n)}, leak_count)."""
    mem = CFEpisodic(cap=1024)
    ev = []
    for c in cells:
        ev.append((c["d"], 1, c["i"]))                                 # query at the decision obs
        if c["own"]:
            ev.append((c["r"], 0, c["i"], "own"))
        elif c["cf"] and arm in ("cf", "shuf", "peek"):
            ev.append((c["r"], 0, c["i"], "cf"))
        if c["base"]:
            ev.append((c["r"], 0, c["i"], "base"))
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    rng = random.Random("shuf:%d" % rng_seed)
    pool, out, retrievals = [], {}, []
    truth = {}
    for c in cells:
        truth["t%d" % c["i"]] = c["r"]
    for e in ev:
        if e[1] == 0:
            c = cells[e[2]]
            kind = e[3]
            tok = "t%d" % c["i"]
            if kind == "cf":
                lab = c["ret"]
                if arm == "shuf":                                      # label of a random OTHER already-resolved cell
                    lab = rng.choice(pool) if pool else None
                    pool.append(c["ret"])
                if lab is not None and arm != "peek":                  # peek inserts at its own query instead
                    mem.add("%d" % c["i"], tok, c["vec"], lab, 1, c["d"], c["r"], c["r"], source=CF_SRC)
            elif kind == "own":
                mem.add("%d" % c["i"], tok, c["vec"], c["ret"], 1, c["d"], c["r"], c["r"], source=M.own_source("c0"))
                if arm == "shuf":
                    pool.append(c["ret"])
            else:
                mem.add("%d" % c["i"], tok, c["vec"], c["ret"], 1, c["d"], c["r"], c["r"], source=M.BASELINE)
            continue
        c = cells[e[2]]
        if arm == "peek" and c["cf"] and not c["own"]:                 # NEGATIVE CONTROL: own outcome visible before its query
            mem.add("%d" % c["i"], "t%d" % c["i"], c["vec"], c["ret"], 1, c["d"], c["d"] - 1, c["d"] - 1, source=CF_SRC)
        r = mem.retrieve(c["vec"], c["d"], c["d"], k=k, cand="c0", base_w_ppm=base_w)
        act, pol = E.hippo_drive(r)
        retrievals.append((c["d"], [x["token"] for x in r["episodes"]]))
        out[c["i"]] = (r["mean_ret_ppm"], act * pol, act > 0, r["n"])
    try:
        leakage_audit(retrievals, truth)
        leaks = 0
    except LeakageError as ex:
        leaks = len(ex.violations)
    return out, leaks


def _z(x):
    """Within-wave midrank-standardised scores (population sd); None when constant."""
    n = len(x)
    order = sorted(range(n), key=lambda q: x[q])
    rk = [0.0] * n
    s = 0
    while s < n:
        e = s
        while e + 1 < n and x[order[e + 1]] == x[order[s]]:
            e += 1
        for q in range(s, e + 1):
            rk[order[q]] = (s + e) / 2.0
        s = e + 1
    m = (n - 1) / 2.0
    sd = math.sqrt(sum((r - m) ** 2 for r in rk) / n)
    return None if sd == 0 else [(r - m) / sd for r in rk]


def contrib(cells, score, idx):
    """Per-cell rank-IC contributions u = z_score * z_return within wave (mean(u) = IC). A wave with a constant score
    contributes u = 0 (it is NOT excluded); a wave with a constant return is excluded for every arm; waves of < 3 cells are
    skipped. Returns (u, wave ids)."""
    byw = {}
    for i in idx:
        byw.setdefault(cells[i]["wave"], []).append(i)
    u, ws = [], []
    for w in sorted(byw):
        ii = byw[w]
        if len(ii) < 3:
            continue
        zs, zr = _z([score[i] for i in ii]), _z([cells[i]["ret"] for i in ii])
        if zr is None:
            continue
        for q, i in enumerate(ii):
            u.append(0.0 if zs is None else zs[q] * zr[q])
            ws.append(w)
    return u, ws


def _lcb_pos(t):
    return (t["ci"] or [-1])[0] > 0


def _cov0(t):
    ci = t["ci"]
    return bool(ci) and ci[0] <= 0 <= ci[1]


def _tstat(t, keys=("n", "n_clusters", "mean", "p_one_sided")):
    out = {k: t[k] for k in keys}
    out["lo"], out["hi"] = (t["ci"] or [None, None])
    return out


def evaluate(kind, seed, regime, tau=1.0, gens=("def", "unl")):
    """One world, both genomes, four arms. Returns a compact JSON-friendly dict (floats unrounded; rounding at report time)."""
    po, pb = REGIMES[regime]
    cells = make_world(kind, seed, po, pb, tau=tau)
    held = [c["i"] for c in cells if c["wave"] >= N_DISC]
    orc = contrib(cells, {c["i"]: c["oracle"] for c in cells}, held)
    out = {"kind": kind, "seed": seed, "regime": regime, "tau": tau, "n_held": len(orc[0]),
           "oracle": BS.mean_test(orc[0], orc[1], alpha=ALPHA)["mean"], "g": {}}
    pconj = {}
    for g in gens:
        k, w = GENOMES[g]
        res, us = {}, {}
        for a in ("prod", "cf", "shuf", "peek"):
            o, lk = run_arm(cells, a, seed, k, w)
            res[a] = {"eng": sum(o[i][2] for i in held) / len(held),
                      "absdrive": sum(abs(o[i][1]) for i in held) / len(held),
                      "drive": sum(o[i][1] for i in held) / len(held), "leaks": lk}
            us[a] = contrib(cells, {i: o[i][0] for i in o}, held)
        ic = {a: BS.mean_test(us[a][0], us[a][1], alpha=ALPHA) for a in us}
        d = {}
        for a in ("cf", "peek"):
            for b in ("prod", "shuf"):
                d[a + "-" + b] = BS.mean_test([x - y for x, y in zip(us[a][0], us[b][0])], us[a][1], alpha=ALPHA)
        e = {}
        for a in ("cf", "peek"):
            comps = [ic[a], d[a + "-prod"], d[a + "-shuf"]]
            body = all(_lcb_pos(t) for t in comps) and res[a]["eng"] >= EMIN
            ps = [1.0 if t["p_one_sided"] is None else t["p_one_sided"] for t in comps]
            e[a] = {"body": body, "pconj": max(ps)}
        clean = res["cf"]["leaks"] == 0
        raw = e["cf"]["body"] and clean
        pconj[g] = e["cf"]["pconj"] if (res["cf"]["eng"] >= EMIN and clean) else 1.0
        out["g"][g] = {"ic": {a: _tstat(ic[a]) for a in ic}, "d": {a: _tstat(d[a]) for a in d},
                       "res": res, "ic_cover0": {a: _cov0(ic[a]) for a in ic},
                       "ic_cover0_95": {a: _cov0(BS.mean_test(us[a][0], us[a][1], alpha=0.025)) for a in ("cf", "shuf")},
                       "raw_imp": bool(raw), "pconj": pconj[g], "noguard_peek": bool(e["peek"]["body"])}
    holm, _ = BS.holm({g: pconj[g] for g in gens}, len(GENOMES))
    for g in gens:
        out["g"][g]["p_holm"] = holm[g]
        out["g"][g]["holm_imp"] = bool(out["g"][g]["raw_imp"] and holm[g] is not None and holm[g] <= ALPHA)
    return out


def _job(args):
    return evaluate(*args)


def pool_map(jobs, procs):
    """Ordered parallel map of evaluate() over jobs; procs<=1 runs in-process. Uses fork (module is not importable by name
    under spawn when loaded from a path)."""
    if procs <= 1 or len(jobs) <= 1:
        return [_job(j) for j in jobs]
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(procs) as p:
        return p.map(_job, jobs, chunksize=1)


# =====================================================================================================================
# R2 property test (library side, reused by the tests and the report)
# =====================================================================================================================
def property_check(n_sets=2000, seed=20262, cls=CFEpisodic):
    """R2 over n_sets random episode sets. Returns {'n_sets', 'violations': {name: count}}. `cls` lets a test inject a broken
    CFEpisodic (negative control)."""
    rng = random.Random("am0002:property:%d" % seed)
    names = ("neff_bound", "base_total_le_own_total", "neff_reconstruct", "cf_zero_parity", "cf_pool_equiv", "visibility")
    viol = dict((n, 0) for n in names)
    for _ in range(n_sets):
        k = rng.randint(1, 8)
        w = rng.choice([0, 1, 125_000, 250_000, 333_334, 500_000, rng.randint(0, 500_000), 750_000])
        n_own, n_base, n_cf = rng.randint(0, 9), rng.randint(0, 20), rng.randint(0, 12)
        q_obs = rng.randint(50, 400)
        spread = rng.choice([40, 400, 4000])
        base_vec = [rng.randint(2000, 8000) for _ in M.DIMS]
        specs = []
        for src, nn in (("own", n_own), ("base", n_base), ("cf", n_cf)):
            for _j in range(nn):
                vec = [min(10_000, max(0, x + rng.randint(-spread, spread))) for x in base_vec]
                closed = rng.randint(1, q_obs + 80)            # some episodes close at/after the query: must stay invisible
                specs.append((src, vec, rng.randint(-200_000, 200_000), closed))
        rng.shuffle(specs)
        srcmap = {"own": M.own_source("c0"), "base": M.BASELINE, "cf": CF_SRC}
        cfm, ref, pool = cls(), M.Episodic(), M.Episodic()
        zero = cls()
        for n, (src, vec, ret, closed) in enumerate(specs):
            for m_, s_ in ((cfm, srcmap[src]), (ref, srcmap[src] if src != "cf" else M.BASELINE),
                           (pool, srcmap[src] if src != "cf" else M.BASELINE)):
                m_.add("k%d" % n, "t%d" % n, vec, ret, 1, 1, closed, closed, source=s_)
            if src != "cf":
                zero.add("k%d" % n, "t%d" % n, vec, ret, 1, 1, closed, closed, source=srcmap[src])
        qv = [min(10_000, max(0, x + rng.randint(-spread, spread))) for x in base_vec]
        r = cfm.retrieve(qv, q_obs, q_obs, k=k, cand="c0", base_w_ppm=w)
        # (1) neff bound and (2) base total <= own total when own exists
        own_tot = sum(x["weight_ppm"] for x in r["episodes"] if x["role"] == "own")
        base_tot = sum(x["weight_ppm"] for x in r["episodes"] if x["role"] == "baseline")
        if r["neff_ppm"] > own_tot + (min(base_tot, own_tot) if own_tot else base_tot):
            viol["neff_bound"] += 1
        if own_tot and base_tot > own_tot:
            viol["base_total_le_own_total"] += 1
        # (3) neff reconstructed from counts == retrieve neff
        if neff_from_counts(r["n_own"], r["n_base"], k, w) != r["neff_ppm"]:
            viol["neff_reconstruct"] += 1
        # (4) CFEpisodic with zero CF episodes == Episodic, bit for bit
        a = zero.retrieve(qv, q_obs, q_obs, k=k, cand="c0", base_w_ppm=w)
        ep0 = M.Episodic()
        for n, (src, vec, ret, closed) in enumerate(specs):
            if src != "cf":
                ep0.add("k%d" % n, "t%d" % n, vec, ret, 1, 1, closed, closed, source=srcmap[src])
        b = ep0.retrieve(qv, q_obs, q_obs, k=k, cand="c0", base_w_ppm=w)
        if json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True):
            viol["cf_zero_parity"] += 1
        # (5) CF episodes behave exactly like baseline-source episodes (pooled, same weight, same cap)
        p = pool.retrieve(qv, q_obs, q_obs, k=k, cand="c0", base_w_ppm=w)
        strip = lambda x: json.dumps({kk: vv for kk, vv in x.items() if kk != "episodes"}, sort_keys=True) + json.dumps(  # noqa: E731
            [{kk: vv for kk, vv in e.items() if kk != "source"} for e in x["episodes"]], sort_keys=True)
        if strip(r) != strip(p):
            viol["cf_pool_equiv"] += 1
        # (6) nothing visible at or after its own close: closed_obs < query_obs and closed_ts <= query_ts
        for x in r["episodes"]:
            if x["closed_obs"] >= q_obs:
                viol["visibility"] += 1
    return {"n_sets": n_sets, "violations": viol}


# =====================================================================================================================
# f. engagement table on SyntheticFeed through the published CircuitLayer (AuditLayer)
# =====================================================================================================================
def _cid_key(c):
    return (len(c), c)


def engagement_table_synthetic(seed=7, n_tokens=400):
    """R6 engagement table on SyntheticFeed. AM-0014 port: the PUBLISHED braincore.fixture.run_fixture + braincore.feed.SyntheticFeed +
    circuits.runtime.CircuitLayer (the release states an identical circuit hash chain); `AuditLayer` records the same
    (type, candidate, obs_id, token, body) tuples the original BenchLayer.audit recorded."""
    from degenbrain.braincore import fixture as FX
    from degenbrain.braincore.feed import SyntheticFeed
    from degenbrain.circuits.runtime import CircuitLayer
    risk = FX.load_risk()

    class AuditLayer(CircuitLayer):
        def __init__(self, *a, **kw):
            self.audit = []
            super().__init__(*a, **kw)

        def _rec(self, typ, cand, token, body):
            self.audit.append((typ, cand, self.obs_id, token, body))
            return super()._rec(typ, cand, token, body)
    obs = []
    for i, o in enumerate(SyntheticFeed(seed=seed, n_tokens=n_tokens), 1):
        o = dict(o)
        o["id"] = i
        obs.append(o)
    layer = AuditLayer(risk, None, t_crit=FX.T2_CRIT, seed=FX.SEED, gen_trades=FX.GEN_TRADES)
    FX.run_fixture(obs, risk=risk, layer=layer)
    decs = [(a[1], a[4]) for a in layer.audit if a[0] == "decision"]
    gen = {cid: layer.cands[cid].genome for cid in sorted({c for c, _ in decs}, key=_cid_key)}
    rows = []
    for cid in sorted(gen, key=_cid_key):
        e = engagement([(c, b) for c, b in decs if c == cid], gen)
        g = gen[cid]
        rows.append({"cid": cid, "k": g["mem_k"], "w": g["mem_base_w_ppm"], "k_times_w": g["mem_k"] * g["mem_base_w_ppm"],
                     "unlockable_baseline_only": g["mem_k"] * g["mem_base_w_ppm"] >= NEFF_UNLOCK,
                     "decisions": e["n"], "entries": e["entries"], "own_pos": e["own_pos"]["n"],
                     "recall_pos": sum(1 for c, b in decs if c == cid and (b.get("mem_n") or 0) > 0),
                     "drive_pos": e["engaged"], "drive_pos_share": e["share"],
                     "own_zero_n": e["own_zero"]["n"], "own_zero_drive_pos": e["own_zero"]["engaged"]})
    tot = engagement(decs, gen)
    inert = [r for r in rows if r["own_zero_n"] and not r["unlockable_baseline_only"]]
    return {"seed": seed, "n_tokens": n_tokens, "n_obs": len(obs), "n_candidates_with_decisions": len(rows),
            "n_decisions": tot["n"], "entries": tot["entries"], "own_pos_decisions": tot["own_pos"]["n"],
            "recall_pos_decisions": tot["recall_pos"]["n"], "drive_pos_decisions": tot["engaged"],
            "own_zero_decisions": tot["own_zero"]["n"], "own_zero_drive_pos": tot["own_zero"]["engaged"],
            "own_zero_drive_pos_share": tot["own_zero"]["share"],
            "n_candidates_own_zero_and_locked": len(inert),
            "locked_own_zero_drive_pos_total": sum(r["own_zero_drive_pos"] for r in inert),
            "locked_own_zero_rate_is_exactly_zero": all(r["own_zero_drive_pos"] == 0 for r in inert),
            "episode_counts_by_source": dict(sorted(layer.mem.counts().items())), "rows": rows}


# =====================================================================================================================
# registered runs, aggregation, report
# =====================================================================================================================
def _m(rows, f):
    v = [f(r) for r in rows]
    return sum(v) / len(v) if v else None


def aggregate(rows):
    """Per-genome summary of evaluate() rows of one world kind/regime."""
    out = {"n_seeds": len(rows), "n_held_min": min(r["n_held"] for r in rows), "oracle_ic": _m(rows, lambda r: r["oracle"]), "g": {}}
    for g in rows[0]["g"]:
        gg = {}
        for a in ("prod", "cf", "shuf", "peek"):
            gg[a] = {"ic": _m(rows, lambda r: r["g"][g]["ic"][a]["mean"]),
                     "eng": _m(rows, lambda r: r["g"][g]["res"][a]["eng"]),
                     "absdrive": _m(rows, lambda r: r["g"][g]["res"][a]["absdrive"]),
                     "signed_drive": _m(rows, lambda r: r["g"][g]["res"][a]["drive"]),
                     "cover0": _m(rows, lambda r: r["g"][g]["ic_cover0"][a]),
                     "lcb_pos": _m(rows, lambda r: (r["g"][g]["ic"][a]["lo"] or -1) > 0),
                     "leak_seeds": _m(rows, lambda r: r["g"][g]["res"][a]["leaks"] > 0)}
        gg["cf"]["cover0_95"] = _m(rows, lambda r: r["g"][g]["ic_cover0_95"]["cf"])
        gg["shuf"]["cover0_95"] = _m(rows, lambda r: r["g"][g]["ic_cover0_95"]["shuf"])
        gg["delta_cf_prod_lcb_pos"] = _m(rows, lambda r: (r["g"][g]["d"]["cf-prod"]["lo"] or -1) > 0)
        gg["delta_cf_shuf_lcb_pos"] = _m(rows, lambda r: (r["g"][g]["d"]["cf-shuf"]["lo"] or -1) > 0)
        gg["raw_improvement_rate"] = _m(rows, lambda r: r["g"][g]["raw_imp"])
        gg["holm_improvement_rate"] = _m(rows, lambda r: r["g"][g]["holm_imp"])
        gg["noguard_peek_improvement_rate"] = _m(rows, lambda r: r["g"][g]["noguard_peek"])
        orc = out["oracle_ic"]
        gg["ratio_cf_over_oracle"] = (gg["cf"]["ic"] / orc) if orc else None
        out["g"][g] = gg
    return out


def _band(name, ok, value, threshold, rule):
    return {"band": name, "rule": rule, "value": value, "threshold": threshold, "result": "PASS" if ok else "FAILED"}


def evaluate_bands(planted, null, props, pins, engagement_tab):
    """Pass/FAIL for every registered band. Thresholds are the PREREG constants in BANDS (never edited)."""
    bands = []
    u = planted["g"]["unl"]
    bands.append(_band("A1_pins", pins["ok"], pins, True, "R1 characterisation pins exact"))
    bands.append(_band("A2_property", all(v == 0 for v in props["violations"].values()), props["violations"], 0,
                       "R2 zero violations over %d sets" % props["n_sets"]))
    bands.append(_band("A4_ratio", u["ratio_cf_over_oracle"] >= BANDS["r3_ratio"], BS.rd(u["ratio_cf_over_oracle"], 4),
                       BANDS["r3_ratio"], "R3 UNL planted L0 CF IC / oracle IC (ratio of seed-mean ICs)"))
    bands.append(_band("A4_n_held", planted["n_held_min"] >= BANDS["r3_n_held"], planted["n_held_min"], BANDS["r3_n_held"],
                       "R3 n_held (min over seeds)"))
    bands.append(_band("A4_power", u["holm_improvement_rate"] >= BANDS["r3_power"], BS.rd(u["holm_improvement_rate"], 4),
                       BANDS["r3_power"], "R3 Holm-IMPROVEMENT share of planted seeds, UNL"))
    for g in ("def", "unl"):
        n = null["g"][g]
        bands.append(_band("A5_cover_" + g, n["cf"]["cover0"] >= BANDS["r4_cover"], BS.rd(n["cf"]["cover0"], 4),
                           BANDS["r4_cover"], "R4 null: 90%% CI of IC_CF covers 0, genome %s" % g))
        bands.append(_band("A5_false_improvement_" + g, n["raw_improvement_rate"] <= BANDS["r4_false_imp"],
                           BS.rd(n["raw_improvement_rate"], 4), BANDS["r4_false_imp"],
                           "R4 null: IMPROVEMENT rule (per-genome, before Holm) share of seeds, genome %s" % g))
    nu = null["g"]["unl"]
    bands.append(_band("A6_peek_raises", nu["peek"]["leak_seeds"] >= BANDS["r5_peek_raise"], BS.rd(nu["peek"]["leak_seeds"], 4),
                       BANDS["r5_peek_raise"], "R5 PEEK leakage audit raises in all null seeds (UNL)"))
    bands.append(_band("A6_noguard_false_improvement", nu["noguard_peek_improvement_rate"] >= BANDS["r5_noguard_false_imp"],
                       BS.rd(nu["noguard_peek_improvement_rate"], 4), BANDS["r5_noguard_false_imp"],
                       "R5 guard-less rule on PEEK reports IMPROVEMENT in null seeds (UNL)"))
    bands.append(_band("A6_shuf_cover", nu["shuf"]["cover0"] >= BANDS["r5_shuf_cover"], BS.rd(nu["shuf"]["cover0"], 4),
                       BANDS["r5_shuf_cover"], "R5 null: 90% CI of IC_SHUF covers 0 (UNL)"))
    bands.append(_band("A6_shuf_planted_lcb", u["shuf"]["lcb_pos"] <= BANDS["r5_shuf_planted_lcb"], BS.rd(u["shuf"]["lcb_pos"], 4),
                       BANDS["r5_shuf_planted_lcb"], "R5 planted: lcb(IC_SHUF)>0 share of seeds (UNL)"))
    t = engagement_tab
    ok = t["n_decisions"] > 0 and t["locked_own_zero_rate_is_exactly_zero"]
    bands.append(_band("A7_engagement_table", ok, {"n_decisions": t["n_decisions"],
                                                   "locked_own_zero_drive_pos_total": t["locked_own_zero_drive_pos_total"]},
                       "n>0 and exact 0", "R6 candidates with mem_own==0 and k*w<2,000,000 have drive>0 rate exactly 0"))
    return bands


def characterisation_pins():
    """R1 pins on the REAL Episodic + engine.hippo_drive (design-stage numbers, section 0 of PREREG)."""
    d = {}
    d["default_baseline_only"] = drive_case(0, 12, 5, 250_000)
    d["k8_1own_10base"] = drive_case(1, 10, 8, 250_000)
    d["k5_1own_10base"] = drive_case(1, 10, 5, 250_000)
    d["w500k_2own"] = drive_case(2, 10, 5, 500_000)
    d["w500k_3own"] = drive_case(3, 10, 5, 500_000)
    on, n_all, iff = baseline_only_grid()
    ok = (d["default_baseline_only"][1][0] == 0 and d["default_baseline_only"][0]["neff_ppm"] == 1_250_000
          and d["k8_1own_10base"][0]["neff_ppm"] == 1_999_999 and d["k8_1own_10base"][1] == (0, 1)
          and d["k5_1own_10base"][0]["neff_ppm"] == 2_000_000 and d["k5_1own_10base"][1] == (112000, -1)
          and d["w500k_2own"][1][1] == -1 and d["w500k_3own"][1][1] == 1 and (on, n_all) == (33, 168) and iff)
    return {"ok": bool(ok), "default_baseline_only_neff": d["default_baseline_only"][0]["neff_ppm"],
            "default_baseline_only_drive": list(d["default_baseline_only"][1]),
            "k8_1own_10base": [d["k8_1own_10base"][0]["neff_ppm"], list(d["k8_1own_10base"][1])],
            "k5_1own_10base": [d["k5_1own_10base"][0]["neff_ppm"], list(d["k5_1own_10base"][1])],
            "w500000_k5_2own_10base_polarity": d["w500k_2own"][1][1],
            "w500000_k5_3own_10base_polarity": d["w500k_3own"][1][1],
            "baseline_only_grid_on": on, "baseline_only_grid_cells": n_all, "baseline_only_unlock_iff_kw_ge_2e6": iff}


def _rdeep(x, nd=4):
    if isinstance(x, float):
        return BS.rd(x, nd)
    if isinstance(x, dict):
        return dict((k, _rdeep(v, nd)) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return [_rdeep(v, nd) for v in x]
    return x


def build_report(n_planted=SEEDS["planted"][1], n_null=SEEDS["null"][1], procs=1, n_props=2000, secondary=True,
                 tab_tokens=400):
    """The full deterministic report dict. n_planted / n_null < registered values is a QUICK run (flagged in the report)."""
    p0, n0 = SEEDS["planted"][0], SEEDS["null"][0]
    planted_rows = pool_map([("planted", s, "L0", 1.0) for s in range(p0, p0 + n_planted)], procs)
    null_rows = pool_map([("null", s, "L0", 1.0) for s in range(n0, n0 + n_null)], procs)
    planted, null = aggregate(planted_rows), aggregate(null_rows)
    pins, props = characterisation_pins(), property_check(n_props)
    tab = engagement_table_synthetic(7, tab_tokens)
    quick = (n_planted, n_null, n_props, tab_tokens) != (SEEDS["planted"][1], SEEDS["null"][1], 2000, 400)
    rep = {"scope": SCOPE, "item": "AM-0014", "base": "r3@c952f36668d4420868f11e09d446bd0d3d6dd088 (published tree)", "quick_run": quick,
           "registered": {"planted_seeds": [p0, n_planted], "null_seeds": [n0, n_null], "genomes": GENOMES, "bands": BANDS,
                          "regimes": REGIMES, "cf_rate": CF_RATE, "emin": EMIN, "alpha": ALPHA},
           "r1_pins": pins, "r2_property": props, "r3_planted_L0": planted, "r4_r5_null_L0": null,
           "r6_engagement_table_synthetic": tab}
    rep["bands"] = evaluate_bands(planted, null, props, pins, tab)
    if secondary:
        sec = {}
        for name, (s0, n, tau) in sorted(SECONDARY.items()):
            reg = "L0" if name == "L0weak" else name
            sec[name] = dict(aggregate(pool_map([("planted", s, reg, tau) for s in range(s0, s0 + n)], procs)),
                             regime=reg, tau=tau, seeds=[s0, n], note="descriptive, not a registered band")
        rep["secondary_descriptive"] = sec
    verdict = {}
    for g in ("def", "unl"):
        verdict[g] = {"holm_improvement_rate_planted": planted["g"][g]["holm_improvement_rate"],
                      "raw_false_improvement_rate_null": null["g"][g]["raw_improvement_rate"]}
    rep["comparative_result_word"] = ("IMPROVEMENT_ON_SYNTHETIC_WORLD (synthetic planted world only; every band must be PASS)"
                                      if all(b["result"] == "PASS" for b in rep["bands"]) and not quick
                                      else "no evidence of improvement (at least one registered band FAILED, or quick run)")
    rep["per_genome"] = verdict
    rep["port"] = public_boot.port_block(INFO)      # evaluated last: the closure covers the whole run
    return _rdeep(rep)


def report_json(rep):
    return json.dumps(rep, sort_keys=True, indent=1) + "\n"


def report_sha(rep):
    return hashlib.sha256((report_json(rep) + report_md(rep)).encode("utf-8")).hexdigest()


def _f(x, nd=3):
    return "n/a" if x is None else ("%." + str(nd) + "f") % x


def report_md(rep):
    L = []
    L.append("# AM-0014 REPORT: public-reproducible port of the AM-0002 hippocampus engagement audit and CF-episode memory arm (offline, synthetic)\n")
    L.append("Scope (%s): %s\n" % (SCOPE_ID, SCOPE_TEXT))
    L.append("Generated by `experiments/E8_memory_port/memory_audit.py` from `report.json` data (deterministic, no timestamps). "
             "Labels: every number below is VERIFIED by this run on SYNTHETIC worlds only; anything about the live circuit is SPECULATIVE.\n")
    pb = rep.get("port")
    if pb:
        L.append("Port: study code run on the published release %s (commit %s) only; import closure %s with %d degenbrain modules, "
                 "forbidden modules loaded: %d; see PORT-NOTES.md.\n" % (
                     pb["published_release"], pb["published_commit"], "PUBLIC-ONLY" if pb["closure"]["ok"] else "NOT public-only",
                     pb["closure"]["n_modules"], len(pb["closure"]["forbidden_loaded"])))
    if rep["quick_run"]:
        L.append("**QUICK RUN: fewer seeds than registered; not a registered result.**\n")
    L.append("## Result word\n\n`%s`\n" % rep["comparative_result_word"])
    L.append("## Registered bands (thresholds frozen in PREREG.md; a miss is FAILED, never edited)\n")
    L.append("| band | rule | value | threshold | result |\n|---|---|---|---|---|")
    for b in rep["bands"]:
        v = json.dumps(b["value"], sort_keys=True) if isinstance(b["value"], dict) else str(b["value"])
        L.append("| %s | %s | %s | %s | %s |" % (b["band"], b["rule"], v, b["threshold"], b["result"]))
    L.append("")
    for key, title in (("r3_planted_L0", "R3 planted world, regime L0 (registered seeds)"),
                       ("r4_r5_null_L0", "R4/R5 null world, regime L0 (registered seeds)")):
        a = rep[key]
        L.append("## %s\n" % title)
        L.append("seeds %d, n_held (min) %d, oracle IC %s\n" % (a["n_seeds"], a["n_held_min"], _f(a["oracle_ic"])))
        L.append("| genome | arm | mean IC | engagement | mean abs drive | signed drive | CI covers 0 | lcb>0 | audit raises |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for g in ("def", "unl"):
            for arm in ("prod", "cf", "shuf", "peek"):
                x = a["g"][g][arm]
                L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    g, arm, _f(x["ic"]), _f(x["eng"]), _f(x["absdrive"], 0), _f(x["signed_drive"], 0), _f(x["cover0"]),
                    _f(x["lcb_pos"]), _f(x["leak_seeds"])))
        L.append("")
        L.append("| genome | CF/oracle | lcb(CF-PROD)>0 | lcb(CF-SHUF)>0 | raw IMPROVEMENT | Holm IMPROVEMENT | guard-less PEEK IMPROVEMENT |")
        L.append("|---|---|---|---|---|---|---|")
        for g in ("def", "unl"):
            x = a["g"][g]
            L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                g, _f(x["ratio_cf_over_oracle"]), _f(x["delta_cf_prod_lcb_pos"]), _f(x["delta_cf_shuf_lcb_pos"]),
                _f(x["raw_improvement_rate"]), _f(x["holm_improvement_rate"]), _f(x["noguard_peek_improvement_rate"])))
        L.append("")
    p = rep["r1_pins"]
    L.append("## R1 characterisation pins (real Episodic + engine.hippo_drive)\n")
    L.append("```\n%s\n```\n" % json.dumps(p, sort_keys=True, indent=1))
    L.append("## R2 property test\n\n%s\n" % json.dumps(rep["r2_property"], sort_keys=True))
    t = rep["r6_engagement_table_synthetic"]
    L.append("## R6 engagement table: SyntheticFeed(seed %d, %d tokens) through the published CircuitLayer (AuditLayer)\n" % (t["seed"], t["n_tokens"]))
    L.append("%d decisions, %d entries, %d with own>0, %d with recall>0, drive>0 in %d; own==0 decisions %d of which drive>0 %d. "
             "Candidates with own==0 and k*w<2,000,000: %d, drive>0 total %d (exactly zero: %s). Episodes by source: %s. "
             "The synthetic feed is far denser than live; any statement about live engagement is SPECULATIVE.\n" % (
                 t["n_decisions"], t["entries"], t["own_pos_decisions"], t["recall_pos_decisions"], t["drive_pos_decisions"],
                 t["own_zero_decisions"], t["own_zero_drive_pos"], t["n_candidates_own_zero_and_locked"],
                 t["locked_own_zero_drive_pos_total"], t["locked_own_zero_rate_is_exactly_zero"],
                 json.dumps(t["episode_counts_by_source"], sort_keys=True)))
    L.append("| cid | k | w | k*w>=2e6 | decisions | entries | own>0 | recall>0 | drive>0 | own==0 n | own==0 drive>0 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(t["rows"], key=lambda r: (-r["decisions"], _cid_key(r["cid"])))[:15]:
        L.append("| %s | %d | %d | %s | %d | %d | %d | %d | %d | %d | %d |" % (
            r["cid"], r["k"], r["w"], r["unlockable_baseline_only"], r["decisions"], r["entries"], r["own_pos"], r["recall_pos"],
            r["drive_pos"], r["own_zero_n"], r["own_zero_drive_pos"]))
    L.append("\n(top 15 candidates by decisions; all %d are in report.json)\n" % t["n_candidates_with_decisions"])
    if "secondary_descriptive" in rep:
        L.append("## Secondary (descriptive, not registered bands)\n")
        L.append("| name | regime | tau | seeds | genome | CF IC | oracle IC | CF engagement | PROD IC | Holm IMPROVEMENT |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for name, a in sorted(rep["secondary_descriptive"].items()):
            for g in ("def", "unl"):
                x = a["g"][g]
                L.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s | %s |" % (
                    name, a["regime"], a["tau"], a["n_seeds"], g, _f(x["cf"]["ic"]), _f(a["oracle_ic"]), _f(x["cf"]["eng"]),
                    _f(x["prod"]["ic"]), _f(x["holm_improvement_rate"])))
        L.append("")
    L.append("Tests passing is not evidence of improved decision quality. %s\n" % SCOPE)
    return "\n".join(L) + "\n" + MARKER + "\n"


def _write_report(rep, out_dir):
    js, md = report_json(rep), report_md(rep)
    with open(os.path.join(out_dir, "report.json"), "w") as f:
        f.write(js)
    path = os.path.join(out_dir, "REPORT.md")
    tail = ""
    if os.path.exists(path):
        old = open(path).read()
        if MARKER in old:
            tail = old.split(MARKER, 1)[1]
    with open(path, "w") as f:
        f.write(md.rsplit(MARKER, 1)[0] + MARKER + tail if tail else md)
    return hashlib.sha256((js + md).encode("utf-8")).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="AM-0014 offline synthetic memory audit (published-code port of AM-0002); writes REPORT.md + report.json")
    ap.add_argument("--out", default=HERE, help="output directory (default: this directory)")
    ap.add_argument("--procs", type=int, default=min(7, os.cpu_count() or 1))
    ap.add_argument("--quick", action="store_true", help="few seeds (determinism / smoke checks only; flagged in the report)")
    ap.add_argument("--no-write", action="store_true", help="print the report sha256 only")
    a = ap.parse_args(argv)
    if a.quick:
        rep = build_report(n_planted=6, n_null=6, procs=a.procs, n_props=200, secondary=False, tab_tokens=120)
    else:
        rep = build_report(procs=a.procs)
    if a.no_write:
        print(report_sha(rep))
    else:
        print(_write_report(rep, a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
