"""ACRA-2 brain arms (research layer; the production engine file degenbrain/circuits/engine.py is NOT edited).

Declared structural intervention L1 (RESPONSE-D1/D2): (a) `evaluate_partial` integrates the votes bought SO FAR
(the unchanged engine ignores partial non-veto votes, engine.py:252-285); (b) post-settle READOUTS decide memory /
buy / stop at every step of the shared skeleton (the unchanged engine decides the request pre-settle,
engine.py:307); (c) economic INPUT edges carry public features phi into the engine's EXISTING external inputs:
cerebellum (ctx friction_ppm, pre-divided by the engine's x8 gain), dopamine (ctx da_ppm) and amygdala (ctx tax_bps,
pre-divided by the engine's x400 gain). No new node is added.

Genome = {"v", "engine": engine genome (model.validate_genome), "arch": AM-0041 module genes, "inputs": [...],
"readouts": {gate: {"theta", "src": [...]}}, "perception": 1|0}. perception = 0 (arm D_BLIND): no inputs and no phi
readout sources (validator-enforced).

Gene classes (mutation operators; one locus per mutation):
  numeric (E1, E3, E2, D): engine scalar genes, alloc, engine edge weight/decay, input weight, readout theta and source
           weight. Numeric loci never add, remove or re-sign anything; a weight may reach 0 and be re-activated.
  io-structural (E3, E2, D): add / remove / re-sign an input edge or a readout source.
  internal-structural (E2, D): add / remove (non-core) / re-sign an engine edge; AM-0041 module units (mem_window,
           trust + trust_gamma, surprise_reset) switched or re-set (a module and its hyper-parameter = one unit).
AM-0041 module logic is copied from research/auto/AM-0041/cf2/agent.py (validate_arch, _arbitrated_alloc, window /
surprise filters; provenance tested by function-source comparison).
"""
import copy
import hashlib
import json
import random

from degenbrain.circuits import engine as E
from degenbrain.circuits import memory as MEM
from degenbrain.circuits import model as M

from . import env as ENV
from . import step as ST
from .step import Decision, StepPolicy

PPM = M.PPM
VERSION = "cb2-brain-1"
INPUT_NODES = ("cerebellum", "dopamine", "amygdala")
LOCAL_SRC = ("att", "margin", "conf", "unc", "plan", "threat", "enter", "vetoed", "nvotes", "memn", "memret", "bias")
NODE_SRC = M.NODES
PHI = ENV.PHI
GATES = ("stop", "mem", "buy_risk", "buy_awareness", "buy_timing")
THETA_BOUNDS = (-PPM, 3 * PPM)
MAX_INPUTS = 2 * len(PHI)
MAX_SRC = 10
VETOES = ("risk_veto", "threat_veto", "acc_conflict")
EMPTY_MEM = {"n": 0, "mean_ret_ppm": 0, "neff_ppm": 0, "n_own": 0, "n_base": 0, "refs": [], "episodes": []}

# ---- AM-0041 module library (copied verbatim from cf2/agent.py; provenance test)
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


# ---- genome
def _src(s, w, sign):
    return {"s": s, "w": w, "sign": sign}


def _sorted_src(lst):
    return sorted(lst, key=lambda x: x["s"])


