"""DEV evolution run (M4 mechanics, DEV ONLY): population search over complete genomes, selection on the chronological
validation folds by the token-clustered LCB of value per opportunity, then ONE evaluation of the selected top-k on the
DEV_HOLDOUT segment, with B0-B3 as competitors.

Protocol (fixed in code before the run; nothing here is tuned on the holdout):
  * data: the read-only snapshot, quality-v1 validator, trades-only mark policy, calibrated execmodel cost model;
  * folds: 5 equal-time segments -> 3 walk-forward validation folds + DEV_HOLDOUT (purge gap = 1800 s + max latency +
    30 min embargo); B2/B3 representatives are selected on TRAIN only (same as dev-baselines);
  * search: `seeds` independent populations (evolve.Search: mutation, crossover, immigrants, speciation by horizon),
    seeded with B1/B2/B3/B3b; fixed notional 0.001 ETH; time stops 10 s .. 30 min; trailing; flow reversal; every
    registry feature (incl. fee_bps, age_s) except leaky ones;
  * fitness: token-clustered one-sided 95% LCB of value per opportunity (no-trade = 0) on the union of validation
    folds; genomes trading < min_tokens tokens or failing the 20% concentration limit rank after all others;
  * selection: top-k distinct genomes over EVERYTHING evaluated by all populations (largest selection pressure);
  * promotion rule (unchanged): validation LCB > 0, >= min_tokens tokens, concentration ok;
  * DEV_HOLDOUT: top-k and B0-B3 evaluated once; paired differences (C - B) on identical opportunities,
    token-clustered, one-sided p, Holm across k x 4; half-split; concentration; cost sensitivity.
Everything is DEV: the data were inspected by the audit."""
import json
import time

from . import LAB_VERSION
from . import baselines as B
from . import costs as C
from . import data as D
from . import evaluate as E
from . import evolve as V
from . import features as F
from . import folds as FO
from . import genome as G
from . import stats as S

LABEL = "DEV -- development data already inspected by the audit; not evidence of out-of-sample performance"
SENS = ("gas_minus50", "gas_plus50", "latency_plus50", "load_binned_latency", "stopgap_gas2_lat10")


def describe(g):
    """Human-readable one-liner of a genome."""
    e, x = g["entry"], g["exit"]
    conds = ["%s %s %s%s" % (c["f"], c["op"], c["x"], "" if c["null"] == "pass" else " (unknown=fail)") +
             ("" if e["mode"] == "all" else " [w=%d]" % c["w"]) for c in e["conds"]]
    ent = ("ALL of: " if e["mode"] == "all" else "SCORE >= %d of: " % e["min_score"]) + "; ".join(conds) \
        if conds else "always"
    if e["max_entries_per_token"]:
        ent += "; max %d entr%s per token" % (e["max_entries_per_token"], "y" if e["max_entries_per_token"] == 1 else "ies")
    if g["regime"]["conds"]:
        ent += "; regime " + "; ".join("%s %s %s" % (c["f"], c["op"], c["x"]) for c in g["regime"]["conds"])
    ex = []
    if x["tp_bps"] is not None:
        ex.append("TP +%d bps" % x["tp_bps"])
    if x["sl_bps"] is not None:
        ex.append("SL -%d bps" % x["sl_bps"])
    if x["trail_bps"] is not None:
        ex.append("trail %d bps" % x["trail_bps"])
    if x["flow_rev"]:
        f = x["flow_rev"]
        ex.append("flow reversal (buy share <= %d bps over %d s, >= %d trades)" % (f["max_buy_bps"], f["window_s"],
                                                                                  f["min_trades"]))
    ex.append("time stop %d s" % x["time_s"])
    sz = g["size"]
    size = ("fixed %.4f ETH" % (sz["notional_wei"] / 1e18)) if sz["mode"] == "fixed" else "depth sizing"
    return "ENTER %s | EXIT %s | %s | grad %s" % (ent, ", ".join(ex), size, x["grad"])


def _c(c, scale=1.0, nd=3):
    if not c:
        return None
    return {"n": c["n"], "tokens": c["k"], "mean": round(c["mean"] * scale, nd),
            "ci95": [round(c["ci95"][0] * scale, nd), round(c["ci95"][1] * scale, nd)],
            "lcb95": round(c["lcb95"] * scale, nd), "se": round(c["se"] * scale, nd + 2)}


