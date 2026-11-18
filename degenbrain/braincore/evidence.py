"""Evidence-based selection over the circuit candidates of a shadow run, and lineage integrity checks (R2 overlay file).

Every recorded decision of every candidate becomes one research row whose outcome is computed by the AUTHENTIC
walk-forward evaluator research_eval.evaluate_decision (entry at the decision quote, exit by the engine's fixed
take-profit / stop-loss / max-hold rule on STRICTLY LATER observations of the same token, net of fees and gas, size =
what the paper risk gate would allow). The observations are loaded into an in-memory degenbrain.store.Store so the
evaluator runs unchanged on the same SQL it uses on a real store. The rows then go through the authentic
selection.evaluate (baseline-anchored LCB promotion rule) and evidence_rule.assess (minimum-evidence rule).

check_lineage() verifies the candidate lineage of a CircuitLayer: parents exist and were born first, genome hashes
match the genomes, research children are reproducible from their recorded seed key, the frozen control c0 is untouched,
and the persisted circuit_lineage rows agree with the in-memory candidates."""
import json

from .. import evidence_rule as ER
from .. import research_eval as RE
from .. import selection as SEL
from ..circuits.evolve import FROZEN_ID, research_mutate
from ..circuits.model import default_genome, genome_hash, validate_genome
from ..store import Store

FEE_DEFAULT_BPS = 200
SELECTION_CFG = {"cost_penalty_ppm_per_micro": 0, "research_min_decisions": 30, "promote_min_tokens": 8,
                 "promote_alpha_milli": 50, "shrink_k": 10, "corr_threshold_pct": 80}


def obs_store(obs_list):
    """In-memory Store holding the observations with the SAME ids as in the run (asserted)."""
    st = Store(":memory:")
    for o in obs_list:
        oid = st.add_obs(o)
        if oid != o["id"]:
            raise ValueError("observation id mismatch: stored %r for %r" % (oid, o["id"]))
    return st


def decision_rows(layer, st, risk):
    """{candidate_id: [research row]} for every 'decision' chain record of the layer (needs a CircuitStore)."""
    out = {}
    for r in layer.cs.chain_rows():
        if r["type"] != "decision":
            continue
        e = json.loads(r["body"])
        b = e["body"]
        cid, tok, obs = r["candidate_id"], r["token"], b["obs"]
        dec = {"k": "%s:%s:%d" % (cid, tok, obs), "policy": cid, "token": tok, "obs_id": obs, "ts": e["t"],
               "action": "enter" if b["action"] == "enter" else "hold", "cost_micro": 0, "reason": b["reason"]}
        out.setdefault(cid, []).append(RE.evaluate_decision(st.db, dec, FEE_DEFAULT_BPS, risk.gas_micro, risk))
    return out


def select(rows_by_cand, cfg=None):
    """Authentic selection.evaluate + evidence_rule.assess per candidate. Returns a JSON-ready summary."""
    sel = SEL.evaluate(rows_by_cand, dict(SELECTION_CFG, **(cfg or {})))
    pool = [r for rs in rows_by_cand.values() for r in SEL.dedupe(rs)]
    cuts = ER.regime_cuts(pool)
    ev = {c: ER.assess(rs, cuts, 0) for c, rs in sorted(rows_by_cand.items())}
    cands = {}
    for c in sorted(rows_by_cand):
        rs = rows_by_cand[c]
        m = sel["models"][c]
        st = {}
        for r in rs:
            st[r["status"]] = st.get(r["status"], 0) + 1
        cands[c] = {"rows": len(rs), "row_status": dict(sorted(st.items())),
                    "entered": sum(1 for r in rs if r["action"] == "enter"),
                    "n_evaluated": m["n_evaluated"], "n_tokens": m["n_tokens"], "mean_value_ppm": m["mean_value_ppm"],
                    "lcb_ppm": m["lcb_ppm"], "vs_baseline": m["vs_baseline"], "halves": m["halves"],
                    "promotable": m["promotable"], "reasons": m["reasons"],
                    "evidence_rule": {k: ev[c][k] for k in ("status", "n_valid", "n_tokens", "mean_ppm", "reasons")}}
    return {"candidates": cands, "promotable": sel["promotable"], "funded_empty_reason": sel["funded_empty_reason"],
            "baselines": sel["baselines"], "m_eff": sel["m_eff"], "alpha_each": sel["alpha_each"], "rule": sel["rule"],
            "regime_cuts": list(cuts) if cuts else None}


def check_lineage(layer):
    """-> list of integrity problems (empty list = intact)."""
    bad = []
    order = {cid: i for i, cid in enumerate(layer.order)}
    c0 = layer.cands.get(FROZEN_ID)
    if c0 is None or c0.genome != default_genome() or c0.ghash != layer.c0_hash or c0.parent_id is not None:
        bad.append("frozen control c0 altered or missing")
    if c0 is not None and c0.status not in ("shadow",):
        bad.append("frozen control status %s" % c0.status)
    persisted = {}
    if layer.cs is not None:
        with layer.cs.lock:
            for r in layer.cs.db.execute("SELECT id, parent_id, status, ghash, genome FROM circuit_lineage"):
                persisted[r[0]] = (r[1], r[2], r[3], json.loads(r[4]))
    for cid in layer.order:
        c = layer.cands[cid]
        try:
            validate_genome(c.genome)
        except ValueError as e:
            bad.append("%s: invalid genome (%s)" % (cid, e))
        if genome_hash(c.genome) != c.ghash:
            bad.append("%s: genome hash mismatch" % cid)
        if c.parent_id is not None:
            p = layer.cands.get(c.parent_id)
            if p is None:
                bad.append("%s: parent %s missing" % (cid, c.parent_id))
                continue
            if order[c.parent_id] >= order[cid]:
                bad.append("%s: parent %s born later" % (cid, c.parent_id))
            mut = c.mutation or {}
            if c.kind == "research":
                key = "%s:research:%d:%s:%d" % (layer.seed, mut.get("rgen", -1), p.ghash, mut.get("attempt", -1))
                try:
                    g, m = research_mutate(p.genome, key)
                except ValueError:
                    g, m = None, None
                if g != c.genome or {k: v for k, v in mut.items() if k not in ("rgen", "attempt")} != m:
                    bad.append("%s: not reproducible from its recorded research seed key" % cid)
        elif cid != FROZEN_ID:
            bad.append("%s: no parent" % cid)
        if layer.cs is not None:
            row = persisted.get(cid)
            if row is None or row[0] != c.parent_id or row[1] != c.status or row[2] != c.ghash or row[3] != c.genome:
                bad.append("%s: persisted lineage row disagrees" % cid)
    return bad


def lineage_table(layer):
    out = []
    for cid in layer.order:
        c = layer.cands[cid]
        p = layer.cands.get(c.parent_id) if c.parent_id else None
        out.append({"id": cid, "parent": c.parent_id, "kind": c.kind, "born_gen": c.born_gen, "born_obs": c.born_obs,
                    "ghash": c.ghash, "parent_hash": p.ghash if p else None, "mutation": c.mutation, "status": c.status,
                    "reason": c.reason, "decisions": c.decisions, "entered": c.entered, "closed": c.stat.n,
                    "cf_closed": c.cf.n, "mean_ret_ppm": c.stat.s1 // c.stat.n if c.stat.n else None,
                    "fails": list(c.fails or [])})
    return out
