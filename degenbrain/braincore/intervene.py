"""Single-observation counterfactual interventions on the authentic circuit layer (R3 overlay file; DRAFT).

Question answered: for ONE recorded decision (one candidate, one synthetic observation), which single internal
mechanism, when changed, changes the outcome?

Procedure (all deterministic, synthetic data only):
  1. Baseline run. The world's observations are replayed through `FixtureStepper` (the per-observation form of
     braincore.fixture.run_fixture: same statements, same order) with an EvalRecorder. Every decision record of the
     circuit hash chain gets its trace (braincore.trace) and the index of the observation that produced it.
  2. Snapshot. The stepper is replayed from scratch up to, but not including, that observation, and frozen with
     `snapshot()` (deep copy; the in-memory CircuitStore is copied with sqlite's backup API). Every arm starts from a
     fresh copy of this one snapshot, so all arms see the SAME engine state.
  3. Arms. The observation is processed once per arm (baseline = identity intervention, then each intervention).
     The intervention is applied ONLY inside the target candidate's decision call on that observation (an
     instance-level wrapper of the snapshot's CircuitLayer._decide); everything else in the step runs unchanged.
     The decision record, the evaluate() inputs and output are captured and turned into a trace with the R2 trace
     code (trace.explain re-evaluates the decision under the same intervention and must reproduce the record).
  4. Diff. Each arm's trace is compared with the baseline trace field by field; fields are grouped into the stages of
     circuits.engine.evaluate (signals, plan/votes, attention, threat, memory, conflict, competition, gate) followed by
     the runtime's regime and execution stages. Reported: verdict, whether it differs, the first stage whose values
     changed and the gate (decision rule) that changed.

Seams. No algorithm source is edited. Interventions use (a) the candidate's genome (data: thresholds, top_k, mem_k,
edges), (b) its learned weight dict, (c) the `relax` argument that circuits.engine.evaluate itself provides for
diagnostics ("never set in production"), passed through a scoped wrapper of circuits.engine.evaluate, and (d) for the
amygdala clamp, a scoped wrapper around circuits.engine.threat that post-processes its authentic output. (c) and (d)
replace a module attribute for the duration of ONE decision call and restore it in a finally block (the same technique
as the R2 EvalRecorder). The retrieval ablation calls the authentic memory.Episodic.retrieve with k=0.
"""
import copy
import sqlite3
import threading

from .. import signals
from .. import ensemble as ens
from ..circuits import engine as E
from ..circuits.evolve import FROZEN_ID
from ..circuits.model import GO, NOGO, PPM, WMAX, CHANNELS, ekey, weights_of
from ..circuits.runtime import CircuitLayer
from ..circuits.store import CircuitStore
from ..config import load_risk
from ..store import canon, sha
from . import trace as TR
from .feed import make_world
from .fixture import (ENS_CFG, FIXTURE_COST_MICRO, GEN_TRADES, MIN_TRADES_TO_DECIDE, SEED, T2_CRIT, _cap_room,
                      fixture_votes)
from .host import ObservationHost
from .record import EvalRecorder

from .cfdiff import STAGES, _flat, _stage_of_path, diff_traces, verdict  # noqa: F401  (re-exported)


# ---------------------------------------------------------------------------------------------- stepping / snapshot
class FixtureStepper:
    """braincore.fixture.run_fixture, one observation per step() call (same statements, same order).
    tests/test_interventions.py checks that stepping a whole world gives run_fixture's chain head."""

    def __init__(self, risk, layer, votes_fn=fixture_votes, sensory=True):
        self.risk, self.layer, self.votes_fn, self.sensory = risk, layer, votes_fn, sensory
        self.eng = ObservationHost()
        self.decided = set()
        self.i = 0

    def step(self, o):
        self.i += 1
        eng, layer, risk = self.eng, self.layer, self.risk
        o = dict(o)
        o.setdefault("id", self.i)
        eng.process(o)
        layer.on_obs(o)
        tok = o["token"]
        ts_ = eng.tokens[tok]
        if self.sensory and layer.sense_due(o, ts_.trades):
            layer.sense(o, signals.signals_for(ts_, o, eng.reserves.get(tok), eng), layer.tax.get(tok))
        if (o["kind"] != "trade" or tok in self.decided or ts_.graduated or ts_.trades < MIN_TRADES_TO_DECIDE
                or not eng.reserves.get(tok)):
            return
        self.decided.add(tok)
        res = eng.reserves[tok]
        sig = signals.signals_for(ts_, o, res, eng)
        votes = self.votes_fn(sig)
        caps = _cap_room(layer.replica, tok, res, layer.reserves)
        d = ens.combine(votes, ens.init_weights(), caps, ENS_CFG, risk.min_order_micro)
        layer.on_votes({"token": tok, "ts": o["ts"], "obs_id": o["id"], "apply_obs": o["id"], "votes": votes,
                        "sig": sig, "cost_by": dict.fromkeys(ens.REGIONS, FIXTURE_COST_MICRO), "thr": 55,
                        "tax_bps": layer.tax.get(tok),
                        "ens": {"action": d["action"], "size_micro": d["size_micro"]}})


