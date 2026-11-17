#!/usr/bin/env python3
"""E4 Many-seed search controls: evolutionary search vs random search at an equal evaluation budget.

For every seed and every synthetic world ('planted' edge, 'null' true null, 'losing' null with an inventory-reflection
drift), run the lab's evolutionary Search exactly as `synth-check` does (pop 24, 6 generations, B1 seed genome,
min 20 tokens), record the number of distinct genomes it evaluated, then run a random search that evaluates the same
number of distinct genomes (B1 plus random genomes from the same generator) and applies the same ranking key and the
same promotion rule. The promoted champion of each method is evaluated once on the untouched holdout window.

usage: python experiments/E4_search_controls/run_e4.py [--seeds 1-50] [--workers N] [--out FILE]
Standard library only, offline, deterministic (output does not depend on --workers).
"""
import argparse
import json
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from degenbrain.lab import baselines as B  # noqa: E402
from degenbrain.lab import costs as C  # noqa: E402
from degenbrain.lab import evaluate as E  # noqa: E402
from degenbrain.lab import evolve as V  # noqa: E402
from degenbrain.lab import features as F  # noqa: E402
from degenbrain.lab import folds as FO  # noqa: E402
from degenbrain.lab import genome as G  # noqa: E402
from degenbrain.lab import stats as S  # noqa: E402
from degenbrain.lab import synth  # noqa: E402

WORLDS = ("planted", "null", "losing")
POP, GENS, MIN_TOKENS = 24, 6, 20


def _holdout(ev, g, hold, hot):
    r = ev.evaluate(g, hold.idxs, window=hold)
    c = S.clustered(r.values_eth())
    ent = r.entries()
    if not c:
        return {"mean_micro_eth": None, "lcb95_micro_eth": None, "entries": len(ent), "hot_share": None}
    return {"mean_micro_eth": round(c["mean"] * 1e6, 6), "lcb95_micro_eth": round(c["lcb95"] * 1e6, 6),
            "tokens": c["k"], "entries": len(ent),
            "hot_share": round(sum(1 for x in ent if hot[x[1]]) / len(ent), 6) if ent else None}


def run_one(args):
    world, seed = args
    s, hot = synth.make_world(world, seed=seed)
    ds = F.build(s, role="SYNTHETIC")
    ev = E.Evaluator(ds, C.default())
    fl, hold = FO.walk_forward(ds, n_segments=5, max_horizon_s=1800)
    val = FO.validation_union(fl)
    out = {"world": world, "seed": seed, "opps": len(ds.opps)}
    # evolutionary search (identical to synth-check)
    se = V.Search(ev, val, seed=seed, pop=POP, min_tokens=MIN_TOKENS, seeds=[B.b1()])
    se.run(GENS)
    budget = len(se.fit)
    pe = se.promoted()
    out["evolution"] = {"distinct_evaluated": budget, "promoted": len(pe),
                        "holdout": _holdout(ev, pe[0], hold, hot) if pe else None}
    # random search with the same number of distinct evaluated genomes, same key, same promotion rule
    sr = V.Search(ev, val, seed=seed, pop=POP, min_tokens=MIN_TOKENS, seeds=[B.b1()])
    rng = random.Random("random-search:%s:%d" % (world, seed))
    cands, seen = [G.deepcopy(B.b1())], {G.genome_hash(B.b1())}
    while len(cands) < budget:
        g = V.random_genome(rng, sr.features)
        h = G.genome_hash(g)
        if h not in seen:
            seen.add(h)
            cands.append(g)
    sr.final = sorted(cands, key=sr._key)
    pr = sr.promoted()
    out["random"] = {"distinct_evaluated": len(sr.fit), "promoted": len(pr),
                     "holdout": _holdout(ev, pr[0], hold, hot) if pr else None}
    return out


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 6), round(c + h, 6)]