def _rows(r):
    return [(x[0], x[1], x[6] / 1e18) for x in r.rows]


def block(ev, g, idxs, window=None):
    """Statistics of one genome on one opportunity set (value per opportunity in micro-ETH)."""
    r = ev.evaluate(g, idxs, window=window)
    ent = r.entries()
    trip = [(x[2], x[1], x[6] / 1e18) for x in ent]
    hs = S.half_split(trip)
    conc = S.concentration([(t, v) for _, t, v in trip])
    out = {"summary": r.summary(), "result_hash": r.result_hash(),
           "value_per_opp_micro_eth": _c(S.clustered(r.values_eth()), 1e6),
           "per_entry_ret_bps": _c(S.clustered(r.entry_rets_bps()), 1, 1),
           "half_split_entries_micro_eth": None if not hs else {
               "first": _c(hs["first"], 1e6), "second": _c(hs["second"], 1e6), "same_sign": hs["same_sign"],
               "both_positive": hs["both_positive"]},
           "concentration": None if not conc else {"ok": conc["ok"], "top_abs_share": round(conc["top_abs_share"], 4),
                                                   "tokens": conc["tokens"]}}
    return out, r


def paired_block(ra, rb):
    d = S.paired(_rows(ra), _rows(rb))
    if not d:
        return None
    out = _c(d, 1e6)
    t = d["t"]
    out["p_one_sided"] = (S.norm_sf(t) if t == t and abs(t) != float("inf") else (0.0 if t > 0 else 1.0))
    return out


def phenotype(f):
    """Behavioural identity of a genome on validation: genomes with the same entries and the same outcomes (e.g. exits
    that never trigger before a short time stop) are the same strategy for selection purposes."""
    return (f["closed"], f["tokens"], round(f["lcb"] * 1e12), round(f["mean"] * 1e12),
            None if f.get("entry_mean_bps") is None else round(f["entry_mean_bps"], 6))


