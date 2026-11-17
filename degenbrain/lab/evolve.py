"""Population search over complete genomes (L4).

Bounded mutation + crossover + random immigrants, speciation by holding horizon (genome.species), deterministic
seeds. Fitness = token-clustered one-sided 95% LOWER CONFIDENCE BOUND of the mean net value per opportunity (ETH,
no-trade = 0) on the union of DEV VALIDATION folds -- never in-sample/training PnL. There is no single-challenger lock:
every generation keeps the best `elite_per_species` of each species and refills the rest.

Promotion (what may leave the search as a candidate) requires: validation LCB > 0, >= min_tokens tokens traded,
concentration ok (no token > 20% of PnL). The DEV_HOLDOUT is evaluated once, after the search, for the promoted
candidates only (never used for selection). An all-losing world therefore promotes nothing."""
import random

from . import genome as G
from . import stats as S
from .features import genome_features

TP_CHOICES = (None, 300, 600, 1000, 2000, 3000, 5000, 10000, 30000)
SL_CHOICES = (None, 300, 400, 600, 1000, 1500, 2500, 5000)
TRAIL_CHOICES = (None, None, None, 500, 1000, 2000, 4000)
TIME_CHOICES = (10, 21, 30, 60, 120, 158, 300, 420, 900, 1800)


def _rand_cond(rng, feats):
    f = rng.choice(feats)
    lo, hi = G.FEATURES.get(f) or feats_bounds_cache[f]
    op = rng.choice(G.OPS)
    x = _rand_threshold(rng, f, lo, hi)
    return G.cond(f, op, x, null=rng.choice(("pass", "fail")), w=rng.randint(1, 3))


feats_bounds_cache = {}


def _rand_threshold(rng, f, lo, hi):
    # sample in a "useful" sub-range: bps features in [-2000, 10000]; counts in [0, 200]; ages log-uniform
    if f.endswith("_bps"):
        a, b = max(lo, -2000), min(hi, 10000)
    elif f.startswith("age") or f.endswith("blocks"):
        a, b = 0, min(hi, 20000)
    elif f == "buy_pct":
        a, b = 0, 100
    else:
        a, b = max(lo, 0), min(hi, 200)
    return rng.randint(a, b)


def random_genome(rng, feats):
    n = rng.randint(1, 3)
    conds = [_rand_cond(rng, feats) for _ in range(n)]
    ex = {"tp_bps": rng.choice(TP_CHOICES), "sl_bps": rng.choice(SL_CHOICES), "trail_bps": rng.choice(TRAIL_CHOICES),
          "time_s": rng.choice(TIME_CHOICES), "flow_rev": None, "grad": "unquoted_last"}
    if rng.random() < 0.15:
        ex["flow_rev"] = {"window_s": rng.choice((10, 30, 60)), "max_buy_bps": rng.choice((2000, 3000, 4000)),
                          "min_trades": rng.choice((2, 3, 5))}
    return G.make(conds, **ex, meta={"origin": "immigrant"}, extra_features=feats_bounds_cache)


