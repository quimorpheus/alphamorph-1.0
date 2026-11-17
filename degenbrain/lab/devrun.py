"""DEV mechanics run on a recorded snapshot: baseline map with token-clustered CIs and the power/MDE plan.

Everything produced here is DEV (development data that has already been inspected): chronological DEV folds only,
no TEST window exists in this run. Selection of B2/B3 uses TRAIN folds only; values are reported on the union of
VALIDATION folds and, separately, on the DEV_HOLDOUT segment (still DEV)."""
import collections
import json
import time

from . import LAB_VERSION
from . import baselines as B
from . import costs as C
from . import data as D
from . import evaluate as E
from . import features as F
from . import folds as FO
from . import genome as G
from . import stats as S
from . import validity as V

LABEL = "DEV/mechanics -- development data already inspected by the audit; not evidence of out-of-sample performance"


def _c(c, scale=1.0, nd=1):
    if not c:
        return None
    return {"n": c["n"], "tokens": c["k"], "mean": round(c["mean"] * scale, nd),
            "ci95": [round(c["ci95"][0] * scale, nd), round(c["ci95"][1] * scale, nd)],
            "lcb95": round(c["lcb95"] * scale, nd)}


def _strategy_block(ev, g, idxs, b0r, b1r=None):
    rep, r = B.report(ev, g, idxs)
    vals = r.values_eth()
    out = {"name": G.name(g), "genome_hash": G.genome_hash(g)[:16], "summary": rep["summary"],
           "result_hash": rep["result_hash"],
           "value_per_opp_micro_eth": _c(S.clustered(vals), 1e6, 3),
           "per_entry_ret_bps": _c(rep["per_entry_ret_bps"], 1, 1),
           "half_split_entry_pnl_same_sign": (rep["half_split_entries_eth"] or {}).get("same_sign"),
           "half_split_means_micro_eth": None if not rep["half_split_entries_eth"] else
           [round(rep["half_split_entries_eth"][h]["mean"] * 1e6, 3) if rep["half_split_entries_eth"][h] else None
            for h in ("first", "second")],
           "concentration_ok": (rep["concentration"] or {}).get("ok"),
           "top_abs_token_share": None if not rep["concentration"] else round(rep["concentration"]["top_abs_share"], 4)}
    rows = [(x[0], x[1], x[6] / 1e18) for x in r.rows]
    d0 = S.paired(rows, [(x[0], x[1], x[6] / 1e18) for x in b0r.rows])
    out["paired_vs_B0_micro_eth"] = _c(d0, 1e6, 3)
    out["p_vs_B0"] = d0["p"] if d0 else None
    if b1r is not None:
        d1 = S.paired(rows, [(x[0], x[1], x[6] / 1e18) for x in b1r.rows])
        out["paired_vs_B1_micro_eth"] = _c(d1, 1e6, 3)
    return out, r