def new_stepper(risk=None, research=None):
    risk = risk or load_risk()
    layer = CircuitLayer(risk, CircuitStore(), t_crit=T2_CRIT, seed=SEED, gen_trades=GEN_TRADES, research=research)
    return FixtureStepper(risk, layer)


def _copy_cstore(cs):
    new = copy.copy(cs)
    new.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    new.db.row_factory = sqlite3.Row
    cs.db.backup(new.db)
    new.lock = threading.RLock()
    return new


def snapshot(stepper):
    """Independent deep copy of a stepper (host, layer, candidates, memory, books, chain, in-memory store)."""
    cs = stepper.layer.cs
    memo = {}
    if cs is not None:
        new = _copy_cstore(cs)
        memo = {id(cs): new, id(cs.db): new.db, id(cs.lock): new.lock}
    return copy.deepcopy(stepper, memo)


def state_digest(stepper):
    """Digest of the replayable state at a step boundary (chain head and length, host and layer counters)."""
    lay, eng = stepper.layer, stepper.eng
    cands = [[c.id, c.ghash, c.status, sorted(c.weights.items()), c.decisions, c.entered, sorted(c.book.positions)]
             for c in (lay.cands[i] for i in lay.order)]
    return sha(canon({"i": stepper.i, "head": lay.circuit_hash(), "n": lay.chain.n, "gen": lay.gen, "rgen": lay.rgen,
                      "obs_n": eng.obs_n, "tokens": len(eng.tokens), "cands": cands,
                      "mem": len(lay.mem.episodes) if hasattr(lay.mem, "episodes") else None}))


# ---------------------------------------------------------------------------------------------- baseline run
def baseline(obs, risk=None):
    """Full baseline run with recorder. Returns dict(traces, step_of_seq, layer, head, risk)."""
    st = new_stepper(risk)
    rec = EvalRecorder()
    step_end = []
    with rec:
        for o in obs:
            st.step(o)
            step_end.append(st.layer.chain.n)
    traces = TR.build_traces(st.layer, rec)
    step_of = {}
    j = 0
    for t in traces:
        while step_end[j] <= t["seq"]:
            j += 1
        step_of[t["seq"]] = j
    return {"traces": traces, "step_of_seq": step_of, "layer": st.layer, "head": st.layer.circuit_hash(),
            "risk": st.risk}


def replay_to(obs, k, risk=None):
    """Stepper after obs[:k] (state just before observation index k)."""
    st = new_stepper(risk)
    for o in obs[:k]:
        st.step(o)
    return st


# ---------------------------------------------------------------------------------------------- interventions
class Intervention:
    """One single-mechanism change. Fields: name, mechanism, seam (real code names), and the transforms."""

    def __init__(self, name, mechanism, seam, genome=None, weights=None, relax=(), threat=None, mem_k=None,
                 swap=None, note=""):
        self.name, self.mechanism, self.seam, self.note = name, mechanism, seam, note
        self._genome, self._weights, self.relax, self._threat = genome, weights, tuple(relax), threat
        self.mem_k, self.swap = mem_k, swap

    def describe(self):
        return {"name": self.name, "mechanism": self.mechanism, "seam": self.seam, "note": self.note}


def _set(**kv):
    def f(g):
        g = copy.deepcopy(g)
        g.update(kv)
        return g
    return f


