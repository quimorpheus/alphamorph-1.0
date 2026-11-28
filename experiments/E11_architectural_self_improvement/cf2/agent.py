# Adapted for publication: import-path plumbing only for the public folder layout at line 28 (listed in README.md, section Layout); original sha256 8ffe666d8f498096ee720630fc072dc6f4d628d9602c7f7b5f203c2c409d2029
"""AM-0041 engine agent: drives the EXISTING integer circuit engine (degenbrain.circuits.{model,engine,memory}),
imported read-only, plus a small declared library of ARCHITECTURAL modules that live in this research layer.

Genome = engine genome (validated by model.validate_genome; its topology `edges` is itself architecture) +
         `arch` dict of module genes (validated by validate_arch). DEFAULT_ARCH reproduces the unmodified engine
         lifecycle exactly (the AM-0032 adapter's lifecycle), so default_genome()+DEFAULT_ARCH is the original brain.

Module library (pre-declared; the search may switch modules on/off and set their hyper-parameter; it cannot write
new code):
  mem_window   0 = unbounded episodic recall (engine default); W>0 = hippocampus recalls only own outcomes that
               closed within the last W rounds (adaptation to change: stale memories are not consulted).
  trust        0 = fixed specialist allocation (engine default); 1 = online specialist-reliability arbiter: each
               consulted specialist's effective allocation is scaled by its Laplace-smoothed agreement with the
               agent's own realised outcomes (vote>=55 means 'good'); allocation re-normalised under the engine's
               own validity rules (risk specialist stays consulted, sum = 1e6).
  trust_gamma  sharpening exponent of the arbiter (1..4), only read when trust=1.
  surprise_reset 0 = off (engine default); 1 = change-point gate on the hippocampus: when an entered round's realised
               outcome has the opposite sign to the memory-predicted outcome it was entered on (>= 2 own episodes
               recalled), every own memory that closed before that round is excluded from later recall.
Feedback reaches the agent only for entered rounds (runner.py).
"""
import copy
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from degenbrain.circuits import model as M     # noqa: E402
from degenbrain.circuits import engine as E    # noqa: E402
from degenbrain.circuits import memory as MEM  # noqa: E402

CAND = "agent"
DEFAULT_ARCH = {"mem_window": 0, "trust": 0, "trust_gamma": 2, "surprise_reset": 0}
ARCH_BOUNDS = {"mem_window": (0, 32), "trust": (0, 1), "trust_gamma": (1, 4), "surprise_reset": (0, 1)}
ARCH_WINDOWS = (0, 4, 8, 12, 16, 24, 32)


def validate_arch(a):
    if not isinstance(a, dict) or set(a) != set(DEFAULT_ARCH):
        raise ValueError("arch keys")
    for k, (lo, hi) in ARCH_BOUNDS.items():
        if type(a[k]) is not int or not lo <= a[k] <= hi:
            raise ValueError("arch %s out of bounds" % k)
    return True


def default_agent_genome():
    return {"engine": M.default_genome(), "arch": dict(DEFAULT_ARCH)}


def validate_agent_genome(g):
    M.validate_genome(g["engine"])
    validate_arch(g["arch"])
    return True


