"""Engine-driven single-observation counterfactual interventions (R3 overlay file; DRAFT).

The fixture-host version (braincore.intervene) drives the circuit layer through the E6 stand-in host. This module drives
the AUTHENTIC exported engine with the null model port: degenbrain/brain.py `Engine(cfg, risk, store, mode,
inference=None)` with its shadow circuit layer (DEGEN_CIRCUITS=shadow), over a synthetic observation list, with the
fixed control schedule of braincore.engine_run (configuration "fast" by default).

Procedure for one decision (candidate c, observation index k):
  1. Baseline pass. The engine runs over the whole list with the R2 EvalRecorder; every decision record of the circuit
     hash chain gets its R2 trace (braincore.trace) and the index of the observation that produced it.
  2. Forward pass. A second engine runs to observation k (process + scheduled controls of every earlier index). Its
     full state (engine, books, ledger, tournament, quality tracker, shadow circuit layer, in-memory sqlite store) is the
     SOURCE of every arm: each arm processes observation k on its own deep copy (sqlite copied with the backup API).
  3. Arms. The reference arm changes nothing. Each other arm changes ONE mechanism, either inside the target candidate's
     decision call only (scope 'target': an instance wrapper of the copy's CircuitLayer._decide) or for the processing of
     observation k only (scope 'observation': a scoped replacement of one module function, or one engine attribute).
  4. Record per arm: the engine step record (all stages of Engine.process in order: quality, intake, exits, halts,
     entries, the target circuit decision's R2 trace stages, the other circuit decisions of the step, generation,
     ledger, state hashes), the verdict of the target decision, and a stage-level diff against the reference arm with the
     first divergent stage.
  5. Checks (A1-A3 of docs/INTERVENTIONS.md section 6): the reference arm reproduces the baseline trace AND the state
     hashes of the forward engine after it processes observation k unmodified; the source state is unchanged after all
     arms (no leak); every arm leaves the stages upstream of its seam unchanged, scoped arms leave the other circuit
     decisions unchanged, and the applied input change is exactly the declared one.

Tree independence. This file imports nothing from `degenbrain` at module level. `Tree()` imports the modules of the
source tree that is first on sys.path and loads the overlay helpers (engine_run, engine_cfg, record, trace, cfdiff) by
file path next to this file, bound to that tree's `degenbrain.circuits`. The private-vs-public acceptance check runs
this same file against both trees.

No algorithm source is edited. Seams: data (genome, learned weights, an engine attribute), the diagnostic `relax`
argument of circuits.engine.evaluate, the authentic memory retrieval with k=0, and scoped replacements of one module
function (restored in a finally block): circuits.engine.threat (post-processing its authentic output), the module
attributes brain.risk_gate, brain.region_ok, circuits.runtime.risk_gate, epoch.selection_epoch,
evolution.judge_elimination, and the engine's quality tracker's `observe` (instance attribute of the copy).
"""
import copy
import hashlib
import importlib
import importlib.util
import json
import os
import random
import sqlite3
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY = "degenbrain._r3overlay"
CONFIG = "fast"
UPSTREAM = ("quality", "intake", "exits", "halts", "entries")
TAIL = ("circuit_others", "generation", "ledger", "state")
STRATA = ("ACCEPTED", "INHIBITED/threat_veto", "INHIBITED/nogo", "INHIBITED/acc_conflict", "INHIBITED/risk_veto",
          "REJECTED")
ABSENT = {"outcome": "ABSENT", "action": None, "reason": "target decision not reached", "stage": None}


