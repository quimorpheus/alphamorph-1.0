"""Frozen baselines and the exit-policy grid.

B0  no-trade: an entry predicate that never fires (trades <= 0 on opportunities that require >= 3 trades); value 0.
B1  frozen rule trades>=6 & buy_pct>=60 with the model exit (TP 600 / SL 400 / 200 blocks ~ 21 s).
B2  the deterministic brain compositions expressible from brain.SEEDS: the 27 base (awareness x timing x risk) and
    the 27 six-region compositions (flow/curve/provenance seeds chosen by brain.NEW_COEFF, the engine's own rule);
    the B2 representative is selected on TRAIN folds only.
B3  a small exhaustive grid of one-condition rules x a few exits, selected on TRAIN folds only (strong dumb baseline).
Exit map: always-enter under a grid of exit policies, broken down by per-token fee class and time horizon."""
import collections

from . import genome as G
from . import stats as S

B0 = G.make([G.cond("trades", "<=", 0, null="fail")], time_s=21, meta={"name": "B0_no_trade"})

EXITS = {
    "model_tp600_sl400_21s": dict(G.MODEL_EXIT),
    "patient_tp2000_sl1000_158s": {"tp_bps": 2000, "sl_bps": 1000, "trail_bps": None, "time_s": G.blocks_to_s(1500),
                                   "flow_rev": None, "grad": "unquoted_last"},
    "swing_tp5000_sl2500_420s": {"tp_bps": 5000, "sl_bps": 2500, "trail_bps": None, "time_s": G.blocks_to_s(4000),
                                 "flow_rev": None, "grad": "unquoted_last"},
}
for _h in (10, 30, 60, 300, 1800):
    EXITS["hold_%ds" % _h] = {"tp_bps": None, "sl_bps": None, "trail_bps": None, "time_s": _h, "flow_rev": None,
                              "grad": "unquoted_last"}
EXITS.update({
    "tp1000_sl500_300s": {"tp_bps": 1000, "sl_bps": 500, "trail_bps": None, "time_s": 300, "flow_rev": None,
                          "grad": "unquoted_last"},
    "tp3000_sl1500_300s": {"tp_bps": 3000, "sl_bps": 1500, "trail_bps": None, "time_s": 300, "flow_rev": None,
                           "grad": "unquoted_last"},
    "trail1500_300s": {"tp_bps": None, "sl_bps": None, "trail_bps": 1500, "time_s": 300, "flow_rev": None,
                       "grad": "unquoted_last"},
    "flowrev30s_300s": {"tp_bps": None, "sl_bps": None, "trail_bps": None, "time_s": 300,
                        "flow_rev": {"window_s": 30, "max_buy_bps": 3000, "min_trades": 3}, "grad": "unquoted_last"},
    "tp10000_sl5000_1800s": {"tp_bps": 10000, "sl_bps": 5000, "trail_bps": None, "time_s": 1800, "flow_rev": None,
                             "grad": "unquoted_last"},
})
FEE_CLASSES = (("fee<=100", 0, 100), ("fee101-200", 101, 200), ("fee201-300", 201, 300), ("fee301-500", 301, 500),
               ("fee>500", 501, 10 ** 6))

GRID_CONDS = ([("buy_pct", ">=", x) for x in (50, 60, 70, 80, 90)]
              + [("trades", ">=", x) for x in (6, 12, 24, 48)]
              + [("age_s", "<=", x) for x in (30, 60, 120, 300, 900)]
              + [("ret_60s_bps", ">=", x) for x in (0, 500, 1000, 2000)]
              + [("buy_flow_60s_bps", ">=", x) for x in (6000, 7500, 9000)]
              + [("trades_60s", ">=", x) for x in (3, 6, 12)]
              + [("grad_progress_bps", "<=", x) for x in (1000, 2500)]
              + [("fee_bps", "<=", x) for x in (100, 200)])
GRID_EXITS = ("model_tp600_sl400_21s", "hold_60s", "hold_300s", "patient_tp2000_sl1000_158s", "swing_tp5000_sl2500_420s")


def b1():
    return G.frozen_rule_b1()


