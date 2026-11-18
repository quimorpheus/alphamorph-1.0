"""Evolution of circuit architecture (shadow only): bounded mutation, shadow portfolios, promotion criteria.

A candidate is a genome (connection weights, routing top-k, <=1 topology edit per mutation, specialist allocation,
thresholds, prompt-genome REFERENCE) plus its OWN paper Book fed the same observations and the same recorded
specialist votes as every other candidate and as the ensemble replica. Promotion only changes which candidate is
marked 'leading' in shadow; it routes nothing anywhere and never touches risk limits."""
import copy
import random
from fractions import Fraction
from math import isqrt

from .. import evolution as evo
from ..paper import Book
from .learning import CFStats
from statistics import NormalDist

from .model import (default_genome, validate_genome, genome_hash, weights_of, ekey, NODES, CORE_EDGES, MAX_EDGES,
                    MIN_ALLOC_PPM, PPM, WMAX, MAX_ITERS, SPECIALISTS, clamp, GENOME_BOUNDS, REGIMES)

CRITERIA = {
    "min_closed": 20,                 # closed SHADOW trades (real paper fills, never counterfactuals)
    "min_mean_ret_ppm": 1,            # strictly positive mean return per trade, net of fees and gas
    "t_crit": None,                   # Welch t vs ensemble replica; None => engine tournament t_crit (cfg.t2_crit)
    "cost_budget_micro": 150,         # inference cost per decision (sum of consulted specialists' recorded cost)
    "min_decisions": 20,              # abstention-pathology check only applies from this many decisions
    "max_abstain_ppm": 950_000,       # abstaining on > 95% of opportunities is a pathology, not selectivity
    "reject_closed": 40,              # a candidate this far in without passing is rejected
    "max_alive": 4,                   # shadow + leading candidates kept alive (bounded)
    "evolve_every": 1,                # spawn a child every N finished generations
    "ci_required": True,              # lower bound of the candidate's mean-return CI must exceed the baselines' means
    "multiple_testing": True,         # Bonferroni: critical t grows with the number of candidates tested
}
FROZEN_ID = "c0"                      # the frozen baseline candidate: default genome, never mutated/rejected/promoted


def criteria(over=None):
    c = dict(CRITERIA)
    c.update(over or {})
    return c


# ------------------------------------------------------------------ mutation
MUTATIONS = ("weights", "topk", "topology", "alloc", "thresholds", "prompt", "attention", "memory", "regime")
ATTENTION_KEYS = ("top_k", "attn_request_ppm", "req_floor_ppm", "sens_enter_ppm", "sens_blend_ppm")
MEMORY_KEYS = ("mem_k", "mem_base_w_ppm")
THRESHOLD_KEYS = ("enter_ppm", "go_margin_ppm", "go_floor_ppm", "veto_ppm", "acc_abstain_ppm", "nogo_bias_ppm",
                  "lr_ppm", "leak_ppm", "carry_ppm", "default_size_pct")


def _edge(g, key):
    for e in g["edges"]:
        if ekey(e["src"], e["dst"]) == key:
            return e
    return None


