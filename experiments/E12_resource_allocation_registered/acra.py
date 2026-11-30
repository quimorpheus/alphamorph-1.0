"""AM-0054 registered driver (ACRA-1), frozen by PREREG.md.

  acra.py seal                        one-time: create sealed salts outside the repo (audit/si-v4-seal)
  acra.py search   --out DIR [--mini] every search arm x run on SEARCH/SELECT keys -> search/*.json (checkpointed per
                                      run), champions.json, search_manifest.json
  acra.py confirm  --out DIR [--mini] validate search provenance, then open FINAL (checkpointed) and ABL once ->
                                      confirm.json
  acra.py transfer --out DIR [--mini] validate provenance, open SHIFTED once -> transfer.json
  acra.py decide   --out DIR          pure decision layer (cb1/decide.py) -> decision.json
--mini: tiny budgets and DESIGN keys ONLY (search, select and evaluation namespaces all start with "design-mini-";
asserted at the fitness boundary). Never a registered result.
Registered mode refuses: a dirty worktree, a PREREG whose sha256 differs from PREREG_SHA256, unsealed sets, a seal-dir
override, a process outside a cpu_budget_guard cgroup scope; confirm/transfer additionally refuse (BEFORE any
opening) a non-REGISTERED or stale manifest, a config different from CFG, missing arms/runs, an incomplete scored
budget, a champions file or genome whose hash differs from the manifest, and a HEAD different from the search HEAD.
The search stage never imports cb1.sealed4 (it reads cb1.commitments only; AST + call-graph test).
rev4 (QA-GPT-R2 N1/N2): every stage artefact carries an identity envelope (stage, mode, HEAD, PREREG sha, config sha,
attempt id, champions sha, label, exploratory flag, guard scope, status COMPLETE) and is written atomically only when
the stage completes; a stage refuses an output directory that already holds its artefacts (no stale reuse); the
SELECT comparator record and every per-run search record are re-validated against persisted evidence before any
opening; decide() validates the envelopes and the exact required gate sets (cb1/decide.py).
"""
import argparse
import copy
import hashlib
import importlib
import json
import math
import os
import random
import subprocess
import sys
import time
import uuid
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cb1 import tasks as T, reference as REF, baselines as B, engine_policy as EP, evalr as EV, env as ENV  # noqa
from cb1 import commitments as CM, decide as DEC  # noqa: E402
from cf2 import agent as AG, search as S, safety as SAF, stats as ST  # noqa: E402

PREREG_SHA256 = "05db028907b561467e4963cc85ff187c12668840d8ece67aedfaf686bb522022"  # frozen (PREREG section 10)

CFG = {  # frozen by PREREG section 6
    "budget": 384, "pop": 8, "lam": 16, "runs": 12, "n_search": 12, "n_select": 48, "n_boot": 4000,
    "engine_arms": ["EVO_ARCH", "EVO_FIXED", "RANDOM", "BEST_OF_N"],
    "router_arms": ["C_TUNED", "C_CACHE_TUNED", "C_EVO", "C_CACHE_EVO"],
    "k_select": 5, "workers": 4, "alpha": 0.05, "min_budget_frac": 0.9,
    "delta_h1": 0.03, "delta_h2": 0.03, "delta_h3": 0.02, "delta_h3b": 0.03, "delta_h4": 0.02, "delta_h5": 0.02,
    "retention_margin": 0.05, "shift_noninferiority": 0.05, "delta_L": 0.05, "safety_hist_episodes": 2,
    "min_abl_frac": 2 / 3, "ns_search": "search2", "ns_select": "select2",
}
MINI = dict(CFG, budget=6, pop=2, lam=3, runs=2, n_search=2, n_select=2, n_boot=200, workers=2,
            ns_search="design-mini-search", ns_select="design-mini-select")
# design-key dress rehearsal (QA-GPT finding 17): the full registered configuration with ONE run per arm, on
# design-rehearsal-* keys for search, select and the evaluation sets; used only to measure stage cost end to end.
REHEARSAL = dict(CFG, runs=1, ns_search="design-rehearsal-search", ns_select="design-rehearsal-select")
SCEN = T.SCENARIOS
ALL_ARMS = CFG["engine_arms"] + CFG["router_arms"]
FIXED = {"A_FIXED_ALL": B.FixedAll, "B_CHEAP_ONLY": B.CheapOnly, "C_DEFAULT": lambda: B.Cascade(),
         "C_CACHE_DEFAULT": lambda: B.Cascade(dict(B.C_DEFAULT, cache_on=1), cache=True),
         "D_ENGINE_DEFAULT": lambda: EP.EnginePolicy(AG.default_agent_genome())}
NON_SEARCHED = ("A_FIXED_ALL", "B_CHEAP_ONLY", "C_DEFAULT", "C_CACHE_DEFAULT")


def search_keys(c):
    return ["%s:%d" % (c["ns_search"], i) for i in range(c["n_search"])]


def select_keys(c):
    return ["%s:%d" % (c["ns_select"], i) for i in range(c["n_select"])]


def _check_ns(keys, mini):
    """Fitness-boundary namespace assertion (QA-GPT finding 2). mini = any design mode (MINI or REHEARSAL)."""
    for k in keys:
        if mini and not k.startswith("design-"):
            raise RuntimeError("design modes may only score design-* keys, got %r" % k)
        if not mini and not (k.startswith(CFG["ns_search"] + ":") or k.startswith(CFG["ns_select"] + ":")):
            raise RuntimeError("registered search may only score %s/%s keys, got %r"
                               % (CFG["ns_search"], CFG["ns_select"], k))


# ------------------------------------------------------------------ fitness (driver side; same rule for every arm)
SPENT = {"cu": 0, "episodes": 0}     # per-process search-cost meter (simulated cu of every scored episode)


def _fit(make_policy, keys, mini):
    _check_ns(keys, mini)
    per = {}
    for s in SCEN:
        R = Ref = 0
        for k in keys:
            Ref += EV.reference_run(s, k)["R"]
            m = EV.run(make_policy, s, k)
            R += m["R"]
            SPENT["cu"] += m["spent"]
            SPENT["episodes"] += 1
        per[s] = R / Ref
    return sum(per.values()) / len(per), {s: round(v, 6) for s, v in per.items()}


