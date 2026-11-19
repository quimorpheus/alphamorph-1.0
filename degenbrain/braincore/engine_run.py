"""Drive the exported trading engine (degenbrain/brain.py, class Engine) over synthetic observations
(R3 overlay file; not part of the private source).

Used by the private-vs-public acceptance check (experiments/E7_interventions/engine_acceptance.py), by its test and by
the intervention tool. The functions take the engine's modules as arguments and import nothing from `degenbrain`
themselves, so the SAME driver code can run the public tree and, for the acceptance check only, an offline read-only
extraction of the private source tree (selected by sys.path in a separate process).

Only SYNTHETIC_TEST observations are used. The engine is always constructed with `inference=None` (the null model
port, degenbrain/modelport.py): no hosted model, no worker thread, no network.
"""
import hashlib
import json
import os

CONFIGS = ("default", "fast")
RESEARCH_FAST_ENV = {"DEGEN_RESEARCH_OBS_PER_GEN": "50", "DEGEN_RESEARCH_MIN_OPPS": "5",
                     "DEGEN_RESEARCH_MIN_GENS": "1", "DEGEN_RESEARCH_EVAL_BLOCK": "10"}


def canon_json(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha_json(x):
    return hashlib.sha256(canon_json(x).encode()).hexdigest()


def schedule(n, config):
    """Control rows applied AFTER the observation at 0-based index i (the engine's replay order: a control row sits
    right after the observation it was recorded at). 'default': the clean evaluation epoch (quality validator v1) at
    n//2. 'fast': entries blocked/allowed, the evaluation epoch at n//3 (epoch reseed), the paper simulator v2 epoch at
    n//2, a kill/resume pair at 2n//3."""
    if config == "default":
        return {n // 2: [("quality_version", "epoch")]}
    return {n // 5: [("block_entries", None)], n // 5 + 40: [("allow_entries", None)],
            n // 3: [("quality_version", "epoch")], n // 2: [("papersim_version", "epoch")],
            (2 * n) // 3: [("kill", None)], (2 * n) // 3 + 25: [("resume", None)]}


def make_engine(mods, cfg_factory, fast_overrides, config, overrides=None):
    """Construct the Engine of `config` ('default' or 'fast'); `overrides` (e.g. {"seed": 2}) are applied on top of the
    configuration's own values (used by the replay checks to change one parameter)."""
    brain, store_mod = mods["brain"], mods["store"]
    saved = {k: os.environ.get(k) for k in ["DEGEN_CIRCUITS"] + list(RESEARCH_FAST_ENV)}
    try:
        for k in saved:
            os.environ.pop(k, None)
        if config == "fast":
            os.environ["DEGEN_CIRCUITS"] = "shadow"
            os.environ.update(RESEARCH_FAST_ENV)
            cfg = cfg_factory(**dict(fast_overrides, **(overrides or {})))
            store = store_mod.Store(":memory:")
            mode = "synthetic"
        else:
            cfg = cfg_factory(**(overrides or {}))
            store = None
            mode = "genuine"
        return brain.Engine(cfg, mods["load_risk"](), store=store, mode=mode, inference=None)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def feed_one(eng, obs_list, i):
    """Process observation i (0-based) with id i + 1; returns the observation dict that was processed."""
    o = dict(obs_list[i])
    o["id"] = i + 1
    eng.process(o)
    return o


def apply_controls(mods, eng, sched, i, o):
    """The control rows scheduled after observation i (see schedule())."""
    Q, PSV = mods["quality"], mods["papersim_version"]
    for action, arg in sched.get(i, ()):
        if arg == "epoch":
            enc = Q.encode_epoch(i + 1) if action == "quality_version" else PSV.encode_epoch(i + 1)
            eng.control(action, o["ts"], i + 1, enc)
        else:
            eng.control(action, o["ts"], i + 1)


def run(mods, cfg_factory, fast_overrides, obs_list, config, keep=False, stop_before=None):
    """Drive one Engine over obs_list under `config` and return its summary (or (summary, engine) if keep).
    mods: dict with brain, quality, papersim_version, store, load_risk. cfg_factory(**overrides) -> config object.
    stop_before: process only obs_list[:stop_before] (and the controls scheduled inside that prefix)."""
    eng = make_engine(mods, cfg_factory, fast_overrides, config)
    sched = schedule(len(obs_list), config)
    end = len(obs_list) if stop_before is None else stop_before
    for i in range(end):
        o = feed_one(eng, obs_list, i)
        apply_controls(mods, eng, sched, i, o)
    s = summary(eng)
    return (s, eng) if keep else s


def summary(eng):
    st = eng.state()
    state_json = canon_json(st)
    h = eng.hashes()
    out = {"hashes": h, "ledger_head": eng.ledger.head, "lineage_hash": eng.lineage_hash(),
           "state_sha256": hashlib.sha256(state_json.encode()).hexdigest(), "state_bytes": len(state_json),
           "counts": {"observations": eng.obs_n, "generations": len(eng.generations), "strategies": len(eng.strategies),
                      "eliminated": sum(1 for s in eng.strategies.values() if s["status"] == "eliminated"),
                      "regions_unlocked": list(eng.unlocked), "fills": eng.fills_n, "closed": eng.closed_total,
                      "quarantined": eng.quarantined_n, "epoch_reached": eng.epoch_reached,
                      "epoch_reseeds": eng.epoch_reseeds, "sim_epoch": eng.sim_epoch,
                      "model_books": len(eng.model_books), "model_worker": eng.model_worker is not None,
                      "inference_records": len(eng.inference_history)}}
    if eng.store is not None:
        rows = [list(r) for r in eng.store.db.execute("SELECT seq, prev, hash, body FROM ledger ORDER BY seq")]
        out["stored_ledger_rows"] = len(rows)
        out["stored_ledger_sha256"] = sha_json(rows)
    lay = eng.circuits.layer if eng.circuits is not None else None
    if lay is not None:
        out["circuits"] = {"chain_head": lay.circuit_hash(), "chain_records": lay.chain.n, "gen": lay.gen,
                           "rgen": lay.rgen, "candidates": len(lay.cands), "errors": lay.errors,
                           "disabled": lay.disabled}
    out["run_sha256"] = sha_json(out)
    return out