def compositions(sizing="fixed"):
    """[(name, genome)] for the 27 base and 27 six-region compositions of brain.SEEDS (deterministic order)."""
    from ..seeds import NEW_COEFF, NEW_REGIONS, SEEDS
    pools = {r: sorted(SEEDS[r], key=lambda s: s[0]) for r in SEEDS}
    out = []
    for six in (False, True):
        for ia, a in enumerate(pools["awareness"]):
            for it, t in enumerate(pools["timing"]):
                for ir, r in enumerate(pools["risk"]):
                    params = {"awareness": a[1], "timing": t[1], "risk": r[1]}
                    ids = [a[0], t[0], r[0]]
                    if six:
                        for j, nr in enumerate(NEW_REGIONS):
                            c = NEW_COEFF[j]
                            s = pools[nr][(c[0] * ia + c[1] * it + c[2] * ir) % len(pools[nr])]
                            params[nr] = s[1]
                            ids.append(s[0])
                    name = "C:" + "|".join(ids)
                    out.append((name, G.composition_genome(params, name, sizing=sizing)))
    return out


def grid_genomes():
    out = []
    for f, op, x in GRID_CONDS:
        for ek in GRID_EXITS:
            name = "B3:%s%s%d|%s" % (f, op, x, ek)
            out.append(G.make([G.cond(f, op, x, null="fail")], meta={"name": name}, **EXITS[ek]))
    return out


def score(ev, g, idxs, key="lcb95"):
    """key: a field of the clustered value-per-opportunity stats (e.g. lcb95, mean) or 'entry_mean' (mean per-entry
    net return in bps; rules without entries score -inf)."""
    r = ev.evaluate(g, idxs)
    if key == "entry_mean":
        c = S.clustered(r.entry_rets_bps())
        return (c["mean"] if c else float("-inf")), r
    c = S.clustered(r.values_eth())
    return (c[key] if c else 0.0), r


def select_on_train(ev, genomes, train_idx, key="lcb95", min_tokens=30):
    """Rank genomes by train-fold clustered `key` of value/opportunity (ETH). Genomes that trade fewer than
    `min_tokens` distinct tokens on train are ranked after all others (a rule that never fires is B0, not a trading
    baseline). Returns [(score, name, genome, tokens)] best first; ties broken by genome hash (deterministic)."""
    ranked = []
    for g in genomes:
        s, r = score(ev, g, train_idx, key)
        ntok = len({x[1] for x in r.entries()})
        ranked.append((s, G.name(g), g, ntok))
    ranked.sort(key=lambda x: (x[3] < min_tokens, -x[0], G.genome_hash(x[2])))
    return ranked


def report(ev, g, idxs, b0_rows=None):
    """Full statistics for one genome on one opportunity set."""
    r = ev.evaluate(g, idxs)
    vals = r.values_eth()
    out = {"name": G.name(g), "genome_hash": G.genome_hash(g), "summary": r.summary(), "result_hash": r.result_hash(),
           "value_per_opp_eth": S.clustered(vals), "per_entry_ret_bps": S.clustered(r.entry_rets_bps())}
    ent = [(row[2], row[1], row[6] / 1e18) for row in r.rows if row[3] == "enter" and row[4] == "closed"]
    out["half_split_entries_eth"] = S.half_split(ent)
    out["concentration"] = S.concentration([(t, v) for _, t, v in ent])
    return out, r


def exit_map(ev, idxs, exits=None, size=None):
    """always-enter x exit policy, overall and by fee class; per-entry net return in bps (token-clustered CI)."""
    out = {}
    for ek, ex in sorted((exits or EXITS).items()):
        g = G.always_enter(ex, "always|" + ek, size=size)
        r = ev.evaluate(g, idxs)
        ent = r.entries()
        fee_of = {i: ev.ds.opps[i]["fee"] for i in idxs}
        row = {"time_s": ex["time_s"], "all": S.clustered((x[1], x[8]) for x in ent),
               "exit_reasons": r.summary()["exit_reasons"], "unfilled": r.summary()["unfilled"]}
        for fname, lo, hi in FEE_CLASSES:
            row[fname] = S.clustered((x[1], x[8]) for x in ent if lo <= fee_of[x[0]] <= hi)
        out[ek] = row
    return out


def fee_class_counts(ds, idxs):
    c = collections.Counter()
    for i in idxs:
        f = ds.opps[i]["fee"]
        for fname, lo, hi in FEE_CLASSES:
            if lo <= f <= hi:
                c[fname] += 1
    return dict(c)