def _go_x2(w, g):
    w = dict(w)
    for e in g["edges"]:
        if e["dst"] == GO and e["sign"] > 0 and e["src"] != GO:
            k = ekey(e["src"], e["dst"])
            w[k] = min(WMAX, 2 * w.get(k, e["w"]))
    return w


def _acc_zero(w, g):
    w = dict(w)
    for e in g["edges"]:
        if e["src"] == "acc" and e["dst"] in (GO, NOGO):
            w[ekey(e["src"], e["dst"])] = 0
    return w


def _clamp_all(thr, seen):
    return {k: 0 for k in seen}


def _clamp_top(thr, seen):
    if not any(seen.values()):
        return dict(seen)
    top = sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return dict(seen, **{top: 0})


IDENTITY = Intervention("baseline", "none", "identity (no change)")

INTERVENTIONS = (
    Intervention("attention_route_all", "attention / signal routing",
                 "genome['top_k'] := %d (circuits.engine.route: thalamic top-k routing of evidence channels)"
                 % len(CHANNELS), genome=_set(top_k=len(CHANNELS))),
    Intervention("attention_floor_off", "attention / signal routing",
                 "evaluate(relax={'attention'}): the no_attention gate (genome['req_floor_ppm']) is skipped",
                 relax=("attention",)),
    Intervention("memory_ablate", "memory retrieval (hippocampus)",
                 "memory.Episodic.retrieve(..., k=0) replaces the retrieval passed to CircuitLayer._decide "
                 "(no episodes => hippo_drive 0)", mem_k=0),
    Intervention("nogo_gate_off", "inhibition: Go/No-Go decision rule",
                 "evaluate(relax={'margin'}): the 'nogo' gate (genome['go_margin_ppm'], ['go_floor_ppm']) is skipped",
                 relax=("margin",)),
    Intervention("nogo_bias_zero", "inhibition: tonic No-Go drive",
                 "genome['nogo_bias_ppm'] := 0 (external drive of basal_ganglia_nogo in settle)",
                 genome=_set(nogo_bias_ppm=0)),
    Intervention("threat_veto_off", "inhibition: amygdala absolute veto",
                 "evaluate(relax={'threat'}): the threat_veto gate (genome['veto_ppm']) is skipped; threat still "
                 "drives No-Go through its edges", relax=("threat",)),
    Intervention("amygdala_clamp_all", "threat (amygdala) components",
                 "wrapper of circuits.engine.threat: every routed component := 0 (threat_ppm 0)", threat=_clamp_all),
    Intervention("amygdala_clamp_top", "threat (amygdala) components",
                 "wrapper of circuits.engine.threat: the largest routed component := 0, noisy-or recomputed with "
                 "circuits.engine._noisy_or", threat=_clamp_top),
    Intervention("acc_veto_off", "conflict (ACC)",
                 "evaluate(relax={'acc'}): the acc_conflict gate (genome['acc_abstain_ppm']) is skipped",
                 relax=("acc",)),
    Intervention("acc_edges_zero", "conflict (ACC)",
                 "learned weights acc>%s and acc>%s := 0 (the conflict term no longer enters the competition)"
                 % (GO, NOGO), weights=_acc_zero),
    Intervention("go_pathway_x2", "Go pathway weight",
                 "learned weights of the excitatory edges into %s (prefrontal, hippocampus, thalamus) x2, clipped "
                 "to WMAX" % GO, weights=_go_x2),
    Intervention("plasticity_reset", "learning (dopamine RPE plasticity)",
                 "learned weights := the genome's initial weights (circuits.model.weights_of)",
                 weights=lambda w, g: weights_of(g)),
    Intervention("selection_swap", "evolution / selection",
                 "genome and learned weights of another candidate at the snapshot: the frozen control c0 for an "
                 "evolved target; the newest alive evolved candidate for a c0 target", swap=True,
                 note="memory, book and activation state stay the target's own"),
)
BY_NAME = {iv.name: iv for iv in INTERVENTIONS}


def _swap_source(layer, target_id):
    if target_id != FROZEN_ID:
        return layer.cands[FROZEN_ID]
    alive = [c for c in layer.alive() if c.id != FROZEN_ID]
    return alive[-1] if alive else None


