"""Read-only JSON views for /api/circuits/*. Pure readers over the shadow layer's recorded state: no side effects,
no authority. Every view returns {enabled: false, reason} when the shadow layer is not running."""
import json

from .evolve import promotion_check, welch_milli
from .model import CIRCUITS, NODES, VERSION, PPM, GO, NOGO, ekey, genome_hash
from .hook import mode


def _layer(engine):
    sh = getattr(engine, "circuits", None)
    if sh is None:
        m = mode()
        why = ("flag_off: set DEGEN_CIRCUITS=shadow" if m == "off" else
               "init_failed: %s" % (getattr(engine, "circuits_error", None) or "unknown"))
        return None, {"enabled": False, "reason": why}
    if sh.layer.disabled:
        return None, {"enabled": False, "reason": sh.layer.disabled}
    return sh.layer, None


def _ens_summary(layer):
    from .. import evolution as evo
    s = evo.Stat()
    for _, pnl, cost, _rg in layer.ens_out:
        s.add(pnl, cost)
    return s


def _leading(layer):
    c = layer.cands.get(layer.leading) if layer.leading else None
    if not c:
        return None
    return {"candidate_id": c.id, "parent_id": c.parent_id, "born_gen": c.born_gen, "ghash": c.ghash,
            "closed": c.stat.n, "mean_ret_ppm": c.stat.s1 // c.stat.n if c.stat.n else 0,
            "welch_t_vs_ensemble": None if c.t_milli is None else c.t_milli / 1000.0, "shadow_only": True}


def status(engine):
    layer, off = _layer(engine)
    if off:
        return off
    ref = layer.cands[layer.order[0]]
    lead = layer.cands.get(layer.leading) if layer.leading else None
    show = lead or next((layer.cands[i] for i in layer.order if layer.cands[i].status in ("shadow", "leading")), ref)
    circuits = [{"id": n, "name": CIRCUITS[n][0], "function": CIRCUITS[n][1], "activation_ppm": show.act.get(n, 0),
                 "last_t": show.last_t or None} for n in NODES]
    wts = show.weights
    edges = [{"src": e["src"], "dst": e["dst"], "weight_ppm": wts.get(ekey(e["src"], e["dst"]), e["w"]),
              "sign": "excitatory" if e["sign"] > 0 else "inhibitory"} for e in show.genome["edges"]]
    es = _ens_summary(layer)
    return {"enabled": True, "mode": "shadow", "version": VERSION, "genome_hash": show.ghash,
            "generation": layer.gen, "displayed_candidate": show.id, "circuits": circuits, "edges": edges,
            "baseline": {"ensemble": {"closed": es.n, "mean_ret_ppm": es.s1 // es.n if es.n else 0,
                                      "cost_micro": layer.ens_cost}},
            "leading": _leading(layer), "chain": layer.chain_view(), "decisions": layer.decisions,
            "errors": layer.errors, "last_error": layer.last_error, "label": "SHADOW_ONLY_NO_AUTHORITY",
            "sensory_decisions": layer.sensory_decisions, "inference": dict(show.inference),
            "memory_sources": layer.mem.counts(),
            "requests_pending": len(layer.cs.requests("pending", 500)) if layer.cs else 0,
            "research": research_view(layer),
            "timescales": {"fast": "settle iterations + attention (per decision)",
                           "medium": "RPE weight + memory updates (per closed shadow trade)",
                           "slow": "candidate selection/mutation (per generation)"}}


def events(engine, since=0, limit=100):
    layer, off = _layer(engine)
    if off:
        return off
    return layer.cs.events_since(since, max(1, min(500, limit))) if layer.cs else []


def benchmark(engine):
    layer, off = _layer(engine)
    if off:
        return off
    return benchmark_of(layer)