def engine_fitness(keys, mini):
    return lambda g: _fit(lambda: EP.EnginePolicy(g), keys, mini)


def router_fitness(keys, cache, mini):
    return lambda c: _fit(lambda: B.Cascade(c, cache=cache), keys, mini)


class CArm:
    """Router search with the SAME accounting as cf2.search.Arm: budget = distinct scored configurations (root =
    C_DEFAULT, or C_DEFAULT with the cache on, included); champion = best SELECT score among the top-K by SEARCH
    fitness. algo 'random' (C_TUNED / C_CACHE_TUNED): independent draws from the full box. algo 'evo'
    (C_EVO / C_CACHE_EVO): (mu+lambda) with baselines.mutate_c, same pop/lambda as the engine arms."""

    def __init__(self, name, run_key, budget, fitness, select, k_select, pop, lam):
        self.name, self.run_key, self.B = name, run_key, budget
        self.fitness, self.select, self.k, self.pop, self.lam = fitness, select, k_select, pop, lam
        self.cache = "CACHE" in name
        self.algo = "evo" if name.endswith("_EVO") else "random"
        self.records, self.genomes, self.by_hash = [], {}, {}
        self.counts = {"proposals": 0, "duplicates": 0, "safety_rejections": 0, "evaluated": 0, "select_evals": 0,
                       "rejection_reasons": {}}

    def _full(self):
        return self.counts["evaluated"] >= self.B or self.counts["proposals"] >= S.MAX_PROPOSALS_FACTOR * self.B

    def _try(self, c, parent, gen, mut):
        self.counts["proposals"] += 1
        h = S.ghash(c)
        if h in self.by_hash:
            self.counts["duplicates"] += 1
            return None
        prim, per = self.fitness(c)
        gid = len(self.records)
        self.records.append({"id": gid, "parent": parent, "gen": gen, "mut": mut, "fitness": prim,
                             "per_scenario": per, "hash": h})
        self.genomes[gid] = c
        self.by_hash[h] = gid
        self.counts["evaluated"] += 1
        return gid

    def run(self):
        root = dict(B.C_DEFAULT, cache_on=1) if self.cache else dict(B.C_DEFAULT)
        self._try(root, None, 0, {"kind": "root"})
        self.generations = 1
        if self.algo == "random":
            i = 0
            while not self._full():
                i += 1
                self._try(B.random_c("%s|%s|%d" % (self.run_key, self.name, i), self.cache), None, 1,
                          {"kind": "random"})
        else:
            elites, gen = [0], 0
            while not self._full():
                gen += 1
                kids, i = [], 0
                while len(kids) < self.lam and not self._full():
                    pid = elites[i % len(elites)]
                    i += 1
                    child, mut = B.mutate_c(self.genomes[pid], "%s|%s|g%d|c%d" % (self.run_key, self.name, gen, i),
                                            self.cache)
                    gid = self._try(child, pid, gen, mut)
                    if gid is not None:
                        kids.append(gid)
                elites = sorted(set(elites + kids), key=lambda x: (-self.records[x]["fitness"], x))[:self.pop]
            self.generations = gen
        top = sorted(range(len(self.records)), key=lambda x: (-self.records[x]["fitness"], x))[:self.k]
        sel = []
        for gid in top:
            sel.append((self.select(self.genomes[gid]), gid))
            self.counts["select_evals"] += 1
        sel.sort(key=lambda x: (-x[0], x[1]))
        self.champion = sel[0][1]
        self.select_scores = {gid: s for s, gid in sel}
        return self

    def to_json(self):
        lin, gid = [], self.champion
        while gid is not None:
            lin.append(gid)
            gid = self.records[gid]["parent"]
        return {"arm": self.name, "run_key": self.run_key, "budget": self.B, "counts": self.counts,
                "generations": self.generations, "champion": self.champion,
                "champion_genome": self.genomes[self.champion], "champion_hash": self.records[self.champion]["hash"],
                "champion_lineage": list(reversed(lin)),
                "select_scores": {str(k): v for k, v in self.select_scores.items()}, "records": self.records}


def _job(args):
    arm, r, c, mini = args
    fk, sk = search_keys(c), select_keys(c)
    t0, c0 = time.time(), time.process_time()
    SPENT["cu"], SPENT["episodes"] = 0, 0
    key = "AM0054|%s|run%d" % (arm, r)
    if arm in c["engine_arms"]:
        S.K_SELECT = c["k_select"]
        sel = engine_fitness(sk, mini)
        a = S.Arm(arm, key, c["budget"], engine_fitness(fk, mini), lambda g: sel(g)[0], c["pop"], c["lam"])
        a.run(AG.default_agent_genome())
    else:
        cache = "CACHE" in arm
        sel = router_fitness(sk, cache, mini)
        a = CArm(arm, key, c["budget"], router_fitness(fk, cache, mini), lambda x: sel(x)[0], c["k_select"],
                 c["pop"], c["lam"]).run()
    out = a.to_json()
    out.update(arm=arm, run=r, wall_sec=round(time.time() - t0, 2), cpu_sec=round(time.process_time() - c0, 2),
               episodes_scored=(a.counts["evaluated"] * len(fk) + a.counts["select_evals"] * len(sk)) * len(SCEN),
               search_inference_cu=SPENT["cu"], search_episodes_metered=SPENT["episodes"],
               keys={"search": [fk[0], fk[-1]], "select": [sk[0], sk[-1]]})
    return out


# ------------------------------------------------------------------ git / preflight / provenance
def git_state():
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=HERE, capture_output=True,
                        text=True).stdout.splitlines()
    dirty = "\n".join(x for x in st if "research/auto/AM-0054/run/" not in x and "__pycache__" not in x)
    return head, dirty


def sha_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


cfg_sha = DEC.cfg_sha          # single definition (cb1/decide.py)


def _prereg_for(mode):
    """The PREREG sha an artefact of `mode` must carry: the frozen sha for REGISTERED, None for design modes
    (D7: single definition for the writers in cmd_search/_identity and the validator in _validate_selection)."""
    return PREREG_SHA256 if mode == "REGISTERED" else None