def canon_json(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha_json(x):
    return hashlib.sha256(canon_json(x).encode()).hexdigest()


def load_overlay(name):
    """Load braincore/<name>.py by path as degenbrain._r3overlay.<name> (its `..circuits` = the tree's circuits)."""
    full = "%s.%s" % (OVERLAY, name)
    m = sys.modules.get(full)
    if m is None:
        spec = importlib.util.spec_from_file_location(full, os.path.join(HERE, name + ".py"))
        m = importlib.util.module_from_spec(spec)
        sys.modules[full] = m
        spec.loader.exec_module(m)
    return m


class Tree:
    """The modules of ONE source tree (the `degenbrain` package found first on sys.path)."""

    def __init__(self, public=True):
        imp = importlib.import_module
        self.public = public
        for name in ("brain", "quality", "papersim_version", "store", "paper", "signals", "epoch", "evolution"):
            setattr(self, name, imp("degenbrain." + name))
        self.E = imp("degenbrain.circuits.engine")
        self.runtime = imp("degenbrain.circuits.runtime")
        self.model = imp("degenbrain.circuits.model")
        self.evolve = imp("degenbrain.circuits.evolve")
        config = imp("degenbrain.config")
        self.er, self.ec = load_overlay("engine_run"), load_overlay("engine_cfg")
        self.trace, self.record, self.cfdiff = load_overlay("trace"), load_overlay("record"), load_overlay("cfdiff")
        self.cfg_factory = self.ec.EngineConfig if public else config.Config
        self.mods = {"brain": self.brain, "quality": self.quality, "papersim_version": self.papersim_version,
                     "store": self.store, "load_risk": config.load_risk}
        self.stages = UPSTREAM + tuple("circuit:" + s for s in self.cfdiff.STAGES) + TAIL


# ---------------------------------------------------------------------------------------------- engine stepping
class EngineStepper:
    """One Engine over a fixed observation list: process(i) then the controls scheduled after i (engine_run order)."""

    def __init__(self, T, obs, config=CONFIG, overrides=None):
        self.T, self.obs, self.config = T, obs, config
        self.eng = T.er.make_engine(T.mods, T.cfg_factory, T.ec.FAST, config, overrides)
        self.sched = T.er.schedule(len(obs), config)
        self.i = 0
        self._o = None

    def process(self):
        self._o = self.T.er.feed_one(self.eng, self.obs, self.i)

    def controls(self):
        self.T.er.apply_controls(self.T.mods, self.eng, self.sched, self.i, self._o)
        self.i += 1

    def step(self):
        self.process()
        self.controls()

    def run_to(self, k):
        while self.i < k:
            self.step()


def snapshot_engine(eng):
    """Independent deep copy of a whole Engine. Every sqlite connection (the Store, and the circuit store, which shares
    it when a Store exists) is copied with the backup API and every lock is replaced by a new RLock.
    Not copied (functions are shared by deepcopy): the shadow layer's `emit` callback, a lambda that forwards to the
    ORIGINAL engine's _event, which does nothing while no emit callback is configured (always the case here)."""
    memo = {}
    holders = [eng.store]
    if eng.circuits is not None:
        holders.append(eng.circuits.layer.cs)
    for h in holders:
        if h is None:
            continue
        if id(h.db) not in memo:
            new = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
            new.row_factory = h.db.row_factory
            h.db.backup(new)
            memo[id(h.db)] = new
        if id(h.lock) not in memo:
            memo[id(h.lock)] = threading.RLock()
    return copy.deepcopy(eng, memo)


def circuit_digest(eng):
    lay = eng.circuits.layer if eng.circuits is not None else None
    if lay is None:
        return None
    cands = [[c.id, c.ghash, c.status, sorted(c.weights.items()), c.decisions, c.entered, c.abstained,
              sorted(c.book.positions), sorted(c.cf_book.positions), sorted(c.act.items()), c.da_ppm, c.friction_ppm,
              c.updates] for c in (lay.cands[i] for i in lay.order)]
    return sha_json({"head": lay.circuit_hash(), "n": lay.chain.n, "gen": lay.gen, "rgen": lay.rgen, "t": lay.t,
                     "obs_id": lay.obs_id, "cands": cands, "mem": len(getattr(lay.mem, "episodes", ()) or ()),
                     "errors": lay.errors, "disabled": lay.disabled})


def engine_state(T, eng):
    """Hashes of the engine state: hashes(), ledger head, lineage_hash(), sha256 of the canonical state() JSON, the
    engine_run summary hash (adds stored ledger rows and counters) and a digest of the shadow circuit layer."""
    s = T.er.summary(eng)
    c = circuit_digest(eng)
    return {"hashes": s["hashes"], "ledger_head": s["ledger_head"], "lineage_hash": s["lineage_hash"],
            "state_sha256": s["state_sha256"], "run_sha256": s["run_sha256"], "circuit_sha256": c,
            "engine_state_sha256": sha_json([s["run_sha256"], c])}


# ---------------------------------------------------------------------------------------------- baseline pass
def baseline(T, obs, config=CONFIG):
    """Full run with the R2 recorder. Returns traces (chain order), step_of_seq, ordinal_of_seq and the final state."""
    st = EngineStepper(T, obs, config)
    rec = T.record.EvalRecorder()
    ends = []
    with rec:
        for _ in range(len(obs)):
            st.process()
            ends.append(st.eng.circuits.layer.chain.n)
            st.controls()
    traces = T.trace.build_traces(st.eng.circuits.layer, rec)
    step_of, ordinal, seen = {}, {}, {}
    j = 0
    for t in traces:
        while ends[j] <= t["seq"]:
            j += 1
        step_of[t["seq"]] = j
        key = (j, t["candidate"])
        ordinal[t["seq"]] = seen.get(key, 0)
        seen[key] = ordinal[t["seq"]] + 1
    return {"traces": traces, "step_of_seq": step_of, "ordinal_of_seq": ordinal,
            "final": engine_state(T, st.eng), "observations": len(obs)}


def stratum_of(tr, T):
    o = tr["outcome"]
    return o if o != "INHIBITED" else "INHIBITED/" + T.trace.base_reason(tr["reason"])


def sample(T, traces, k, rng_key):
    """Stratified sample: per stratum, random.Random('<rng_key>:<stratum>').sample of min(k, n) decisions out of the
    stratum's decisions in chain order; returns {stratum: [trace, ...]} (chain order) and the stratum sizes."""
    pools = {s: [] for s in STRATA}
    for t in traces:
        s = stratum_of(t, T)
        if s in pools:
            pools[s].append(t)
    out = {}
    for s in STRATA:
        pool = pools[s]
        rng = random.Random("%s:%s" % (rng_key, s))
        idx = sorted(rng.sample(range(len(pool)), min(k, len(pool))))
        out[s] = [pool[i] for i in idx]
    return out, {s: len(pools[s]) for s in STRATA}


# ---------------------------------------------------------------------------------------------- interventions
class EIV:
    """One single-mechanism change for the engine harness.
    scope 'target': applied only inside the target candidate's decision call; 'observation': applied while the engine
    processes observation k. entry: the first stage (Tree.stages) the seam can reach; every earlier stage must stay
    unchanged. declared: the keys the 'applied' record may contain."""

    def __init__(self, name, mechanism, seam, entry, scope="target", genome=None, weights=None, relax=(),
                 threat=None, mem_k=None, swap=False, call_patch=None, obs_patch=None, quality=None, attr=None,
                 declared=(), note="", control=None):
        self.name, self.mechanism, self.seam, self.entry, self.scope = name, mechanism, seam, entry, scope
        self._genome, self._weights, self.relax, self._threat = genome, weights, tuple(relax), threat
        self.mem_k, self.swap, self.call_patch, self.obs_patch = mem_k, swap, call_patch, obs_patch
        self.quality, self.attr, self.declared, self.note, self.control = quality, attr, set(declared), note, control

    def describe(self):
        d = {"name": self.name, "mechanism": self.mechanism, "seam": self.seam, "scope": self.scope,
             "entry_stage": self.entry, "note": self.note}
        if self.control:
            d["control"] = self.control
        return d


def _set(**kv):
    def f(g, T):
        g = copy.deepcopy(g)
        g.update(kv)
        return g
    return f


def _route_all(g, T):
    g = copy.deepcopy(g)
    g["top_k"] = len(T.model.CHANNELS)
    return g


def _go_x2(w, g, T):
    M = T.model
    w = dict(w)
    for e in g["edges"]:
        if e["dst"] == M.GO and e["sign"] > 0 and e["src"] != M.GO:
            k = M.ekey(e["src"], e["dst"])
            w[k] = min(M.WMAX, 2 * w.get(k, e["w"]))
    return w


def _acc_zero(w, g, T):
    M = T.model
    w = dict(w)
    for e in g["edges"]:
        if e["src"] == "acc" and e["dst"] in (M.GO, M.NOGO):
            w[M.ekey(e["src"], e["dst"])] = 0
    return w


def _clamp_all(thr, seen):
    return {k: 0 for k in seen}


def _clamp_top(thr, seen):
    if not any(seen.values()):
        return dict(seen)
    top = sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return dict(seen, **{top: 0})


def _no_violations(orig, cnt):
    def risk_gate(*a, **k):
        v = orig(*a, **k)
        cnt["calls"] += 1
        if v:
            cnt["effective"] += 1
        return []
    return risk_gate


def _region_pass(orig, cnt):
    def region_ok(*a, **k):
        r = orig(*a, **k)
        cnt["calls"] += 1
        if not r:
            cnt["effective"] += 1
        return True
    return region_ok


def _all_history(orig, cnt):
    def selection_epoch(engine):
        r = orig(engine)
        cnt["calls"] += 1
        if r is not None:
            cnt["effective"] += 1
        return None
    return selection_epoch


def _no_elimination(orig, cnt):
    def judge_elimination(al, stats, min_trades, t_crit):
        victim, det = orig(al, stats, min_trades, t_crit)
        cnt["calls"] += 1
        if victim:
            cnt["effective"] += 1
        return orig(al, stats, min_trades, float("inf"))
    return judge_elimination


def _force_invalid(T, verdict):
    return T.quality.Verdict("intervention_forced_invalid")


C_ENTRY = "circuit:plan"          # the first stage circuits.engine.evaluate computes (signals are its inputs)
IDENTITY = EIV("identity", "none", "reference arm: no change", None, declared=())

INTERVENTIONS = (
    EIV("identity_repeat", "none (control)", "a second identity arm from a fresh copy of the same snapshot; must "
        "equal the reference arm field for field", None, control="identity"),
    EIV("placebo_unread_genome_key", "none (control)", "genome['r3_placebo_unread'] := 1 for the target call: a "
        "genome key that circuits.engine.evaluate and the runtime never read", C_ENTRY,
        genome=_set(r3_placebo_unread=1), declared=("genome",), control="placebo"),
    EIV("attention_route_all", "attention / signal routing", "genome['top_k'] := len(circuits.model.CHANNELS) "
        "(circuits.engine.route: thalamic top-k routing passes every salient channel)", C_ENTRY, genome=_route_all,
        declared=("genome",)),
    EIV("attention_floor_off", "attention / signal routing", "evaluate(relax={'attention'}): the no_attention gate "
        "(genome['req_floor_ppm']) is skipped", C_ENTRY, relax=("attention",), declared=("relax",)),
    EIV("memory_ablate", "memory retrieval (hippocampus)", "memory.Episodic.retrieve(..., k=0) replaces the retrieval "
        "passed to CircuitLayer._decide (no episodes => hippocampal drive 0)", C_ENTRY, mem_k=0,
        declared=("mem_k",)),
    EIV("nogo_gate_off", "inhibition: Go/No-Go decision rule", "evaluate(relax={'margin'}): the 'nogo' gate "
        "(genome['go_margin_ppm'], ['go_floor_ppm']) is skipped", C_ENTRY, relax=("margin",), declared=("relax",)),
    EIV("nogo_bias_zero", "inhibition: tonic No-Go drive", "genome['nogo_bias_ppm'] := 0 (external drive of "
        "basal_ganglia_nogo in settle)", C_ENTRY, genome=_set(nogo_bias_ppm=0), declared=("genome",)),
    EIV("threat_veto_off", "inhibition: amygdala absolute veto", "evaluate(relax={'threat'}): the threat_veto gate "
        "(genome['veto_ppm']) is skipped; threat still drives No-Go through its edges", C_ENTRY, relax=("threat",),
        declared=("relax",)),
    EIV("amygdala_clamp_all", "threat (amygdala) components", "scoped wrapper of circuits.engine.threat: every routed "
        "component := 0 (threat_ppm 0)", C_ENTRY, threat=_clamp_all, declared=("threat_wrapper",)),
    EIV("amygdala_clamp_top", "threat (amygdala) components", "scoped wrapper of circuits.engine.threat: the largest "
        "routed component := 0, noisy-or recomputed with circuits.engine._noisy_or", C_ENTRY, threat=_clamp_top,
        declared=("threat_wrapper",)),
    EIV("acc_veto_off", "conflict (ACC)", "evaluate(relax={'acc'}): the acc_conflict gate (genome['acc_abstain_ppm']) "
        "is skipped", C_ENTRY, relax=("acc",), declared=("relax",)),
    EIV("acc_edges_zero", "conflict (ACC)", "learned weights acc>basal_ganglia_go and acc>basal_ganglia_nogo := 0",
        C_ENTRY, weights=_acc_zero, declared=("weights",)),
    EIV("go_pathway_x2", "Go pathway weight", "learned weights of the excitatory edges into basal_ganglia_go x2, "
        "clipped to circuits.model.WMAX", C_ENTRY, weights=_go_x2, declared=("weights",)),
    EIV("plasticity_reset", "learning (dopamine RPE plasticity)", "learned weights := the genome's initial weights "
        "(circuits.model.weights_of)", C_ENTRY, weights=lambda w, g, T: T.model.weights_of(g),
        declared=("weights",)),
    EIV("selection_swap", "evolution / selection (circuit candidates)", "genome and learned weights of another "
        "candidate at the snapshot: the frozen control c0 for an evolved target; the newest alive evolved candidate for "
        "a c0 target", C_ENTRY, swap=True, declared=("genome", "genome_edges_changed", "weights", "swapped_from",
                                                     "skipped"),
        note="memory, book and activation state stay the target's own"),
    EIV("circuit_risk_gate_off", "paper risk gate (circuit execution stage)", "scoped replacement of "
        "circuits.runtime.risk_gate (the name CircuitLayer._decide calls) by a function that calls the authentic gate "
        "and returns no violations, for the target call only", "circuit:execution",
        call_patch=("runtime", "risk_gate", _no_violations), declared=("call_patch",)),
    EIV("risk_gate_off", "paper risk gate (engine compositions)", "scoped replacement of brain.risk_gate (the name "
        "Engine._entries and Engine._model_apply call) by a function that calls the authentic gate and returns no "
        "violations, while observation k is processed", "entries", scope="observation",
        obs_patch=("brain", "risk_gate", _no_violations), declared=("obs_patch",)),
    EIV("region_gate_off", "signals: new-region entry filters", "scoped replacement of brain.region_ok (the name "
        "Engine._entries calls for every unlocked region) by a function that calls the authentic filter and returns "
        "True", "entries", scope="observation", obs_patch=("brain", "region_ok", _region_pass),
        declared=("obs_patch",)),
    EIV("quality_force_quarantine", "data quality: validator verdict / quarantine", "instance wrapper of the copy's "
        "Engine.quality.observe: the authentic Tracker.observe runs (its per-token state is updated as usual) and "
        "the verdict returned to Engine.process is replaced by quality.Verdict('intervention_forced_invalid'); it "
        "acts only where validator v1 is enforced (observation id > the quality epoch)", "quality",
        scope="observation", quality=_force_invalid, declared=("quality",)),
    EIV("selection_all_history", "epoch: clean-era selection rule", "scoped replacement of epoch.selection_epoch (read "
        "by Engine.sel_stats) by a function returning None: selection uses the all-history statistics instead of the "
        "clean-era ones, while observation k is processed", "generation", scope="observation",
        obs_patch=("epoch", "selection_epoch", _all_history), declared=("obs_patch",)),
    EIV("elimination_rule_off", "tournament elimination evidence rule", "scoped replacement of "
        "evolution.judge_elimination (called by Engine.run_generation) by the authentic function with t_crit = +inf "
        "(no elimination can pass the Welch test), while observation k is processed", "generation",
        scope="observation", obs_patch=("evolution", "judge_elimination", _no_elimination), declared=("obs_patch",)),
)
BY_NAME = {iv.name: iv for iv in INTERVENTIONS}

NO_SEAM = (
    ("ACC conflict activation", "computed inside circuits.engine.evaluate from the vote spread and memory polarity; no "
     "parameter clamps it. acc_veto_off and acc_edges_zero act on its gate and its outgoing edges."),
    ("specialist votes / risk veto", "inputs, not mechanisms; with the null model port the engine records no votes, so "
     "every engine-driven circuit decision is sensory-only and INHIBITED/risk_veto cannot occur."),
    ("cerebellum and dopamine drives", "learned per-candidate state (friction_ppm, da_ppm) read from the candidate; "
     "not intervened on."),
    ("quality validator enforcement switch", "quality.enforced is shared by Engine.process and epoch.is_clean (clean "
     "accounting); replacing it would change two mechanisms at once. Only the verdict seam is used."),
    ("composition awareness/timing/risk filters", "inline comparisons inside Engine._entries (no function, no "
     "parameter besides the strategies' own params, which are tournament state)."),
    ("research generations, performance generations, tournament mutation", "they act across observations; a "
     "single-observation intervention can only change the generation that happens at observation k "
     "(elimination_rule_off, selection_all_history)."),
    ("evidence_rule.py (R1 research evidence rule)", "not called by brain.Engine."),
    ("hosted-model path", "inert with the null model port (inference=None)."),
)


class _Patch:
    """Replace attribute `attr` of T.<mod> by factory(orig, counter) inside the block (restored in finally)."""

    def __init__(self, T, spec, cnt):
        self.mod = getattr(T, spec[0])
        self.attr, self.factory, self.cnt = spec[1], spec[2], cnt
        self.orig = None

    def __enter__(self):
        self.orig = getattr(self.mod, self.attr)
        setattr(self.mod, self.attr, self.factory(self.orig, self.cnt))
        return self

    def __exit__(self, *exc):
        setattr(self.mod, self.attr, self.orig)
        return False


class _Null:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Scope:
    """Replace circuits.engine.evaluate (relax + capture) and optionally circuits.engine.threat for one call."""

    def __init__(self, T, relax=(), threat=None, capture=None):
        self.T, self.relax, self.threat_fn, self.capture = T, tuple(relax), threat, capture
        self._ev = self._th = None

    def __enter__(self):
        E = self.T.E
        self._ev, self._th = E.evaluate, E.threat
        orig_ev, orig_th, relax, cap, tf = self._ev, self._th, self.relax, self.capture, self.threat_fn

        def evaluate(genome, weights, ctx, legacy=False, rel=()):
            out = orig_ev(genome, weights, ctx, legacy, tuple(rel) + relax)
            if cap is not None:
                cap.append({"genome": copy.deepcopy(genome), "weights": dict(weights), "ctx": copy.deepcopy(ctx)})
            return out
        E.evaluate = evaluate
        if tf is not None:
            def threat(sig, tax_bps, passed):
                thr, seen = orig_th(sig, tax_bps, passed)
                seen = tf(thr, seen)
                return E._noisy_or(sorted(seen.values())), seen
            E.threat = threat
        return self

    def __exit__(self, *exc):
        self.T.E.evaluate, self.T.E.threat = self._ev, self._th
        return False


def _swap_source(T, layer, target_id):
    if target_id != T.evolve.FROZEN_ID:
        return layer.cands[T.evolve.FROZEN_ID]
    alive = [c for c in layer.alive() if c.id != T.evolve.FROZEN_ID]
    return alive[-1] if alive else None


def _input_diff(g0, w0, g, w):
    d = {}
    gk = sorted(k for k in set(g0) | set(g) if k != "edges" and g0.get(k) != g.get(k))
    if gk:
        d["genome"] = {k: [g0.get(k), g.get(k)] for k in gk}
    if g0.get("edges") != g.get("edges"):
        d["genome_edges_changed"] = True
    wk = sorted(k for k in set(w0) | set(w) if w0.get(k) != w.get(k))
    if wk:
        d["weights"] = {k: [w0.get(k), w.get(k)] for k in wk}
    return d


def _ledger_entry(e):
    return {"seq": e["seq"], "type": e["type"], "label": e["label"], "ts": e["ts"], "body": e["body"]}


def run_arm(T, src, obs, k, target, iv):
    """Process observation k on a fresh copy of the engine `src` with intervention `iv`.
    target = (candidate id, ordinal of that candidate's decision within the step). Returns the arm record."""
    eng = snapshot_engine(src)
    lay = eng.circuits.layer
    led0, q0 = len(eng.ledger.entries), eng.quarantined_n
    cnt = {"calls": 0, "effective": 0}
    applied = {}
    got, others, seen, qv = {}, [], {"n": 0}, {}
    orig_decide = lay._decide
    orig_observe = eng.quality.observe
    o_id = k + 1

    def observe(o):
        v = orig_observe(o)
        if iv.quality is not None:
            cnt["calls"] += 1
            if T.quality.enforced(eng.quality_epoch, o.get("id")) and v.valid:
                cnt["effective"] += 1
            v = iv.quality(T, v)
            applied["quality"] = v.reason
        qv["v"] = v
        return v

    def decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime="any", sensory=False):
        hit = c.id == target[0] and seen["n"] == target[1]
        if c.id == target[0]:
            seen["n"] += 1
        if not hit:
            n0 = lay.chain.n
            orig_decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime, sensory)
            row = lay.cs.chain_row(n0)
            others.append({"seq": n0, "candidate": c.id, "body_sha256": None if row is None else
                           sha_json(json.loads(row["body"]))})
            return
        g0, w0 = c.genome, c.weights
        g, w = g0, w0
        if iv.swap:
            s = _swap_source(T, lay, c.id)
            if s is None:
                applied["skipped"] = "no evolved candidate alive at the snapshot"
            else:
                g, w = s.genome, dict(s.weights)
                applied["swapped_from"] = s.id
        if iv._genome is not None:
            g = iv._genome(g0, T)
        if iv._weights is not None:
            w = iv._weights(w0, g0, T)
        if iv.mem_k is not None:
            retr = lay.mem.retrieve(vec, apply_obs, lay.t, iv.mem_k, cand=c.id, base_w_ppm=g0["mem_base_w_ppm"])
            applied["mem_k"] = iv.mem_k
        applied.update(_input_diff(g0, w0, g, w))
        if iv.relax:
            applied["relax"] = list(iv.relax)
        if iv._threat is not None:
            applied["threat_wrapper"] = iv.name
        if iv.call_patch is not None:
            applied["call_patch"] = "%s.%s" % (iv.call_patch[0], iv.call_patch[1])
        cap = []
        n0 = lay.chain.n
        c.genome, c.weights = g, w
        try:
            with _Scope(T, iv.relax, iv._threat, cap):
                with (_Patch(T, iv.call_patch, cnt) if iv.call_patch is not None else _Null()):
                    orig_decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime, sensory)
        finally:
            c.genome, c.weights = g0, w0
        body = json.loads(lay.cs.chain_row(n0)["body"])["body"]
        call = cap[0]
        with _Scope(T, iv.relax, iv._threat):
            tr = T.trace.explain(call["genome"], call["weights"], call["ctx"], body, c.id, rec["token"], n0)
        if iv.relax:
            tr["why"] += (" [intervention: evaluate() gate(s) %s skipped, so a threshold comparison quoted above may "
                          "not have been applied]" % "/".join(iv.relax))
        got.update(trace=tr, seq=n0)
        if iv.scope == "target" and iv.call_patch is None:     # a target-scoped data/relax/wrapper seam: reached once
            cnt["calls"] += 1
            cnt["effective"] += 1 if applied and "skipped" not in applied else 0

    lay._decide = decide
    eng.quality.observe = observe
    if iv.obs_patch is not None:
        applied["obs_patch"] = "%s.%s" % (iv.obs_patch[0], iv.obs_patch[1])
    try:
        with (_Patch(T, iv.obs_patch, cnt) if iv.obs_patch is not None else _Null()):
            o = T.er.feed_one(eng, obs, k)
    finally:
        del lay._decide
        del eng.quality.observe
    new = [_ledger_entry(e) for e in eng.ledger.entries[led0:]]
    tok = o["token"]
    ts_ = eng.tokens.get(tok)
    v = qv.get("v")
    step = {
        "quality": {"enforced": bool(T.quality.enforced(eng.quality_epoch, o_id)),
                    "verdict": None if v is None else {"valid": v.valid, "reason": v.reason, "flags": list(v.flags)},
                    "quarantined": eng.quarantined_n - q0},
        "intake": {"obs_n": eng.obs_n, "token": tok, "kind": o["kind"],
                   "token_state": None if ts_ is None else
                   {"trades": ts_.trades, "graduated": ts_.graduated, "recent": list(ts_.recent),
                    "reserves": [str(x) for x in (eng.reserves.get(tok) or ())]}},
        "exits": [e for e in new if e["type"] == "fill" and e["body"].get("side") == "sell"],
        "halts": [e for e in new if e["type"] == "halt"],
        "entries": [e for e in new if e["type"] == "decision" or (e["type"] == "fill" and
                                                                  e["body"].get("side") == "buy")],
        "circuit": got.get("trace"),
        "circuit_others": others,
        "generation": {"ledger": [e for e in new if e["type"] in ("generation", "elimination", "birth",
                                                                   "region_birth")],
                       "circuit_gen": lay.gen, "circuit_rgen": lay.rgen},
        "ledger": {"head": eng.ledger.head, "len": len(eng.ledger.hashes),
                   "other_types": [e["type"] for e in new if e["type"] not in (
                       "fill", "halt", "decision", "generation", "elimination", "birth", "region_birth")]},
        "state": engine_state(T, eng),
    }
    tr = got.get("trace")
    return {"intervention": iv.describe(), "applied": applied, "seam": dict(cnt), "target_found": tr is not None,
            "seq": got.get("seq"), "verdict": T.cfdiff.verdict(tr) if tr is not None else dict(ABSENT),
            "step": step}


