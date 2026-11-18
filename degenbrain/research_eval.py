"""Research evaluator: leak-free, walk-forward HYPOTHETICAL outcomes for every cohort decision (ENTER or HOLD).

Everything here is labelled RESEARCH_HYPOTHETICAL. It is never a trade: it reads the stored observation stream and the
recorded `model_apply` control rows, writes ONLY its own tables (research_outcomes / research_scores) and never touches
paper books, live, risk or the ledger.

Outcome of one decision = "what a paper entry of RESEARCH_SIZE_MICRO into that token at the decision observation would
have returned", under the paper rules:
  * entry quote: the curve reserves (vQuote, vToken) stored IN the decision observation itself, per-token fee
    (feeBps+creatorTaxBps from the token's 'created' row, else the legacy flat risk fee), flat gas per fill;
  * exit: the existing model-book exit rule (take-profit +600 bps, stop -400 bps, max-hold 200 blocks, graduation),
    evaluated on observations of the token with id STRICTLY GREATER than the decision observation id;
  * max-hold fires at the first stored observation (any token) whose block >= entry_block + 200, using the token's
    reserves as of that observation (same as the engine, which checks exits on every observation).
No-leakage contract: the outcome walk only reads rows with id > decision observation id. Features for the baselines
(trades, buy_pct) and the fee come from rows with id <= decision id, i.e. what the model could see. A decision whose
exit has not happened in the stored stream yet is 'pending' and is not scored (same censoring as real paper trades).
"""
import json
import math

from .paper import BPS, WEI_MICRO, curve_buy, depth_micro, sell_quote
from .store import canon

LABEL = "RESEARCH_HYPOTHETICAL"
RESEARCH_SIZE_MICRO = 20_000             # fallback notional only; the real size is the paper depth cap (see research_size)
TAKE_PROFIT_BPS = 600                    # mirrors brain.Engine._model_process (pinned by a test)
STOP_BPS = 400
MAX_HOLD_BLOCKS = 200
PPM = 1_000_000
Z95 = 1.959964
INACTIVE_MIN_DECISIONS = 30
MAX_DECISIONS_PER_RUN = 3000

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS research_outcomes(k TEXT PRIMARY KEY, policy TEXT NOT NULL, token TEXT NOT NULL,
  obs_id INTEGER NOT NULL, ts REAL, gen INTEGER, action TEXT NOT NULL, decision_reason TEXT, status TEXT NOT NULL,
  ret_ppm INTEGER, exit_reason TEXT, exit_obs_id INTEGER, hold_blocks INTEGER, fee_bps INTEGER, size_micro INTEGER,
  trades INTEGER, buy_pct INTEGER, latency_ms INTEGER, cost_micro INTEGER, score REAL,
  label TEXT NOT NULL DEFAULT 'RESEARCH_HYPOTHETICAL', eval_ts REAL);
CREATE INDEX IF NOT EXISTS research_outcomes_policy ON research_outcomes(policy);
CREATE TABLE IF NOT EXISTS research_scores(policy TEXT PRIMARY KEY, computed_ts REAL, generation INTEGER,
  n_evaluated INTEGER, body TEXT NOT NULL);
