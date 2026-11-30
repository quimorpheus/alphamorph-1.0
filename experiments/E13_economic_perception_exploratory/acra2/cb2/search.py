"""ACRA-2 search: ONE algorithm family for every searched arm (brains, routers, controller), equal candidate budget.

budget  = distinct scored genomes (root included); duplicates (same canonical hash) and infeasible proposals are
          counted, not scored; proposal cap = MAX_PROPOSALS_FACTOR x budget.
algos   evo        (mu+lambda): pop elites, lam children per generation, one mutation per child.
        random     independent draws from the arm's sampler (root first).
        best_of_n  one-step mutants of the root only (no inheritance).
champion = best SELECT score among the top-K by search fitness (same rule for every arm; AM-0054 rule).
This is OFFLINE selection between fixed genomes, never within-lifetime learning.
"""
import hashlib
import json

from . import brain as BR
from . import evalr as EV
from . import routers as RT
from . import step as ST
from . import tasks as T

MAX_PROPOSALS_FACTOR = 4

CFG = {"budget": 384, "pop": 8, "lam": 16, "k_select": 5, "runs": 12, "n_search": {"HARD": 12, "CARRY": 2},
       "n_select": {"HARD": 48, "CARRY": 8}}
MINI = {"budget": 6, "pop": 2, "lam": 3, "k_select": 2, "runs": 1, "n_search": {"HARD": 1, "CARRY": 1},
        "n_select": {"HARD": 1, "CARRY": 1}}

BRAIN_ARMS = ("E1", "E3", "E2", "D_BLIND", "RANDOM", "BEST_OF_N")
PARAM_ARMS = ("C1", "C2", "C3", "C4", "E_CTRL")
SEARCHED = BRAIN_ARMS + PARAM_ARMS
FIXED = ("A_FIXED_ALL", "B_CHEAP_ONLY", "C1_DEF", "C2_DEF", "C3_DEF", "C4_DEF", "E_CTRL_DEF", "ROOT", "B_HAND")
DIAGNOSTIC_HARD_ONLY = ("D0_LEGACY",)