def run(db_path, seeds=(0, 1, 2), pop=40, gens=12, n_segments=5, min_tokens=30, top_k=3, log=print, max_obs=None,
        max_cached_exits=64, distinct="phenotype"):
    t_start = time.time()
    stream = D.load_db(db_path, max_id=max_obs)
    ds = F.build(stream, role="DEV")
    leak = F.leakage_check(stream[: min(len(stream), 60000)], n_cuts=2)
    del stream
    log("dataset %d opps, leak %s (%.0fs)" % (len(ds.opps), leak["leaky"], time.time() - t_start))
    cost = C.default()
    variants = C.calibrated_variants()
    max_lat = max(C.max_latency_s(v) for v in variants.values())
    fl, hold = FO.walk_forward(ds, n_segments=n_segments, max_horizon_s=1800, max_latency_s=max_lat)
    val, train = FO.validation_union(fl), FO.train_union(fl)
    ev = E.Evaluator(ds, cost, leak_report=leak, max_cached_exits=max_cached_exits)

    # ---- competitors (B2/B3 selected on TRAIN only)
    uniq = {}
    for _, g in B.compositions():
        uniq.setdefault(G.genome_hash(g), g)
    b2 = B.select_on_train(ev, list(uniq.values()), train, min_tokens=min_tokens)[0][2]
    grid = B.grid_genomes()
    b3 = B.select_on_train(ev, grid, train, min_tokens=min_tokens)[0][2]
    b3b = B.select_on_train(ev, grid, train, key="entry_mean", min_tokens=min_tokens)[0][2]
    comp = {"B0": B.B0, "B1": B.b1(), "B2": b2, "B3": b3}
    log("baselines selected (%.0fs): B2 %s, B3 %s" % (time.time() - t_start, G.name(b2), G.name(b3)))

    # ---- search
    pooled_fit, pooled_g, traces = {}, {}, []
    sims0 = ev.sim_calls
    for sd in seeds:
        t0 = time.time()
        se = V.Search(ev, val, seed=sd, pop=pop, min_tokens=min_tokens, leak_report=leak,
                      seeds=[comp["B1"], b2, b3, b3b])
        se.run(gens)
        for h, f in se.fit.items():
            pooled_fit.setdefault(h, dict(f, population_seed=sd))
        for h, g in se.genomes.items():
            pooled_g.setdefault(h, g)
        traces.append({"seed": sd, "history": se.history, "distinct_genomes_evaluated": len(se.fit),
                       "fitness_calls": se.n_fitness_calls, "runtime_s": round(time.time() - t0, 1)})
        log("search seed %d: %d genomes, best %s (%.0fs)" % (sd, len(se.fit), se.history[-1], time.time() - t0))

    def key(h):
        f = pooled_fit[h]
        return (not f["eligible"], -f["lcb"], h)
    ranked = sorted(pooled_g, key=key)
    comp_h = {G.genome_hash(g): k for k, g in comp.items()}
    comp_h[G.genome_hash(b3b)] = "B3b"
    competitor_rank = {comp_h[h]: j + 1 for j, h in enumerate(ranked) if h in comp_h}
    if distinct not in ("phenotype", "genotype"):
        raise ValueError(distinct)
    top, seen_ph = [], {phenotype(pooled_fit[h]) for h in comp_h if h in pooled_fit}
    for h in ranked:                                    # candidates must differ from the competitors
        if h in comp_h:
            continue
        ph = phenotype(pooled_fit[h])
        if distinct == "phenotype":
            if ph in seen_ph:
                continue
            seen_ph.add(ph)
        top.append(pooled_g[h])
        if len(top) >= top_k:
            break
    n_elig = sum(1 for f in pooled_fit.values() if f["eligible"])
    n_pos = sum(1 for f in pooled_fit.values() if f["eligible"] and f["lcb"] > 0)
    budget = {"population_seeds": list(seeds), "pop": pop, "generations": gens,
              "distinct_genomes_evaluated": len(pooled_fit), "eligible_genomes": n_elig,
              "eligible_with_validation_lcb_gt_0": n_pos,
              "evaluator_simulations_search": ev.sim_calls - sims0, "min_tokens": min_tokens,
              "features_searched": sorted(f for f in G.FEATURES if f not in set(leak["leaky"])),
              "time_stop_choices_s": list(V.TIME_CHOICES), "tp_choices": list(V.TP_CHOICES),
              "sl_choices": list(V.SL_CHOICES), "trail_choices": list(V.TRAIL_CHOICES),
              "notional_wei": G.DEFAULT_NOTIONAL_WEI, "selection_distinctness": distinct,
              "distinct_phenotypes_evaluated": len({phenotype(f) for f in pooled_fit.values()}),
              "distinct_eligible_phenotypes": len({phenotype(f) for f in pooled_fit.values() if f["eligible"]})}
    leaderboard = []
    for h in ranked[:15]:  # includes competitors if they rank there
        f = pooled_fit[h]
        leaderboard.append({"hash": h[:16], "describe": describe(pooled_g[h]), "species": G.species(pooled_g[h]),
                            "val_lcb_micro_eth": round(f["lcb"] * 1e6, 4), "val_mean_micro_eth": round(f["mean"] * 1e6, 4),
                            "tokens": f["tokens"], "closed": f["closed"], "eligible": f["eligible"],
                            "entry_mean_bps": None if f.get("entry_mean_bps") is None else round(f["entry_mean_bps"], 1),
                            "population_seed": f["population_seed"]})
    # diagnostic (NOT a selection criterion): best per-entry mean among eligible genomes
    el = [h for h in pooled_fit if pooled_fit[h]["eligible"] and pooled_fit[h].get("entry_mean_bps") is not None]
    best_entry = max(el, key=lambda h: (pooled_fit[h]["entry_mean_bps"], h)) if el else None
    log("selection done (%.0fs)" % (time.time() - t_start))

    # ---- validation (selection set: optimistic for the top genomes) and per-fold
    names = ["C%d" % (k + 1) for k in range(len(top))]
    cands = dict(zip(names, top))
    allg = dict(comp, **cands)
    valres, valr = {}, {}
    for k, g in allg.items():
        valres[k], valr[k] = block(ev, g, val)
        valres[k]["per_fold_value_micro_eth"] = []
        for _, va in fl:
            c = S.clustered(ev.evaluate(g, va.idxs).values_eth())
            valres[k]["per_fold_value_micro_eth"].append({"fold": va.name, "v": _c(c, 1e6)})
    val_paired = {c: {b: paired_block(valr[c], valr[b]) for b in comp} for c in cands}
    log("validation reports done (%.0fs)" % (time.time() - t_start))

    # ---- DEV_HOLDOUT: evaluated once for the selected genomes and the competitors
    hres, hr = {}, {}
    for k, g in allg.items():
        hres[k], hr[k] = block(ev, g, hold.idxs, window=hold)
    h_paired = {c: {b: paired_block(hr[c], hr[b]) for b in comp} for c in cands}
    holm_h = S.holm({"%s-%s" % (c, b): h_paired[c][b]["p_one_sided"] for c in cands for b in comp
                     if h_paired[c][b] is not None})
    holm_v = S.holm({"%s-%s" % (c, b): val_paired[c][b]["p_one_sided"] for c in cands for b in comp
                     if val_paired[c][b] is not None})
    log("holdout done (%.0fs)" % (time.time() - t_start))

    # ---- cost sensitivity for the selected genomes (validation + holdout)
    sens = {}
    for vn in SENS:
        evv = E.Evaluator(ds, variants[vn], leak_report=leak, max_cached_exits=8)
        sens[vn] = {"cost_model": variants[vn].to_dict(), "results": {}}
        for k, g in cands.items():
            sens[vn]["results"][k] = {
                "validation_value_per_opp_micro_eth": _c(S.clustered(evv.evaluate(g, val).values_eth()), 1e6),
                "holdout_value_per_opp_micro_eth": _c(S.clustered(evv.evaluate(g, hold.idxs, window=hold).values_eth()),
                                                       1e6)}
        del evv
    log("sensitivity done (%.0fs)" % (time.time() - t_start))

    promoted = [k for k, g in cands.items() if pooled_fit[G.genome_hash(g)]["lcb"] > 0
                and pooled_fit[G.genome_hash(g)]["eligible"]]
    beats_val = [k for k in cands if valres[k]["value_per_opp_micro_eth"]["lcb95"] > 0]
    beats_hold = [k for k in cands if hres[k]["value_per_opp_micro_eth"]["lcb95"] > 0]
    verdict = {
        "any_selected_validation_value_lcb_gt_0": bool(beats_val), "selected_validation_value_lcb_gt_0": beats_val,
        "any_selected_holdout_value_lcb_gt_0": bool(beats_hold), "selected_holdout_value_lcb_gt_0": beats_hold,
        "promoted_under_lab_rule": promoted,
        "any_evaluated_genome_validation_lcb_gt_0": n_pos > 0,
        "statement": ("Nothing beat no-trade: no selected genome has a value-per-opportunity LCB > 0 on the DEV "
                      "validation folds%s or on the DEV_HOLDOUT." % (
                          "" if n_pos == 0 else " (although %d eligible genomes of the search did)" % n_pos))
        if not beats_val and not beats_hold else
        ("At least one selected genome has value LCB > 0 on %s (DEV; see caveats)." % (
            " and ".join(x for x, y in (("validation", beats_val), ("DEV_HOLDOUT", beats_hold)) if y)))}
    out = {"label": LABEL, "lab_version": LAB_VERSION, "dataset": ds.meta, "leakage_check": leak,
           "validator_version": ds.meta["validity_version"], "marks_policy": ds.meta["marks_policy"],
           "cost_model": cost.to_dict(), "cost_model_hash": cost.hash(), "cost_model_version": cost.version,
           "folds": [[tr.to_dict(), va.to_dict()] for tr, va in fl], "holdout_window": hold.to_dict(),
           "gap_s": FO.required_gap_s(1800, max_lat), "budget": budget, "selection_trace": traces,
           "competitor_rank_in_search": competitor_rank,
           "leaderboard_validation_top15": leaderboard,
           "diagnostic_best_entry_mean_eligible": None if not best_entry else {
               "hash": best_entry[:16], "describe": describe(pooled_g[best_entry]),
               "entry_mean_bps": round(pooled_fit[best_entry]["entry_mean_bps"], 1),
               "val_lcb_micro_eth": round(pooled_fit[best_entry]["lcb"] * 1e6, 4),
               "tokens": pooled_fit[best_entry]["tokens"]},
           "competitors": {k: {"name": G.name(g), "hash": G.genome_hash(g), "describe": describe(g)}
                           for k, g in comp.items()},
           "selected": {k: {"hash": G.genome_hash(g), "describe": describe(g), "species": G.species(g),
                            "genome": G.strip_meta(g)} for k, g in cands.items()},
           "validation": valres, "validation_paired_vs_baselines": val_paired, "validation_holm_one_sided": holm_v,
           "holdout": hres, "holdout_paired_vs_baselines": h_paired, "holdout_holm_one_sided": holm_h,
           "cost_sensitivity": sens, "verdict": verdict,
           "runtime_s": round(time.time() - t_start, 1), "evaluator_sim_calls": ev.sim_calls}
    return out


