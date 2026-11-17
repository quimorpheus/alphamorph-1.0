"""Execution cost model interface (gas per fill, entry/exit latency in seconds, fill rule).

DEFAULT = `calibrated()`: degenbrain/execmodel.py parameters (docs/execmodel-params.json, 72 real round trips):
  * gas per fill = execmodel.GasModel.per_fill_micro() (buy + sell + the per-trip approve, amortised over 2 fills);
  * entry latency = empirical inverse-ECDF (execmodel.LatencyModel) of decision obs -> landed buy, seconds (n=40);
  * exit latency  = empirical inverse-ECDF of exit decision obs -> landed sell, seconds (n=37);
  * fill rule "state_at_landing": a tx landing at t is priced on the curve state in force at t (the last valid trade
    with ts < t), the execmodel convention (reserves at the START of the landing block). Exits likewise: the sell is
    priced on the state in force at trigger + exit latency.
Draws are DETERMINISTIC: u = sha256(seed, side, opportunity id) -> quantile(u), so every genome evaluated on the same
opportunity sees the same draws (paired comparisons stay paired) and a re-run reproduces bit-identically.
Load dependence (EXEC-RECON: delay rises with feed load, Spearman 0.38-0.45, one night): `LoadBinnedLatency` = two
empirical ECDFs split at the calibration median of the feed-load covariate (observations in the 600 blocks before the
decision), selected per opportunity by `opp["load600b"]`. Indicative only -> sensitivity variant, not the default.

The former stop-gap (gas 2 micro-ETH per fill, fixed 10 s entry latency, fill at the first valid observation at or after
decision + latency, exits at the triggering observation) is kept as `stopgap()` / variant "stopgap_gas2_lat10"."""
import hashlib
import json
import os

from .genome import canon, sha256

WEI_MICRO = 10 ** 12
PARAMS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs",
                           "execmodel-params.json")
LOAD_CALIB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "latency_load_calib.json")
FILL_RULES = ("first_at_or_after", "state_at_landing")


def _u(seed, side, key):
    """Deterministic uniform in [0, 1) from (seed, side, key)."""
    h = int(hashlib.sha256(("%d:%s:%s" % (seed, side, key)).encode()).hexdigest()[:13], 16)
    return h / float(1 << 52)


class FixedLatency:
    def __init__(self, seconds):
        self.seconds = float(seconds)

    def draw(self, opp_id, opp=None):
        return self.seconds

    def to_dict(self):
        return {"kind": "fixed", "s": self.seconds}


class EmpiricalLatency:
    """Draws from a list of observed latencies (seconds), optionally scaled (e.g. 1.5 for +50% sensitivity)."""

    def __init__(self, samples, scale=1.0, seed=0):
        if not samples:
            raise ValueError("empty latency sample")
        self.samples = sorted(float(x) for x in samples)
        self.scale, self.seed = float(scale), int(seed)

    def draw(self, opp_id, opp=None):
        h = int(hashlib.sha256(("%d:%s" % (self.seed, opp_id)).encode()).hexdigest()[:12], 16)
        return self.samples[h % len(self.samples)] * self.scale

    def to_dict(self):
        return {"kind": "empirical", "n": len(self.samples), "scale": self.scale, "seed": self.seed,
                "samples_hash": sha256(canon(self.samples))}


class CalibratedLatency:
    """execmodel.LatencyModel (empirical inverse CDF, linear interpolation) with deterministic per-key draws."""

    def __init__(self, samples, scale=1.0, seed=0, side="entry", source=""):
        from ..execmodel import LatencyModel
        self.model = LatencyModel(samples)
        self.samples = list(self.model.xs)
        self.scale, self.seed, self.side, self.source = float(scale), int(seed), side, source

    def draw(self, key, opp=None):
        return self.model.quantile(_u(self.seed, self.side, key)) * self.scale

    def to_dict(self):
        return {"kind": "execmodel_ecdf", "side": self.side, "n": len(self.samples), "scale": self.scale,
                "seed": self.seed, "samples_hash": sha256(canon(self.samples)), "source": self.source,
                "median": self.model.quantile(0.5), "p10": self.model.quantile(0.1), "p90": self.model.quantile(0.9)}