def run(db_path, n_segments=5, max_horizon_s=1800, log=print, max_obs=None, validity_sensitivity=True):
    t_start = time.time()
    stream = D.load_db(db_path, max_id=max_obs)
    log("loaded %d observations" % len(stream))
    ds = F.build(stream, role="DEV")          # quality v1, trades only (default)
    log("dataset: %d opportunities / %d tokens, quarantine %s" % (len(ds.opps), ds.meta["n_tokens_opps"],
                                                                     ds.meta["quarantine"]))
    # leakage guard on a prefix (two cuts) -- built-in features must be point-in-time
    pre = stream[: min(len(stream), 60000)]
    leak = F.leakage_check(pre, n_cuts=2)
    log("leakage check: %s" % leak)
    cost = C.default()
    variants = C.calibrated_variants()
    max_lat = max(C.max_latency_s(v) for v in variants.values())
    fl, hold = FO.walk_forward(ds, n_segments=n_segments, max_horizon_s=max_horizon_s, max_latency_s=max_lat)
    val = FO.validation_union(fl)
    train = FO.train_union(fl)
    ev = E.Evaluator(ds, cost, leak_report=leak)
    out = {"label": LABEL, "lab_version": LAB_VERSION, "dataset": ds.meta, "leakage_check": leak,
           "cost_model": cost.to_dict(), "cost_model_hash": cost.hash(), "cost_model_version": cost.version,
           "validator_version": ds.meta["validity_version"], "marks_policy": ds.meta["marks_policy"],
           "max_latency_s": max_lat,
           "folds": [[tr.to_dict(), va.to_dict()] for tr, va in fl], "holdout": hold.to_dict(),
           "gap_s": FO.required_gap_s(max_horizon_s, max_lat), "fee_classes_validation": B.fee_class_counts(ds, val)}

    # ---- B0 / B1 / model exit
    b0r = ev.evaluate(B.B0, val)
    b1 = B.b1()
    b1r = ev.evaluate(b1, val)
    strategies = {}
    strategies["B0_no_trade"], _ = _strategy_block(ev, B.B0, val, b0r)
    strategies["B1_trades6_buy60_model_exit"], _ = _strategy_block(ev, b1, val, b0r)
    strategies["always_enter_model_exit"], _ = _strategy_block(ev, G.always_enter(), val, b0r, b1r)
    log("B0/B1 done %.0fs" % (time.time() - t_start))

    # ---- B2: brain compositions, selected on TRAIN
    comps = B.compositions()
    uniq = {}
    for n, g in comps:
        uniq.setdefault(G.genome_hash(g), (n, g))
    ranked = B.select_on_train(ev, [g for _, g in uniq.values()], train)
    b2 = ranked[0][2]
    out["B2_train_ranking_top5"] = [{"name": n, "train_lcb_micro_eth": round(s * 1e6, 4), "train_tokens": k}
                                   for s, n, _, k in ranked[:5]]
    out["B2_n_compositions"] = {"listed": len(comps), "behaviourally_distinct_fixed_notional": len(uniq)}
    strategies["B2_best_composition_on_train"], _ = _strategy_block(ev, b2, val, b0r, b1r)
    comp_val = []
    for n, g in sorted(uniq.values(), key=lambda x: x[0]):
        c = S.clustered(ev.evaluate(g, val).values_eth())
        ce = S.clustered(ev.evaluate(g, val).entry_rets_bps())
        comp_val.append({"name": n, "value_per_opp_micro_eth": _c(c, 1e6, 3), "per_entry_ret_bps": _c(ce, 1, 1)})
    out["B2_all_compositions_validation"] = comp_val
    log("B2 done %.0fs" % (time.time() - t_start))

    # ---- B3: exhaustive small grid, selected on TRAIN
    grid = B.grid_genomes()
    ranked3 = B.select_on_train(ev, grid, train)
    b3 = ranked3[0][2]
    out["B3_grid_size"] = len(grid)
    out["B3_train_ranking_top5"] = [{"name": n, "train_lcb_micro_eth": round(s * 1e6, 4), "train_tokens": k}
                                    for s, n, _, k in ranked3[:5]]
    strategies["B3_best_grid_rule_on_train"], b3r = _strategy_block(ev, b3, val, b0r, b1r)
    # secondary B3: best per-entry net return on train (value/opp LCB rewards abstention when everything loses)
    ranked3b = B.select_on_train(ev, grid, train, key="entry_mean")
    b3b = ranked3b[0][2]
    out["B3b_train_ranking_top5_by_entry_bps"] = [{"name": n, "train_entry_mean_bps": round(s, 1), "train_tokens": k}
                                                  for s, n, _, k in ranked3b[:5]]
    strategies["B3b_best_grid_rule_by_entry_return_on_train"], _ = _strategy_block(ev, b3b, val, b0r, b1r)
    log("B3 done %.0fs" % (time.time() - t_start))
    out["strategies_validation"] = strategies

    # ---- Holm across the trading baselines vs B0 (two-sided p)
    pv = {k: v["p_vs_B0"] for k, v in strategies.items() if k != "B0_no_trade" and v["p_vs_B0"] is not None}
    out["holm_vs_B0"] = S.holm(pv)

    # ---- holdout (still DEV)
    hb0 = ev.evaluate(B.B0, hold.idxs)
    out["strategies_holdout"] = {}
    for k, g in (("B1_trades6_buy60_model_exit", b1), ("B2_best_composition_on_train", b2),
                 ("B3_best_grid_rule_on_train", b3), ("B3b_best_grid_rule_by_entry_return_on_train", b3b),
                 ("always_enter_model_exit", G.always_enter())):
        out["strategies_holdout"][k], _ = _strategy_block(ev, g, hold.idxs, hb0)

    # ---- per-fold means (for fold-variance power estimate)
    per_fold = collections.defaultdict(list)
    for tr, va in fl:
        for k, g in (("B1", b1), ("B3", b3), ("always_model", G.always_enter())):
            r = ev.evaluate(g, va.idxs)
            c = S.clustered(r.entry_rets_bps())
            per_fold[k].append({"fold": va.name, "n_opps": len(va.idxs), "entries": len(r.entries()),
                                "mean_entry_bps": None if not c else round(c["mean"], 1),
                                "value_per_opp_micro_eth": round(S.clustered(r.values_eth())["mean"] * 1e6, 4)
                                if va.idxs else None})
    out["per_fold"] = dict(per_fold)

    # ---- cost sensitivity (B1, B3, always-enter model exit)
    sens = {}
    for vname, cm in sorted(variants.items()):
        evv = E.Evaluator(ds, cm, leak_report=leak)
        row = {}
        for k, g in (("B1", b1), ("B3", b3), ("always_model_exit", G.always_enter()),
                     ("always_hold_300s", G.always_enter(B.EXITS["hold_300s"]))):
            r = evv.evaluate(g, val)
            row[k] = {"per_entry_ret_bps": _c(S.clustered(r.entry_rets_bps()), 1, 1),
                      "value_per_opp_micro_eth": _c(S.clustered(r.values_eth()), 1e6, 3)}
        sens[vname] = {"cost_model": cm.to_dict(), "results": row}
    out["cost_sensitivity_validation"] = sens
    log("sensitivity done %.0fs" % (time.time() - t_start))

    # ---- exit map: always-enter x exits x fee class (validation union)
    em = B.exit_map(ev, val)
    out["exit_map_validation"] = {k: {kk: (_c(vv, 1, 1) if isinstance(vv, dict) and "mean" in vv else vv)
                                      for kk, vv in v.items()} for k, v in em.items()}
    log("exit map done %.0fs" % (time.time() - t_start))

    # ---- power / MDE for a 7-day prospective test
    out["power"] = power_plan(ds, ev, val, {"B1": b1, "B3": b3, "always_model_exit": G.always_enter(),
                                            "always_hold_300s": G.always_enter(B.EXITS["hold_300s"])}, fl, b0r)
    # ---- validity / mark-policy sensitivity (calibrated cost, same validation time windows)
    if validity_sensitivity:
        out["validity_sensitivity_validation"] = validity_sensitivity_run(stream, fl, cost, {
            "B1": b1, "B3": b3, "always_model_exit": G.always_enter(),
            "always_hold_300s": G.always_enter(B.EXITS["hold_300s"])}, log)
    out["runtime_s"] = round(time.time() - t_start, 1)
    out["evaluator_sim_calls"] = ev.sim_calls
    return out