"""


def migrate(store):
    """Safe, additive, idempotent (CREATE IF NOT EXISTS only; the token index only speeds up read queries)."""
    with store.lock:
        store.db.executescript(SCHEMA_SQL)
        store.db.execute("CREATE INDEX IF NOT EXISTS research_obs_token ON observations(token, id)")


# ------------------------------------------------------------------ pure outcome maths
def token_fee(payload):
    from .signals import token_fee_bps
    return token_fee_bps(payload or {})


def hypothetical_outcome(entry, later, fee_bps, gas_micro, size=RESEARCH_SIZE_MICRO, max_hold_cutoff_id=None,
                         decision_id=None):
    """entry: {vQuote, vToken, block} of the DECISION observation. later: iterable of observation dicts of the same
    token with id > decision id, ascending by id (dicts: id, block, kind, payload). max_hold_cutoff_id: id of the first
    stored observation (any token) at/after entry_block+MAX_HOLD_BLOCKS, or None when the stream has not reached it.
    Returns {status, ret_ppm, exit_reason, exit_obs_id, hold_blocks}; status in resolved / pending / unquoted."""
    vq, vt = int(entry["vQuote"]), int(entry["vToken"])
    net = size * BPS // (BPS + fee_bps)
    qty = curve_buy(vq, vt, net * WEI_MICRO)
    cost = size + gas_micro
    if qty <= 0 or cost <= 0:
        return {"status": "unquoted", "ret_ppm": None, "exit_reason": None, "exit_obs_id": None, "hold_blocks": None}
    res, last_id, last_block = (vq, vt), None, entry["block"]

    def close(reason, oid, block):
        gross, fee = sell_quote(res[0], res[1], qty, fee_bps)
        pnl = gross - fee - gas_micro - cost
        return {"status": "resolved", "ret_ppm": pnl * PPM // cost, "exit_reason": reason, "exit_obs_id": oid,
                "hold_blocks": block - entry["block"]}
    for o in later:
        if decision_id is not None and o["id"] <= decision_id:
            continue                                # defence in depth: nothing at/before the decision can move an outcome
        if max_hold_cutoff_id is not None and o["id"] > max_hold_cutoff_id:
            break                                   # the engine would already have exited at the cutoff observation
        if o["kind"] == "graduated":
            return close("graduation_unquoted", o["id"], o["block"])
        if o["kind"] in ("trade", "mark"):
            p = o["payload"]
            res = (int(p["vQuote"]), int(p["vToken"]))
            last_id, last_block = o["id"], o["block"]
            gross, fee = sell_quote(res[0], res[1], qty, fee_bps)
            pnl_bps = (gross - fee - cost) * BPS // cost
            if pnl_bps >= TAKE_PROFIT_BPS:
                return close("take_profit", o["id"], o["block"])
            if pnl_bps <= -STOP_BPS:
                return close("stop_loss", o["id"], o["block"])
            if o["block"] - entry["block"] >= MAX_HOLD_BLOCKS:
                return close("max_hold", o["id"], o["block"])
    if max_hold_cutoff_id is not None:
        return close("max_hold", last_id, last_block)
    return {"status": "pending", "ret_ppm": None, "exit_reason": None, "exit_obs_id": None, "hold_blocks": None}


def research_size(vq, vt, risk):
    """Hypothetical notional = what the immutable paper risk gate would have allowed at the decision quote:
    min(per-token cap, depth cap at the decision reserves). Pure function of the decision observation + risk limits.
    Below min_order => 0 (the paper gate would have rejected the entry: not evaluable)."""
    eq = getattr(risk, "initial_equity_micro", 1_000_000_000)
    per = eq * getattr(risk, "per_token_bps", 200) // BPS
    dep = depth_micro(vq, vt, getattr(risk, "depth_impact_bps", 500)) * getattr(risk, "depth_order_bps", 100) // BPS
    size = min(per, dep)
    return size if size >= getattr(risk, "min_order_micro", 100) else 0


# ------------------------------------------------------------------ pure statistics (normal approximation)
def _cluster_var_of_mean(xs, gs):
    """Cluster-robust variance of the mean (clusters = tokens): decisions on one token overlap in time and are NOT
    independent. None when fewer than 2 clusters."""
    n = len(xs)
    if n == 0:
        return None
    m = sum(xs) / n
    by = {}
    for x, g in zip(xs, gs):
        by[g] = by.get(g, 0.0) + (x - m)
    G = len(by)
    if G < 2:
        return None
    return G / (G - 1) * sum(s * s for s in by.values()) / (n * n)


def mean_ci(xs, gs=None):
    """{n, n_clusters, mean, se, ci95:[lo,hi]|None}. gs: cluster id per value (default: each value its own cluster)."""
    xs = list(xs)
    gs = list(gs) if gs is not None else list(range(len(xs)))
    n = len(xs)
    if n == 0:
        return {"n": 0, "n_clusters": 0, "mean": None, "se": None, "ci95": None}
    m = sum(xs) / n
    v = _cluster_var_of_mean(xs, gs)
    se = math.sqrt(v) if v is not None else None
    return {"n": n, "n_clusters": len(set(gs)), "mean": round(m, 1), "se": None if se is None else round(se, 1),
            "ci95": None if se is None else [round(m - Z95 * se, 1), round(m + Z95 * se, 1)]}


def diff_ci(a, ga, b, gb):
    """mean(a) - mean(b), independent-sample normal approximation with cluster-robust variances."""
    if not a or not b:
        return {"diff": None, "se": None, "ci95": None}
    d = sum(a) / len(a) - sum(b) / len(b)
    va, vb = _cluster_var_of_mean(a, ga), _cluster_var_of_mean(b, gb)
    if va is None or vb is None:
        return {"diff": round(d, 1), "se": None, "ci95": None}
    se = math.sqrt(va + vb)
    return {"diff": round(d, 1), "se": round(se, 1), "ci95": [round(d - Z95 * se, 1), round(d + Z95 * se, 1)]}


def quantile(xs, q):
    s = sorted(xs)
    if not s:
        return None
    i = (len(s) - 1) * q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def worst_decile_mean(xs):
    s = sorted(xs)
    if not s:
        return None
    k = max(1, len(s) // 10)
    return round(sum(s[:k]) / k, 1)


# ------------------------------------------------------------------ per-model score from resolved rows (pure)
def score_model(rows, cost_penalty_ppm_per_micro=0, realized=None, ens_scores=None, min_inactive=INACTIVE_MIN_DECISIONS):
    """rows: resolved research_outcomes dicts of ONE model, ONE row per decision (deduplicated by the caller/DB key).
    policy value per decision = ret_ppm if ENTER else 0 (a hold earns nothing and loses nothing: a hold in a bad market is
    not penalised, an entry is paid exactly what it would have returned: losing entries are never rewarded, and there is no
    term that grows with activity)."""
    res = [r for r in rows if r["status"] == "resolved" and r["ret_ppm"] is not None]
    ent = [r for r in res if r["action"] == "enter"]
    hld = [r for r in res if r["action"] != "enter"]
    ge, gh = [r["token"] for r in ent], [r["token"] for r in hld]
    xe, xh = [r["ret_ppm"] for r in ent], [r["ret_ppm"] for r in hld]
    pv = [r["ret_ppm"] if r["action"] == "enter" else 0 for r in res]
    costs = [r["cost_micro"] for r in rows if r.get("cost_micro") is not None]
    cpd = sum(costs) / len(costs) if costs else 0.0
    lats = [r["latency_ms"] for r in rows if r.get("latency_ms") is not None]
    out = {"label": LABEL, "n_decisions": len(rows), "n_evaluated": len(res), "n_enter": len(ent), "n_hold": len(hld),
           "n_pending": len([r for r in rows if r["status"] == "pending"]),
           "n_unquoted": len([r for r in rows if r["status"] == "unquoted"]),
           "hold_rate": round(len(hld) / len(res), 4) if res else None,
           "realized": realized,
           "counterfactual": {"enter": mean_ci(xe, ge), "hold": mean_ci(xh, gh)},
           "selection_quality_ppm": diff_ci(xe, ge, xh, gh),
           "abstention": {"n_hold": len(hld),
                          "avoided_loss_ppm": round(sum(-x for x in xh if x < 0) / len(xh), 1) if xh else None,
                          "missed_gain_ppm": round(sum(x for x in xh if x > 0) / len(xh), 1) if xh else None,
                          "net_ppm": round(-sum(xh) / len(xh), 1) if xh else None},
           "policy_value_ppm": mean_ci(pv, [r["token"] for r in res]),
           "inference_cost_per_decision_micro": round(cpd, 3),
           "worst_decile_ppm": {"enter": worst_decile_mean(xe), "all_decisions": worst_decile_mean(pv)},
           "latency_ms": {"n": len(lats), "p50": quantile(lats, 0.5), "p90": quantile(lats, 0.9)}}
    pvm = out["policy_value_ppm"]
    pen = cost_penalty_ppm_per_micro * cpd
    out["cost_adjusted_value_ppm"] = None if pvm["mean"] is None else round(pvm["mean"] - pen, 1)
    base = [r["ret_ppm"] for r in res]
    wr_e = sum(1 for x in xe if x > 0) / len(xe) if xe else None
    out["calibration"] = {"base_win_rate": round(sum(1 for x in base if x > 0) / len(base), 4) if base else None,
                          "enter_win_rate": None if wr_e is None else round(wr_e, 4),
                          "enter_lift": None if wr_e is None or not base else round(
                              wr_e - sum(1 for x in base if x > 0) / len(base), 4),
                          "score_calibration": _score_calibration(ent, ens_scores) if ens_scores else None,
                          "note": "single-model decisions carry no probability; expected = cohort base win rate"}
    out["inactive"] = bool(len(res) >= min_inactive and not ent)
    out["inactive_note"] = ("held on 100%% of %d evaluated decisions (report only: no forced trades, no bonus)" % len(res)
                            if out["inactive"] else None)
    return out


def _score_calibration(ent, ens_scores):
    """Ensemble only: combined score (0-100) read as P(win); bins of 10 -> actual win rate; mean |gap|."""
    bins = {}
    for r in ent:
        s = ens_scores.get(r["k"])
        if s is None:
            continue
        bins.setdefault(min(9, int(s // 10)), []).append((s / 100.0, 1 if r["ret_ppm"] > 0 else 0))
    rows = [{"bin": "%d-%d" % (b * 10, b * 10 + 10), "n": len(v), "expected": round(sum(e for e, _ in v) / len(v), 3),
             "actual": round(sum(a for _, a in v) / len(v), 3)} for b, v in sorted(bins.items())]
    n = sum(r["n"] for r in rows)
    return {"bins": rows, "mean_abs_gap": round(sum(abs(r["expected"] - r["actual"]) * r["n"] for r in rows) / n, 4)
            if n else None}


# ------------------------------------------------------------------ DB layer (reads observations/controls; writes research_* only)
def _obs_row(r):
    d = dict(r)
    d["payload"] = json.loads(d["payload"])
    return d


def normalized_decision(res):
    """The decision dict of a stored model_apply result, mapped EXACTLY as brain.Engine._model_apply maps it at replay: legacy rows
    (written before the intel wrapper normalised results) carry the raw adapter shape {"output": {...}, "reason", "evidence"} and
    have no "decision" key. Without this a reader silently drops them (a material share of the recorded rows) and reports
    zero decisions for models that did trade. Returns None when the row carries no usable decision."""
    if not isinstance(res, dict):
        return None
    if "decision" in res:
        d = res["decision"]
    else:
        out = res.get("output")
        d = out if isinstance(out, dict) and out.get("action") else {"action": "hold", "size_micro": 0, "rationale": "hold"}
    return d if isinstance(d, dict) else None


def collect_decisions(store, allow_synthetic=False):
    """Recorded cohort decisions: the `model_apply` control rows (one per applied model result). Failed calls
    (reason != model_decision) are not decisions and are excluded. Synthetic data is excluded. One row per (policy,token,obs)."""
    out, seen = [], set()
    with store.lock:
        rows = store.db.execute("SELECT arg FROM controls WHERE action='model_apply' ORDER BY id").fetchall()
    for r in rows:
        try:
            it = json.loads(r["arg"])
            res = it["result"]
            d = normalized_decision(res)
            obs_id = it["obs_id"]
        except (KeyError, TypeError, ValueError):
            continue
        if d is None:
            continue
        if (type(obs_id) is not int or (it.get("data_label") == "SYNTHETIC_TEST" and not allow_synthetic)
                or res.get("reason") != "model_decision"):
            continue
        k = "%s:%s:%d" % (it["policy"], it["token"], obs_id)
        if k in seen or d.get("action") not in ("enter", "hold"):
            continue
        seen.add(k)
        ev = res.get("evidence") or {}
        lat, cost = ev.get("latency_ms"), ev.get("buyer_cost_micro")
        out.append({"k": k, "policy": it["policy"], "token": it["token"], "obs_id": obs_id, "ts": it.get("ts"),
                    "gen": it.get("gen"), "action": d["action"], "decision_reason": res.get("reason"),
                    "latency_ms": lat if type(lat) is int else None, "cost_micro": cost if type(cost) is int else None})
    return out


def _decision_obs(db, obs_id):
    r = db.execute("SELECT * FROM observations WHERE id=?", (obs_id,)).fetchone()
    return _obs_row(r) if r else None


def _features(db, token, obs_id, fee_default):
    """Decision-time facts only (rows with id <= obs_id): per-token fee, trade count, recent buy %."""
    c = db.execute("SELECT payload FROM observations WHERE token=? AND kind='created' AND id<=? ORDER BY id LIMIT 1",
                   (token, obs_id)).fetchone()
    fee = token_fee(json.loads(c["payload"])) if c else None
    rows = db.execute("SELECT payload FROM observations WHERE token=? AND kind='trade' AND id<=? ORDER BY id DESC LIMIT 10",
                      (token, obs_id)).fetchall()
    n = db.execute("SELECT COUNT(*) c FROM observations WHERE token=? AND kind='trade' AND id<=?",
                   (token, obs_id)).fetchone()["c"]
    buys = sum(1 for r in rows if json.loads(r["payload"]).get("isBuy"))
    return (fee if fee is not None else fee_default), fee is not None, n, (buys * 100 // max(1, len(rows)))


def evaluate_decision(db, dec, fee_default_bps, gas_micro, risk=None):
    """-> row dict for research_outcomes. Reads: the decision observation (entry quote), decision-time features
    (id <= decision), and STRICTLY LATER rows of the token for the walk."""
    o = _decision_obs(db, dec["obs_id"])
    from .quality import has_table
    qx = " AND id NOT IN (SELECT obs_id FROM obs_quarantine)" if has_table(db) else ""   # P0: enforced quarantine only
    if qx and o is not None and db.execute("SELECT 1 FROM obs_quarantine WHERE obs_id=?", (o["id"],)).fetchone():
        o = None                                  # a quarantined decision quote is never an entry price
    row = dict(dec, status="unquoted", ret_ppm=None, exit_reason=None, exit_obs_id=None, hold_blocks=None,
               fee_bps=None, size_micro=0, trades=None, buy_pct=None)
    if o is None or o["token"] != dec["token"] or o["kind"] not in ("trade", "mark") or "vQuote" not in o["payload"]:
        return row
    fee, _, trades, buy_pct = _features(db, dec["token"], dec["obs_id"], fee_default_bps)
    size = research_size(int(o["payload"]["vQuote"]), int(o["payload"]["vToken"]), risk)
    row.update(fee_bps=fee, trades=trades, buy_pct=buy_pct, size_micro=size)
    if size <= 0:
        return row
    cut = db.execute("SELECT MIN(id) m FROM observations WHERE id>? AND block>=?" + qx,
                     (dec["obs_id"], o["block"] + MAX_HOLD_BLOCKS)).fetchone()["m"]
    later = (_obs_row(r) for r in db.execute(
        "SELECT * FROM observations WHERE token=? AND id>? AND kind IN ('trade','mark','graduated')" + qx + " ORDER BY id",
        (dec["token"], dec["obs_id"])))
    out = hypothetical_outcome({"vQuote": o["payload"]["vQuote"], "vToken": o["payload"]["vToken"], "block": o["block"]},
                               later, fee, gas_micro, size, cut, dec["obs_id"])
    row.update(out)
    return row


def run(store, risk=None, generation=None, cost_penalty_ppm_per_micro=0, ens_scores=None, realized=None,
        now=None, limit=MAX_DECISIONS_PER_RUN, allow_synthetic=False, epoch=None):
    """Evaluate every not-yet-resolved decision, persist outcomes, recompute and persist per-model scores.
    Idempotent: a resolved decision is never re-evaluated or double counted (key = policy:token:obs_id).
    Returns {policy: score}. Never raises into the engine (callers wrap anyway)."""
    migrate(store)
    fee_default = getattr(risk, "fee_bps", 200)
    gas = getattr(risk, "gas_micro", 10)
    decs = collect_decisions(store, allow_synthetic)
    if ens_scores is None:
        ens_scores = ensemble_scores(store)
    with store.lock:
        done = {r["k"]: r["status"] for r in store.db.execute("SELECT k,status FROM research_outcomes")}
    todo = [d for d in decs if done.get(d["k"]) in (None, "pending")][:limit]
    with store.lock:
        for d in todo:
            row = evaluate_decision(store.db, d, fee_default, gas, risk)
            cols = ("k", "policy", "token", "obs_id", "ts", "gen", "action", "decision_reason", "status", "ret_ppm",
                    "exit_reason", "exit_obs_id", "hold_blocks", "fee_bps", "size_micro", "trades", "buy_pct",
                    "latency_ms", "cost_micro", "eval_ts")
            vals = [row.get(c) for c in cols[:-1]] + [now]
            if d["k"] in done:       # pending -> resolved/unquoted/pending (resolved rows are immutable)
                store.db.execute("UPDATE research_outcomes SET status=?, ret_ppm=?, exit_reason=?, exit_obs_id=?, "
                                 "hold_blocks=?, fee_bps=?, size_micro=?, trades=?, buy_pct=?, eval_ts=? WHERE k=? AND status='pending'",
                                 (row["status"], row["ret_ppm"], row["exit_reason"], row["exit_obs_id"], row["hold_blocks"],
                                  row["fee_bps"], row["size_micro"], row["trades"], row["buy_pct"], now, d["k"]))
            else:
                store.db.execute("INSERT OR IGNORE INTO research_outcomes(%s) VALUES(%s)" % (",".join(cols),
                                 ",".join("?" * len(cols))), vals)
    return persist_scores(store, generation, cost_penalty_ppm_per_micro, ens_scores, realized, now, epoch=epoch)


def ensemble_scores(store):
    """{decision key: combined 0-100 score} from the recorded ensemble audit table (decision-time values)."""
    out = {}
    try:
        with store.lock:
            rows = store.db.execute("SELECT intent, token, combined FROM intel_ensemble WHERE combined IS NOT NULL").fetchall()
    except Exception:
        return out
    for r in rows:
        oid = str(r["intent"]).split(":")[0]
        if oid.isdigit():
            out["ens:%s:%s" % (r["token"], oid)] = float(r["combined"])
    return out


def load_rows(store, policy=None, epoch=None):
    """research_outcomes rows (all of them, every era: the table is never rewritten). `epoch` (the clean evaluation epoch,
    epoch.py) => only rows whose decision observation id > epoch, i.e. the evidence selection may use."""
    from .epoch import clean_research
    with store.lock:
        q = "SELECT * FROM research_outcomes" + (" WHERE policy=?" if policy else "") + " ORDER BY obs_id, k"
        rows = [dict(r) for r in store.db.execute(q, (policy,) if policy else ())]
    return clean_research(rows, epoch)


def persist_scores(store, generation, cost_penalty_ppm_per_micro=0, ens_scores=None, realized=None, now=None, epoch=None):
    """Per-policy research scores. With a clean evaluation epoch the score is computed from clean-era rows only and its body
    carries `evaluation_epoch` + `era` (absent without an epoch: body bytes unchanged)."""
    by = {}
    for r in load_rows(store, epoch=epoch):
        by.setdefault(r["policy"], []).append(r)
    out = {}
    with store.lock:
        for pid, rows in by.items():
            sc = score_model(rows, cost_penalty_ppm_per_micro, (realized or {}).get(pid),
                             ens_scores if pid == "ens" else None)
            if epoch is not None:
                sc = dict(sc, evaluation_epoch=epoch, era="clean")
            out[pid] = sc
            store.db.execute("INSERT OR REPLACE INTO research_scores(policy,computed_ts,generation,n_evaluated,body) "
                             "VALUES(?,?,?,?,?)", (pid, now, generation, sc["n_evaluated"], canon(sc)))
    return out


def stored_scores(store):
    """Read-only view of the persisted scores ({} if the tables do not exist yet)."""
    try:
        with store.lock:
            rows = store.db.execute("SELECT policy,computed_ts,generation,body FROM research_scores ORDER BY policy").fetchall()
    except Exception:
        return {}
    return {r["policy"]: dict(json.loads(r["body"]), computed_ts=r["computed_ts"], generation=r["generation"]) for r in rows}