# ---------------------------------------------------------------------------------------------- diff and checks
def _stage_key(T, path):
    top = path.split(".", 1)[0]
    if top == "circuit":
        sub = path[len("circuit."):] if path.startswith("circuit.") else ""
        return "circuit:" + (T.cfdiff._stage_of_path(sub) if sub else "verdict")
    return top


def diff_steps(T, base, alt):
    fb = T.cfdiff._flat({k: v for k, v in base.items()})
    fa = T.cfdiff._flat({k: v for k, v in alt.items()})
    for f in (fb, fa):                 # a missing target trace (None) is compared as a missing value per field
        if f.get("circuit", 0) is None:
            del f["circuit"]
    order = {s: i for i, s in enumerate(T.stages)}
    changed = []
    for key in sorted(set(fb) | set(fa)):
        if key in ("circuit.seq", "circuit.why"):
            continue
        if fb.get(key) != fa.get(key):
            changed.append({"field": key, "stage": _stage_key(T, key), "baseline": fb.get(key),
                            "intervened": fa.get(key)})
    changed.sort(key=lambda d: (order[d["stage"]], d["field"]))
    stages = sorted({d["stage"] for d in changed}, key=lambda s: order[s])
    return {"changed_fields": changed, "changed_stages": stages, "first_divergent_stage": stages[0] if stages else None}