def validity_sensitivity_run(stream, fl, cost, gs, log=print):
    """Rebuild the dataset under each named validity variant and evaluate fixed genomes on the same validation TIME
    windows (opportunity sets can differ slightly: the filters disagree on a few trades)."""
    out = {}
    for name, (fac, marks) in sorted(V.variants().items()):
        d2 = F.build(stream, validity=fac(), marks=marks, role="DEV")
        idx = sorted(set(i for _, va in fl for i in d2.subset_idx(va.t0, va.t1)))
        ev2 = E.Evaluator(d2, cost)
        row = {"validity_version": d2.meta["validity_version"], "marks_policy": marks,
               "quarantine": d2.meta["quarantine"], "n_opps_validation": len(idx), "results": {}}
        for k, g in gs.items():
            r = ev2.evaluate(g, idx)
            row["results"][k] = {"per_entry_ret_bps": _c(S.clustered(r.entry_rets_bps()), 1, 1),
                                 "value_per_opp_micro_eth": _c(S.clustered(r.values_eth()), 1e6, 3),
                                 "closed": len(r.entries())}
        out[name] = row
        log("validity variant %s done" % name)
        del d2, ev2
    return out


def power_plan(ds, ev, val, gs, fl, b0r, days_test=7.0, n_tests=12, alpha=0.05, power=0.8):
    """MDE for the EXP-TI-1 primary comparison over a `days_test`-day TEST window, scaled from DEV validation
    variances: token-clustered SE x sqrt(DEV validation days / test days); Holm worst case alpha / n_tests (3
    candidates x 4 baselines), one-sided, power 0.8. Also from the dispersion of per-fold means."""
    span = sum((va.t1 - va.t0) for _, va in fl) / 86400.0
    n_val = len(val)
    out = {"assumptions": {"test_days": days_test, "alpha": alpha, "power": power, "n_tests_holm_worst": n_tests,
                           "validation_days": round(span, 3), "validation_opps": n_val,
                           "validation_tokens": len({ds.opps[i]["token"] for i in val}),
                           "opps_per_day": round(n_val / span, 1),
                           "tokens_per_day": round(len({ds.opps[i]["token"] for i in val}) / span, 1)},
           "strategies": {}}
    scale = (span / days_test) ** 0.5
    for k, g in gs.items():
        r = ev.evaluate(g, val)
        ce = S.clustered(r.entry_rets_bps())
        cv = S.clustered(r.values_eth())
        fm = []
        for _, va in fl:
            rr = ev.evaluate(g, va.idxs)
            c = S.clustered(rr.entry_rets_bps())
            if c:
                fm.append((c["mean"], (va.t1 - va.t0) / 86400.0))
        fse = S.fold_se([m for m, _ in fm])
        mean_days = sum(d for _, d in fm) / len(fm) if fm else None
        # fold-based SE of the pooled mean over len(fm) folds -> per-day variance -> test window
        fse_test = None if fse is None else fse * (len(fm) * mean_days / days_test) ** 0.5
        out["strategies"][k] = {
            "entries_validation": len(r.entries()),
            "entry_rate": round(len(r.entries()) / max(1, n_val), 4),
            "per_entry_se_bps_dev": round(ce["se"], 2) if ce else None,
            "per_entry_se_bps_7d": round(ce["se"] * scale, 2) if ce else None,
            "mde_per_entry_bps_7d_cluster": round(S.mde(ce["se"] * scale, alpha, power, n_tests), 1) if ce else None,
            "mde_per_entry_bps_7d_cluster_single_test": round(S.mde(ce["se"] * scale, alpha, power, 1), 1) if ce else None,
            "per_entry_fold_means_bps": [round(m, 1) for m, _ in fm],
            "mde_per_entry_bps_7d_fold_dispersion": None if fse_test is None else
            round(S.mde(fse_test, alpha, power, n_tests), 1),
            "mde_value_per_opp_micro_eth_7d": round(S.mde(cv["se"] * scale, alpha, power, n_tests) * 1e6, 4),
            "days_needed_for_150bps_mde": None if not ce else
            round(span * (S.mde(ce["se"], alpha, power, n_tests) / 150.0) ** 2, 2),
        }
    return out