class LoadBinnedLatency:
    """Two execmodel ECDFs (low / high feed load) split at the calibration median of the load covariate. The covariate
    of an opportunity is opp['load600b'] (recorded observations in the 600 blocks up to the decision block, the same
    definition execrecon used). Falls back to the pooled ECDF when the opportunity carries no load."""

    def __init__(self, pairs, scale=1.0, seed=0, side="entry", source=""):
        from ..execmodel import LatencyModel
        pairs = sorted((int(l), float(x)) for l, x in pairs)
        loads = [l for l, _ in pairs]
        self.threshold = loads[len(loads) // 2]
        lo = [x for l, x in pairs if l < self.threshold]
        hi = [x for l, x in pairs if l >= self.threshold]
        self.lo, self.hi, self.all = LatencyModel(lo), LatencyModel(hi), LatencyModel([x for _, x in pairs])
        self.scale, self.seed, self.side, self.source = float(scale), int(seed), side, source
        self.n = len(pairs)

    def draw(self, key, opp=None):
        u = _u(self.seed, self.side, key)
        load = None if opp is None else opp.get("load600b")
        m = self.all if load is None else (self.hi if load >= self.threshold else self.lo)
        return m.quantile(u) * self.scale

    def to_dict(self):
        return {"kind": "execmodel_ecdf_load2", "side": self.side, "n": self.n, "threshold_load600b": self.threshold,
                "median_low": self.lo.quantile(0.5), "median_high": self.hi.quantile(0.5), "scale": self.scale,
                "seed": self.seed, "source": self.source}


class CostModel:
    """gas_micro_per_fill: flat gas per fill (entry and exit) in micro-ETH (float allowed; converted to wei).
    latency: object with draw(opp_id) -> seconds (entry). exit_latency_s: seconds between an exit trigger and the
    sell fill. fill_rule 'first_at_or_after' = entry at the first valid observation of the token with ts >= decision
    ts + latency (spec default). sell_cap_frac: a sell whose gross exceeds this fraction of the REAL quote reserve
    (vQuote - phantom) is flagged 'exceeds_real_reserve' (such sells revert on chain)."""

    def __init__(self, gas_micro_per_fill=2.0, latency=None, exit_latency_s=0.0, fill_rule="first_at_or_after",
                 sell_cap_frac_bps=5000, label="default", exit_latency=None, version=None):
        self.gas_micro_per_fill = float(gas_micro_per_fill)
        self.gas_wei = int(round(self.gas_micro_per_fill * WEI_MICRO))
        self.latency = latency if latency is not None else FixedLatency(10.0)
        self.exit_latency_s = float(exit_latency_s)
        self.exit_latency = exit_latency          # object with draw(key, opp) (calibrated) or None (fixed seconds)
        if fill_rule not in FILL_RULES:
            raise ValueError("unsupported fill_rule %r" % fill_rule)
        self.fill_rule = fill_rule
        self.sell_cap_frac_bps = int(sell_cap_frac_bps)
        self.label = label
        self.version = version or "lab-stopgap-v1"

    def entry_latency(self, opp):
        return self.latency.draw(opp["id"], opp)

    def exit_latency_for(self, opp, n_exit=0):
        if self.exit_latency is not None:
            return self.exit_latency.draw("%s:%d" % (opp["id"], n_exit), opp)
        return self.exit_latency_s

    def has_exit_latency(self):
        return self.exit_latency is not None or self.exit_latency_s > 0

    def to_dict(self):
        d = {"gas_wei": self.gas_wei, "latency": self.latency.to_dict(), "exit_latency_s": self.exit_latency_s,
             "fill_rule": self.fill_rule, "sell_cap_frac_bps": self.sell_cap_frac_bps}
        if self.exit_latency is not None:      # keys added only for calibrated models: stop-gap hashes are unchanged
            d["exit_latency"] = self.exit_latency.to_dict()
            d["version"] = self.version
        return d

    def hash(self):
        return sha256(canon(self.to_dict()))


def load_params(path=None):
    with open(path or PARAMS_PATH) as f:
        return json.load(f)


def params_hash(path=None):
    with open(path or PARAMS_PATH, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def calibrated(gas_scale=1.0, latency_scale=1.0, exit_latency_scale=None, load=False, seed=0, params_path=None,
               label="calibrated"):
    """The calibrated execmodel cost model (default). Scales are for the pre-declared sensitivity set."""
    from ..execmodel import GasModel
    p = load_params(params_path)
    ph = params_hash(params_path)[:16]
    src = "docs/execmodel-params.json sha256:%s" % ph
    gas = GasModel.from_params(p).per_fill_micro() * gas_scale
    xs = latency_scale if exit_latency_scale is None else exit_latency_scale
    if load:
        with open(LOAD_CALIB_PATH) as f:
            lc = json.load(f)
        lat = LoadBinnedLatency(lc["entry"], latency_scale, seed, "entry", "latency_load_calib.json")
        xlat = LoadBinnedLatency(lc["exit"], xs, seed, "exit", "latency_load_calib.json")
    else:
        lm = p["latency_model"]
        lat = CalibratedLatency(lm["entry_s"]["samples"], latency_scale, seed, "entry", src)
        xlat = CalibratedLatency(lm["exit_s"]["samples"], xs, seed, "exit", src)
    return CostModel(gas, lat, fill_rule="state_at_landing", label=label, exit_latency=xlat,
                     version="execmodel-params/1@%s" % ph)


def stopgap():
    """The former stop-gap model (lab-stopgap-v1), kept for sensitivity / comparison."""
    return CostModel(label="stopgap_gas2_lat10")


def default():
    return calibrated()


def calibrated_variants():
    """EXP-TI-1 sensitivity set around the calibrated model (+ the stop-gap and paper references)."""
    return {
        "calibrated": calibrated(),
        "gas_minus50": calibrated(gas_scale=0.5, label="gas_minus50"),
        "gas_plus50": calibrated(gas_scale=1.5, label="gas_plus50"),
        "latency_plus50": calibrated(latency_scale=1.5, label="latency_plus50"),
        "exit_latency_zero": calibrated(exit_latency_scale=0.0, label="exit_latency_zero"),
        "load_binned_latency": calibrated(load=True, label="load_binned_latency"),
        "stopgap_gas2_lat10": stopgap(),
        "paper_gas10_lat0": CostModel(10.0, FixedLatency(0.0), label="paper_gas10_lat0"),
    }


def sensitivity_variants(base_gas=2.0, base_latency_s=10.0):
    """STOP-GAP sensitivity set (kept for the appendix comparison): +-50% gas, +50% latency, paper gas, zero latency (paper-like), slow exits."""
    return {
        "default_gas2_lat10": CostModel(base_gas, FixedLatency(base_latency_s), label="default_gas2_lat10"),
        "gas_minus50": CostModel(base_gas * 0.5, FixedLatency(base_latency_s), label="gas_minus50"),
        "gas_plus50": CostModel(base_gas * 1.5, FixedLatency(base_latency_s), label="gas_plus50"),
        "latency_plus50": CostModel(base_gas, FixedLatency(base_latency_s * 1.5), label="latency_plus50"),
        "paper_gas10_lat0": CostModel(10.0, FixedLatency(0.0), label="paper_gas10_lat0"),
        "exit_latency10": CostModel(base_gas, FixedLatency(base_latency_s), exit_latency_s=10.0, label="exit_latency10"),
    }


def max_latency_s(cm):
    """Upper bound of entry + exit latency of a cost model (for the purge gap)."""
    def mx(lat):
        if lat is None:
            return 0.0
        if isinstance(lat, FixedLatency):
            return lat.seconds
        if isinstance(lat, LoadBinnedLatency):
            return max(lat.all.xs) * lat.scale
        return max(lat.samples) * getattr(lat, "scale", 1.0)
    return mx(cm.latency) + (mx(cm.exit_latency) if cm.exit_latency is not None else cm.exit_latency_s)
