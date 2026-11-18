"""E6 'brain core' experiment logic (R2 overlay file), shared by experiments/E6_brain_core/run_e6.py,
tools/decision_trace.py and the tests.

Pipeline per synthetic world (all deterministic, SYNTHETIC_TEST data only):
  1. decision path   synthetic observations -> ObservationHost (token state, signals) -> authentic CircuitLayer:
                     thalamic attention/routing, hippocampal memory retrieval, amygdala threat, ACC conflict,
                     settle (Go/No-Go with mutual inhibition), absolute vetoes, execution stage; recorded in the
                     circuit hash chain; every decision is re-evaluated and explained (braincore.trace).
  2. evolution       the same run: performance generations (mutate) and research generations (research_mutate),
                     retirement, the circuit promotion check (circuits.evolve.promotion_check); lineage verified.
  3. selection       every decision of every candidate -> walk-forward outcome (research_eval.evaluate_decision)
                     -> selection.evaluate (promotion rule) and evidence_rule.assess (minimum-evidence rule).
                     A labelled ORACLE CONTROL policy (enters iff the HIDDEN token type is 'hot'; a placebo set of
                     the same size in the null world) is evaluated on the same decision points as c0, separately, as
                     the positive/negative control of the selection machinery. It is not a circuit and not a strategy.
Numbers produced here describe synthetic worlds only. They are not evidence of profitability, and the circuits'
evolution is not shown to improve out-of-sample performance."""
import hashlib

from .. import research_eval as RE
from .. import selection as SEL
from ..circuits import api
from ..circuits.runtime import CircuitLayer
from ..circuits.store import CircuitStore
from ..config import load_risk
from ..store import canon, sha
from . import evidence as EV
from . import trace as TR
from .feed import make_world
from .fixture import run_fixture, T2_CRIT, SEED, GEN_TRADES
from .record import EvalRecorder

N_TOKENS = 160
WORLD_FEE_BPS, WORLD_TAX_BPS = 25, 0          # per-token fee written into each synthetic 'created' payload
ARMS = (("planted", "planted", 1, WORLD_FEE_BPS, WORLD_TAX_BPS),
        ("null", "null", 1, WORLD_FEE_BPS, WORLD_TAX_BPS),
        ("planted_fee200", "planted", 1, 100, 100))      # cost arm: same planted world, per-token fee 2% (100+100)


def decision_stage(world="planted", seed=1, n_tokens=N_TOKENS, fee_bps=WORLD_FEE_BPS, tax_bps=WORLD_TAX_BPS,
                   record=True, research=None):
    """Run stages 1+2. Returns dict(obs, truth, layer, recorder, risk)."""
    risk = load_risk()
    obs, truth = make_world(world, seed, n_tokens=n_tokens, fee_bps=fee_bps, tax_bps=tax_bps)
    layer = CircuitLayer(risk, CircuitStore(), t_crit=T2_CRIT, seed=SEED, gen_trades=GEN_TRADES, research=research)
    rec = EvalRecorder()
    if record:
        with rec:
            run_fixture(obs, risk=risk, layer=layer)
    else:
        run_fixture(obs, risk=risk, layer=layer)
    return {"obs": obs, "truth": truth, "layer": layer, "recorder": rec if record else None, "risk": risk}


def placebo_hot(token, seed):
    """Null-world placebo for the oracle control: a fixed ~30% token subset (hash of token and seed)."""
    return int(hashlib.sha256(("%s:%d" % (token, seed)).encode()).hexdigest(), 16) % 10 < 3


def oracle_rows(rows_c0, truth, world, seed, st, risk):
    out = []
    for r in rows_c0:
        tok = r["token"]
        hot = truth[tok] == "hot" if world == "planted" else placebo_hot(tok, seed)
        d = {"k": "oracle:%s:%d" % (tok, r["obs_id"]), "policy": "oracle_control", "token": tok, "obs_id": r["obs_id"],
             "ts": r["ts"], "action": "enter" if hot else "hold", "cost_micro": 0}
        out.append(RE.evaluate_decision(st.db, d, EV.FEE_DEFAULT_BPS, risk.gas_micro, risk))
    return out


def _count(pairs):
    out = {}
    for a, b in pairs:
        out.setdefault(a, {})
        out[a][b] = out[a].get(b, 0) + 1
    return {a: dict(sorted(v.items())) for a, v in sorted(out.items())}