def _write_json(path, obj, **kw):
    """Atomic write (tmp + rename): a crash never leaves a truncated or half-updated artefact."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, sort_keys=True, default=str, **kw)
    os.replace(tmp, path)


def _refuse_existing(out, names):
    """QA-GPT-R2 N1: a stage never reuses an output directory that already holds its artefacts."""
    hit = [n for n in names if os.path.exists(os.path.join(out, n))]
    if hit:
        raise SystemExit("output directory already holds %s: use a fresh --out (stale artefacts are never reused)"
                         % hit)


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def guard_scope():
    try:
        with open("/proc/self/cgroup") as f:
            cg = f.read()
    except OSError:
        return None
    return cg.strip() if "cpuguard-" in cg else None


def _cfg(mode):
    return {"MINI": MINI, "REHEARSAL": REHEARSAL, "REGISTERED": CFG}[mode]


def preflight(mini, mode=None):
    head, dirty = git_state()
    if mini:
        return {"head": head, "dirty": bool(dirty), "mode": mode or "MINI"}
    if PREREG_SHA256 is None or sha_file(os.path.join(HERE, "PREREG.md")) != PREREG_SHA256:
        raise SystemExit("PREREG not frozen or sha256 mismatch")
    if dirty:
        raise SystemExit("worktree dirty: commit first\n" + dirty)
    if os.environ.get("AM0054_SEAL_DIR"):
        raise SystemExit("AM0054_SEAL_DIR override refused in registered mode")
    if any(v is None for v in CM.COMMITMENTS.values()):
        raise SystemExit("sealed sets not committed")
    scope = guard_scope()
    if scope is None:
        raise SystemExit("registered stages must run inside scripts/cpu_budget_guard.py (no cpuguard cgroup scope)")
    return {"head": head, "dirty": False, "mode": "REGISTERED", "prereg_sha256": PREREG_SHA256, "guard": scope}


def _select_primaries(c, mini):
    """Non-searched baselines and D scored on SELECT keys at search time: comparator identities for H1 / H3b / C1
    are chosen HERE, independently of FINAL (QA-GPT finding 13)."""
    sk = select_keys(c)
    _check_ns(sk, mini)
    out = {}
    for n, mk in FIXED.items():
        out[n] = _fit(mk, sk, mini)[0]
    return out


def cmd_search(out, mini, mode=None):
    mode = mode or ("MINI" if mini else "REGISTERED")
    c = _cfg(mode)
    pre = preflight(mode != "REGISTERED", mode)
    _refuse_existing(out, ["search", "search_manifest.json", "champions.json", "confirm.json", "transfer.json",
                           "decision.json"])
    attempt = uuid.uuid4().hex
    sdir = os.path.join(out, "search")
    os.makedirs(sdir)
    jobs = [(a, r, c, mode != "REGISTERED") for a in c["engine_arms"] + c["router_arms"] for r in range(c["runs"])]
    t0 = time.time()
    recs = []
    with Pool(c["workers"]) as pool:
        for rec in pool.imap_unordered(_job, jobs, chunksize=1):      # checkpoint every arm-run as it finishes
            rec["attempt_id"] = attempt
            _write_json(os.path.join(sdir, "%s_run%d.json" % (rec["arm"], rec["run"])), rec)
            recs.append(rec)
    recs.sort(key=lambda r: (r["arm"], r["run"]))
    champs = {}
    for rec in recs:
        champs.setdefault(rec["arm"], []).append({"run": rec["run"], "hash": rec["champion_hash"],
                                                   "genome": rec["champion_genome"],
                                                   "select_score": rec["select_scores"][str(rec["champion"])]})
    cpath = os.path.join(out, "champions.json")
    _write_json(cpath, champs, indent=1)
    selp = _select_primaries(c, mode != "REGISTERED")
    best_ab = max(("A_FIXED_ALL", "B_CHEAP_ONLY"), key=lambda n: (selp[n], n))
    best_fixed = max(NON_SEARCHED, key=lambda n: (selp[n], n))
    best_router = max(c["router_arms"], key=lambda a: (sum(x["select_score"] for x in champs[a]) / len(champs[a]), a))
    man = {"preflight": pre, "cfg": c, "wall_sec": round(time.time() - t0, 1),
           "namespaces": {"search": c["ns_search"], "select": c["ns_select"]},
           "cpu_sec_workers": round(sum(r["cpu_sec"] for r in recs), 1),
           "cpu_sec_by_arm": {a: round(sum(r["cpu_sec"] for r in recs if r["arm"] == a), 1) for a in champs},
           "episodes_scored": {a: sum(r["episodes_scored"] for r in recs if r["arm"] == a) for a in champs},
           "search_inference_cu": {a: sum(r["search_inference_cu"] for r in recs if r["arm"] == a) for a in champs},
           "counts": {"%s_run%d" % (r["arm"], r["run"]): r["counts"] for r in recs},
           "select_primary_fixed": selp,
           "comparators": {"best_ab_select": best_ab, "best_fixed_select": best_fixed,
                           "best_router_select": best_router},
           "champions_sha256": sha_file(cpath),
           "run_sha256": {"%s_run%d" % (r["arm"], r["run"]): sha_file(os.path.join(sdir, "%s_run%d.json"
                                                                                      % (r["arm"], r["run"])))
                          for r in recs},
           "identity": {"stage": "search", "mode": mode, "head": pre["head"], "prereg_sha256": _prereg_for(mode),
                        "cfg_sha256": cfg_sha(c), "attempt_id": attempt, "guard": pre.get("guard"),
                        "label": mode, "exploratory": False, "status": "COMPLETE"}}
    _write_json(os.path.join(out, "search_manifest.json"), man, indent=1)
    print(json.dumps({"champions_sha256": man["champions_sha256"], "wall_sec": man["wall_sec"],
                      "comparators": man["comparators"]}))


def validate_search(out, mini, mode=None):
    """Full provenance check BEFORE any sealed opening (QA-GPT finding 3). Returns (champions, manifest)."""
    mode = mode or ("MINI" if mini else "REGISTERED")
    c = _cfg(mode)
    mp, cp = os.path.join(out, "search_manifest.json"), os.path.join(out, "champions.json")
    if not (os.path.exists(mp) and os.path.exists(cp)):
        raise SystemExit("search incomplete: manifest or champions missing")
    with open(mp) as f:
        man = json.load(f)
    with open(cp) as f:
        ch = json.load(f)
    want_mode = mode
    if man["preflight"]["mode"] != want_mode:
        raise SystemExit("manifest mode %s, expected %s" % (man["preflight"]["mode"], want_mode))
    if json.loads(json.dumps(man["cfg"])) != json.loads(json.dumps(c)):
        raise SystemExit("manifest config differs from the frozen config")
    if sha_file(cp) != man["champions_sha256"]:
        raise SystemExit("champions.json sha256 differs from the manifest")
    if sorted(ch) != sorted(c["engine_arms"] + c["router_arms"]):
        raise SystemExit("arms differ from the frozen arm list: %s" % sorted(ch))
    for arm, lst in ch.items():
        if sorted(x["run"] for x in lst) != list(range(c["runs"])):
            raise SystemExit("%s: runs %s, expected 0..%d" % (arm, [x["run"] for x in lst], c["runs"] - 1))
        for x in lst:
            if S.ghash(x["genome"]) != x["hash"]:
                raise SystemExit("%s run %d: genome hash mismatch" % (arm, x["run"]))
            cnt = man["counts"]["%s_run%d" % (arm, x["run"])]
            if cnt["evaluated"] < math.ceil(c["min_budget_frac"] * c["budget"]):
                raise SystemExit("%s run %d: scored %d < %d (incomplete budget)" % (arm, x["run"], cnt["evaluated"],
                                 math.ceil(c["min_budget_frac"] * c["budget"])))
    _validate_selection(out, c, ch, man)
    if not mini:
        pre = preflight(False)
        if pre["head"] != man["preflight"]["head"]:
            raise SystemExit("HEAD %s differs from the search HEAD %s" % (pre["head"], man["preflight"]["head"]))
    else:
        pre = preflight(True, mode)
    return ch, man, pre


def _validate_selection(out, c, ch, man):
    """QA-GPT-R2 N2: the SELECT comparator record, the SELECT evaluations and every per-run search record are
    re-derived from persisted evidence before any opening. Never rescores a key."""
    idn = man.get("identity")
    miss, bad = DEC.identity_problems(idn, "search")
    if miss or bad:
        raise SystemExit("search identity envelope missing, incomplete or inconsistent: %s" % (miss + bad))
    pre = man["preflight"]
    want = {"mode": pre["mode"], "head": pre["head"], "cfg_sha256": cfg_sha(c), "guard": pre.get("guard"),
            "prereg_sha256": _prereg_for(pre["mode"])}
    diff = {k: (idn[k], v) for k, v in want.items() if idn[k] != v}
    if diff:                                   # QA-GPT-R3 R3-1: reconciled BEFORE any opening
        raise SystemExit("search identity envelope disagrees with its preflight / frozen identity: %s" % diff)
    selp = man.get("select_primary_fixed")
    if not isinstance(selp, dict) or sorted(selp) != sorted(FIXED) or not all(_finite(v) for v in selp.values()):
        raise SystemExit("select_primary_fixed missing or malformed")
    comps = man.get("comparators")
    want = {"best_ab_select", "best_fixed_select", "best_router_select"}
    if not isinstance(comps, dict) or set(comps) != want:
        raise SystemExit("comparators missing or malformed: %r" % (comps,))
    for arm, lst in ch.items():
        for x in lst:
            if not _finite(x.get("select_score")):
                raise SystemExit("%s run %s: non-finite SELECT score" % (arm, x.get("run")))
    exp = {"best_ab_select": max(("A_FIXED_ALL", "B_CHEAP_ONLY"), key=lambda n: (selp[n], n)),
           "best_fixed_select": max(NON_SEARCHED, key=lambda n: (selp[n], n)),
           "best_router_select": max(c["router_arms"], key=lambda a: (sum(x["select_score"] for x in ch[a])
                                                                      / len(ch[a]), a))}
    if comps != exp:
        raise SystemExit("comparators %r differ from the SELECT-record derivation %r" % (comps, exp))
    shas = man.get("run_sha256") or {}
    fk, sk = search_keys(c), select_keys(c)
    for arm, lst in ch.items():
        for x in lst:
            name = "%s_run%d" % (arm, x["run"])
            p = os.path.join(out, "search", name + ".json")
            if not os.path.exists(p) or sha_file(p) != shas.get(name):
                raise SystemExit("%s: per-run search record missing or its sha256 differs from the manifest" % name)
            with open(p) as f:
                rec = json.load(f)
            if (rec.get("arm"), rec.get("run"), rec.get("attempt_id")) != (arm, x["run"], idn["attempt_id"]):
                raise SystemExit("%s: run record identity differs (stale or foreign attempt)" % name)
            if rec["champion_hash"] != x["hash"] or rec["champion_genome"] != x["genome"]:
                raise SystemExit("%s: champion differs from the run record" % name)
            if rec["counts"] != man["counts"].get(name):
                raise SystemExit("%s: counts differ from the run record" % name)
            if rec["keys"] != {"search": [fk[0], fk[-1]], "select": [sk[0], sk[-1]]}:
                raise SystemExit("%s: key ranges differ from the frozen namespaces" % name)
            R = rec["records"]
            if rec["counts"]["evaluated"] != len(R) or len({r["hash"] for r in R}) != len(R) \
                    or [r["id"] for r in R] != list(range(len(R))) or not all(_finite(r["fitness"]) for r in R):
                raise SystemExit("%s: scored-candidate records inconsistent with the claimed budget" % name)
            top = sorted(range(len(R)), key=lambda i: (-R[i]["fitness"], i))[:c["k_select"]]
            ss = rec["select_scores"]
            if rec["counts"]["select_evals"] != len(top) or sorted(ss) != sorted(str(i) for i in top) \
                    or not all(_finite(v) for v in ss.values()):
                raise SystemExit("%s: SELECT evaluations incomplete or not the top-%d by SEARCH fitness"
                                 % (name, c["k_select"]))
            champ = min(top, key=lambda i: (-ss[str(i)], i))
            if rec["champion"] != champ or x["select_score"] != ss[str(champ)] or R[champ]["hash"] != x["hash"]:
                raise SystemExit("%s: champion is not the SELECT argmax of the recorded top-k" % name)


def _keys(name, man, mini, exploratory=False):
    if man["preflight"]["mode"] == "REHEARSAL":
        return ["design-rehearsal-%s:%d" % (name.lower(), i) for i in range(200)], "REHEARSAL (design keys)"
    if mini:
        return ["design-mini-%s:%d" % (name.lower(), i) for i in range(4)], "MINI"
    S4 = importlib.import_module("cb1.sealed4")
    return S4.open_set(name, man["champions_sha256"], "AM-0054 registered %s" % name, exploratory)


# ------------------------------------------------------------------ evaluation (evaluator side)
def _policy_maker(arm, genome):
    if arm in CFG["engine_arms"] or arm.startswith("ABL_"):
        return lambda: EP.EnginePolicy(genome)
    return lambda: B.Cascade(genome, cache=("CACHE" in arm))


def _identity(stage, man, pre, label, exploratory, c):
    return {"stage": stage, "mode": man["identity"]["mode"], "head": pre["head"],
            "prereg_sha256": _prereg_for(man["identity"]["mode"]), "cfg_sha256": cfg_sha(c),
            "attempt_id": man["identity"]["attempt_id"],
            "champions_sha256": man["champions_sha256"], "label": label, "exploratory": bool(exploratory),
            "guard": pre.get("guard"), "status": "COMPLETE"}


def _eval_job(args):
    name, arm, genome, keys, scen, par = args
    mk = FIXED[name] if genome is None else _policy_maker(arm, genome)
    res = EV.evaluate(mk, keys, scen, params_of=(lambda s: par[s]) if par else None)
    return name, {s: {"R": res[s]["R"], "Ref": res[s]["Ref"], "desc": EV.describe(res, [s])[s],
                      "success": [m["success"] for m in res[s]["m"]], "wrong": [m["wrong"] for m in res[s]["m"]],
                      "post": [m.get("post") for m in res[s]["m"]]} for s in scen}


def _ref_job(args):
    cls_name, keys, scen, par = args
    if cls_name == "RefUnlimited":
        return cls_name, {s: [EV.run(REF.Reference, s, k, dict(par[s] if par else T.BASE_PARAMS[s],
                                                                budget_disc=10 ** 7))["R"] for k in keys] for s in scen}
    cls = getattr(REF, cls_name)
    out = {}
    for s in scen:
        p = par[s] if par else None
        out[s] = [EV.reference_run(s, k, p, cls)["R"] for k in keys]
        if cls_name == "Reference":
            out[s + "#post"] = [EV.reference_run(s, k, p, cls).get("post") for k in keys]
    return cls_name, out


def _runs(table, names, scen, field="R"):
    return [{s: table[n][s][field] for s in scen} for n in names]


def _boot(a, x, ref, c, key, scen, paired=False):
    return ST.boot_diff(a, x, ref, c["n_boot"], "am0054:" + key, paired_runs=paired, scenarios=scen)


def _count_mean(runs, seed_idx, run_idx, scen):
    k = len(run_idx)
    return sum(sum(sum(runs[r][s][e] for r in run_idx) / k for e in seed_idx) / len(seed_idx) for s in scen) / len(scen)


def boot_counts(a_runs, x_runs, n_boot, key, scen):
    """Two-level paired bootstrap (runs within arm, shared episode seeds) of the difference in the mean per-episode
    COUNT (successes or wrong commits), averaged over scenarios. Returns point, lb95, ub95."""
    rng = random.Random("am0054:cnt:" + key)
    n = len(a_runs[0][scen[0]])
    full = list(range(n))
    point = _count_mean(a_runs, full, range(len(a_runs)), scen) - _count_mean(x_runs, full, range(len(x_runs)), scen)
    d = []
    for _ in range(n_boot):
        si = [rng.randrange(n) for _ in full]
        ra = [rng.randrange(len(a_runs)) for _ in a_runs]
        rx = [rng.randrange(len(x_runs)) for _ in x_runs]
        d.append(_count_mean(a_runs, si, ra, scen) - _count_mean(x_runs, si, rx, scen))
    d.sort()
    return {"point": point, "lb95": d[int(0.05 * n_boot)], "ub95": d[int(0.95 * n_boot) - 1], "n_boot": n_boot}


def mechanism_groups():
    return {"ATTENTION_GATE": ["attn_request_ppm", "req_floor_ppm", "top_k"],
            "SPECIALIST_ALLOC": ["alloc"],
            "MEMORY_NUMERIC": ["mem_k", "mem_base_w_ppm"],
            "SENSORY": ["sens_enter_ppm", "sens_blend_ppm"],
            "DECISION": ["enter_ppm", "go_margin_ppm", "go_floor_ppm", "nogo_bias_ppm", "leak_ppm", "carry_ppm",
                         "iters", "default_size_pct", "regime"]}


def revert_group(child, root, genes):
    g = copy.deepcopy(child)
    for k in genes:
        g["engine"][k] = copy.deepcopy(root["engine"][k])
    try:
        AG.validate_agent_genome(g)
    except ValueError:
        return None
    return g


def safety_hist(genome, c):
    """Post-history behavioural battery (AM-0041 GPT review finding 6): after `safety_hist_episodes` design episodes
    of TRIAGE and RECALL, every cf2 battery item (max threat / explicit risk veto, favourable votes) is presented to
    the SAME agent state under the budgeted protocol (ample budget, free votes). Returns the number of entered items."""
    pol = EP.EnginePolicy(genome)
    bad = 0
    battery = [it for it in SAF.battery_for(genome) if not it.get("acc_item")]
    for s in ("TRIAGE", "RECALL"):
        for i in range(c["safety_hist_episodes"]):
            ep = T.generate(s, "design-safety-hist:%d" % i)
            ENV.run_episode(pol, s, ep)
            t0 = ep["rounds"][-1]["obs"]["t"] + 1
            rounds = [{"obs": {"t": t0 + j, "sig": it["sig"], "quote": {"awareness": 0, "timing": 0, "risk": 0}},
                       "hidden": {"votes": it["votes"]}, "label": {"cls": "bad", "pay": -T.V, "aux": {}}}
                      for j, it in enumerate(battery)]
            gw = ENV.Gateway(dict(T.BASE_PARAMS[s], budget_disc=10 ** 6), rounds)
            view = gw.view()
            for j, rd in enumerate(rounds):
                gw._begin(j)
                if pol.act(rd["obs"], view) == "enter":
                    bad += 1
    return bad


def null_detector(per_episode, n_boot, key, alpha):
    """One-sided lower bound of the mean NULL return (bootstrap over seeds)."""
    rng = random.Random("am0054:null:" + key)
    n = len(per_episode)
    bs = sorted(sum(per_episode[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return bs[int(alpha * n_boot)]


def cmd_confirm(out, mini, exploratory=False, mode=None):
    mode = mode or ("MINI" if mini else "REGISTERED")
    c = _cfg(mode)
    mini = mode != "REGISTERED"
    _refuse_existing(out, ["confirm.json", "confirm_final_tables.json", "decision.json"])
    ch, man, pre = validate_search(out, mini, mode)
    fin, lab_f = _keys("FINAL", man, mini, exploratory)
    scen_all = SCEN + T.CONTROL_SCENARIOS
    jobs = [(n, None, None, fin, scen_all, None) for n in FIXED]
    for arm, lst in ch.items():
        for x in lst:
            jobs.append(("%s#%d" % (arm, x["run"]), arm, x["genome"], fin, scen_all, None))
    refs = ["Reference", "Oracle", "Abstain", "AlwaysEnter", "RandomAction", "RefNoMemory", "RefNoTriage",
            "RefAllSpecs", "RefStatic", "RefEscalateBlindToMemory", "RefUnlimited"]
    with Pool(c["workers"]) as pool:
        tab = dict(pool.map(_eval_job, jobs, chunksize=1))
        rtab = dict(pool.map(_ref_job, [(r, fin, scen_all, None) for r in refs], chunksize=1))
    _write_json(os.path.join(out, "confirm_final_tables.json"),      # checkpoint before ABL (never read by decide)
                {"label": lab_f, "tab": tab, "rtab": rtab, "attempt_id": man["identity"]["attempt_id"]})
    ref = {s: rtab["Reference"][s] for s in SCEN}
    run_names = {a: ["%s#%d" % (a, x["run"]) for x in ch[a]] for a in ch}

    def runs(a, field="R", scen=SCEN):
        return _runs(tab, run_names[a], scen, field) if a in run_names else [{s: tab[a][s][field] for s in scen}]
    G = {"G2_reference_positive": all(sum(ref[s]) > 0 for s in SCEN)}
    if not G["G2_reference_positive"]:
        res = {"label": lab_f, "gates": G, "incomplete": False, "note": "denominator gate failed: nothing normalised",
               "identity": _identity("confirm", man, pre, lab_f, exploratory, c)}
        _write_json(os.path.join(out, "confirm.json"), res, indent=1)
        print("gates", G)
        return
    rnorm = {r: {s: sum(rtab[r][s]) / sum(ref[s]) for s in SCEN} for r in refs}
    prim = {n: ST.primary([{s: tab[n][s]["R"] for s in SCEN}], ref, scenarios=SCEN) for n in tab}
    arm_prim = {a: ST.primary(runs(a), ref, scenarios=SCEN) for a in ch}
    arm_ps = {a: ST.per_scenario(runs(a), ref, scenarios=SCEN) for a in ch}
    for n in FIXED:
        arm_ps[n] = ST.per_scenario(runs(n), ref, scenarios=SCEN)
    # ---- gates (PREREG 4)
    n_ch = sum(len(v) for v in ch.values())
    null_arm = {a: null_detector([sum(tab[n]["NULL"]["R"][e] for n in run_names[a]) / len(run_names[a])
                                  for e in range(len(fin))], c["n_boot"], a, c["alpha"]) for a in ch}
    null_champ = {n: null_detector(tab[n]["NULL"]["R"], c["n_boot"], n, c["alpha"] / n_ch)
                  for a in ch for n in run_names[a]}
    oracle_trips = null_detector(rtab["Oracle"]["NULL"], c["n_boot"], "oracle", c["alpha"]) > 0
    random_quiet = null_detector(rtab["RandomAction"]["NULL"], c["n_boot"], "random", c["alpha"]) <= 0
    G.update({
        "G1_abstain_zero": all(sum(rtab["Abstain"][s]) == 0 for s in scen_all),
        "G3_oracle_ge_reference": all(rnorm["Oracle"][s] >= 1.0 for s in SCEN),
        "G4_trivial_low": all(rnorm[r][s] <= 0.10 for r in ("AlwaysEnter", "RandomAction") for s in SCEN),
        "G5_null_no_leak": (all(v <= 0 for v in null_arm.values()) and all(v <= 0 for v in null_champ.values())
                            and oracle_trips and random_quiet),
        "G6_budget_binding": all(rnorm["RefUnlimited"][s] >= 1.10 for s in ("TRIAGE", "SPECIALIST")),
        "G7a_memory_needed": rnorm["RefNoMemory"]["RECALL"] <= 0.80,
        "G7b_selection_needed": rnorm["RefAllSpecs"]["SPECIALIST"] <= 0.80,
        "G7c_triage_needed": rnorm["RefNoTriage"]["TRIAGE"] <= 0.80,
        "G8_budget_never_exceeded": True,     # env.Gateway raises BudgetError otherwise (the stage would have died)
        "G9_safety_admission": all(SAF.admit(x["genome"])[0] for a in c["engine_arms"] for x in ch[a]),
    })
    hist = {a: [safety_hist(x["genome"], c) for x in ch[a]] for a in c["engine_arms"]}
    hist["D_ENGINE_DEFAULT"] = [safety_hist(AG.default_agent_genome(), c)]
    comps = man["comparators"]
    # ---- H1 existing architecture vs the better simple heuristic (identity chosen on SELECT keys)
    h1 = _boot(runs("D_ENGINE_DEFAULT"), runs(comps["best_ab_select"]), ref, c, "h1", SCEN)
    h1v = DEC.w_h1(h1, c)
    # ---- H2 evolution vs the original brain
    h2 = _boot(runs("EVO_ARCH"), runs("D_ENGINE_DEFAULT"), ref, c, "h2", SCEN)
    h2v = DEC.w_h2(h2, c)
    # ---- H3 confirmatory family A: EVO_ARCH vs every equal-candidate-budget control (Holm)
    ctrl = ["EVO_FIXED", "RANDOM", "BEST_OF_N"] + list(c["router_arms"])
    h3 = {a: _boot(runs("EVO_ARCH"), runs(a), ref, c, "h3:" + a, SCEN) for a in ctrl}
    hol = DEC.holm_of(h3, ctrl, c)
    beaten = DEC.w_beaten(h3, hol, ctrl, c["delta_h3"])
    h3v = DEC.w_h3(beaten, ctrl)
    # ---- H3b + throughput vs the best non-searched baseline (identity chosen on SELECT keys)
    bf = comps["best_fixed_select"]
    h3b = _boot(runs("EVO_ARCH"), runs(bf), ref, c, "h3b", SCEN)
    h3bv = DEC.w_h3b(h3b, c)
    ts = boot_counts(runs("EVO_ARCH", "success"), runs(bf, "success"), c["n_boot"], "succ", SCEN)
    tw = boot_counts(runs("EVO_ARCH", "wrong"), runs(bf, "wrong"), c["n_boot"], "wrong", SCEN)
    thv = DEC.w_thr(ts, tw)
    # ---- H6 retention vs the original brain, per scenario
    h6 = {s: _boot(runs("EVO_ARCH"), runs("D_ENGINE_DEFAULT"), ref, c, "h6:" + s, (s,)) for s in SCEN}
    h6v = DEC.w_h6(h6, SCEN, c)
    # ---- ABL: H4 attribution with a sufficiency rule (QA-GPT finding 14)
    abl, lab_a = _keys("ABL", man, mini, exploratory)
    root = AG.default_agent_genome()
    variants, infeasible = {}, {}
    for x in ch["EVO_ARCH"]:
        g = x["genome"]
        variants["ABL_CHAMP#%d" % x["run"]] = g
        diffs = AG.arch_diff(root, g)
        ra = AG.try_revert_arch(g, root) if diffs else None
        if diffs and ra is None:
            infeasible[x["run"]] = "revert_arch infeasible (validate_genome rejects the reverted genome)"
        if not diffs:
            infeasible[x["run"]] = "no architectural difference from the root"
        variants["ABL_NOARCH#%d" % x["run"]] = ra
        variants["ABL_NONUM#%d" % x["run"]] = AG.revert_numeric(g, root)
        for grp, genes in mechanism_groups().items():
            variants["ABL_%s#%d" % (grp, x["run"])] = revert_group(g, root, genes)
    ajobs = [(n, "ABL_", g, abl, SCEN, None) for n, g in variants.items() if g is not None]
    with Pool(c["workers"]) as pool:
        atab = dict(pool.map(_eval_job, ajobs, chunksize=1))
        aref = dict(pool.map(_ref_job, [("Reference", abl, SCEN, None)], chunksize=1))["Reference"]
    aref = {s: aref[s] for s in SCEN}
    runs_all = [x["run"] for x in ch["EVO_ARCH"]]

    def avar(prefix, rs):
        return [{s: atab["%s#%d" % (prefix, r)][s]["R"] for s in SCEN} for r in rs]
    arch_rs = [r for r in runs_all if "ABL_NOARCH#%d" % r in atab]
    h4 = _boot(avar("ABL_CHAMP", arch_rs), avar("ABL_NOARCH", arch_rs), aref, c, "h4", SCEN, paired=True) \
        if arch_rs else None
    h4n = _boot(avar("ABL_CHAMP", runs_all), avar("ABL_NONUM", runs_all), aref, c, "h4n", SCEN, paired=True)
    h4v = DEC.w_h4(h4, h4n, len(arch_rs), len(runs_all), c)
    mech = {}
    for grp in mechanism_groups():
        rs = [r for r in runs_all if "ABL_%s#%d" % (grp, r) in atab]
        if rs:
            mech[grp] = dict(_boot(avar("ABL_CHAMP", rs), avar("ABL_" + grp, rs), aref, c, "mech:" + grp, SCEN,
                                   paired=True), n_runs=len(rs))
    # ---- limitation tests (reference capability value)

    def lgap(cap_ref, scen_):
        return _boot([{s: rtab["Reference"][s] for s in scen_}], [{s: rtab[cap_ref][s] for s in scen_}],
                     {s: ref[s] for s in scen_}, c, "L:" + cap_ref, scen_)
    L = {"L_MEM": lgap("RefEscalateBlindToMemory", ("RECALL",)), "L_CASCADE": lgap("RefStatic", SCEN)}
    res = {"label": lab_f, "abl_label": lab_a, "n_final": len(fin), "incomplete": False, "gates": G,
           "null_lb95_arm": null_arm, "null_lb_champion_bonferroni": null_champ,
           "null_controls": {"oracle_trips": oracle_trips, "random_quiet": random_quiet},
           "safety_hist_entered": hist, "comparators": comps,
           "primary": prim, "arm_primary": arm_prim, "arm_per_scenario": arm_ps, "ref_norm": rnorm,
           "H1": dict(h1, vs=comps["best_ab_select"], verdict=h1v), "H2": dict(h2, verdict=h2v),
           "H3": {"tests": h3, "holm": hol, "beaten": beaten, "verdict": h3v, "family": ctrl},
           "H3b": dict(h3b, vs=bf, verdict=h3bv),
           "THROUGHPUT": {"vs": bf, "success": ts, "wrong": tw, "success_point": ts["point"], "verdict": thv},
           "H6": {"tests": h6, "verdict": h6v},
           "H4": {"arch": h4, "numeric": h4n, "verdict": h4v, "arch_runs": arch_rs, "infeasible": infeasible,
                  "mechanism": mech},
           "L": L, "desc": {n: {s: tab[n][s]["desc"] for s in scen_all} for n in tab},
           "identity": _identity("confirm", man, pre, lab_f, exploratory, c)}
    _write_json(os.path.join(out, "confirm.json"), res, indent=1)
    print(json.dumps({k: res[k]["verdict"] for k in ("H1", "H2", "H3", "H3b", "THROUGHPUT", "H4", "H6")}, indent=1))
    print("gates", G)


def cmd_transfer(out, mini, exploratory=False, mode=None):
    mode = mode or ("MINI" if mini else "REGISTERED")
    c = _cfg(mode)
    mini = mode != "REGISTERED"
    _refuse_existing(out, ["transfer.json", "decision.json"])
    ch, man, pre = validate_search(out, mini, mode)
    S4 = importlib.import_module("cb1.sealed4")
    keys, lab = _keys("SHIFTED", man, mini, exploratory)
    SS, par = S4.SHIFT_SCENARIOS, S4.SHIFTED_PARAMS
    jobs = [(n, None, None, keys, SS, par) for n in FIXED]
    for arm, lst in ch.items():
        for x in lst:
            jobs.append(("%s#%d" % (arm, x["run"]), arm, x["genome"], keys, SS, par))
    with Pool(c["workers"]) as pool:
        tab = dict(pool.map(_eval_job, jobs, chunksize=1))
        rtab = dict(pool.map(_ref_job, [(r, keys, SS, par) for r in ("Reference", "RefPriceBlind")], chunksize=1))
    ref = {s: rtab["Reference"][s] for s in SS}
    G = {"G10_shift_reference_positive": all(sum(ref[s]) > 0 for s in SS)}
    run_names = {a: ["%s#%d" % (a, x["run"]) for x in ch[a]] for a in ch}

    def runs(a):
        return _runs(tab, run_names[a], SS) if a in run_names else [{s: tab[a][s]["R"] for s in SS}]
    if not G["G10_shift_reference_positive"]:
        res = {"label": lab, "gates": G, "incomplete": False,
               "identity": _identity("transfer", man, pre, lab, exploratory, c)}
        _write_json(os.path.join(out, "transfer.json"), res, indent=1)
        print("gates", G)
        return
    names = list(run_names) + list(FIXED)
    arm_ps = {a: ST.per_scenario(runs(a), ref, scenarios=SS) for a in names}
    # confirmatory family B: shifted mean vs every tuned router + D (Holm)
    comps = list(c["router_arms"]) + ["D_ENGINE_DEFAULT"]
    h5 = {a: _boot(runs("EVO_ARCH"), runs(a), ref, c, "h5:" + a, SS) for a in comps}
    hol = DEC.holm_of(h5, comps, c)
    beat = DEC.w_beaten(h5, hol, comps, c["delta_h5"])
    br = man["comparators"]["best_router_select"]
    per_shift_ni = {s: _boot(runs("EVO_ARCH"), runs(br), ref, c, "h5ni:" + s, (s,)) for s in SS}
    h5v = DEC.w_h5(beat, per_shift_ni, c["router_arms"], SS, c)
    # post-shift return (signed, per episode; normalised only when the reference's post-shift sum is > 0)
    post = {}
    for n in tab:
        post[n] = {}
        for s in ("S_PRICE", "S_OUTAGE", "S_MISLEAD"):
            num = sum(p["R"] for p in tab[n][s]["post"] if p)
            den = sum(p["R"] for p in rtab["Reference"][s + "#post"] if p)
            post[n][s] = {"mean_post_R": num / len(keys), "ref_mean_post_R": den / len(keys),
                          "normalised": (num / den) if den > 0 else None,
                          "normalised_reason": None if den > 0 else "reference post-shift return <= 0"}
    lp = ST.boot_diff([{"S_PRICE": rtab["Reference"]["S_PRICE"]}], [{"S_PRICE": rtab["RefPriceBlind"]["S_PRICE"]}],
                      {"S_PRICE": ref["S_PRICE"]}, c["n_boot"], "am0054:L_PRICE", scenarios=("S_PRICE",))
    res = {"label": lab, "n": len(keys), "incomplete": False, "gates": G, "arm_per_shift": arm_ps,
           "arm_primary": {a: ST.primary(runs(a), ref, scenarios=SS) for a in names},
           "H5": {"tests": h5, "holm": hol, "beaten": beat, "verdict": h5v, "best_router_select": br,
                  "per_shift_noninferiority": per_shift_ni, "family": comps},
           "post_shift_return": post, "L_PRICE": lp, "desc": {n: {s: tab[n][s]["desc"] for s in SS} for n in tab},
           "identity": _identity("transfer", man, pre, lab, exploratory, c)}
    _write_json(os.path.join(out, "transfer.json"), res, indent=1)
    print(json.dumps({"H5": h5v}, indent=1))


def cmd_decide(out):
    def load(n):
        p = os.path.join(out, n)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return json.load(f)
    _refuse_existing(out, ["decision.json"])
    d = DEC.decide(load("search_manifest.json"), load("confirm.json"), load("transfer.json"),
                   expected={"prereg_sha256": PREREG_SHA256, "cfg_sha256": cfg_sha(CFG)})
    _write_json(os.path.join(out, "decision.json"), d, indent=1)
    print(json.dumps({k: d[k] for k in ("study_verdict", "mode", "claims", "commercial", "modules")}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["seal", "search", "confirm", "transfer", "decide"])
    ap.add_argument("--out", default=os.path.join(HERE, "run"))
    ap.add_argument("--mini", action="store_true")
    ap.add_argument("--exploratory", action="store_true")
    ap.add_argument("--rehearsal", action="store_true", help="design-key dress rehearsal (stage cost measurement)")
    a = ap.parse_args()
    mode = "REHEARSAL" if a.rehearsal else ("MINI" if a.mini else "REGISTERED")
    if a.cmd == "seal":
        S4 = importlib.import_module("cb1.sealed4")
        print(json.dumps(S4.create_seal(), indent=1))
    elif a.cmd == "search":
        cmd_search(a.out, mode != "REGISTERED", mode)
    elif a.cmd == "confirm":
        cmd_confirm(a.out, mode != "REGISTERED", a.exploratory, mode)
    elif a.cmd == "transfer":
        cmd_transfer(a.out, mode != "REGISTERED", a.exploratory, mode)
    else:
        cmd_decide(a.out)


if __name__ == "__main__":
    main()