class _Scope:
    """Replace circuits.engine.evaluate / threat for the duration of one call (restored on exit)."""

    def __init__(self, relax=(), threat=None, capture=None):
        self.relax, self.threat_fn, self.capture = tuple(relax), threat, capture
        self._ev = self._th = None

    def __enter__(self):
        self._ev, self._th = E.evaluate, E.threat
        orig_ev, orig_th, relax, cap, tf = self._ev, self._th, self.relax, self.capture, self.threat_fn

        def evaluate(genome, weights, ctx, legacy=False, rel=()):
            out = orig_ev(genome, weights, ctx, legacy, tuple(rel) + relax)
            if cap is not None:
                cap.append({"genome": copy.deepcopy(genome), "weights": dict(weights), "ctx": copy.deepcopy(ctx),
                            "out": copy.deepcopy(out)})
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
        E.evaluate, E.threat = self._ev, self._th
        return False


def run_arm(snap, obs_k, target_cand, target_ordinal, iv):
    """Process observation obs_k on a fresh copy of `snap` with intervention `iv` applied to the target decision.
    Returns dict(trace, applied, other_decisions, record)."""
    st = snapshot(snap)
    layer = st.layer
    orig_decide = layer._decide
    seen = {"n": 0}
    got = {}
    others = []

    def decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime="any", sensory=False):
        hit = c.id == target_cand and seen["n"] == target_ordinal
        if c.id == target_cand:
            seen["n"] += 1
        if not hit:
            n0 = layer.chain.n
            orig_decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime, sensory)
            others.append(_row_body(layer, n0))
            return
        g0, w0 = c.genome, c.weights
        applied = {}
        g, w = g0, w0
        if iv.swap:
            src = _swap_source(layer, c.id)
            if src is None:
                applied["skipped"] = "no evolved candidate alive at the snapshot"
            else:
                g, w = src.genome, dict(src.weights)
                applied["swapped_from"] = src.id
        if iv._genome is not None:
            g = iv._genome(g0)
        if iv._weights is not None:
            w = iv._weights(w0, g0)
        if iv.mem_k is not None:
            retr = layer.mem.retrieve(vec, apply_obs, layer.t, iv.mem_k, cand=c.id,
                                      base_w_ppm=g0["mem_base_w_ppm"])
        applied.update(_input_diff(g0, w0, g, w))
        if iv.relax:
            applied["relax"] = list(iv.relax)
        if iv._threat is not None:
            applied["threat_wrapper"] = iv.name
        if iv.mem_k is not None:
            applied["mem_k"] = iv.mem_k
        cap = []
        n0 = layer.chain.n
        c.genome, c.weights = g, w
        try:
            with _Scope(iv.relax, iv._threat, cap):
                orig_decide(c, rec, votes, sig, tax, retr, vec, dec_obs, apply_obs, cost_by, regime, sensory)
        finally:
            c.genome, c.weights = g0, w0
        row = layer.cs.chain_row(n0)
        import json
        body = json.loads(row["body"])["body"]
        call = cap[0]
        with _Scope(iv.relax, iv._threat):
            tr = TR.explain(call["genome"], call["weights"], call["ctx"], body, c.id, rec["token"], n0)
        if iv.relax:
            tr["why"] += (" [intervention: evaluate() gate(s) %s skipped, so a threshold comparison quoted above may "
                          "not have been applied]" % "/".join(iv.relax))
        got.update(trace=tr, applied=applied, seq=n0)

    layer._decide = decide
    st.step(obs_k)
    if "trace" not in got:
        raise LookupError("target decision (candidate %s, ordinal %d) did not occur" % (target_cand, target_ordinal))
    return {"trace": got["trace"], "applied": got["applied"], "seq": got["seq"], "other_decisions": others,
            "post_state": state_digest(st)}


def _row_body(layer, seq):
    import json
    row = layer.cs.chain_row(seq)
    return None if row is None else sha(canon(json.loads(row["body"])))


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


# trace diff: braincore.cfdiff (STAGES, diff_traces, verdict; shared with braincore.engine_intervene)