def _margin(tr):
    return None if tr is None else tr["go_nogo"]["margin_ppm"]


def compare(T, ref, arm, iv):
    d = diff_steps(T, ref["step"], arm["step"])
    v0, v1 = ref["verdict"], arm["verdict"]
    order = {s: i for i, s in enumerate(T.stages)}
    fds = d["first_divergent_stage"]
    upstream_ok = iv.entry is None and fds is None or iv.entry is not None and (
        fds is None or order[fds] >= order[iv.entry])
    others_ok = iv.scope != "target" or ref["step"]["circuit_others"] == arm["step"]["circuit_others"]
    inputs_ok = set(arm["applied"]) <= iv.declared
    m0, m1 = _margin(ref["step"]["circuit"]), _margin(arm["step"]["circuit"])
    changed = v1["outcome"] != v0["outcome"]
    return {"intervention": iv.describe(), "applied": arm["applied"], "seam": arm["seam"], "verdict": v1,
            "verdict_changed": v1 != v0, "outcome_changed": changed,
            "direction": ("to_" + v1["outcome"]) if changed else None,
            "gate_changed": (ref["step"]["circuit"] or {}).get("circuit_reason") !=
            (arm["step"]["circuit"] or {}).get("circuit_reason"),
            "margin_ppm": m1, "margin_delta_ppm": None if m0 is None or m1 is None else m1 - m0,
            "first_divergent_stage": fds, "changed_stages": d["changed_stages"],
            "changed_fields": d["changed_fields"],
            "engine_step_changed": any(s in d["changed_stages"] for s in UPSTREAM + ("generation",)),
            "checks": {"upstream_unchanged": upstream_ok, "other_circuit_decisions_unchanged": others_ok,
                       "inputs_as_declared": inputs_ok},
            "post_state": arm["step"]["state"], "step": arm["step"]}


