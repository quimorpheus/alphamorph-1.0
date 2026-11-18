"""Dopamine reward-prediction-error plasticity. Pure integer functions.

Only VALIDATED closed paper outcomes (a realised Book.sell, net of fees/gas) call rpe_update; counterfactual
outcomes of abstentions are accounted separately (CFStats) and NEVER change weights."""
from .model import PPM, WMAX, SPECIALISTS, mulppm, clamp, ekey, GO, NOGO
from .engine import SENSORY

PRED_SCALE_PPM = 100_000      # predicted return at full go-vs-nogo margin (10%)
CLIP_PPM = 200_000            # |RPE| beyond 20% return saturates
DA_RATE_PPM = 250_000         # EMA rate of the dopamine surprise level (feeds the ACC)
FRICTION_RATE_PPM = 150_000


def predicted_ret(margin_ppm):
    return mulppm(margin_ppm, PRED_SCALE_PPM)


def rpe(actual_ret_ppm, margin_ppm):
    """(rpe_ppm, normalised in [-PPM, PPM])."""
    r = actual_ret_ppm - predicted_ret(margin_ppm)
    return r, clamp(r * PPM // CLIP_PPM, -PPM, PPM)


def rpe_update(weights, priors, contribs, actual_ret_ppm, margin_ppm, lr_ppm, decay_ppm):
    """contribs: [[edge_key, sign, signed_src_activation]] recorded at decision time. A better-than-predicted outcome
    (RPE>0) strengthens edges that promoted the Go drive and weakens those that promoted No-Go; RPE<0 the reverse.
    Then exponential decay toward the prior and a hard clip to [0, WMAX]. Returns (new_weights, info)."""
    r, norm = rpe(actual_ret_ppm, margin_ppm)
    new = dict(weights)
    deltas = {}
    for key, sg, a in contribs:
        src, dst = key.split(">")
        if src not in SENSORY or key not in new:
            continue                             # recurrent/competition edges keep their structural weights
        direction = sg if dst == GO else -sg
        d = mulppm(mulppm(lr_ppm, norm), a) * direction
        deltas[key] = deltas.get(key, 0) + d
    for key in sorted(new):
        w = new[key] + deltas.get(key, 0)
        w += mulppm(priors.get(key, new[key]) - w, decay_ppm)
        new[key] = clamp(w, 0, WMAX)
    return new, {"actual_ppm": actual_ret_ppm, "pred_ppm": predicted_ret(margin_ppm), "rpe_ppm": r, "norm_ppm": norm,
                 "deltas": {k: deltas[k] for k in sorted(deltas)}}


def da_update(da_ppm, norm_ppm):
    """Surprise level: EMA of |normalised RPE|."""
    return da_ppm + mulppm(abs(norm_ppm) - da_ppm, DA_RATE_PPM)


def friction_update(pred_ppm, realized_ppm):
    """Cerebellum: calibrate the predicted round-trip friction toward the realised one (EMA)."""
    return pred_ppm + mulppm(realized_ppm - pred_ppm, FRICTION_RATE_PPM)


class CFStats:
    """Counterfactual (never traded) paper outcomes of abstentions. Reported separately from real shadow trades.
    SELECTION BIAS: abstained tokens are the ones the circuit judged worse, the sample is not random, and they are
    entered at a fixed small notional at the abstention time; so the report always carries n and a ~95% band and the
    label COUNTERFACTUAL. It must never be read as a trade record and never feeds weights, memory or promotion."""
    __slots__ = ("n", "sum_ret", "sum_sq", "missed", "avoided", "wins")
    Z95_MILLI = 1960

    def __init__(self):
        self.n = self.sum_ret = self.sum_sq = self.missed = self.avoided = self.wins = 0

    def add(self, ret_ppm):
        self.n += 1
        self.sum_ret += ret_ppm
        self.sum_sq += ret_ppm * ret_ppm
        if ret_ppm > 0:
            self.missed += ret_ppm
            self.wins += 1
        else:
            self.avoided += -ret_ppm

    def band_ppm(self):
        """(lo, hi) ~95% band of the mean counterfactual return in ppm; None while n < 2."""
        if self.n < 2:
            return None
        mean = self.sum_ret / self.n
        var = max(0.0, (self.sum_sq - self.n * mean * mean) / (self.n - 1))
        half = self.Z95_MILLI * (var / self.n) ** 0.5 / 1000
        return int(mean - half), int(mean + half)

    def as_dict(self):
        b = self.band_ppm()
        return {"closed": self.n, "missed_opportunity_ppm": self.missed // self.n if self.n else 0,
                "avoided_loss_ppm": self.avoided // self.n if self.n else 0,
                "mean_ret_ppm": self.sum_ret // self.n if self.n else 0, "label": "COUNTERFACTUAL",
                "band95_ppm": list(b) if b else None, "n": self.n,
                "selection_bias": "abstentions are self-selected and fixed-notional; not a trade record"}