def counterfactual(obs, seq, interventions=INTERVENTIONS, base=None):
    """All arms for the decision with chain sequence number `seq` of the baseline run over `obs`."""
    base = base or baseline(obs)
    btr = next(t for t in base["traces"] if t["seq"] == seq)
    k = base["step_of_seq"][seq]
    ordinal = sum(1 for t in base["traces"] if t["candidate"] == btr["candidate"] and base["step_of_seq"][t["seq"]] == k
                  and t["seq"] < seq)
    snap = replay_to(obs, k, base["risk"])
    snap_digest = state_digest(snap)
    b = run_arm(snap, obs[k], btr["candidate"], ordinal, IDENTITY)
    if b["trace"] != btr or b["seq"] != seq:
        raise TR.TraceMismatch("identity arm does not reproduce the baseline decision seq %d" % seq)
    arms = []
    for iv in interventions:
        a = run_arm(snap, obs[k], btr["candidate"], ordinal, iv)
        d = diff_traces(b["trace"], a["trace"])
        v0, v1 = verdict(b["trace"]), verdict(a["trace"])
        arms.append({"intervention": iv.describe(), "applied": a["applied"], "verdict": v1,
                     "applicable": "skipped" not in a["applied"],
                     "differs": v1 != v0, "outcome_changed": v0["outcome"] != v1["outcome"],
                     "gate_changed": b["trace"]["circuit_reason"] != a["trace"]["circuit_reason"],
                     "first_changed_stage": d["first_changed_stage"], "changed_stages": d["changed_stages"],
                     "changed_fields": d["changed_fields"], "why": a["trace"]["why"],
                     "other_decisions_unchanged": a["other_decisions"] == b["other_decisions"],
                     "trace": a["trace"]})
    return {"seq": seq, "candidate": btr["candidate"], "token": btr["token"], "obs": btr["obs"], "obs_index": k,
            "ordinal_in_step": ordinal, "snapshot_digest": snap_digest, "baseline": verdict(btr),
            "baseline_why": btr["why"], "baseline_trace": btr, "arms": arms}


# ---------------------------------------------------------------------------------------------- rendering
def _short(v):
    s = repr(v)
    return s if len(s) <= 70 else s[:67] + "..."


def render(cf, fields=8):
    L = ["COUNTERFACTUAL seq=%d candidate=%s token=%s obs=%s (observation index %d, snapshot %s)"
         % (cf["seq"], cf["candidate"], cf["token"], cf["obs"], cf["obs_index"], cf["snapshot_digest"][:16]),
         "  baseline: %s / %s (stage %s)" % (cf["baseline"]["outcome"], cf["baseline"]["reason"] or "go",
                                              cf["baseline"]["stage"]),
         "  baseline why: " + cf["baseline_why"]]
    for a in cf["arms"]:
        iv, v = a["intervention"], a["verdict"]
        flag = "CHANGED" if a["differs"] else "same" if a["applicable"] else "n/a"
        L.append("  - %-20s %-8s -> %s / %s, action %s; first changed stage: %s"
                 % (iv["name"], flag, v["outcome"], v["reason"] or "go", v["action"], a["first_changed_stage"] or "none"))
        L.append("      seam: " + iv["seam"])
        if a["applied"]:
            L.append("      applied: " + _short(a["applied"]) if len(repr(a["applied"])) < 200 else
                     "      applied: %s" % ", ".join(sorted(a["applied"])))
        if a["differs"]:
            L.append("      why: " + a["why"])
        for d in a["changed_fields"][:fields]:
            L.append("      [%s] %s: %s -> %s" % (d["stage"], d["field"], _short(d["baseline"]), _short(d["intervened"])))
        if len(a["changed_fields"]) > fields:
            L.append("      ... %d more changed fields" % (len(a["changed_fields"]) - fields))
    return "\n".join(L)


def world(name="planted", seed=1, n_tokens=160, fee_bps=25, tax_bps=0):
    """The E6 worlds (default: exactly the E6 'planted' arm)."""
    return make_world(name, seed, n_tokens=n_tokens, fee_bps=fee_bps, tax_bps=tax_bps)


__all__ = ["FixtureStepper", "snapshot", "baseline", "replay_to", "counterfactual", "render", "INTERVENTIONS",
           "IDENTITY", "BY_NAME", "diff_traces", "world", "PPM"]