class Mismatch(Exception):
    """A1/A2 failure: the reference arm does not reproduce the baseline, or the snapshot leaked."""


def arms_at(T, src, obs, k, target, ivs, base_trace=None, order=None):
    """Reference arm + every intervention in `ivs` (in `order`, a permutation of range(len(ivs)), if given) for one
    decision. Results are returned in the order of `ivs` whatever the execution order."""
    ref = run_arm(T, src, obs, k, target, IDENTITY)
    if base_trace is not None and ref["step"]["circuit"] != base_trace:
        raise Mismatch("reference arm does not reproduce the baseline trace (seq %s)" % base_trace.get("seq"))
    res = [None] * len(ivs)
    for j in (order if order is not None else range(len(ivs))):
        res[j] = compare(T, ref, run_arm(T, src, obs, k, target, ivs[j]), ivs[j])
    return ref, res


def counterfactuals(T, obs, picks, ivs=INTERVENTIONS, base=None, reverse_check=1, config=CONFIG, finish=False):
    """Forward pass over obs; at each picked decision (a baseline trace) run every arm.
    Returns {"decisions": per-decision dicts in the order of `picks` with the A1/A2 check results, "final": the forward
    engine's state hashes after the whole list (finish=True) or None}.
    reverse_check: for the first `reverse_check` decisions the arms are run a second time in reverse order (A2)."""
    base = base or baseline(T, obs, config)
    by_k = {}
    for j, t in enumerate(picks):
        by_k.setdefault(base["step_of_seq"][t["seq"]], []).append(j)
    st = EngineStepper(T, obs, config)
    out = [None] * len(picks)
    done = 0
    for k in sorted(by_k):
        st.run_to(k)
        pre = engine_state(T, st.eng)
        for j in by_k[k]:
            t = picks[j]
            target = (t["candidate"], base["ordinal_of_seq"][t["seq"]])
            ref, res = arms_at(T, st.eng, obs, k, target, ivs, t)
            rev_ok = None
            if done < reverse_check:
                _r2, res2 = arms_at(T, st.eng, obs, k, target, ivs, t, order=list(range(len(ivs)))[::-1])
                rev_ok = sha_json(res2) == sha_json(res)
            done += 1
            out[j] = {"pick": t, "obs_index": k, "target": list(target), "reference": ref, "arms": res,
                      "reverse_order_identical": rev_ok}
        src_unchanged = engine_state(T, st.eng) == pre
        st.process()
        post = engine_state(T, st.eng)
        st.controls()
        for j in by_k[k]:
            r = out[j]
            r["a1_reference_trace_equals_baseline"] = r["reference"]["step"]["circuit"] == r["pick"]
            r["a1_reference_post_state_equals_forward"] = r["reference"]["step"]["state"] == post
            r["a2_source_unchanged_after_arms"] = src_unchanged
            r["forward_post_state"] = post
    final = None
    if finish:
        st.run_to(len(obs))
        final = engine_state(T, st.eng)
    return {"decisions": out, "final": final, "baseline_final": base["final"]}