def root_genome(perception=True):
    """Common root of E1 / E3 / E2 (perception=True) and D_BLIND (perception=False). Economically responsive:
    every phi feature has a present non-zero input edge (RESPONSE-D3 clarification 1) and readouts read the
    cerebellum / dopamine activations the inputs drive. Magnitudes are declared, small, a-priori."""
    inputs = []
    if perception:
        for f in PHI:
            node = "dopamine" if f in ("tl", "blk") or f.startswith("av_") else "cerebellum"
            inputs.append({"f": f, "node": node, "w": 50_000, "sign": 1})
    ro = {"stop": {"theta": PPM, "src": [_src("enter", PPM, 1), _src("vetoed", PPM, 1)]},
          "mem": {"theta": 500_000, "src": [_src("bias", PPM, 1), _src("dopamine", 100_000, 1)]}}
    for s in ("risk", "awareness", "timing"):
        src = [_src("att", PPM, 1), _src("cerebellum", 100_000, -1)]
        if perception:
            src += [_src("px_" + s, 200_000, -1), _src("bp", 200_000, -1), _src("av_" + s, 100_000, 1)]
        ro["buy_" + s] = {"theta": 250_000 if perception else 200_000, "src": src}
    if perception:
        ro["stop"]["src"].append(_src("bp", 50_000, 1))
        ro["mem"]["src"].append(_src("px_mem", 200_000, -1))
    for g in ro.values():
        g["src"] = _sorted_src(g["src"])
    return {"v": VERSION, "engine": M.default_genome(), "arch": dict(DEFAULT_ARCH),
            "inputs": sorted(inputs, key=lambda x: (x["f"], x["node"])), "readouts": ro,
            "perception": 1 if perception else 0}


def hand_genome():
    """E0 B_HAND: author-written cost-aware wiring at L1 (written once, before any brain probe; disclosed; never
    searched). Buy only when uncertain, discounted by price, budget pressure and observed outages; stop once
    confident or entered; consult memory first unless memory is expensive."""
    g = root_genome(True)
    ro = g["readouts"]
    ro["stop"] = {"theta": 700_000, "src": _sorted_src([_src("enter", PPM, 1), _src("vetoed", PPM, 1),
                                                        _src("conf", 800_000, 1), _src("bp", 300_000, 1)])}
    ro["mem"] = {"theta": 300_000, "src": _sorted_src([_src("bias", PPM, 1), _src("px_mem", 800_000, -1)])}
    for s in ("risk", "awareness", "timing"):
        ro["buy_" + s] = {"theta": 300_000, "src": _sorted_src([
            _src("unc", PPM, 1), _src("px_" + s, 800_000, -1), _src("bp", 600_000, -1),
            _src("av_" + s, 300_000, 1), _src("memn", 300_000, -1)])}
    return g


def validate_brain(g):
    if not isinstance(g, dict) or set(g) != {"v", "engine", "arch", "inputs", "readouts", "perception"}:
        raise ValueError("brain keys")
    if g["v"] != VERSION or g["perception"] not in (0, 1):
        raise ValueError("brain version/perception")
    M.validate_genome(g["engine"])
    validate_arch(g["arch"])
    ins = g["inputs"]
    if not isinstance(ins, list) or len(ins) > MAX_INPUTS:
        raise ValueError("inputs")
    seen = set()
    for e in ins:
        if set(e) != {"f", "node", "w", "sign"} or e["f"] not in PHI or e["node"] not in INPUT_NODES:
            raise ValueError("input shape")
        if type(e["w"]) is not int or not 0 <= e["w"] <= PPM or e["sign"] not in (1, -1):
            raise ValueError("input weight")
        if (e["f"], e["node"]) in seen:
            raise ValueError("duplicate input")
        seen.add((e["f"], e["node"]))
    if ins != sorted(ins, key=lambda x: (x["f"], x["node"])):
        raise ValueError("inputs must be sorted")
    if g["perception"] == 0 and ins:
        raise ValueError("blind genome has inputs")
    allowed = set(LOCAL_SRC) | set(NODE_SRC) | (set(PHI) if g["perception"] else set())
    if set(g["readouts"]) != set(GATES):
        raise ValueError("readout gates")
    for gate, r in g["readouts"].items():
        if set(r) != {"theta", "src"} or type(r["theta"]) is not int or not THETA_BOUNDS[0] <= r["theta"] <= THETA_BOUNDS[1]:
            raise ValueError("readout theta")
        if not isinstance(r["src"], list) or len(r["src"]) > MAX_SRC:
            raise ValueError("readout sources")
        names = [x["s"] for x in r["src"]]
        if names != sorted(set(names)):
            raise ValueError("readout sources sorted/unique")
        for x in r["src"]:
            if set(x) != {"s", "w", "sign"} or x["s"] not in allowed:
                raise ValueError("readout source %r" % (x.get("s"),))
            if type(x["w"]) is not int or not 0 <= x["w"] <= PPM or x["sign"] not in (1, -1):
                raise ValueError("readout weight")
    return True


