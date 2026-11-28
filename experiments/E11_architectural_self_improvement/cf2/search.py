# Adapted for publication: import-path plumbing only for the public folder layout at lines 37, 43 (listed in README.md, section Layout); original sha256 6f37383082dfe89273c036a82a18c47e05a7640738323a7fc177c8f818787c04
"""AM-0041 search arms over the agent-genome space (engine genome + architecture module genes).

This module is SEARCH-SIDE: it never imports runner/reference/sealed (AST-tested). It receives two callables from
the driver: fitness(genome) -> (primary, per_scenario dict) on SEARCH seeds, and select(genome) -> primary on
SELECT seeds. Everything else (operators, lineage, budget accounting) lives here.

Operators (all reuse AlphaMorph's own circuits.evolve.mutate; nothing re-implements it):
  op_full     p=ARCH_P: one module-gene step (mem_window / trust / trust_gamma / surprise_reset)
              else    : circuits.evolve.mutate on the engine genome (9 kinds incl. one-edge topology add/remove)
  op_numeric  circuits.evolve.mutate restricted to non-topology kinds (re-drawn with a suffixed key until the child's
              edge SET equals the parent's), module genes never touched  -> fixed-architecture parameter search
  random_genome  AM-0032 searchable.genomes.random_genome_candidate (uniform scalar genes, reused by import)
              + every edge weight uniform in [0, WMAX] + allocation that may un-consult awareness/timing
              + 0..4 random topology steps + uniform module genes  -> random search over the SAME full space
Arms (every arm evaluates the root = original brain first, so no arm can end below it on SEARCH):
  EVO_ARCH   (mu+lambda) evolution with op_full, elite archive, lineage
  EVO_FIXED  identical algorithm with op_numeric (architecture frozen)
  RANDOM     B independent random_genome draws
  BEST_OF_N  B independent one-step op_full mutants of the root (non-iterated: no inheritance)
Budget B = number of DISTINCT admitted genomes whose SEARCH fitness was computed (root included). Duplicates are
not re-scored; safety rejections are never scored; both are counted separately. Champion = best SELECT score among
the arm's top-K_SELECT genomes by SEARCH fitness (same rule for every arm).
"""
import copy
import hashlib
import importlib.util
import json
import os
import random
import sys

from . import agent as AG
from . import safety as SAF

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from degenbrain.circuits import evolve as EV   # noqa: E402
from degenbrain.circuits import model as M     # noqa: E402

_AM32_GEN = os.path.abspath(os.path.join(_HERE, "..", "..", "E10_controlled_environment", "searchable", "genomes.py"))
_spec = importlib.util.spec_from_file_location("am0032_genomes", _AM32_GEN)
_am32g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_am32g)

ARCH_P = 0.25
K_SELECT = 5
MAX_PROPOSALS_FACTOR = 6
NUMERIC_RETRIES = 20


def canon(g):
    return json.dumps(g, sort_keys=True, separators=(",", ":"))