def _step(child, mut, rng, keys):
    """One bounded numeric step on one genome key (never leaves GENOME_BOUNDS; veto/acc/size stay inside them)."""
    k = keys[rng.randrange(len(keys))]
    lo, hi = GENOME_BOUNDS[k]
    step = max(1, (hi - lo) // 10)
    nv = clamp(child[k] + rng.choice((-1, 1)) * rng.randint(1, 2) * step, lo, hi)
    if nv == child[k]:
        nv = clamp(child[k] + (step if child[k] - lo < hi - child[k] else -step), lo, hi)
    mut["changes"] = {k: [child[k], nv]}
    child[k] = nv


def mutate(parent, seed_key, prompt_refs=()):
    """Deterministic (seeded) bounded child genome. Returns (child, mutation). Changes at most ONE topology edge.
    The child is validated; an invalid proposal falls back to a weights mutation (never raises)."""
    rng = random.Random(seed_key)
    kind = MUTATIONS[rng.randrange(len(MUTATIONS))]
    if kind == "prompt" and not prompt_refs:
        kind = "weights"
    child = copy.deepcopy(parent)
    mut = {"kind": kind}
    if kind == "weights":
        keys = sorted(ekey(e["src"], e["dst"]) for e in child["edges"])
        picks = rng.sample(keys, min(len(keys), rng.randint(1, 3)))
        ch = {}
        for k in sorted(picks):
            e = _edge(child, k)
            d = rng.randint(-150_000, 150_000) or 50_000
            nv = clamp(e["w"] + d, 0, WMAX)
            if nv == e["w"]:
                nv = clamp(e["w"] - d, 0, WMAX)
            ch[k] = [e["w"], nv]
            e["w"] = nv
        mut["changes"] = ch
    elif kind == "topk":
        lo, hi = GENOME_BOUNDS["top_k"]
        nv = clamp(child["top_k"] + rng.choice((-1, 1)), lo, hi)
        if nv == child["top_k"]:
            nv = clamp(child["top_k"] - (nv - child["top_k"]) - 1, lo, hi) if nv == hi else clamp(nv + 1, lo, hi)
        mut["changes"] = {"top_k": [child["top_k"], nv]}
        child["top_k"] = nv
    elif kind == "topology":
        have = {ekey(e["src"], e["dst"]) for e in child["edges"]}
        removable = sorted(k for k in have if k not in CORE_EDGES)
        addable = sorted(ekey(s, d) for s in NODES for d in NODES if d != "dopamine" and s != d
                         and ekey(s, d) not in have and not (s == "dopamine"))
        if (removable and rng.random() < 0.5) or len(have) >= MAX_EDGES or not addable:
            if removable:
                k = removable[rng.randrange(len(removable))]
                child["edges"] = [e for e in child["edges"] if ekey(e["src"], e["dst"]) != k]
                mut["changes"] = {"removed": k}
            else:
                mut["kind"], mut["changes"] = "weights", {}
        else:
            k = addable[rng.randrange(len(addable))]
            s, d = k.split(">")
            child["edges"].append({"src": s, "dst": d, "w": rng.randint(100_000, 400_000),
                                   "sign": rng.choice((1, -1)), "decay": 100_000})
            mut["changes"] = {"added": k}
        child["edges"].sort(key=lambda e: ekey(e["src"], e["dst"]))
    elif kind == "alloc":
        a = dict(child["alloc"])
        src, dst = rng.sample(SPECIALISTS, 2)
        amt = min(a[src], rng.randint(50_000, 200_000))
        a[src] -= amt
        a[dst] += amt
        mut["changes"] = {"alloc": [dict(child["alloc"]), dict(a)]}
        child["alloc"] = a
    elif kind == "thresholds":
        _step(child, mut, rng, THRESHOLD_KEYS)
    elif kind == "attention":
        _step(child, mut, rng, ATTENTION_KEYS)
    elif kind == "memory":
        _step(child, mut, rng, MEMORY_KEYS)
    elif kind == "regime":
        opts = [r for r in REGIMES if r != child["regime"]]
        nv = opts[rng.randrange(len(opts))]
        mut["changes"] = {"regime": [child["regime"], nv]}
        child["regime"] = nv
    else:
        ref = prompt_refs[rng.randrange(len(prompt_refs))]
        mut["changes"] = {"prompt_ref": [child["prompt_ref"], ref]}
        child["prompt_ref"] = ref
    try:
        validate_genome(child)
    except ValueError:
        child = copy.deepcopy(parent)
        keys = sorted(ekey(e["src"], e["dst"]) for e in child["edges"])
        k = keys[rng.randrange(len(keys))]
        e = _edge(child, k)
        nv = clamp(e["w"] + (80_000 if e["w"] < WMAX - 80_000 else -80_000), 0, WMAX)
        mut = {"kind": "weights", "changes": {k: [e["w"], nv]}, "fallback": True}
        e["w"] = nv
        validate_genome(child)
    return child, mut


# ------------------------------------------------------------------ research mutations (circuits3 part 4)
RESEARCH_FAMILIES = ("nogo_bias", "go_threshold", "acc_abstain", "threat", "inhibitory", "alloc", "attention",
                     "memory", "entry_threshold")
# genome keys each family may change. The paper risk gate (paper.risk_gate, the risk specialist's veto) is NOT in this
# table and not a genome field at all: a mutation cannot weaken it. alloc keeps the risk specialist consulted.
FAMILY_KEYS = {"nogo_bias": ("nogo_bias_ppm",), "go_threshold": ("go_floor_ppm", "go_margin_ppm"),
               "acc_abstain": ("acc_abstain_ppm",), "threat": ("veto_ppm", "edge:amygdala>basal_ganglia_nogo"),
               "inhibitory": ("edge:amygdala>basal_ganglia_go", "edge:acc>basal_ganglia_go",
                               "edge:cerebellum>basal_ganglia_go", "edge:basal_ganglia_go>basal_ganglia_nogo",
                               "edge:basal_ganglia_nogo>basal_ganglia_go"),
               "alloc": ("alloc",), "attention": ("top_k", "attn_request_ppm", "req_floor_ppm"),
               "memory": ("mem_base_w_ppm", "mem_k"), "entry_threshold": ("sens_enter_ppm", "enter_ppm")}
RESEARCH_TOL_PPM = 50_000           # two alive challengers with the same family+param within this are 'identical'


def _research_numeric(child, mut, rng, family, param):
    if param.startswith("edge:"):
        e = _edge(child, param[5:])
        if e is None:
            raise ValueError("edge absent")
        d = rng.choice((-1, 1)) * rng.randint(50_000, 200_000)
        nv = clamp(e["w"] + d, 0, WMAX)
        if nv == e["w"]:
            nv = clamp(e["w"] - d, 0, WMAX)
        mut["changes"] = {param[5:]: [e["w"], nv]}
        e["w"] = nv
        return
    lo, hi = GENOME_BOUNDS[param]
    step = max(1, (hi - lo) // 10)
    nv = clamp(child[param] + rng.choice((-1, 1)) * rng.randint(1, 2) * step, lo, hi)
    if nv == child[param]:
        nv = clamp(child[param] + (step if child[param] - lo < hi - child[param] else -step), lo, hi)
    mut["changes"] = {param: [child[param], nv]}
    child[param] = nv


def _research_alloc(child, mut, rng):
    """Move allocation between specialists keeping: sum == PPM, every entry 0 or >= MIN_ALLOC_PPM, risk >= MIN."""
    a = dict(child["alloc"])
    old = dict(a)
    srcs = [r for r in SPECIALISTS if a[r] > 0 and (a[r] - (MIN_ALLOC_PPM if r == "risk" else 0)) >= MIN_ALLOC_PPM]
    if not srcs:
        raise ValueError("nothing to move")
    src = srcs[rng.randrange(len(srcs))]
    dst = [r for r in SPECIALISTS if r != src][rng.randrange(len(SPECIALISTS) - 1)]
    room = a[src] - (MIN_ALLOC_PPM if src == "risk" else 0)
    amt = min(room, rng.randint(MIN_ALLOC_PPM, 250_000))
    a[src] -= amt
    a[dst] += amt
    if 0 < a[src] < MIN_ALLOC_PPM:                    # dust: a specialist below the floor is never consulted nor paid
        a[dst] += a[src]
        a[src] = 0
    mut["changes"] = {"alloc": [old, dict(a)]}
    child["alloc"] = a


def research_mutate(parent, seed_key):
    """Deterministic bounded challenger genome from `parent` (never modified; the child is a validated deep copy).
    Returns (child, mutation) with mutation = {kind: 'research:<family>', family, param, changes}. Raises ValueError
    when the proposal cannot be made valid (the caller skips the attempt). Pure function of (parent, seed_key)."""
    rng = random.Random(seed_key)
    family = RESEARCH_FAMILIES[rng.randrange(len(RESEARCH_FAMILIES))]
    params = FAMILY_KEYS[family]
    param = params[rng.randrange(len(params))]
    child = copy.deepcopy(parent)
    mut = {"kind": "research:" + family, "family": family, "param": param}
    if family == "alloc":
        _research_alloc(child, mut, rng)
    else:
        _research_numeric(child, mut, rng, family, param)
    validate_genome(child)
    return child, mut


def mutation_value(mut):
    """Comparable numeric signature of a research mutation's new value (alloc => tuple)."""
    ch = (mut or {}).get("changes") or {}
    for k, v in ch.items():
        if isinstance(v, list) and len(v) == 2:
            nv = v[1]
            return tuple(nv[r] for r in SPECIALISTS) if isinstance(nv, dict) else nv
    return None


def too_similar(mut_a, mut_b, tol=RESEARCH_TOL_PPM):
    """Identical mutation kind + param within tolerance (tolerance is relative to the parameter's own range)."""
    if not mut_a or not mut_b or mut_a.get("family") != mut_b.get("family") or mut_a.get("param") != mut_b.get("param"):
        return False
    va, vb = mutation_value(mut_a), mutation_value(mut_b)
    if va is None or vb is None:
        return False
    if isinstance(va, tuple):
        return all(abs(x - y) <= tol for x, y in zip(va, vb))
    p = mut_a["param"]
    if p.startswith("edge:"):
        rng_ = WMAX
    else:
        lo, hi = GENOME_BOUNDS[p]
        rng_ = hi - lo
    return abs(va - vb) * PPM <= rng_ * tol


def with_weights(genome, weights):
    """Genome whose edge weights are the learned `weights` (child prior = parent's current learned state)."""
    g = copy.deepcopy(genome)
    for e in g["edges"]:
        e["w"] = int(weights.get(ekey(e["src"], e["dst"]), e["w"]))
    return g


# ------------------------------------------------------------------ candidates
class Candidate:
    """One circuit configuration + its own shadow portfolio (a real paper Book) + counterfactual accounting."""

    def __init__(self, cid, genome, risk, parent_id=None, born_gen=0, mutation=None, born_obs=0, kind=None):
        validate_genome(genome)
        self.id, self.genome, self.parent_id = cid, genome, parent_id
        self.born_gen, self.mutation, self.born_obs = born_gen, mutation or {}, born_obs
        self.ghash = genome_hash(genome)
        self.priors = weights_of(genome)
        self.weights = dict(self.priors)
        self.book = Book("circ:" + cid, risk)
        self.cf_book = Book("cf:" + cid, risk)
        self.cf_book.cash = self.cf_book.peak = self.cf_book.day_start = 10 ** 15      # counterfactual: no cash limit
        self.stat = evo.Stat()          # REAL shadow trades (returns net of fees+gas)
        self.cf = CFStats()             # counterfactual, never mixed into stat
        self.decisions = self.entered = self.abstained = 0
        self.cost_micro = 0
        self.act = dict.fromkeys(NODES, 0)
        self.last_t = 0
        self.da_ppm = 0                 # dopamine surprise level
        self.friction_ppm = 40_000      # cerebellum's predicted round-trip friction (ppm of cost)
        self.pending = {}               # token -> entry record (for learning on close)
        self.cf_pending = {}
        self.status = "shadow"
        self.reason = None
        self.updates = 0
        self.t_milli = None
        self.fails = []
        self.frozen = cid == FROZEN_ID  # frozen baseline: genome never mutated, never promoted over
        # how this candidate was born: 'root' (the frozen control), 'research' (bootstrap generation) or 'performance'
        self.kind = "root" if self.frozen else (kind or "performance")
        self.retired_reason = None
        self.last_learn_seq = None      # chain seq of this candidate's latest learning record (evidence marker)
        self.outs = []                  # closed REAL shadow trades (entry_obs, pnl, cost, regime), bounded
        self.inference = {"present": 0, "missing": 0, "not_requested": 0}
        self.off_regime = 0
        self.late_votes = 0
        self.vetoed = 0                 # abstentions forced by an absolute veto/ACC conflict (not a pathology)
        self.fitness = {}               # last promotion evidence (for the lineage record)

    def evaluated_opps(self):
        """Priced outcomes this candidate has produced: closed real shadow trades + closed counterfactuals."""
        return self.stat.n + self.cf.n

    def add_out(self, entry_obs, pnl, cost, regime):
        self.outs.append((entry_obs, pnl, cost, regime))
        if len(self.outs) > 5000:
            del self.outs[:1000]

    def stat_since(self, born_obs, regime="any"):
        s = evo.Stat()
        for eo, pnl, cost, rg in self.outs:
            if eo >= born_obs and (regime == "any" or rg == regime):
                s.add(pnl, cost)
        return s

    def weight_deltas(self):
        return {k: self.weights[k] - self.priors.get(k, self.weights[k]) for k in sorted(self.weights)
                if self.weights[k] != self.priors.get(k, self.weights[k])}

    def snapshot_weights(self):
        return dict(self.weights)

    def abstain_ppm(self):
        """Share of abstentions among decisions that no veto forbade and that were in the candidate's regime (a
        candidate blocked by genuine threats or specialised away from this regime is selective, not pathological)."""
        gone = self.vetoed + self.off_regime
        free = self.decisions - gone
        return max(0, self.abstained - gone) * PPM // free if free > 0 else 0

    def cost_per_decision(self):
        """Inference cost per decision that actually USED specialist inference (sensory-only decisions cost 0 and must
        not dilute the budget check)."""
        used = self.inference.get("present", 0)
        return self.cost_micro // used if used else 0


def _welch(a, b):
    """Exact-rational Welch statistic for mean(b) > mean(a) using the integer Stat accumulators (no floats).
    Returns (d, se2) as Fractions or None if either n<2. t = d / sqrt(se2)."""
    if a.n < 2 or b.n < 2:
        return None
    ma, mb = Fraction(a.s1, a.n), Fraction(b.s1, b.n)
    va = max(Fraction(0), (Fraction(a.s2) - a.n * ma * ma) / (a.n - 1))
    vb = max(Fraction(0), (Fraction(b.s2) - b.n * mb * mb) / (b.n - 1))
    return mb - ma, va / a.n + vb / b.n


def welch_milli(cand_stat, ens_stat):
    """Welch t of candidate vs ensemble replica in thousandths (int) or None (n<2). Zero variance => +-10**9."""
    w = _welch(ens_stat, cand_stat)
    if w is None:
        return None
    d, se2 = w
    if se2 == 0:
        return 10 ** 9 if d > 0 else 0 if d == 0 else -10 ** 9
    q = d * d * 1_000_000 / se2                     # (t*1000)^2, exact Fraction
    r = isqrt(q.numerator // q.denominator)
    return r if d >= 0 else -r


def t_at_least(cand_stat, ens_stat, t_crit_milli):
    """Exact test t >= t_crit (t_crit given in thousandths). Undefined t (n<2) never passes."""
    w = _welch(ens_stat, cand_stat)
    if w is None:
        return False
    d, se2 = w
    if d <= 0:
        return False
    return se2 == 0 or d * d * 1_000_000 >= Fraction(t_crit_milli * t_crit_milli) * se2


_Z = NormalDist()


def t_eff_milli(t_crit, n_tested):
    """Critical t (thousandths) after a Bonferroni-style correction for `n_tested` candidates compared against the
    same baselines: alpha = 1 - Phi(t_crit) is divided by n_tested and mapped back to a normal quantile, the increment
    is added to t_crit. n_tested <= 1 leaves t_crit unchanged. Deterministic table of a pure function."""
    base = int(round(t_crit * 1000))
    if n_tested <= 1:
        return base
    a = 1.0 - _Z.cdf(t_crit)
    inc = _Z.inv_cdf(1.0 - a / n_tested) - t_crit
    return base + max(0, int(round(inc * 1000)))


def ci_lower_above(stat, base_mean, t_milli):
    """Exact test: mean(stat) - t * se(stat) > base_mean (the candidate's CI lower bound beats the baseline mean; the
    caller floors base_mean at 0 so a candidate whose profit is not distinguishable from zero never promotes).
    Needs n >= 2; zero variance passes only when the mean itself is above the baseline."""
    if stat.n < 2:
        return False
    m = Fraction(stat.s1, stat.n)
    d = m - base_mean
    if d <= 0:
        return False
    var = max(Fraction(0), (Fraction(stat.s2) - stat.n * m * m) / (stat.n - 1))
    return d * d * 1_000_000 > Fraction(t_milli * t_milli) * var / stat.n


def mean_of(stat):
    return Fraction(stat.s1, stat.n) if stat.n else Fraction(0)


def promotion_check(cand, ens_stat, crit, t_crit, base_stat=None, n_tested=1):
    """Predefined promotion criteria. Returns (passes, reasons[failed], t_milli). Never relaxes on missing data:
    unknown t (n<2) fails. base_stat: the FROZEN baseline candidate's trades over the same window; when given, the
    candidate must also beat it (Welch) and its mean-return CI lower bound must exceed BOTH baselines' means.
    n_tested: candidates compared so far (multiple testing => higher critical t). The frozen baseline never promotes."""
    tc = crit["t_crit"] if crit.get("t_crit") is not None else t_crit
    tcm = t_eff_milli(tc, n_tested) if crit.get("multiple_testing", True) else int(round(tc * 1000))
    st = cand.stat
    fails = []
    tm = welch_milli(st, ens_stat)
    ok_t = t_at_least(st, ens_stat, tcm)
    if getattr(cand, "frozen", False):
        fails.append("frozen_baseline")
    if st.n < crit["min_closed"]:
        fails.append("min_closed")
    mean = st.s1 // st.n if st.n else 0
    if not st.n or mean < crit["min_mean_ret_ppm"]:
        fails.append("net_return")
    if not ok_t:
        fails.append("welch_t")
    if base_stat is not None and not t_at_least(st, base_stat, tcm):
        fails.append("welch_t_frozen")
    if crit.get("ci_required", True):
        bm = max(mean_of(ens_stat), Fraction(0))        # beat the ensemble AND be significantly profitable in absolute terms
        if base_stat is not None and base_stat.n:
            bm = max(bm, mean_of(base_stat))
        if not ci_lower_above(st, bm, tcm):
            fails.append("ci_lower")
    if cand.cost_per_decision() > crit["cost_budget_micro"]:
        fails.append("cost_budget")
    if cand.decisions >= crit["min_decisions"] and cand.abstain_ppm() > crit["max_abstain_ppm"]:
        fails.append("abstention_pathology")
    cand.fitness = {"closed": st.n, "mean_ret_ppm": mean, "t_ens_milli": tm, "t_eff_milli": tcm, "n_tested": n_tested,
                    "ci_lower_ppm": ci_lower_ppm(st, tcm), "base_mean_ppm": int(mean_of(base_stat)) if base_stat is not None
                    and base_stat.n else None, "ens_mean_ppm": int(mean_of(ens_stat)) if ens_stat.n else None}
    return (not fails), fails, tm


def ci_lower_ppm(stat, t_milli):
    """mean - t*se in ppm (float only for REPORTING; the promotion test above is exact)."""
    if stat.n < 2:
        return None
    m = stat.s1 / stat.n
    var = max(0.0, (stat.s2 - stat.n * m * m) / (stat.n - 1))
    return int(m - (t_milli / 1000.0) * (var / stat.n) ** 0.5)