# ---------------------------------------------------------------------------------------------- rendering
def _short(v, n=70):
    s = repr(v)
    return s if len(s) <= n else s[:n - 3] + "..."


def render_step(step):
    q, it = step["quality"], step["intake"]
    v = q["verdict"] or {}
    L = ["  [quality] enforced %s, verdict %s%s, quarantined %d" % (
             q["enforced"], "valid" if v.get("valid") else "INVALID", "" if v.get("valid") else " (%s)" % v.get("reason"),
             q["quarantined"]),
         "  [intake] obs_n %s, token %s kind %s, token trades %s" % (
             it["obs_n"], it["token"], it["kind"], (it["token_state"] or {}).get("trades")),
         "  [exits] %d paper exit fill(s); [halts] %d; [entries] %d composition decision/fill record(s)" % (
             len(step["exits"]), len(step["halts"]), len(step["entries"])),
         "  [circuit] target decision %s; %d other circuit decision(s) in the step" % (
             "absent" if step["circuit"] is None else "%s/%s" % (step["circuit"]["outcome"], step["circuit"]["reason"]),
             len(step["circuit_others"])),
         "  [generation] %d tournament record(s); circuit gen %d, research gen %d" % (
             len(step["generation"]["ledger"]), step["generation"]["circuit_gen"], step["generation"]["circuit_rgen"]),
         "  [ledger] head %s len %d; [state] engine state %s" % (
             step["ledger"]["head"][:16], step["ledger"]["len"], step["state"]["engine_state_sha256"][:16])]
    return "\n".join(L)