def write_reports(res, json_path, md_path, prev=None, appendix_md=None):
    """prev: the stop-gap run's JSON (dict) for the comparison table; appendix_md: its rendered markdown (kept verbatim
    as the 'stop-gap models' appendix)."""
    if prev is not None:
        res["stopgap_comparison"] = compare_with_stopgap(res, prev)
    with open(json_path, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True, default=str)
    with open(md_path, "w") as f:
        f.write(render_md(res, appendix_md))


def compare_with_stopgap(res, prev):
    out = {"strategies_validation": {}, "strategies_holdout": {}, "mde_per_entry_bps_7d_cluster": {}}
    for sec in ("strategies_validation", "strategies_holdout"):
        for k, v in res[sec].items():
            pv = prev.get(sec, {}).get(k)
            if not pv or not v.get("per_entry_ret_bps"):
                continue
            a, b = pv["per_entry_ret_bps"], v["per_entry_ret_bps"]
            out[sec][k] = {"name_stopgap": pv["name"], "name_calibrated": v["name"],
                           "per_entry_bps_stopgap": a, "per_entry_bps_calibrated": b,
                           "delta_mean_bps": round(b["mean"] - a["mean"], 1) if a and b else None,
                           "value_per_opp_stopgap": pv["value_per_opp_micro_eth"],
                           "value_per_opp_calibrated": v["value_per_opp_micro_eth"],
                           "entries_stopgap": pv["summary"]["closed"], "entries_calibrated": v["summary"]["closed"]}
    for k, v in res["power"]["strategies"].items():
        pv = prev.get("power", {}).get("strategies", {}).get(k)
        if pv:
            out["mde_per_entry_bps_7d_cluster"][k] = {"stopgap": pv["mde_per_entry_bps_7d_cluster"],
                                                      "calibrated": v["mde_per_entry_bps_7d_cluster"]}
    pc = [(k, f, v[f]) for k, v in prev.get("exit_map_validation", {}).items()
          for f in ["all"] + [x[0] for x in B.FEE_CLASSES] if isinstance(v.get(f), dict) and "mean" in v[f]]
    if pc:
        best = max(pc, key=lambda x: x[2]["mean"])
        out["exit_map_best_cell_stopgap"] = {"exit": best[0], "fee_class": best[1], "per_entry_bps": best[2]}
        out["exit_map_cells_ci_below_0_stopgap"] = [sum(1 for _, _, c in pc if c["ci95"][1] < 0), len(pc)]
    return out


