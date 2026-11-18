"""Glue between the engine and the circuit layer (read-only access to engine state; no authority).

capture(): builds the RECORDED vote record for one applied ensemble decision. Votes come from the persisted
intel_ensemble row (the same record the baseline used), never from the network, so replay reproduces it."""
import json
import os

from .. import signals
from .model import SPECIALISTS

MODES = ("off", "shadow")


def mode():
    m = os.environ.get("DEGEN_CIRCUITS", "off").strip().lower()
    return m if m in MODES else "off"


def ens_row(store, intent):
    try:
        with store.lock:
            r = store.db.execute("SELECT votes, cost_micro, action, size_micro, reason FROM intel_ensemble WHERE intent=?",
                                 (intent,)).fetchone()
    except Exception:
        return None
    if r is None:
        return None
    try:
        return {"votes": json.loads(r["votes"]), "cost_micro": r["cost_micro"] or 0}
    except (TypeError, ValueError):
        return None


def _thr(engine):
    it = getattr(engine, "intel", None)
    try:
        return int(it.cfg["enter_threshold"]) if it is not None else 55
    except (KeyError, TypeError, ValueError):
        return 55


def capture(engine, intent, result, row, thr=55):
    """intent: the applied model intent dict (policy 'ens'). row: ens_row() or None (=> specialist failure)."""
    tok = intent["token"]
    ts_, res = engine.tokens.get(tok), engine.reserves.get(tok)
    sig = signals.signals_for(ts_, {"block": engine.last_block}, res, engine) if ts_ is not None else {}
    d = result.get("decision") or {}
    ok = result.get("reason") == "model_decision"
    votes = (row or {}).get("votes") if ok else None
    if not isinstance(votes, dict):
        votes = {}
    ev = (result.get("evidence") or {}).get("specialists") or {}
    oid = intent.get("obs_id")
    return {"token": tok, "ts": engine.last_ts, "obs_id": oid if type(oid) is int else 0,
            "apply_obs": engine.last_obs_id, "votes": {r: votes.get(r) for r in SPECIALISTS}, "sig": sig,
            "cost_by": {r: (ev.get(r) or {}).get("buyer_cost_micro") or 0 for r in SPECIALISTS}, "thr": thr,
            "ens": {"action": d.get("action") if ok else "hold", "size_micro": d.get("size_micro", 0) if ok else 0}}


class Shadow:
    """What the engine holds as `engine.circuits`. Every entry point is wrapped: a circuit failure is recorded in
    the layer (and the circuit_state table) and NEVER propagates into the trading engine."""

    def __init__(self, engine, layer):
        self.engine, self.layer = engine, layer

    def on_obs(self, obs):
        if self.layer.disabled:
            return
        try:
            self.layer.on_obs(obs)
            self._sense(obs)
            self.layer.consecutive_errors = 0
        except Exception as e:           # noqa: BLE001 - isolation boundary
            self.layer.fail("on_obs", e)

    def _sense(self, obs):
        """Sensory independence: deterministic signals for every eligible token, with or without the ensemble."""
        ts_ = self.engine.tokens.get(obs["token"])
        if ts_ is None or not self.layer.sense_due(obs, ts_.trades):
            return
        sig = signals.signals_for(ts_, obs, self.engine.reserves.get(obs["token"]), self.engine)
        self.layer.sense(obs, sig, self.layer.tax.get(obs["token"]))

    def on_applied(self, intent, result):
        if self.layer.disabled or intent.get("policy") != "ens":
            return
        try:
            key = "vote:%s" % intent["intent"]
            cs = self.layer.cs
            rec = cs.get_state(key) if cs is not None else None
            if rec is None:                      # first sight: record the votes the baseline used, then never re-read
                ad = getattr(self.engine, "model_adapter", None)
                row = ens_row(ad.store, intent["intent"]) if ad is not None else None
                rec = capture(self.engine, intent, result, row, _thr(self.engine))
                rec["tax_bps"] = self.layer.tax.get(intent["token"])
                if cs is not None:
                    cs.set_state(key, rec)
            self.layer.on_votes(rec)
            self.layer.consecutive_errors = 0
        except Exception as e:           # noqa: BLE001
            self.layer.fail("on_votes", e)


def attach(engine):
    """Build the shadow layer for an Engine, or None when DEGEN_CIRCUITS is off (the default)."""
    if mode() != "shadow":
        return None
    from . import research as rsh
    from .runtime import CircuitLayer
    from .store import CircuitStore
    cstore = CircuitStore(engine.store)
    layer = CircuitLayer(engine.risk, cstore, emit=lambda typ, label, payload: engine._event(typ, label, payload),
                         t_crit=engine.t_crit, seed=engine.cfg.seed, gen_trades=engine.cfg.gen_trades,
                         research=rsh.from_config(engine.cfg))
    return Shadow(engine, layer)