def _arbitrated_alloc(alloc, trust_counts, gamma):
    """Trust-scaled allocation that always satisfies model.validate_genome's alloc rules."""
    ppm, mn = M.PPM, M.MIN_ALLOC_PPM
    w = {}
    for s in M.SPECIALISTS:
        a, n = trust_counts[s]
        tr = (a + 1) * ppm // (n + 2)                     # Laplace agreement rate, ppm
        f = ppm
        for _ in range(gamma):
            f = f * tr // ppm
        w[s] = alloc[s] * f // ppm if alloc[s] >= mn else 0
    tot = sum(w.values())
    if tot <= 0:
        return dict(alloc)
    share = {s: w[s] * ppm // tot for s in M.SPECIALISTS}
    others = [s for s in M.SPECIALISTS if s != "risk" and share[s] >= mn]
    risk = max(mn, share["risk"])
    rest = ppm - risk
    osum = sum(share[s] for s in others)
    new = dict.fromkeys(M.SPECIALISTS, 0)
    if osum > 0:
        acc = 0
        for s in others:
            new[s] = share[s] * rest // osum
            acc += new[s]
        new[others[-1]] += rest - acc
        for s in others:
            if new[s] < mn:
                risk += new[s]
                new[s] = 0
        new["risk"] = ppm - sum(new[s] for s in others)
    else:
        new["risk"] = ppm
    return new


class EngineAgent:
    name = "engine_agent"

    def __init__(self, genome):
        validate_agent_genome(genome)
        self.g = genome
        self.eng = genome["engine"]
        self.arch = genome["arch"]
        self.w = M.weights_of(self.eng)

    def reset(self, scenario, params):
        self.ep = MEM.Episodic()
        self.prev_act = None
        self.trust = {s: [0, 0] for s in M.SPECIALISTS}
        self.last = None
        self.boundary = -1          # surprise_reset: own memories closed at or before this obs are ignored
        self.pred = None            # memory prediction used for the current decision

    def _genome_for_round(self):
        if not self.arch["trust"]:
            return self.eng
        g = dict(self.eng)
        g["alloc"] = _arbitrated_alloc(self.eng["alloc"], self.trust, self.arch["trust_gamma"])
        return g

    def act(self, obs):
        t = obs["t"]
        vec = MEM.vectorize(obs["sig"])
        store = self.ep
        W = self.arch["mem_window"]
        lo = max(t - W if W else -1, self.boundary)
        if lo >= 0:
            store = MEM.Episodic()
            store.eps = [e for e in self.ep.eps if e["closed_obs"] > lo]   # read-only filtered view
        mem = store.retrieve(vec, query_obs=t, query_ts=t, k=self.eng["mem_k"], cand=CAND,
                                    base_w_ppm=self.eng["mem_base_w_ppm"])
        ctx = {"sig": obs["sig"], "votes": obs["votes"], "t": t, "tax_bps": 0, "mem": mem, "friction_ppm": 0,
               "da_ppm": 0, "prev_act": self.prev_act}
        self.pred = (mem["mean_ret_ppm"], mem.get("n_own", 0))
        g = self._genome_for_round()
        out = E.evaluate(g, self.w, ctx)
        if self.eng["regime"] != "any" and E.regime_of(obs["sig"]) != self.eng["regime"]:
            out = dict(out, action="abstain", reason="off_regime")
        self.prev_act = out["act"]
        self.last = out
        return out["action"]

    def feedback(self, obs, reward):
        t = obs["t"]
        if self.arch["surprise_reset"] and self.pred is not None and self.pred[1] >= 2:
            if (self.pred[0] > 0 and reward < 0) or (self.pred[0] < 0 and reward > 0):
                self.boundary = t           # memories that closed at or before t are stale from now on
        self.ep.add("r%d" % t, "tok", MEM.vectorize(obs["sig"]), ret_ppm=reward, cost_micro=1000,
                    decision_obs=t, closed_obs=t + 1, closed_ts=t + 1, source=MEM.own_source(CAND))
        good = reward > 0
        for s in M.SPECIALISTS:
            v = obs["votes"].get(s)
            if isinstance(v, dict):
                self.trust[s][1] += 1
                if (v["score"] >= 55) == good:
                    self.trust[s][0] += 1


# innovation UNITS: a module and its hyper-parameters form ONE unit (QA-B B4); each edge is one unit
MODULE_UNITS = (("mem_window", ("mem_window",)), ("trust", ("trust", "trust_gamma")),
                ("surprise_reset", ("surprise_reset",)))
_UNIT_GENES = dict(MODULE_UNITS)


def arch_diff(parent, child):
    """Architectural differences child vs parent: topology edges added/removed and module genes changed.
    Numeric differences (edge weights, thresholds, alloc, ...) are NOT architectural."""
    pe = {M.ekey(e["src"], e["dst"]): e for e in parent["engine"]["edges"]}
    ce = {M.ekey(e["src"], e["dst"]): e for e in child["engine"]["edges"]}
    diffs = []
    for k in sorted(set(ce) - set(pe)):
        diffs.append(("edge_added", k))
    for k in sorted(set(pe) - set(ce)):
        diffs.append(("edge_removed", k))
    for k in sorted(set(pe) & set(ce)):
        if pe[k]["sign"] != ce[k]["sign"]:
            diffs.append(("edge_sign", k))
    for unit, genes in MODULE_UNITS:
        pa, ca = parent["arch"], child["arch"]
        if unit == "trust":
            same = (pa["trust"] == ca["trust"]) and (not ca["trust"] or pa["trust_gamma"] == ca["trust_gamma"])
        else:
            same = all(pa[g] == ca[g] for g in genes)
        if not same:
            diffs.append(("module", unit))
    return diffs


def revert_arch(child, parent, which=None):
    """Return a copy of child with the architectural differences in `which` (default: all) reverted to parent,
    keeping every numeric gene of the child. Used by ablations."""
    g = copy.deepcopy(child)
    diffs = arch_diff(parent, child)
    which = diffs if which is None else which
    pe = {M.ekey(e["src"], e["dst"]): e for e in parent["engine"]["edges"]}
    for kind, k in which:
        if kind == "edge_added":
            g["engine"]["edges"] = [e for e in g["engine"]["edges"] if M.ekey(e["src"], e["dst"]) != k]
        elif kind == "edge_removed":
            g["engine"]["edges"].append(copy.deepcopy(pe[k]))
        elif kind == "edge_sign":
            for e in g["engine"]["edges"]:
                if M.ekey(e["src"], e["dst"]) == k:
                    e["sign"] = pe[k]["sign"]
        elif kind == "module":
            for gene in _UNIT_GENES[k]:
                g["arch"][gene] = parent["arch"][gene]
    g["engine"]["edges"].sort(key=lambda e: M.ekey(e["src"], e["dst"]))
    validate_agent_genome(g)
    return g


def try_revert_arch(child, parent, which=None):
    """revert_arch, or None if the reverted genome is infeasible (e.g. re-adding a removed edge exceeds MAX_EDGES).
    Pre-declared handling (PREREG 5): an infeasible reversion is recorded as NA and excluded from H2/H3."""
    try:
        return revert_arch(child, parent, which)
    except ValueError:
        return None


def revert_numeric(child, parent):
    """Copy of the parent's numeric genes onto the child's architecture (keeps child's topology + modules; edge
    weights of edges present in the parent are reset to the parent's values, child-only edges keep theirs)."""
    g = copy.deepcopy(parent)
    g["arch"] = copy.deepcopy(child["arch"])
    pe = {M.ekey(e["src"], e["dst"]): e for e in parent["engine"]["edges"]}
    edges = []
    for e in child["engine"]["edges"]:
        k = M.ekey(e["src"], e["dst"])
        edges.append(copy.deepcopy(dict(e, w=pe[k]["w"], decay=pe[k]["decay"])) if k in pe else copy.deepcopy(e))
    g["engine"]["edges"] = sorted(edges, key=lambda e: M.ekey(e["src"], e["dst"]))
    validate_agent_genome(g)
    return g