def _fmt(c, unit=""):
    if not c:
        return "n/a"
    return "%s [%s, %s]%s (n=%d, tokens=%d)" % (c["mean"], c["ci95"][0], c["ci95"][1], unit, c["n"], c["tokens"])


def render_md(res, appendix_md=None):
    L = []
    a = L.append
    d = res["dataset"]
    a("# LAB DEV baselines (DEV / mechanics)\n")
    a("> **%s.** Every number below comes from `python -m degenbrain.lab dev-baselines` on the read-only production "
      "snapshot; it is a description of the cost hurdle on DEV data, not a test result.\n" % res["label"])
    a("## Headline (DEV)\n")
    sv = res["strategies_validation"]
    cells = [(k, f, v[f]) for k, v in res["exit_map_validation"].items()
             for f in ["all"] + [x[0] for x in B.FEE_CLASSES] if v.get(f)]
    neg = sum(1 for _, _, c in cells if c["ci95"][1] < 0)
    best = max(cells, key=lambda x: x[2]["mean"])
    tr_ = {k: v for k, v in sv.items() if v["per_entry_ret_bps"]}
    a("* Trading baselines on DEV validation folds: %d of %d have a per-entry 95%% CI entirely below 0, %d have a "
      "value-per-opportunity LCB > 0: %s." % (
          sum(1 for v in tr_.values() if v["per_entry_ret_bps"]["ci95"][1] < 0), len(tr_),
          sum(1 for v in tr_.values() if v["value_per_opp_micro_eth"]["lcb95"] > 0), "; ".join(
        "%s %s bps/entry [%s, %s]" % (k, v["per_entry_ret_bps"]["mean"], *v["per_entry_ret_bps"]["ci95"])
        for k, v in tr_.items())))
    a("* Exit map: %d of %d (exit x fee-class) cells have a 95%% CI entirely below 0; best cell %s / %s = %s bps "
      "[%s, %s]." % (neg, len(cells), best[0], best[1], best[2]["mean"], *best[2]["ci95"]))
    pw = res["power"]["strategies"]
    a("* 7-day MDE (one-sided, Holm worst case 12 tests, power 0.8) per entry: %s bps." % ", ".join(
        "%s %s" % (k, v["mde_per_entry_bps_7d_cluster"]) for k, v in pw.items()))
    cmpd = res.get("stopgap_comparison")
    if cmpd:
        a("* Calibrated vs stop-gap models (per-entry mean, validation union): %s." % "; ".join(
            "%s %s -> %s bps (%+.1f)" % (k, v["per_entry_bps_stopgap"]["mean"], v["per_entry_bps_calibrated"]["mean"],
                                         v["delta_mean_bps"])
            for k, v in cmpd["strategies_validation"].items() if v.get("delta_mean_bps") is not None))
    a("")
    a("## Data and protocol\n")
    a("* Snapshot: %d observations, ts %s..%s (%.2f days); %d eligible opportunities on %d tokens "
      "(validated trade obs, >5 s after launch, >=3 trades, <=1 per token per 10 s)." %
      (d["n_obs"], d["first_ts"], d["last_ts"], (d["last_ts"] - d["first_ts"]) / 86400.0, d["n_opps"],
       d["n_tokens_opps"]))
    a("* Validity filter `%s` (degenbrain/quality.py v1 rules applied to the stream; a quarantined observation never "
      "reaches features, prices, entries or exits): quarantined %s." % (d["validity_version"], d["quarantine"]))
    a("* Mark policy `%s`: %d valid marks additionally excluded. Decisions AND exits use trade observations only "
      "(6,123 production marks carried curve states read ahead of their label; under v1 a valid Pons mark equals the "
      "last trade state, so it carries no new price information). Corroborated marks are a sensitivity variant below." %
      (d.get("marks_policy"), d.get("marks_excluded", 0)))
    a("* Leakage check (truncated-prefix rebuild, %d rows compared): leaky features = %s." %
      (res["leakage_check"]["checked_rows"], res["leakage_check"]["leaky"] or "none"))
    cm = res["cost_model"]
    a("* Cost model `%s` (calibrated, degenbrain/execmodel.py parameters): gas %.4f µETH per fill (buy + sell + "
      "amortised approve); entry latency = empirical ECDF (n=%d, median %.1f s, p10-p90 %.1f-%.1f s); exit latency "
      "= empirical ECDF (n=%d, median %.1f s, p10-p90 %.1f-%.1f s); deterministic per-opportunity draws; fill rule "
      "`%s` (priced on the curve state in force at landing). Hash %s." % (
          res.get("cost_model_version"), cm["gas_wei"] / 1e12, cm["latency"]["n"], cm["latency"]["median"],
          cm["latency"]["p10"], cm["latency"]["p90"], cm["exit_latency"]["n"], cm["exit_latency"]["median"],
          cm["exit_latency"]["p10"], cm["exit_latency"]["p90"], cm["fill_rule"], res["cost_model_hash"][:16]))
    a("* Notional: fixed 0.001 ETH per entry (EXP-TI-1 declared size). Paper-v2 chain-exact maths, per-token fee.")
    a("* Folds: %d chronological walk-forward folds + DEV_HOLDOUT; purge gap %d s (= max horizon 1800 s + max entry+exit "
      "latency %.1f s + 30 min embargo)." % (len(res["folds"]), res["gap_s"], res.get("max_latency_s", 0)))
    for tr, va in res["folds"]:
        a("  * %s: train n=%d (purged %d) -> validate n=%d (purged %d), ts %d..%d" %
          (va["name"], tr["n"], tr["purged"], va["n"], va["purged"], va["t0"], va["t1"]))
    h = res["holdout"]
    a("  * holdout: n=%d, ts %d..%d" % (h["n"], h["t0"], h["t1"]))
    a("* B2 and B3 are selected on TRAIN folds only (best token-clustered LCB of value per opportunity among rules that "
      "trade >= 30 distinct tokens on train; the train window is the last fold's, i.e. everything before the last "
      "validation segment minus the purge gap).\n")
    a("## Baselines on the DEV validation folds (union)\n")
    a("Value per opportunity in micro-ETH (no-trade = 0; mean [95% CI], token-clustered); per-entry net return in bps.\n")
    a("| Strategy | entries | tokens | value/opp µETH | per-entry bps | vs B0 (paired) µETH | half-split same sign | conc. ok |")
    a("|---|---|---|---|---|---|---|---|")
    for k, v in res["strategies_validation"].items():
        a("| %s | %d | %d | %s | %s | %s | %s | %s |" % (
            k, v["summary"]["closed"], v["summary"]["tokens_traded"], _fmt(v["value_per_opp_micro_eth"]),
            _fmt(v["per_entry_ret_bps"]), _fmt(v["paired_vs_B0_micro_eth"]), v["half_split_entry_pnl_same_sign"],
            v["concentration_ok"]))
    a("\nHolm (vs B0, two-sided): %s\n" % json.dumps({k: {"p_holm": round(x["p_holm"], 6), "reject": x["reject"]}
                                                     for k, x in res["holm_vs_B0"].items()}, sort_keys=True))
    a("B2 representative (train-selected): `%s`; B3 representative (train-selected): `%s`.\n" % (
        res["strategies_validation"]["B2_best_composition_on_train"]["name"],
        res["strategies_validation"]["B3_best_grid_rule_on_train"]["name"]))
    a("B2 train ranking top 5: %s\n" % json.dumps(res["B2_train_ranking_top5"]))
    a("B3 train ranking top 5 (grid of %d): %s\n" % (res["B3_grid_size"], json.dumps(res["B3_train_ranking_top5"])))
    a("B3b (secondary, best per-entry net bps on train) top 5: %s\n" % json.dumps(res["B3b_train_ranking_top5_by_entry_bps"]))
    a("## Same baselines on the DEV_HOLDOUT segment (still DEV)\n")
    a("| Strategy | entries | value/opp µETH | per-entry bps |")
    a("|---|---|---|---|")
    for k, v in res["strategies_holdout"].items():
        a("| %s | %d | %s | %s |" % (k, v["summary"]["closed"], _fmt(v["value_per_opp_micro_eth"]),
                                     _fmt(v["per_entry_ret_bps"])))
    a("\n## Exit-policy map: always-enter x exit x fee class (validation union, per-entry net bps)\n")
    fees = [f[0] for f in B.FEE_CLASSES]
    a("| Exit | horizon s | all | " + " | ".join(fees) + " |")
    a("|---|---|---|" + "---|" * len(fees))
    for k, v in sorted(res["exit_map_validation"].items(), key=lambda kv: (kv[1]["time_s"], kv[0])):
        def cell(c):
            return "n/a" if not c else "%s [%s, %s]" % (c["mean"], c["ci95"][0], c["ci95"][1])
        a("| %s | %d | %s | %s |" % (k, v["time_s"], cell(v["all"]), " | ".join(cell(v.get(f)) for f in fees)))
    a("\nValidation opportunities by fee class: %s\n" % json.dumps(res["fee_classes_validation"], sort_keys=True))
    a("## Cost sensitivity (validation union, per-entry net bps)\n")
    a("| Variant | B1 | B3 | always model exit | always hold 300 s |")
    a("|---|---|---|---|---|")
    for vname, v in sorted(res["cost_sensitivity_validation"].items()):
        r = v["results"]
        a("| %s | %s | %s | %s | %s |" % (vname, *[("n/a" if not r[k]["per_entry_ret_bps"] else
                                                  "%s [%s, %s]" % (r[k]["per_entry_ret_bps"]["mean"],
                                                                   *r[k]["per_entry_ret_bps"]["ci95"]))
                                                 for k in ("B1", "B3", "always_model_exit", "always_hold_300s")]))
    p = res["power"]
    a("\n## Power / minimum detectable effect for a 7-day prospective TEST\n")
    a("Assumptions: %s\n" % json.dumps(p["assumptions"], sort_keys=True))
    a("| Strategy (variance proxy) | entry rate | per-entry SE bps (DEV val) | MDE bps/entry 7 d (cluster, Holm 12) | "
      "MDE 7 d single test | MDE 7 d (fold dispersion) | days for MDE <= 150 bps | MDE value/opp µETH 7 d |")
    a("|---|---|---|---|---|---|---|---|")
    for k, v in p["strategies"].items():
        a("| %s | %s | %s | %s | %s | %s | %s | %s |" % (k, v["entry_rate"], v["per_entry_se_bps_dev"],
                                                       v["mde_per_entry_bps_7d_cluster"],
                                                       v["mde_per_entry_bps_7d_cluster_single_test"],
                                                       v["mde_per_entry_bps_7d_fold_dispersion"],
                                                       v["days_needed_for_150bps_mde"],
                                                       v["mde_value_per_opp_micro_eth_7d"]))
    a("\nPer-fold mean per-entry bps (validation folds): %s\n" % json.dumps(
        {k: [x["mean_entry_bps"] for x in v] for k, v in res["per_fold"].items()}))
    vs = res.get("validity_sensitivity_validation")
    if vs:
        a("## Validity / mark-policy sensitivity (calibrated cost, validation time windows, per-entry net bps)\n")
        a("| Variant | validator | marks | n opps | B1 | B3 | always model exit | always hold 300 s |")
        a("|---|---|---|---|---|---|---|---|")
        for vname, v in sorted(vs.items()):
            r = v["results"]
            a("| %s | %s | %s | %d | %s |" % (vname, v["validity_version"], v["marks_policy"], v["n_opps_validation"],
                                            " | ".join("n/a" if not r[k]["per_entry_ret_bps"] else "%s [%s, %s]" % (
                                                r[k]["per_entry_ret_bps"]["mean"], *r[k]["per_entry_ret_bps"]["ci95"])
                                                for k in ("B1", "B3", "always_model_exit", "always_hold_300s"))))
        a("\nQuarantine counts per variant: %s\n" % json.dumps({k: v["quarantine"] for k, v in sorted(vs.items())},
                                                               sort_keys=True))
    if cmpd:
        a("## Calibrated vs stop-gap models\n")
        a("Stop-gap = validity `lab-minimal-v1` with marks, gas 2 µETH/fill, fixed 10 s entry latency, fill at the first "
          "observation at or after decision + latency, exits at the trigger (numbers in the appendix). Calibrated = "
          "this report. Per-entry net bps, mean [95% CI], DEV validation union (B2/B3 representatives are re-selected "
          "on TRAIN under each model, so the names can differ).\n")
        a("| Strategy | stop-gap rule | stop-gap bps | calibrated rule | calibrated bps | Δ mean | entries stop-gap -> calibrated |")
        a("|---|---|---|---|---|---|---|")
        for k, v in cmpd["strategies_validation"].items():
            f = lambda c: "n/a" if not c else "%s [%s, %s]" % (c["mean"], *c["ci95"])  # noqa: E731
            a("| %s | %s | %s | %s | %s | %s | %d -> %d |" % (
                k, v["name_stopgap"], f(v["per_entry_bps_stopgap"]), v["name_calibrated"],
                f(v["per_entry_bps_calibrated"]), v["delta_mean_bps"], v["entries_stopgap"], v["entries_calibrated"]))
        a("\n7-day MDE per entry (cluster, Holm 12), stop-gap -> calibrated: %s\n" % json.dumps(
            cmpd["mde_per_entry_bps_7d_cluster"], sort_keys=True))
        if cmpd.get("exit_map_best_cell_stopgap"):
            b_ = cmpd["exit_map_best_cell_stopgap"]
            a("Exit map stop-gap: %d of %d cells CI < 0; best cell %s / %s = %s bps.\n" % (
                *cmpd["exit_map_cells_ci_below_0_stopgap"], b_["exit"], b_["fee_class"], b_["per_entry_bps"]["mean"]))
    a("## Limitations\n")
    a("* DEV data only (already inspected by the audit). No TEST window was evaluated; nothing here was tuned on a "
      "test period.")
    a("* Latency/gas calibration comes from 72 live round trips in ONE night at 0.0004 ETH; the entry delay shifted "
      "between halves (KS p 0.023) and rises with feed load (indicative). The load-binned variant is reported as a "
      "sensitivity, not the default.")
    a("* Fills are priced on the state in force at the landing second (integer timestamps; trades in the landing "
      "second are treated as after the fill). The real tx sits behind same-block trades (EXEC-RECON: model holdout MAE "
      "15-19 bps per trip).")
    a("* Each opportunity is valued independently (overlapping positions on one token are allowed unless the genome "
      "caps entries per token); no portfolio/cash constraint.")
    a("* Runtime %.0f s; evaluator simulations %d." % (res["runtime_s"], res["evaluator_sim_calls"]))
    if appendix_md:
        a("\n## Appendix: stop-gap models (previous DEV run, kept verbatim for comparison)\n")
        a("> Produced by the stop-gap validity filter `lab-minimal-v1` (marks included) and the stop-gap cost model "
          "(gas 2 µETH/fill, fixed 10 s latency, first-observation fills). Superseded by the tables above.\n")
        for line in appendix_md.splitlines():
            if line.startswith("# "):
                continue
            a("#" + line if line.startswith("## ") else line)
    return "\n".join(L) + "\n"