def benchmark_of(layer):
    es = _ens_summary(layer)
    cands = []
    for i in layer.order:
        c = layer.cands[i]
        ok, fails, tm = layer._check(c)
        cands.append({"id": c.id, "parent_id": c.parent_id, "born_gen": c.born_gen, "status": c.status,
                      "closed": c.stat.n, "mean_ret_ppm": c.stat.s1 // c.stat.n if c.stat.n else 0,
                      "win_rate": round(c.stat.wins / c.stat.n, 4) if c.stat.n else 0.0,
                      "welch_t_vs_ensemble": None if tm is None else tm / 1000.0,
                      "cost_micro_per_decision": c.cost_per_decision(),
                      "abstain_rate": round(c.abstained / c.decisions, 4) if c.decisions else 0.0,
                      "missed_opportunity_ppm": c.cf.as_dict()["missed_opportunity_ppm"],
                      "counterfactual": c.cf.as_dict(), "decisions": c.decisions,
                      "regime": c.genome["regime"], "frozen": c.frozen, "inference": dict(c.inference),
                      "kind": c.kind, "evaluated_opps": c.evaluated_opps(), "retired_reason": c.retired_reason,
                      "off_regime": c.off_regime, "fitness": c.fitness,
                      "criteria": {"passes": ok, "failed": fails}})
    return {"ensemble": {"closed": es.n, "mean_ret_ppm": es.s1 // es.n if es.n else 0,
                         "win_rate": round(es.wins / es.n, 4) if es.n else 0.0,
                         "cost_micro_per_decision": layer.ens_cost // layer.ens_decisions if layer.ens_decisions else 0},
            "candidates": cands, "criteria": layer.crit, "t_crit": layer.t_crit, "label": "SHADOW_PAPER_NET_OF_FEES"}


def lineage(engine):
    layer, off = _layer(engine)
    if off:
        return off
    return [lineage_row(layer, c) for c in (layer.cands[i] for i in layer.order)]


def lineage_row(layer, c):
    """Existing fields unchanged; v2 adds (additive only): genome_hash, parent_hash, regime, frozen, fitness evidence,
    learned-weight deltas vs the genome prior, closed trades, inference mix."""
    par = layer.cands.get(c.parent_id) if c.parent_id else None
    return {"id": c.id, "parent_id": c.parent_id, "born_gen": c.born_gen, "mutation": c.mutation,
            "status": c.status, "reason": c.reason, "ghash": c.ghash,
            "genome_hash": c.ghash, "parent_hash": par.ghash if par else None, "regime": c.genome["regime"],
            "frozen": c.frozen, "closed": c.stat.n, "fitness": c.fitness, "weight_deltas": c.weight_deltas(),
            "updates": c.updates, "inference": dict(c.inference), "shadow_only": True,
            "kind": c.kind, "retired_reason": c.retired_reason, "evaluated_opps": c.evaluated_opps(),
            "cf_closed": c.cf.n, "born_rgen": (c.mutation or {}).get("rgen"),
            "mutation_family": (c.mutation or {}).get("family")}


def requests(engine, limit=100):
    """Read-only inference request queue (what the attention circuit thinks is worth asking the specialists)."""
    layer, off = _layer(engine)
    if off:
        return off
    return {"enabled": True, "requests": layer.cs.requests("pending", max(1, min(500, limit))) if layer.cs else [],
            "label": "READ_ONLY_REQUESTS_NOT_EXECUTED"}


def memory(engine, token=None):
    layer, off = _layer(engine)
    if off:
        return off
    if not token or token not in layer.last_mem:
        return {"enabled": True, "token": token, "episodes": [], "reason": "no_decision_for_token"}
    m = layer.last_mem[token]
    return {"enabled": True, "token": token, "obs": m["obs"], "t": m["t"], "n": m["memory"]["n"],
            "mean_ret_ppm": m["memory"]["mean_ret_ppm"], "evidence_refs": m["memory"]["refs"],
            "episodes": m["memory"]["episodes"]}


def research_view(layer):
    """Research-generation state (additive): config with hard bounds, counters since the last research generation,
    population, and the bounded generation log. 'research' generations never promote; only 'performance' ones can."""
    from .research import HARD_MAX_POP
    ch = layer.challengers()
    return {"config": dict(layer.research), "hard_max_pop": HARD_MAX_POP, "research_generations": layer.rgen,
            "performance_generations": layer.gen,
            "since_last": {"eligible_obs": layer.r_obs, "evaluated_opps": layer.r_opps,
                           "eval_generations": layer.r_evalgens},
            "population": {"control": layer.c0_hash, "challengers_alive": [c.id for c in ch], "n_challengers": len(ch),
                           "retired": [c.id for c in layer.cands.values() if c.status == "retired"],
                           "total_alive": len(layer.alive())},
            "skipped": dict(layer.skip_log), "born": layer.r_born, "recent": list(layer.gen_log[-10:]),
            "promotion": "performance generations only (closed-trade rule); research generations never promote",
            "label": "SHADOW_ONLY_NO_AUTHORITY"}


def research(engine):
    """Function for a future /api/circuits/research route (server.py untouched; reported to the integration owner)."""
    layer, off = _layer(engine)
    if off:
        return off
    return dict(research_view(layer), enabled=True)


def evidence(engine, token=None, candidate=None, limit=50, after_seq=-1):
    """Function for a future /api/circuits/evidence route. Recorded (hash-chained) decision / learning /
    counterfactual evidence for a candidate and/or token, newest last. COUNTERFACTUAL records are labelled and never
    mix with real shadow trades. Pure read of the stored chain."""
    layer, off = _layer(engine)
    if off:
        return off
    if layer.cs is None:
        return {"enabled": True, "records": [], "reason": "no_store"}
    out = []
    for r in layer.cs.chain_rows(after=after_seq, limit=100000):
        if r["type"] not in ("decision", "learning", "counterfactual", "generation", "evolution"):
            continue
        if candidate and r["candidate_id"] != candidate:
            continue
        if token and r["token"] != token:
            continue
        e = json.loads(r["body"])
        out.append({"seq": r["seq"], "hash": r["hash"], "prev": r["prev"], "type": r["type"], "t": r["t"],
                    "candidate_id": r["candidate_id"], "token": r["token"], "body": e["body"]})
    lim = max(1, min(500, limit))
    return {"enabled": True, "records": out[-lim:], "n_matching": len(out), "chain": layer.chain_view(),
            "label": "SHADOW_EVIDENCE_HASH_CHAINED"}


def decision_effects(records):
    """Derive, from evidence records alone (decision + learning dicts as stored, in chain order, one candidate), the
    later-decision marker: for every learning record, the first LATER decision of that candidate and whether its
    recorded weight hash / own-memory count differs from the last decision made before the learning (i.e. the
    weight change or memory insert is visible to a subsequent decision). Pure function, no engine needed."""
    out, last_dec = [], None
    pend = []
    for r in records:
        b = r.get("body") or {}
        if r.get("type") == "decision":
            for p in pend:
                before = p["before"]
                out.append({"learning_seq": p["seq"], "next_decision_seq": r.get("seq"), "token": r.get("token"),
                            "whash_before": before.get("whash") if before else None, "whash_at_decision": b.get("whash"),
                            "weights_changed": bool(before) and before.get("whash") != b.get("whash"),
                            "mem_own_before": before.get("mem_own") if before else None, "mem_own_at_decision": b.get("mem_own"),
                            "memory_grew": bool(before) and (b.get("mem_own") or 0) > (before.get("mem_own") or 0),
                            "memory_insert": p["insert"]})
            pend = []
            last_dec = b
        elif r.get("type") == "learning" and b.get("label") == "REALIZED_SHADOW":
            pend.append({"seq": r.get("seq"), "before": last_dec, "insert": b.get("memory_insert")})
    return out