def ghash(g):
    return hashlib.sha256(json.dumps(g, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def policy_maker(arm, genome=None):
    """factory for any arm name; genome = brain genome or param dict (None = default)."""
    if arm in BRAIN_ARMS or arm in ("ROOT", "B_HAND", "ROOT_BLIND"):
        g = genome if genome is not None else (BR.hand_genome() if arm == "B_HAND" else
                                               BR.root_genome(arm not in ("D_BLIND", "ROOT_BLIND")))
        return lambda: BR.BrainPolicy(g, tag=arm)
    fam = arm[:-4] if arm.endswith("_DEF") else arm
    if fam in RT.FAMILIES:
        return lambda: RT.make(fam, genome)
    if arm == "A_FIXED_ALL":
        return RT.FixedAll
    if arm == "B_CHEAP_ONLY":
        return RT.CheapOnly
    if arm == "D0_LEGACY":
        from . import legacy as LG
        from . import legacy_agent as LA
        g = genome if genome is not None else LA.default_agent_genome()
        return lambda: LG.EnginePolicy(g, tag="D0_LEGACY")
    raise ValueError(arm)


def ops_for(arm):
    """(root, mutate(g, key), sample(key), algo)"""
    if arm in ("E1", "E3", "E2", "D_BLIND"):
        return (BR.root_genome(arm != "D_BLIND"), lambda g, k: BR.mutate(g, k, arm),
                None, "evo")
    if arm == "RANDOM":
        return BR.root_genome(True), None, lambda k: BR.random_genome(k, "E2"), "random"
    if arm == "BEST_OF_N":
        return BR.root_genome(True), lambda g, k: BR.mutate(g, k, "E2"), None, "best_of_n"
    if arm in PARAM_ARMS:
        root = dict(RT.FAMILIES[arm][0])

        def mut(g, k):
            return RT.mutate_params(arm, g, k)
        return root, mut, None, "evo"
    raise ValueError(arm)


def fitness_fn(arm, keys, regime):
    def f(g):
        res = EV.evaluate(policy_maker(arm, g), keys, regime)
        ns = EV.normalised(res)
        units = sum(len(res[s]["m"]) for s in res)
        spent = sum(m["spent"] for s in res for m in res[s]["m"])
        return ns["primary"], {s: round(ns[s], 6) for s in T.SCENARIOS}, units, spent
    return f


class Arm:
    def __init__(self, name, run_key, cfg, fit, sel):
        self.name, self.run_key, self.cfg = name, run_key, cfg
        self.B = cfg["budget"]
        self.fit, self.sel = fit, sel
        self.root, self.mut, self.sample, self.algo = ops_for(name)
        self.records, self.genomes, self.by_hash = [], {}, {}
        self.counts = {"proposals": 0, "duplicates": 0, "infeasible": 0, "evaluated": 0, "select_evals": 0,
                       "units_scored": 0, "search_cu": 0}

    def _full(self):
        return self.counts["evaluated"] >= self.B or self.counts["proposals"] >= MAX_PROPOSALS_FACTOR * self.B

    def _try(self, g, parent, gen, rec):
        self.counts["proposals"] += 1
        if g is None:
            self.counts["infeasible"] += 1
            return None
        h = ghash(g)
        if h in self.by_hash:
            self.counts["duplicates"] += 1
            return None
        prim, per, units, spent = self.fit(g)
        self.counts["units_scored"] += units
        self.counts["search_cu"] += spent
        gid = len(self.records)
        self.records.append({"id": gid, "parent": parent, "gen": gen, "mut": rec, "fitness": prim, "per": per,
                             "hash": h})
        self.genomes[gid] = g
        self.by_hash[h] = gid
        self.counts["evaluated"] += 1
        return gid

    def run(self):
        self._try(self.root, None, 0, {"kind": "root"})
        gen = 0
        if self.algo == "random":
            i = 0
            while not self._full():
                i += 1
                self._try(self.sample("%s|%s|%d" % (self.run_key, self.name, i)), None, 1, {"kind": "random"})
        elif self.algo == "best_of_n":
            i = 0
            while not self._full():
                i += 1
                c, rec = self.mut(self.root, "%s|%s|b%d" % (self.run_key, self.name, i))
                self._try(c, 0, 1, rec)
        else:
            elites = [0]
            while not self._full():
                gen += 1
                kids, i = [], 0
                while len(kids) < self.cfg["lam"] and not self._full():
                    pid = elites[i % len(elites)]
                    i += 1
                    c, rec = self.mut(self.genomes[pid], "%s|%s|g%d|c%d" % (self.run_key, self.name, gen, i))
                    gid = self._try(c, pid, gen, rec)
                    if gid is not None:
                        kids.append(gid)
                elites = sorted(set(elites + kids), key=lambda x: (-self.records[x]["fitness"], x))[:self.cfg["pop"]]
        self.generations = gen
        top = sorted(range(len(self.records)), key=lambda x: (-self.records[x]["fitness"], x))[:self.cfg["k_select"]]
        sel = []
        for gid in top:
            s, _, units, spent = self.sel(self.genomes[gid])
            self.counts["select_evals"] += 1
            self.counts["units_scored"] += units
            self.counts["search_cu"] += spent
            sel.append((s, gid))
        sel.sort(key=lambda x: (-x[0], x[1]))
        self.champion = sel[0][1]
        self.select_scores = {gid: s for s, gid in sel}
        return self

    def to_json(self):
        lin, gid = [], self.champion
        while gid is not None:
            lin.append(gid)
            gid = self.records[gid]["parent"]
        champ = self.genomes[self.champion]
        out = {"arm": self.name, "run_key": self.run_key, "budget": self.B, "algo": self.algo, "counts": self.counts,
               "generations": self.generations, "champion": self.champion, "champion_genome": champ,
               "champion_hash": self.records[self.champion]["hash"], "champion_lineage": list(reversed(lin)),
               "champion_search_fitness": self.records[self.champion]["fitness"],
               "select_scores": {str(k): v for k, v in self.select_scores.items()},
               "fitness_trace": [r["fitness"] for r in self.records]}
        if self.name in BRAIN_ARMS:
            out["champion_struct_diff"] = [list(map(str, d)) for d in BR.struct_diff(self.root, champ)]
        return out


def run_arm(arm, run, regime, cfg, ns):
    """Search one arm-run on design keys of namespace `ns` (must start with 'design-')."""
    EV.clear_caches()
    fk = ["%s-search-r%d-%d" % (ns, run, i) for i in range(cfg["n_search"][regime])]
    sk = ["%s-select-%d" % (ns, i) for i in range(cfg["n_select"][regime])]
    EV.check_design_keys(fk + sk)
    key = "ACRA2|%s|%s|run%d" % (regime, arm, run)
    a = Arm(arm, key, cfg, fitness_fn(arm, fk, regime), fitness_fn(arm, sk, regime)).run()
    out = a.to_json()
    out.update(regime=regime, run=run, keys={"search": [fk[0], fk[-1]], "select": [sk[0], sk[-1]]},
               cache={"ep_hits": EV._EP.hits, "ep_misses": EV._EP.misses, "ep_size": len(EV._EP)})
    EV.clear_caches()
    return out


assert issubclass(RT.Cascade, ST.StepPolicy)