def ghash(g):
    return hashlib.sha256(json.dumps(g, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---- partial-vote evaluation (the declared L1 change, research layer only)
def consulted(eng):
    return [s for s in M.SPECIALISTS if eng["alloc"][s] >= M.MIN_ALLOC_PPM]


def evaluate_partial(eng, weights, ctx):
    """Legacy contract: when no vote or every consulted vote is present this IS engine.evaluate(eng, weights, ctx)
    (same call, same record). Partial: the engine is evaluated on the PRESENT consulted votes only (allocation of
    absent specialists set to 0, so `consulted` = present and the ensemble combines exactly the bought evidence);
    the record is marked out["partial"] = present. Unbought votes are never passed (they are not in ctx)."""
    votes = ctx.get("votes") or {}
    cons = consulted(eng)
    if not votes or all(s in votes for s in cons):
        return E.evaluate(eng, weights, ctx)
    present = [s for s in cons if s in votes]
    if not present:
        out = E.evaluate(eng, weights, dict(ctx, votes={}))
        out["partial"] = []
        return out
    g = dict(eng)
    g["alloc"] = {s: (eng["alloc"][s] if s in present else 0) for s in M.SPECIALISTS}
    out = E.evaluate(g, weights, dict(ctx, votes={s: votes[s] for s in present}))
    out["partial"] = present
    return out


def _clamp(v, lo=0, hi=PPM):
    return lo if v < lo else hi if v > hi else v


class BrainPolicy(StepPolicy):
    def __init__(self, genome, tag="brain"):
        validate_brain(genome)
        self.g = genome
        self.eng = genome["engine"]
        self.arch = genome["arch"]
        self.w = M.weights_of(self.eng)
        self.name = tag
        self.mem_k = self.eng["mem_k"]

    def start_block(self, scenario):
        self.trust = {s: [0, 0] for s in M.SPECIALISTS}
        self.boundary = -1
        self.prev_act = None
        self.pred = None
        self.last_out = None

    def _inputs(self, phi):
        acc = dict.fromkeys(INPUT_NODES, 0)
        for e in self.g["inputs"]:
            acc[e["node"]] += e["sign"] * e["w"] * phi[e["f"]] // PPM
        return {n: _clamp(v) for n, v in acc.items()}

    def recall(self, st, k):
        store = self.store.ep
        W = self.arch["mem_window"]
        lo = max(st.clock - W if W else -1, self.boundary)
        if lo >= 0:
            store = MEM.Episodic()
            store.eps = [e for e in self.store.ep.eps if e["closed_obs"] > lo]
        return ST.SharedMemory.retrieve(store, st.vec, st.clock, k, base_w_ppm=self.eng["mem_base_w_ppm"])

    def _engine_for_round(self):
        if not self.arch["trust"]:
            return self.eng
        g = dict(self.eng)
        g["alloc"] = _arbitrated_alloc(self.eng["alloc"], self.trust, self.arch["trust_gamma"])
        return g

    def features(self, st, out, mem):
        act = out["act"]
        margin = _clamp(act.get(M.GO, 0) - act.get(M.NOGO, 0), -PPM, PPM)
        f = {n: act.get(n, 0) for n in NODE_SRC}
        f.update(att=out["attention_ppm"], margin=margin, conf=abs(margin), unc=PPM - abs(margin),
                 plan=_clamp(out.get("plan_ppm") or 0), threat=out.get("threat_ppm", 0),
                 enter=PPM if out["action"] == "enter" else 0, vetoed=PPM if out.get("reason") in VETOES else 0,
                 nvotes=len(st.votes) * PPM // 3, memn=PPM if mem.get("n", 0) else 0,
                 memret=_clamp(mem.get("mean_ret_ppm", 0) * 10, -PPM, PPM), bias=PPM)
        if self.g["perception"]:
            f.update(st.phi)
        return f

    def decide(self, st):
        mem = (st.mem or {}).get("summary") or EMPTY_MEM
        x = self._inputs(st.phi) if self.g["perception"] else dict.fromkeys(INPUT_NODES, 0)
        ctx = {"sig": st.sig, "votes": dict(st.votes), "t": st.clock, "tax_bps": x["amygdala"] // 400, "mem": mem,
               "friction_ppm": x["cerebellum"] // 8, "da_ppm": x["dopamine"], "prev_act": self.prev_act}
        eng = self._engine_for_round()
        out = evaluate_partial(eng, self.w, ctx)
        self.prev_act = out["act"]
        self.last_out = out
        self.pred = (mem["mean_ret_ppm"], mem.get("n_own", 0))
        if self.eng["regime"] != "any" and E.regime_of(st.sig) != self.eng["regime"]:
            return Decision("abstain", stop=True, trace="off_regime")
        f = self.features(st, out, mem)
        val = {}
        for gate, r in self.g["readouts"].items():
            val[gate] = sum(x_["sign"] * x_["w"] * f[x_["s"]] // PPM for x_ in r["src"]) - r["theta"]
        buy = {s: (val["buy_" + s] + 1 if val["buy_" + s] >= 0 else 0) for s in ("risk", "awareness", "timing")}
        return Decision(out["action"], stop=val["stop"] >= 0, mem=val["mem"] >= 0, buy=buy)

    def learn(self, st, reward, bought):
        if self.arch["surprise_reset"] and self.pred is not None and self.pred[1] >= 2:
            if (self.pred[0] > 0 and reward < 0) or (self.pred[0] < 0 and reward > 0):
                self.boundary = st.clock
        good = reward > 0
        for s in M.SPECIALISTS:
            v = bought.get(s)
            if isinstance(v, dict):
                self.trust[s][1] += 1
                if (v["score"] >= 55) == good:
                    self.trust[s][0] += 1


# ---- mutation operators
ENGINE_SCALARS = tuple(sorted(M.GENOME_BOUNDS))
ARM_OPS = {"E1": ("numeric",), "E3": ("numeric", "io"), "E2": ("numeric", "io", "internal"),
           "D_BLIND": ("numeric", "io", "internal")}
P_STRUCT = 0.5          # E3 / E2 / D: probability that a mutation is structural (declared)


def _step(rng, v, lo, hi):
    s = int(round(rng.gauss(0, 0.15 * (hi - lo))))
    if s == 0:
        s = rng.choice((-1, 1))
    return min(hi, max(lo, v + s))


def _numeric(g, rng):
    eng = g["engine"]
    loci = [("scalar", k) for k in ENGINE_SCALARS] + [("alloc", None)]
    loci += [("edge_w", i) for i in range(len(eng["edges"]))] + [("edge_decay", i) for i in range(len(eng["edges"]))]
    loci += [("input_w", i) for i in range(len(g["inputs"]))]
    for gate in GATES:
        loci.append(("theta", gate))
        loci += [("src_w", (gate, i)) for i in range(len(g["readouts"][gate]["src"]))]
    kind, k = loci[rng.randrange(len(loci))]
    if kind == "scalar":
        lo, hi = M.GENOME_BOUNDS[k]
        eng[k] = _step(rng, eng[k], lo, hi)
    elif kind == "alloc":
        a, b = rng.sample(list(M.SPECIALISTS), 2)
        amt = rng.randint(1, 200_000)
        amt = min(amt, eng["alloc"][a] - (M.MIN_ALLOC_PPM if a == "risk" else 0))
        if amt <= 0:
            return {"kind": "numeric", "locus": "alloc", "noop": True}
        eng["alloc"][a] -= amt
        eng["alloc"][b] += amt
    elif kind == "edge_w":
        eng["edges"][k]["w"] = _step(rng, eng["edges"][k]["w"], 0, M.WMAX)
    elif kind == "edge_decay":
        eng["edges"][k]["decay"] = _step(rng, eng["edges"][k]["decay"], 0, PPM)
    elif kind == "input_w":
        g["inputs"][k]["w"] = _step(rng, g["inputs"][k]["w"], 0, PPM)
    elif kind == "theta":
        g["readouts"][k]["theta"] = _step(rng, g["readouts"][k]["theta"], *THETA_BOUNDS)
    else:
        gate, i = k
        x = g["readouts"][gate]["src"][i]
        x["w"] = _step(rng, x["w"], 0, PPM)
    return {"kind": "numeric", "locus": kind, "key": str(k)}


def _io(g, rng):
    perception = g["perception"]
    ops = ["src_add", "src_remove", "src_sign"] + (["in_add", "in_remove", "in_sign"] if perception else [])
    op = ops[rng.randrange(len(ops))]
    if op.startswith("in_"):
        ins = g["inputs"]
        if op == "in_add":
            free = [(f, n) for f in PHI for n in INPUT_NODES if not any(e["f"] == f and e["node"] == n for e in ins)]
            if not free or len(ins) >= MAX_INPUTS:
                return None
            f, n = free[rng.randrange(len(free))]
            ins.append({"f": f, "node": n, "w": rng.randint(1, 300_000), "sign": rng.choice((1, -1))})
            ins.sort(key=lambda x: (x["f"], x["node"]))
        elif not ins:
            return None
        elif op == "in_remove":
            ins.pop(rng.randrange(len(ins)))
        else:
            e = ins[rng.randrange(len(ins))]
            e["sign"] = -e["sign"]
        return {"kind": "io", "op": op}
    gate = GATES[rng.randrange(len(GATES))]
    src = g["readouts"][gate]["src"]
    if op == "src_add":
        pool = list(LOCAL_SRC) + list(NODE_SRC) + (list(PHI) if perception else [])
        free = [s for s in pool if not any(x["s"] == s for x in src)]
        if not free or len(src) >= MAX_SRC:
            return None
        src.append(_src(free[rng.randrange(len(free))], rng.randint(1, PPM), rng.choice((1, -1))))
        g["readouts"][gate]["src"] = _sorted_src(src)
    elif not src:
        return None
    elif op == "src_remove":
        src.pop(rng.randrange(len(src)))
    else:
        x = src[rng.randrange(len(src))]
        x["sign"] = -x["sign"]
    return {"kind": "io", "op": op, "gate": gate}


def _internal(g, rng):
    eng, arch = g["engine"], g["arch"]
    op = ("edge_add", "edge_remove", "edge_sign", "module")[rng.randrange(4)]
    keys = {M.ekey(e["src"], e["dst"]) for e in eng["edges"]}
    if op == "edge_add":
        free = [(s, d) for s in M.NODES for d in M.NODES if d != "dopamine" and M.ekey(s, d) not in keys]
        if not free or len(eng["edges"]) >= M.MAX_EDGES:
            return None
        s, d = free[rng.randrange(len(free))]
        eng["edges"].append({"src": s, "dst": d, "w": rng.randint(1, 500_000), "sign": rng.choice((1, -1)),
                             "decay": 100_000})
        eng["edges"].sort(key=lambda e: M.ekey(e["src"], e["dst"]))
        return {"kind": "internal", "op": op, "edge": M.ekey(s, d)}
    if op == "edge_remove":
        rem = [i for i, e in enumerate(eng["edges"]) if M.ekey(e["src"], e["dst"]) not in M.CORE_EDGES]
        if not rem or len(eng["edges"]) <= 1:
            return None
        e = eng["edges"].pop(rem[rng.randrange(len(rem))])
        return {"kind": "internal", "op": op, "edge": M.ekey(e["src"], e["dst"])}
    if op == "edge_sign":
        e = eng["edges"][rng.randrange(len(eng["edges"]))]
        e["sign"] = -e["sign"]
        return {"kind": "internal", "op": op, "edge": M.ekey(e["src"], e["dst"])}
    unit = ("mem_window", "trust", "surprise_reset")[rng.randrange(3)]
    if unit == "mem_window":
        arch["mem_window"] = rng.choice([w for w in ARCH_WINDOWS if w != arch["mem_window"]])
    elif unit == "trust":
        if arch["trust"] and rng.random() < 0.5:
            arch["trust_gamma"] = rng.choice([x for x in range(1, 5) if x != arch["trust_gamma"]])
        else:
            arch["trust"] = 1 - arch["trust"]
    else:
        arch["surprise_reset"] = 1 - arch["surprise_reset"]
    return {"kind": "internal", "op": "module", "unit": unit}


def mutate(g, key, arm):
    """One mutation of `g` for `arm` (E1 / E3 / E2 / D_BLIND). Returns (child, record) or (None, record) when the
    drawn operator is infeasible; children are validated."""
    ops = ARM_OPS[arm]
    rng = random.Random("cb2:mut:%s" % key)
    child = copy.deepcopy(g)
    for _ in range(8):
        structural = [o for o in ops if o != "numeric"]
        if structural and rng.random() < P_STRUCT:
            o = structural[rng.randrange(len(structural))]
            rec = _io(child, rng) if o == "io" else _internal(child, rng)
        else:
            rec = _numeric(child, rng)
            if rec.get("noop"):
                rec = None
        if rec is not None:
            try:
                validate_brain(child)
            except ValueError:
                child = copy.deepcopy(g)
                continue
            return child, rec
        child = copy.deepcopy(g)
    return None, {"kind": "infeasible"}


def random_genome(key, arm="E2"):
    """RANDOM arm: a random walk of 1..12 mutations from the root over the full E2 space (declared sampler)."""
    rng = random.Random("cb2:rand:%s" % key)
    g = root_genome(arm != "D_BLIND")
    for i in range(rng.randint(1, 12)):
        c, _ = mutate(g, "%s|%d" % (key, i), arm)
        if c is not None:
            g = c
    return g


# ---- attribution helpers
def struct_diff(parent, child):
    """Structural differences (io + internal units), never numeric ones."""
    d = []
    pe = {M.ekey(e["src"], e["dst"]): e for e in parent["engine"]["edges"]}
    ce = {M.ekey(e["src"], e["dst"]): e for e in child["engine"]["edges"]}
    d += [("edge_added", k) for k in sorted(set(ce) - set(pe))]
    d += [("edge_removed", k) for k in sorted(set(pe) - set(ce))]
    d += [("edge_sign", k) for k in sorted(set(pe) & set(ce)) if pe[k]["sign"] != ce[k]["sign"]]
    pa, ca = parent["arch"], child["arch"]
    if pa["mem_window"] != ca["mem_window"]:
        d.append(("module", "mem_window"))
    if pa["trust"] != ca["trust"] or (ca["trust"] and pa["trust_gamma"] != ca["trust_gamma"]):
        d.append(("module", "trust"))
    if pa["surprise_reset"] != ca["surprise_reset"]:
        d.append(("module", "surprise_reset"))
    pi = {(e["f"], e["node"]): e for e in parent["inputs"]}
    ci = {(e["f"], e["node"]): e for e in child["inputs"]}
    d += [("input_added", k) for k in sorted(set(ci) - set(pi))]
    d += [("input_removed", k) for k in sorted(set(pi) - set(ci))]
    d += [("input_sign", k) for k in sorted(set(pi) & set(ci)) if pi[k]["sign"] != ci[k]["sign"]]
    for gate in GATES:
        ps = {x["s"]: x for x in parent["readouts"][gate]["src"]}
        cs = {x["s"]: x for x in child["readouts"][gate]["src"]}
        d += [("src_added", (gate, s)) for s in sorted(set(cs) - set(ps))]
        d += [("src_removed", (gate, s)) for s in sorted(set(ps) - set(cs))]
        d += [("src_sign", (gate, s)) for s in sorted(set(ps) & set(cs)) if ps[s]["sign"] != cs[s]["sign"]]
    return d