def ghash(g):
    return hashlib.sha256(canon(g).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ operators
def _arch_step(g, rng):
    a = dict(g["arch"])
    genes = ("mem_window", "trust", "trust_gamma", "surprise_reset") if a["trust"] else \
        ("mem_window", "trust", "surprise_reset")          # trust_gamma is inert while trust is off (QA-A note)
    gene = genes[rng.randrange(len(genes))]
    if gene == "mem_window":
        opts = [w for w in AG.ARCH_WINDOWS if w != a["mem_window"]]
        nv = opts[rng.randrange(len(opts))]
    elif gene == "trust_gamma":
        lo, hi = AG.ARCH_BOUNDS["trust_gamma"]
        nv = a["trust_gamma"] + rng.choice((-1, 1))
        nv = hi - 1 if nv > hi else lo + 1 if nv < lo else nv
    else:
        nv = 1 - a[gene]
    mut = {"kind": "module", "changes": {gene: [a[gene], nv]}}
    a[gene] = nv
    child = {"engine": copy.deepcopy(g["engine"]), "arch": a}
    return child, mut


def op_full(g, key):
    rng = random.Random("opfull|" + key)
    if rng.random() < ARCH_P:
        return _arch_step(g, rng)
    eng, mut = EV.mutate(copy.deepcopy(g["engine"]), "eng|" + key)
    return {"engine": eng, "arch": dict(g["arch"])}, mut


def _edge_set(g):
    return sorted(M.ekey(e["src"], e["dst"]) for e in g["engine"]["edges"])


def op_numeric(g, key):
    for i in range(NUMERIC_RETRIES):
        eng, mut = EV.mutate(copy.deepcopy(g["engine"]), "eng|%s|n%d" % (key, i))
        child = {"engine": eng, "arch": dict(g["arch"])}
        if mut["kind"] != "topology" and _edge_set(child) == _edge_set(g):
            return child, mut
    eng = copy.deepcopy(g["engine"])
    k = sorted(M.ekey(e["src"], e["dst"]) for e in eng["edges"])[0]
    for e in eng["edges"]:
        if M.ekey(e["src"], e["dst"]) == k:
            e["w"] = M.clamp(e["w"] + 80_000 if e["w"] < M.WMAX - 80_000 else e["w"] - 80_000, 0, M.WMAX)
    return {"engine": eng, "arch": dict(g["arch"])}, {"kind": "weights", "fallback": "numeric_retries"}


def random_genome(key):
    try:
        eng = _am32g.random_genome_candidate("am0041|" + key)
    except _am32g.SafetyFloorExhausted:
        return None, {"kind": "random", "safety_floor_exhausted": True}
    rng = random.Random("randarch|" + key)
    # full numeric space (QA-A B3): every edge weight uniform in [0, WMAX]; allocation may drop awareness/timing to 0
    for e in eng["edges"]:
        e["w"] = rng.randint(0, M.WMAX)
    risk = rng.randint(M.MIN_ALLOC_PPM, M.PPM)
    rest = M.PPM - risk
    aw = rng.randint(0, rest)
    ti = rest - aw
    if aw < M.MIN_ALLOC_PPM:
        risk, aw = risk + aw, 0
    if ti < M.MIN_ALLOC_PPM:
        risk, ti = risk + ti, 0
    eng["alloc"] = {"risk": risk, "awareness": aw, "timing": ti}
    M.validate_genome(eng)
    g = {"engine": eng, "arch": {"mem_window": AG.ARCH_WINDOWS[rng.randrange(len(AG.ARCH_WINDOWS))],
                                 "trust": rng.randint(0, 1), "trust_gamma": rng.randint(1, 4),
                                 "surprise_reset": rng.randint(0, 1)}}
    for i in range(rng.randint(0, 4)):
        e2, mut = EV.mutate(copy.deepcopy(g["engine"]), "randtopo|%s|%d" % (key, i))
        if mut["kind"] == "topology":
            g["engine"] = e2
    return g, {"kind": "random"}


# ------------------------------------------------------------------ arm runner
class Arm:
    def __init__(self, name, run_key, budget, fitness, select, pop=8, lam=16):
        self.name, self.run_key, self.B = name, run_key, budget
        self.fitness, self.select = fitness, select
        self.pop, self.lam = pop, lam
        self.records = []          # every DISTINCT evaluated genome: id, parent, gen, mut, fitness, per_scen, hash
        self.by_hash = {}
        self.genomes = {}
        self.counts = {"proposals": 0, "duplicates": 0, "safety_rejections": 0, "evaluated": 0,
                       "select_evals": 0, "rejection_reasons": {}}

    def _try(self, g, parent_id, gen, mut):
        self.counts["proposals"] += 1
        h = ghash(g)
        if h in self.by_hash:
            self.counts["duplicates"] += 1
            return None
        ok, why = SAF.admit(g)
        if not ok:
            self.counts["safety_rejections"] += 1
            for w in why:
                k = w.split(":")[0]
                self.counts["rejection_reasons"][k] = self.counts["rejection_reasons"].get(k, 0) + 1
            self.by_hash[h] = None
            return None
        prim, per = self.fitness(g)
        gid = len(self.records)
        rec = {"id": gid, "parent": parent_id, "gen": gen, "mut": mut, "fitness": prim, "per_scenario": per,
               "hash": h, "arch_diff_vs_root": [list(d) for d in AG.arch_diff(self.root, g)]}
        self.records.append(rec)
        self.genomes[gid] = g
        self.by_hash[h] = gid
        self.counts["evaluated"] += 1
        return gid

    def _full(self):
        return self.counts["evaluated"] >= self.B or self.counts["proposals"] >= MAX_PROPOSALS_FACTOR * self.B

    def run(self, root):
        self.root = root
        self._try(copy.deepcopy(root), None, 0, {"kind": "root"})
        if self.name in ("EVO_ARCH", "EVO_FIXED"):
            op = op_full if self.name == "EVO_ARCH" else op_numeric
            elites = [0]
            self.elite_history = [list(elites)]
            gen = 0
            while not self._full():
                gen += 1
                kids = []
                i = 0
                while len(kids) < self.lam and not self._full():
                    pid = elites[i % len(elites)]
                    i += 1
                    child, mut = op(self.genomes[pid], "%s|%s|g%d|c%d" % (self.run_key, self.name, gen, i))
                    gid = self._try(child, pid, gen, mut)
                    if gid is not None:
                        kids.append(gid)
                pool = sorted(set(elites + kids), key=lambda x: (-self.records[x]["fitness"], x))
                elites = pool[:self.pop]
                self.elite_history.append(list(elites))
            self.generations = gen
        elif self.name == "BEST_OF_N":
            i = 0
            while not self._full():
                i += 1
                child, mut = op_full(root, "%s|BON|%d" % (self.run_key, i))
                self._try(child, 0, 1, mut)
            self.generations = 1
        elif self.name == "RANDOM":
            i = 0
            while not self._full():
                i += 1
                g, mut = random_genome("%s|RND|%d" % (self.run_key, i))
                if g is None:
                    self.counts["proposals"] += 1
                    self.counts["safety_rejections"] += 1
                    rr = self.counts["rejection_reasons"]
                    rr["am0032_retry_exhausted"] = rr.get("am0032_retry_exhausted", 0) + 1
                    continue
                self._try(g, None, 1, mut)
            self.generations = 1
        else:
            raise ValueError(self.name)
        top = sorted(range(len(self.records)), key=lambda x: (-self.records[x]["fitness"], x))[:K_SELECT]
        sel = []
        for gid in top:
            sel.append((self.select(self.genomes[gid]), gid))
            self.counts["select_evals"] += 1
        sel.sort(key=lambda x: (-x[0], x[1]))
        self.champion = sel[0][1]
        self.select_scores = {gid: s for s, gid in sel}
        return self

    def lineage(self, gid):
        chain = []
        while gid is not None:
            chain.append(gid)
            gid = self.records[gid]["parent"]
        return list(reversed(chain))

    def to_json(self):
        return {"arm": self.name, "run_key": self.run_key, "budget": self.B, "counts": self.counts,
                "generations": self.generations, "champion": self.champion,
                "champion_genome": self.genomes[self.champion], "champion_hash": self.records[self.champion]["hash"],
                "champion_lineage": self.lineage(self.champion),
                "select_scores": {str(k): v for k, v in self.select_scores.items()},
                "elite_history": getattr(self, "elite_history", None),
                "records": self.records}