def summarize(world, seed, run, traces=None):
    obs, truth, layer, risk = run["obs"], run["truth"], run["layer"], run["risk"]
    types = {}
    for t in truth.values():
        types[t] = types.get(t, 0) + 1
    rows_ = layer.cs.chain_rows()
    out = {"world": world, "seed": seed, "observations": len(obs), "obs_sha256": sha(canon(obs)),
           "token_types": dict(sorted(types.items()))}
    dp = {"chain_head": layer.circuit_hash(), "chain_records": layer.chain.n,
          "record_types": dict(sorted(_count(("t", r["type"]) for r in rows_)["t"].items()))}
    if traces is not None:
        dp["decisions"] = len(traces)
        dp["traces_verified"] = len(traces)
        dp["outcome_by_candidate"] = _count((t["candidate"], t["outcome"]) for t in traces)
        dp["c0_reason_counts"] = dict(sorted(_count(("c0", t["reason"]) for t in traces
                                                    if t["candidate"] == "c0").get("c0", {}).items()))
        dp["c0_outcome_by_hidden_type"] = _count((truth[t["token"]], t["outcome"]) for t in traces
                                                 if t["candidate"] == "c0")
        acc = {}
        for typ, d in dp["c0_outcome_by_hidden_type"].items():
            n = sum(d.values())
            acc[typ] = {"decisions": n, "accepted_ppm": d.get("ACCEPTED", 0) * 1_000_000 // n,
                        "inhibited_ppm": d.get("INHIBITED", 0) * 1_000_000 // n}
        dp["c0_rates_by_hidden_type"] = acc
    out["decision_path"] = dp
    promos = [{"seq": r["seq"], "leading": r["candidate_id"]} for r in rows_ if r["type"] == "promotion"]
    out["evolution"] = {"performance_generations": layer.gen, "research_generations": layer.rgen,
                        "research_skips": dict(sorted(layer.skip_log.items())), "leading": layer.leading,
                        "promotion_records": promos, "lineage_problems": EV.check_lineage(layer),
                        "candidates": EV.lineage_table(layer),
                        "benchmark_view": api.benchmark_of(layer)}
    st = EV.obs_store(obs)
    rows = EV.decision_rows(layer, st, risk)
    sel = EV.select(rows)
    orc = oracle_rows(rows["c0"], truth, world, seed, st, risk)
    o = SEL.evaluate({"oracle_control": orc}, EV.SELECTION_CFG)
    m = o["models"]["oracle_control"]
    sel["oracle_control"] = {"definition": ("enter iff the hidden token type is 'hot'" if world == "planted" else
                                            "enter on a fixed ~30% placebo token subset (no planted type exists)"),
                             "entered": sum(1 for r in orc if r["action"] == "enter"),
                             "n_evaluated": m["n_evaluated"], "mean_value_ppm": m["mean_value_ppm"],
                             "lcb_ppm": m["lcb_ppm"], "vs_baseline": m["vs_baseline"], "promotable": m["promotable"],
                             "reasons": m["reasons"]}
    st.close()
    out["selection"] = sel
    return out


def pick_samples(traces):
    """Deterministic sample: the first decision of each (outcome, reason) kind of interest, c0 first."""
    want = [("ACCEPTED", None), ("INHIBITED", "threat_veto"), ("INHIBITED", "risk_veto"), ("INHIBITED", "acc_conflict"),
            ("INHIBITED", "nogo"), ("REJECTED", "no_plan"), ("REJECTED", "no_attention"), ("REJECTED", "off_regime")]
    out = []
    for oc, r in want:
        for pref in (True, False):
            hit = next((t for t in traces if t["outcome"] == oc and (r is None or TR.base_reason(t["reason"]) == r)
                        and (t["candidate"] == "c0") == pref), None)
            if hit is not None:
                out.append(hit)
                break
    exe = next((t for t in traces if t["stage"] == "execution"), None)
    if exe is not None:
        out.append(exe)
    return out


def run_all(n_tokens=N_TOKENS):
    """-> (result dict, sample traces) for every arm."""
    res = {"experiment": "E6_brain_core", "label": "SYNTHETIC_TEST",
           "scope": ("Mechanism interaction on synthetic data only. Not evidence of profitability; not evidence that "
                     "evolution improves out-of-sample performance."),
           "config": {"n_tokens": n_tokens, "t2_crit": T2_CRIT, "seed": SEED, "gen_trades": GEN_TRADES,
                      "arms": [{"arm": a, "world": w, "seed": s, "fee_bps": f, "tax_bps": t} for a, w, s, f, t in ARMS],
                      "selection_cfg": EV.SELECTION_CFG, "paper_fee_bps_shadow_books": load_risk().fee_bps},
           "arms": {}}
    samples = []
    for arm, world, seed, fee, tax in ARMS:
        run = decision_stage(world, seed, n_tokens, fee, tax, record=True)
        traces = TR.build_traces(run["layer"], run["recorder"])
        res["arms"][arm] = summarize(world, seed, run, traces)
        if arm == "planted":
            samples = pick_samples(traces)
    return res, samples