def _f(c, unit=""):
    if not c:
        return "n/a"
    return "%s [%s, %s]%s" % (c["mean"], c["ci95"][0], c["ci95"][1], unit)


def render_md(res):
    L = []
    a = L.append
    v = res["verdict"]
    b = res["budget"]
    a("# LAB DEV evolution (M4 mechanics, DEV only)\n")
    a("> **%s.** Every number below comes from `python -m degenbrain.lab evolve-dev` on the read-only snapshot. "
      "Selection used the DEV validation folds; the DEV_HOLDOUT was evaluated once afterwards. Both are DEV.\n" % LABEL)
    a("## Result\n")
    a("* **%s**" % v["statement"])
    for k in res["selected"]:
        vv, hh = res["validation"][k]["value_per_opp_micro_eth"], res["holdout"][k]["value_per_opp_micro_eth"]
        a("* %s: validation value/opp %s µETH (LCB %s); DEV_HOLDOUT %s µETH (LCB %s); per entry validation %s bps, "
          "holdout %s bps." % (k, _f(vv), vv["lcb95"], _f(hh), hh["lcb95"],
                               _f(res["validation"][k]["per_entry_ret_bps"]), _f(res["holdout"][k]["per_entry_ret_bps"])))
    a("* Search budget: %d population seeds x pop %d x %d generations = %d distinct genomes (%s distinct phenotypes) "
      "evaluated on validation (%d met the activity floor of >= %d tokens + concentration; %d of those had validation "
      "LCB > 0)." % (len(b["population_seeds"]), b["pop"], b["generations"], b["distinct_genomes_evaluated"],
                     b.get("distinct_phenotypes_evaluated"), b["eligible_genomes"], b["min_tokens"],
                     b["eligible_with_validation_lcb_gt_0"]))
    a("* Promoted under the lab rule (validation LCB > 0, >= %d tokens, concentration ok): %s." % (
        b["min_tokens"], v["promoted_under_lab_rule"] or "none"))
    a("* B1/B2/B3/B3b seeded every population; candidates identical to a competitor are skipped for C1-C3. Rank of the "
      "competitors in the pooled validation ranking: %s." % json.dumps(res["competitor_rank_in_search"], sort_keys=True))
    a("")
    a("## Protocol\n")
    d = res["dataset"]
    a("* Data: %d observations, %d opportunities on %d tokens; validator `%s`, marks `%s`; cost model `%s` (hash %s)." % (
        d["n_obs"], d["n_opps"], d["n_tokens_opps"], res["validator_version"], res["marks_policy"],
        res["cost_model_version"], res["cost_model_hash"][:16]))
    a("* Folds: %s; DEV_HOLDOUT n=%d (ts %d..%d); purge gap %d s." % (
        "; ".join("%s n=%d" % (va["name"], va["n"]) for _, va in res["folds"]), res["holdout_window"]["n"],
        res["holdout_window"]["t0"], res["holdout_window"]["t1"], res["gap_s"]))
    a("* Genome space: entry = 1-4 conditions over %d registry features (incl. fee_bps, age_s; leaky: %s), all/score "
      "mode, token cap; exit = TP %s, SL %s, trailing %s, flow reversal, time stop %s s; fixed notional %.3f ETH." % (
          len(b["features_searched"]), res["leakage_check"]["leaky"] or "none", b["tp_choices"], b["sl_choices"],
          sorted(set(x for x in b["trail_choices"] if x)), b["time_stop_choices_s"], b["notional_wei"] / 1e18))
    a("* Fitness: token-clustered one-sided 95%% LCB of value per opportunity (no-trade = 0) on the validation union; "
      "genomes trading < %d tokens or failing the 20%% concentration limit rank last. Top-3 = best 3 genomes "
      "over everything any population evaluated, distinct by %s (phenotype = identical validation entries and outcomes)." % (
          b["min_tokens"], b.get("selection_distinctness", "genotype")))
    a("* Competitors: %s." % "; ".join("%s `%s`" % (k, c["name"]) for k, c in res["competitors"].items()))
    a("")
    a("## Selected genomes (human-readable)\n")
    for k, s in res["selected"].items():
        a("* **%s** `%s` (%s): %s" % (k, s["hash"][:16], s["species"], s["describe"]))
    a("")
    for title, sec, pk, hk in (("DEV validation folds (selection set: optimistic for C*)", "validation",
                                "validation_paired_vs_baselines", "validation_holm_one_sided"),
                               ("DEV_HOLDOUT (evaluated once)", "holdout", "holdout_paired_vs_baselines",
                                "holdout_holm_one_sided")):
        a("## %s\n" % title)
        a("| Strategy | entries | tokens | value/opp µETH [95% CI] | LCB | per-entry bps | half-split (same sign / both > 0) | conc. ok |")
        a("|---|---|---|---|---|---|---|---|")
        for k, r in res[sec].items():
            hs, cc = r["half_split_entries_micro_eth"], r["concentration"]
            a("| %s | %d | %d | %s | %s | %s | %s | %s |" % (
                k, r["summary"]["closed"], r["summary"]["tokens_traded"], _f(r["value_per_opp_micro_eth"]),
                r["value_per_opp_micro_eth"]["lcb95"], _f(r["per_entry_ret_bps"]),
                "n/a" if not hs else "%s / %s" % (hs["same_sign"], hs["both_positive"]),
                "n/a" if not cc else cc["ok"]))
        a("\nPaired differences C - B on identical opportunities (µETH per opportunity, token-clustered; one-sided p, "
          "Holm over %d tests):\n" % len(res[hk]))
        a("| C | vs B0 | vs B1 | vs B2 | vs B3 |")
        a("|---|---|---|---|---|")
        for c, row in res[pk].items():
            cells = []
            for bb in ("B0", "B1", "B2", "B3"):
                x = row.get(bb)
                hk_ = res[hk].get("%s-%s" % (c, bb))
                cells.append("n/a" if not x else "%s (LCB %s; p %.3g; Holm %s)" % (
                    _f(x), x["lcb95"], x["p_one_sided"], "reject" if hk_ and hk_["reject"] else "no"))
            a("| %s | %s |" % (c, " | ".join(cells)))
        a("")
    a("Per-fold validation value/opp (µETH): %s\n" % json.dumps(
        {k: [None if not x["v"] else x["v"]["mean"] for x in r["per_fold_value_micro_eth"]]
         for k, r in res["validation"].items()}))
    a("## Cost sensitivity of the selected genomes (value/opp µETH)\n")
    a("| Variant | " + " | ".join("%s validation | %s holdout" % (k, k) for k in res["selected"]) + " |")
    a("|---|" + "---|---|" * len(res["selected"]))
    for vn, sv in res["cost_sensitivity"].items():
        a("| %s | %s |" % (vn, " | ".join("%s | %s" % (_f(sv["results"][k]["validation_value_per_opp_micro_eth"]),
                                                       _f(sv["results"][k]["holdout_value_per_opp_micro_eth"]))
                                          for k in res["selected"])))
    a("\n## Selection trace\n")
    for t in res["selection_trace"]:
        a("* population seed %d: %d distinct genomes, %.0f s. Best per generation (validation LCB µETH / tokens): %s" % (
            t["seed"], t["distinct_genomes_evaluated"], t["runtime_s"], ", ".join(
                "g%d %.3f/%d%s" % (h["gen"], h["best_lcb"] * 1e6, h["best_tokens"], "" if h["best_eligible"] else "*")
                for h in t["history"])))
    a("\n(* = best genome below the activity floor.)\n")
    a("Validation leaderboard (top 15 of %d):\n" % b["distinct_genomes_evaluated"])
    a("| # | hash | species | val LCB µETH | val mean µETH | tokens | entries | per-entry bps | eligible | genome |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for j, r in enumerate(res["leaderboard_validation_top15"]):
        a("| %d | %s | %s | %s | %s | %d | %d | %s | %s | %s |" % (
            j + 1, r["hash"], r["species"], r["val_lcb_micro_eth"], r["val_mean_micro_eth"], r["tokens"], r["closed"],
            r["entry_mean_bps"], r["eligible"], r["describe"]))
    be = res.get("diagnostic_best_entry_mean_eligible")
    if be:
        a("\nDiagnostic (not a selection criterion): best per-entry mean among eligible genomes = %s bps/entry on "
          "validation (value LCB %s µETH, %d tokens): %s\n" % (be["entry_mean_bps"], be["val_lcb_micro_eth"],
                                                              be["tokens"], be["describe"]))
    dv = res.get("deviation")
    if dv:
        a("## Deviation (labelled): selection rule changed after run 1\n")
        a("* Reason: %s" % dv["reason"])
        a("* Same search: %s (%d genomes). Run 1 JSON: `%s`." % (dv["search_identical"], dv["same_search"],
                                                               dv["previous_json"]))
        for k, v in dv["previous_selected"].items():
            a("* Run 1 %s `%s`: validation %s µETH/opp, DEV_HOLDOUT %s µETH/opp: %s" % (
                k, v["hash"], _f(dv["previous_validation_value"][k]), _f(dv["previous_holdout_value"][k]), v["describe"]))
        a("* Run 1 statement: %s\n" % dv["previous_verdict"])
    a("## Caveats\n")
    a("* DEV only. The validation numbers of C1-C3 are the selection set (winner's curse over %d genomes); only the "
      "DEV_HOLDOUT numbers are out of the selection loop, and the holdout itself is DEV data the audit has seen." %
      b["distinct_genomes_evaluated"])
    a("* The LCB-of-value-per-opportunity objective rewards abstention when every trading rule loses: with the activity "
      "floor the selected genomes are the least-losing rules that still trade >= %d tokens." % b["min_tokens"])
    a("* Cost model calibrated on 72 live round trips from one night; see docs/EXEC-RECON.md and LAB-DEV-BASELINES.md.")
    a("* Runtime %.0f s; evaluator simulations %d." % (res["runtime_s"], res["evaluator_sim_calls"]))
    return "\n".join(L) + "\n"


def deviation_note(prev):
    """Summary of a previous run of the same search whose selection rule was changed (labelled deviation)."""
    return {"previous_selection_distinctness": prev["budget"].get("selection_distinctness", "genotype"),
            "previous_selected": {k: {"hash": v["hash"][:16], "describe": v["describe"]} for k, v in prev["selected"].items()},
            "previous_validation_value": {k: prev["validation"][k]["value_per_opp_micro_eth"] for k in prev["selected"]},
            "previous_holdout_value": {k: prev["holdout"][k]["value_per_opp_micro_eth"] for k in prev["selected"]},
            "previous_verdict": prev["verdict"]["statement"],
            "same_search": prev["budget"]["distinct_genomes_evaluated"]}


def write_reports(res, json_path, md_path, prev=None, prev_name=None):
    if prev is not None:
        res["deviation"] = dict(deviation_note(prev), previous_json=prev_name,
                                reason="run 1 selected genotype-distinct genomes; its top-3 were the same strategy "
                                       "(identical validation entries/outcomes, exits that never trigger before the "
                                       "10 s time stop). Run 2 = same deterministic search, top-3 distinct by "
                                       "phenotype. This is a second look at the DEV_HOLDOUT (labelled deviation).")
        res["deviation"]["search_identical"] = (res["deviation"]["same_search"] ==
                                                res["budget"]["distinct_genomes_evaluated"])
    with open(json_path, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True, default=str)
    with open(md_path, "w") as f:
        f.write(render_md(res))
