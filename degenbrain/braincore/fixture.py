"""Shadow-run driver for the authentic circuit layer (R2 overlay file; adapted from the private benchmark harness).

`run_fixture` is release-a-rc2 degenbrain/circuits/benchmark.py::run_fixture with exactly two substitutions:
  1. the private `brain.Engine` (which pulls the hosted-inference, bridge and live modules) is replaced by
     braincore.host.ObservationHost, which keeps the token state/reserves/creator table the loop reads;
  2. the private `config.Config` is replaced by explicit constants of the same values: t2_crit 2.7, seed 1337 and the
     benchmark's gen_trades=5 (Config(gen_trades=5) in the original).
Everything the loop does with the circuit layer (on_obs, sense_due/sense, the recorded-vote record passed to
on_votes, ensemble.combine of the votes) is unchanged. The constants, `fixture_votes` and `_cap_room` below are a
verbatim excerpt of benchmark.py lines 26-45 (checked by tests/test_braincore_provenance.py). `fixture_votes` are
deterministic stand-in specialists (a pure function of the signals), NOT model output: they let the vote path,
the ensemble replica and the ACC conflict monitor run without any hosted model.

Acceptance: on the same observations this driver and the private benchmark.run_fixture produce the same circuit hash
chain (docs/BRAIN-CORE.md, 'Acceptance check')."""
from .. import ensemble as ens
from .. import signals
from ..circuits.runtime import CircuitLayer
from ..config import load_risk
from .host import ObservationHost

T2_CRIT = 2.7          # private Config.t2_crit default
SEED = 1337            # private Config.seed default
GEN_TRADES = 5         # benchmark.run_fixture used Config(gen_trades=5)


# >>> verbatim excerpt: release-a-rc2 degenbrain/circuits/benchmark.py lines 26-45
FIXTURE_COST_MICRO = 10          # per consulted specialist, fixture only (labelled)
ENS_CFG = {"enter_threshold": 55, "disagreement_spread": 30}
MIN_TRADES_TO_DECIDE = 3


def fixture_votes(sig):
    """Deterministic stand-in specialists (a pure function of signals). NOT model output."""
    bf = sig.get("buy_flow_short_bps")
    bf = 5000 if bf is None else bf
    vel = min(10, sig.get("trades_per_100b") or 0)
    aw = max(0, min(100, bf // 100 + vel * 2 - 10))
    ti = max(0, min(100, 40 + (sig.get("price_chg_20_bps") or 0) // 100 + vel * 3))
    thr = max(sig.get("sniper_bps") or 0, (sig.get("whale_bps") or 0) - 3000)
    return {"awareness": {"score": aw}, "timing": {"score": ti},
            "risk": {"score": max(0, 100 - thr // 100), "veto": thr > 9000,
                     "size_pct": max(10, min(100, 100 - thr // 100))}}


def _cap_room(book, tok, res, reserves):
    return book.caps(tok, res[0], res[1], reserves)
# <<< end of verbatim excerpt


def run_fixture(obs_list, risk=None, cfg=None, layer=None, votes_fn=fixture_votes, crit=None, sensory=True, host=None):
    """Drive an ObservationHost + a standalone CircuitLayer over the same ordered observations.
    cfg: optional object with t2_crit / seed / gen_trades attributes (defaults above). host: optional ObservationHost to
    use (pass one to inspect token state afterwards). Returns the layer."""
    risk = risk or load_risk()
    t2, seed, gen = (getattr(cfg, "t2_crit", T2_CRIT), getattr(cfg, "seed", SEED),
                     getattr(cfg, "gen_trades", GEN_TRADES)) if cfg is not None else (T2_CRIT, SEED, GEN_TRADES)
    eng = host or ObservationHost()
    layer = layer or CircuitLayer(risk, None, t_crit=t2, seed=seed, gen_trades=gen, crit=crit)
    decided = set()
    for i, o in enumerate(obs_list, 1):
        o = dict(o)
        o.setdefault("id", i)
        eng.process(o)
        layer.on_obs(o)
        tok = o["token"]
        ts_ = eng.tokens[tok]
        if sensory and layer.sense_due(o, ts_.trades):
            layer.sense(o, signals.signals_for(ts_, o, eng.reserves.get(tok), eng), layer.tax.get(tok))
        if (o["kind"] != "trade" or tok in decided or ts_.graduated or ts_.trades < MIN_TRADES_TO_DECIDE
                or not eng.reserves.get(tok)):
            continue
        decided.add(tok)
        res = eng.reserves[tok]
        sig = signals.signals_for(ts_, o, res, eng)
        votes = votes_fn(sig)
        caps = _cap_room(layer.replica, tok, res, layer.reserves)
        d = ens.combine(votes, ens.init_weights(), caps, ENS_CFG, risk.min_order_micro)
        layer.on_votes({"token": tok, "ts": o["ts"], "obs_id": o["id"], "apply_obs": o["id"], "votes": votes,
                        "sig": sig, "cost_by": dict.fromkeys(ens.REGIONS, FIXTURE_COST_MICRO), "thr": 55,
                        "tax_bps": layer.tax.get(tok),
                        "ens": {"action": d["action"], "size_micro": d["size_micro"]}})
    return layer