def render(T, cf, fields=6, full_traces=False):
    ref = cf["reference"]
    t = cf["pick"]
    L = ["ENGINE COUNTERFACTUAL seq=%s candidate=%s token=%s obs=%s (observation index %d)" % (
            t["seq"], t["candidate"], t["token"], t["obs"], cf["obs_index"]),
         "  baseline: %s / %s (stage %s); A1 trace %s, A1 post-state %s, A2 source unchanged %s, reverse order %s" % (
             t["outcome"], t["reason"], t["stage"], cf["a1_reference_trace_equals_baseline"],
             cf["a1_reference_post_state_equals_forward"], cf["a2_source_unchanged_after_arms"],
             cf["reverse_order_identical"]),
         "  reference engine step:", render_step(ref["step"]),
         "  reference decision trace:"]
    L += ["    " + ln for ln in T.trace.render(ref["step"]["circuit"]).splitlines()]
    for a in cf["arms"]:
        iv, v = a["intervention"], a["verdict"]
        flag = "CHANGED" if a["verdict_changed"] else "same"
        L.append("  - %-26s %-7s -> %s / %s; first divergent stage: %s; seam calls %d (effective %d); checks %s" % (
            iv["name"], flag, v["outcome"], v["reason"], a["first_divergent_stage"] or "none", a["seam"]["calls"],
            a["seam"]["effective"], "ok" if all(a["checks"].values()) else a["checks"]))
        if a["verdict_changed"] and a["step"]["circuit"] is not None:
            L.append("      why: " + a["step"]["circuit"]["why"])
        for d in a["changed_fields"][:fields]:
            L.append("      [%s] %s: %s -> %s" % (d["stage"], d["field"], _short(d["baseline"]), _short(d["intervened"])))
        if len(a["changed_fields"]) > fields:
            L.append("      ... %d more changed fields" % (len(a["changed_fields"]) - fields))
        if full_traces and a["step"]["circuit"] is not None and a["verdict_changed"]:
            L += ["      " + ln for ln in T.trace.render(a["step"]["circuit"]).splitlines()]
    return "\n".join(L)