def mutate(rng, g, feats):
    g = G.deepcopy(g)
    g.pop("meta", None)
    e, x = g["entry"], g["exit"]
    op = rng.choice(("thr", "thr", "thr", "add", "drop", "feat", "flip", "null", "tp", "sl", "trail", "time", "flow",
                     "mode", "cap"))
    conds = e["conds"]
    if op == "thr" and conds:
        c = rng.choice(conds)
        lo, hi = G.FEATURES.get(c["f"]) or feats_bounds_cache[c["f"]]
        span = max(1, abs(c["x"]) // 4, 5)
        c["x"] = min(hi, max(lo, c["x"] + rng.randint(-span, span)))
    elif op == "add" and len(conds) < 4:
        conds.append(_rand_cond(rng, feats))
    elif op == "drop" and len(conds) > 1:
        conds.pop(rng.randrange(len(conds)))
    elif op == "feat" and conds:
        conds[rng.randrange(len(conds))] = _rand_cond(rng, feats)
    elif op == "flip" and conds:
        c = rng.choice(conds)
        c["op"] = "<=" if c["op"] == ">=" else ">="
    elif op == "null" and conds:
        c = rng.choice(conds)
        c["null"] = "fail" if c["null"] == "pass" else "pass"
    elif op == "tp":
        x["tp_bps"] = rng.choice(TP_CHOICES)
    elif op == "sl":
        x["sl_bps"] = rng.choice(SL_CHOICES)
    elif op == "trail":
        x["trail_bps"] = rng.choice(TRAIL_CHOICES)
    elif op == "time":
        x["time_s"] = rng.choice(TIME_CHOICES)
    elif op == "flow":
        x["flow_rev"] = None if x["flow_rev"] else {"window_s": 30, "max_buy_bps": 3000, "min_trades": 3}
    elif op == "mode":
        e["mode"] = "score" if e["mode"] == "all" else "all"
        e["min_score"] = max(1, len(conds) - 1) if e["mode"] == "score" else 0
    elif op == "cap":
        e["max_entries_per_token"] = rng.choice((0, 1, 3))
    g["meta"] = {"origin": "mutation:" + op}
    return G.validate(g, feats_bounds_cache)


def crossover(rng, a, b):
    g = G.deepcopy(a)
    g.pop("meta", None)
    if rng.random() < 0.5:
        g["exit"] = G.deepcopy(b)["exit"]          # entry of A + exit of B
    else:
        ca, cb = a["entry"]["conds"], b["entry"]["conds"]
        pool = ca[: max(1, len(ca) // 2 + 1)] + cb[len(cb) // 2:]
        g["entry"]["conds"] = [dict(c) for c in pool[:4]] or [dict(c) for c in ca]
        if g["entry"]["mode"] == "score":
            g["entry"]["min_score"] = min(g["entry"]["min_score"], sum(max(0, c["w"]) for c in g["entry"]["conds"]))
    g["meta"] = {"origin": "crossover"}
    return G.validate(g, feats_bounds_cache)


class Search:
    """activity_floor=True ranks genomes that trade fewer than `min_tokens` distinct tokens on validation, or fail the
    concentration limit, after all genomes that pass (the same floor as the B2/B3 train selection). Without it, when
    everything loses, LCB-of-value-per-opportunity selection drifts to genomes that almost never trade (LCB -> 0-),
    which are B0 in disguise. The floor never makes promotion easier: promotion still requires LCB > 0."""

    def __init__(self, ev, val_idx, train_idx=None, seed=0, pop=32, elite_per_species=3, immigrants=4,
                 min_tokens=30, features=None, leak_report=None, seeds=(), activity_floor=True):
        self.ev, self.val_idx, self.train_idx = ev, val_idx, train_idx
        self.rng = random.Random(seed)
        self.pop_n, self.elite, self.imm = pop, elite_per_species, immigrants
        self.min_tokens = min_tokens
        leaky = set((leak_report or {}).get("leaky", ()))
        feats_bounds_cache.clear()
        feats_bounds_cache.update(ev.ds.extra_bounds)
        allf = sorted(set(G.FEATURES) | set(ev.ds.extra_bounds))
        self.features = [f for f in (features or allf) if f not in leaky]
        self.leaky = leaky
        self.seeds = list(seeds)
        self.activity_floor = activity_floor
        self.fit = {}
        self.genomes = {}
        self.history = []
        self.n_fitness_calls = 0

    def fitness(self, g):
        h = G.genome_hash(g)
        f = self.fit.get(h)
        self.n_fitness_calls += 1
        if f is None:
            self.genomes[h] = G.strip_meta(g)
            if set(genome_features(g)) & self.leaky:
                f = {"lcb": float("-inf"), "mean": None, "tokens": 0, "rejected": "leaky_feature"}
            else:
                r = self.ev.evaluate(g, self.val_idx)
                c = S.clustered(r.values_eth())
                ent = r.entries()
                conc = S.concentration([(x[1], x[6]) for x in ent])
                ce = S.clustered(r.entry_rets_bps())
                f = {"lcb": c["lcb95"] if c else 0.0, "mean": c["mean"] if c else 0.0,
                     "tokens": len({x[1] for x in ent}), "closed": len(ent),
                     "conc_ok": bool(conc and conc["ok"]), "result_hash": r.result_hash(),
                     "entry_mean_bps": ce["mean"] if ce else None, "order": len(self.fit)}
            f["eligible"] = f["tokens"] >= self.min_tokens and bool(f.get("conc_ok"))
            self.fit[h] = f
        return f

    def _key(self, g):
        f = self.fitness(g)
        return ((not f["eligible"]) if self.activity_floor else False, -f["lcb"], G.genome_hash(g))

    def ranked_all(self):
        """Every genome evaluated during the search (all generations), best first by the selection key."""
        return sorted(self.genomes.values(), key=self._key)

    def run(self, generations=8):
        pop = [G.deepcopy(s) for s in self.seeds]
        while len(pop) < self.pop_n:
            pop.append(random_genome(self.rng, self.features))
        pop = _dedupe(pop)
        for gen in range(generations):
            by_sp = {}
            for g in pop:
                by_sp.setdefault(G.species(g), []).append(g)
            elites = []
            for sp in sorted(by_sp):
                elites.extend(sorted(by_sp[sp], key=self._key)[: self.elite])
            best = min(pop, key=self._key)
            fb = self.fitness(best)
            self.history.append({"gen": gen, "pop": len(pop), "species": {k: len(v) for k, v in sorted(by_sp.items())},
                                 "best": G.short(best), "best_lcb": fb["lcb"], "best_mean": fb["mean"],
                                 "best_tokens": fb["tokens"], "best_eligible": fb["eligible"],
                                 "eligible_in_pop": sum(1 for g in pop if self.fitness(g)["eligible"]),
                                 "evaluated_so_far": len(self.fit)})
            nxt = list(elites)
            ranked = sorted(pop, key=self._key)
            while len(nxt) < self.pop_n - self.imm:
                a = _tournament(self.rng, ranked, self._key)
                if self.rng.random() < 0.3:
                    b = _tournament(self.rng, ranked, self._key)
                    child = crossover(self.rng, a, b)
                else:
                    child = mutate(self.rng, a, self.features)
                nxt.append(child)
                nxt = _dedupe(nxt)
            while len(nxt) < self.pop_n:
                nxt.append(random_genome(self.rng, self.features))
                nxt = _dedupe(nxt)
            pop = nxt
        self.final = sorted(pop, key=self._key)
        return self.final

    def promoted(self, k=3):
        out = []
        for g in sorted({G.genome_hash(g): g for g in self.final}.values(), key=self._key):
            f = self.fitness(g)
            if f["lcb"] > 0 and f["tokens"] >= self.min_tokens and f.get("conc_ok"):
                out.append(g)
            if len(out) >= k:
                break
        return out


def _tournament(rng, ranked, key, k=3):
    cand = [ranked[rng.randrange(len(ranked))] for _ in range(k)]
    return min(cand, key=key)


def _dedupe(gs):
    seen, out = set(), []
    for g in gs:
        h = G.genome_hash(g)
        if h not in seen:
            seen.add(h)
            out.append(g)
    return out