def summarise(rows):
    summ = {}
    for w in WORLDS:
        rs = [r for r in rows if r["world"] == w]
        n = len(rs)
        d = {"seeds": n}
        for m in ("evolution", "random"):
            k = sum(1 for r in rs if r[m]["promoted"] > 0)
            hl = [r[m]["holdout"] for r in rs if r[m]["holdout"] and r[m]["holdout"]["mean_micro_eth"] is not None]
            pos = sum(1 for h in hl if h["lcb95_micro_eth"] > 0)
            means = sorted(h["mean_micro_eth"] for h in hl)
            d[m] = {"seeds_with_promotion": k, "promotion_rate": round(k / n, 4) if n else None,
                    "promotion_rate_wilson95": wilson(k, n),
                    "champions_with_holdout_lcb95_above_0": pos,
                    "holdout_lcb95_above_0_rate_wilson95": wilson(pos, n),
                    "median_holdout_mean_micro_eth": means[len(means) // 2] if means else None,
                    "mean_distinct_evaluated": round(sum(r[m]["distinct_evaluated"] for r in rs) / n, 2) if n else None}
        # paired: seeds where both promoted, compare champion holdout means
        both = [(r["evolution"]["holdout"]["mean_micro_eth"], r["random"]["holdout"]["mean_micro_eth"]) for r in rs
                if r["evolution"]["holdout"] and r["random"]["holdout"]
                and r["evolution"]["holdout"]["mean_micro_eth"] is not None and r["random"]["holdout"]["mean_micro_eth"] is not None]
        wins = sum(1 for a, b in both if a > b)
        ties = sum(1 for a, b in both if a == b)
        ev_pos = [bool(r["evolution"]["holdout"] and r["evolution"]["holdout"]["lcb95_micro_eth"] is not None and r["evolution"]["holdout"]["lcb95_micro_eth"] > 0) for r in rs]
        ra_pos = [bool(r["random"]["holdout"] and r["random"]["holdout"]["lcb95_micro_eth"] is not None and r["random"]["holdout"]["lcb95_micro_eth"] > 0) for r in rs]
        b_only = sum(1 for a, b in zip(ev_pos, ra_pos) if a and not b)
        c_only = sum(1 for a, b in zip(ev_pos, ra_pos) if b and not a)
        d["paired_holdout_lcb95_above_0"] = {"evolution_only": b_only, "random_only": c_only,
                                             "both": sum(1 for a, b in zip(ev_pos, ra_pos) if a and b),
                                             "mcnemar_exact_p_two_sided": sign_test(b_only, c_only)}
        d["paired_champion_holdout"] = {"pairs": len(both), "evolution_higher": wins, "random_higher": len(both) - wins - ties,
                                        "ties": ties, "sign_test_p_two_sided": sign_test(wins, len(both) - wins - ties)}
        summ[w] = d
    return summ


def sign_test(a, b):
    n = a + b
    if n == 0:
        return None
    k = min(a, b)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * p), 6)


def parse_seeds(s):
    a, _, b = s.partition("-")
    return list(range(int(a), int(b or a) + 1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-50")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out")
    ap.add_argument("--check-against", help="stored full result: compare the rows of the seeds run here, print MATCH/DIFF")
    a = ap.parse_args(argv)
    jobs = [(w, s) for s in parse_seeds(a.seeds) for w in WORLDS]
    if a.workers > 1:
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            rows = list(ex.map(run_one, jobs))
    else:
        rows = [run_one(j) for j in jobs]
    rows.sort(key=lambda r: (WORLDS.index(r["world"]), r["seed"]))
    res = {"experiment": "E4", "config": {"seeds": a.seeds, "worlds": list(WORLDS), "pop": POP, "generations": GENS,
                                          "min_tokens": MIN_TOKENS, "budget_rule": "random search evaluates the same number of distinct genomes as evolution evaluated for that world and seed"},
           "summary": summarise(rows), "rows": rows}
    txt = json.dumps(res, indent=1, sort_keys=True)
    if a.out:
        open(a.out, "w").write(txt + "\n")
    if a.check_against:
        with open(a.check_against) as f:
            ref = json.load(f)
        want = [x for x in ref["rows"] if (x["world"], x["seed"]) in set(jobs)]
        ok = json.dumps(want, sort_keys=True) == json.dumps(rows, sort_keys=True) and len(want) == len(rows)
        print("E4 rows for seeds %s: %s" % (a.seeds, "MATCH" if ok else "DIFF"))
        sys.exit(0 if ok else 1)
    print(json.dumps(res["summary"], indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
