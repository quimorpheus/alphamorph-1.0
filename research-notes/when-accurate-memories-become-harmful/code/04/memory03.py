"""SHIFT-X 03 causal predictors; no world, schedule, or decision-policy inputs.

Each factor has its own observed-feedback clock and history. Internally T is
indexed by (mode, route), R by (mode, successor). A transition likelihood is
mixed over the decoded belief; a reward likelihood uses only the chosen arm.
"""

import math
import operator
from dataclasses import dataclass

import numpy as np

from sx02 import adapt


_FLOOR = 1e-12
_FAST = .24
_CONSOLIDATION = .12
_INTERVAL = 24
_DECAY = .85
_RETRIEVE = 1.5
_RELEASE = .35


def _log_ratio(x, y):
    return math.log(max(x, _FLOOR) / max(y, _FLOOR))


def _bounded_gain(x, y):
    return max(-1., min(1., _log_ratio(x, y)))


@dataclass
class _Snapshot:
    rows: np.ndarray
    covered: np.ndarray
    evidence: float = 0.

    def overlay(self, group, current):
        mask = self.covered[group]
        if current.ndim > mask.ndim:
            mask = mask[..., None]
        return np.where(mask, self.rows[group], current)


class _Factor:
    """One factor's current estimators and FIFO of immutable learned laws."""

    def __init__(self, rows, capacity):
        self.fast = rows.copy()
        self.steady = rows.copy()
        self.transition = rows.ndim == 3
        self.support = np.zeros(rows.shape[:2])
        self.gain = np.zeros(9 if self.transition else (9, 2))
        self.capacity = capacity
        self.slots = []
        self.active = None
        self.ticks = self.created = self.evicted = 0
        self.retrieved = self.released = self.forecasts = 0

    def _weight(self, group):
        gain = np.maximum(0., self.gain[group])
        return .65 * gain / (1. + gain)

    def models(self, mode, base):
        start = mode * 3
        span = slice(start, start + 3)
        weight = self._weight(span)
        if self.transition:
            weight = weight[:, None, None]
        current = base + weight * (self.fast[span] - base)
        return self._predict(span, current)

    def _predict(self, group, current):
        return current if self.active is None else self.active.overlay(group, current)

    def _route(self, predict, p_current):
        if self.active is not None:
            p_active = predict(self.active)
            self.forecasts += 1
            self.active.evidence = _DECAY * self.active.evidence + _bounded_gain(p_active, p_current)
            if self.active.evidence < _RELEASE:
                self.active = None
                self.released += 1
            return

        best = None
        for slot in self.slots:
            p_slot = predict(slot)
            self.forecasts += 1
            slot.evidence = max(0., _DECAY * slot.evidence + _bounded_gain(p_slot, p_current))
            if slot.evidence >= _RETRIEVE and (best is None or slot.evidence > best.evidence):
                best = slot
        if best is not None:
            self.active = _Snapshot(best.rows.copy(), best.covered.copy(), best.evidence)
            self.retrieved += 1
            self._clear_evidence()

    def _clear_evidence(self):
        for slot in self.slots:
            slot.evidence = 0.

    def observe(self, group, base, outcome, *, p=None, b=None):
        gain_index = group if self.transition else (group, b)
        weight = self._weight(gain_index)
        if self.transition:
            base_col, fast_col = base[:, outcome], self.fast[group, :, outcome]
            p_base, p_fast = float(p @ base_col), float(p @ fast_col)
            current_col = base_col + weight * (fast_col - base_col)

            def predict_t(slot):
                return float(p @ np.where(slot.covered[group], slot.rows[group, :, outcome], current_col))

            predict = predict_t
        else:
            p_base, p_fast = float(base[b]), float(self.fast[group, b])
            if not outcome:
                p_base, p_fast = 1. - p_base, 1. - p_fast

            def predict_r(slot):
                if not slot.covered[group, b]:
                    return p_current
                mean = slot.rows[group, b]
                return mean if outcome else 1. - mean

            predict = predict_r

        self.forecasts += 2
        p_current = p_base + weight * (p_fast - p_base)
        self._route(predict, p_current)
        self.gain[gain_index] = _DECAY * self.gain[gain_index] + _log_ratio(p_fast, p_base)

        self.support *= .99
        if self.transition:
            adapt._update_transition(self.fast[group], p, outcome, _FAST)
            adapt._update_transition(self.steady[group], p, outcome, _CONSOLIDATION)
            self.support[group] += p
        else:
            self.fast[group, b] += _FAST * (outcome - self.fast[group, b])
            self.steady[group, b] += _CONSOLIDATION * (outcome - self.steady[group, b])
            self.support[group, b] += 1.
        self.ticks += 1
        if self.capacity and self.ticks % _INTERVAL == 0:
            self._consolidate()

    def _distance(self, a, b):
        delta = np.abs(a - b)
        return .5 * delta.sum(axis=-1) if self.transition else delta

    def _consolidate(self):
        # A row needs recent visible evidence and agreement of two rates.
        covered = (self.support >= 1.5) & (self._distance(self.fast, self.steady) <= .18)
        if not covered.any():
            return
        # A snapshot contributes something new if existing experts cannot
        # individually explain all candidate rows within the novelty margin.
        for slot in self.slots:
            close = self._distance(self.steady, slot.rows) < .22
            if np.all(~covered | (slot.covered & close)):
                return
        if len(self.slots) == self.capacity:
            self._evict()
            self.evicted += 1
        self._append(_Snapshot(self.steady.copy(), covered))
        self.created += 1

    def _append(self, slot):
        self.slots.append(slot)

    def _evict(self):
        self.slots.pop(0)


class _MarkovFactor(_Factor):
    """Sticky Bayesian filtering over current and the same learned experts.

    Per observed tick, retain the previous latent state with probability .96;
    otherwise redraw uniformly (including current). Multiply this predictive
    prior by the pre-update likelihoods, then normalize. New experts start
    with zero posterior mass; evicted mass transfers to current.
    """

    def __init__(self, rows, capacity):
        super().__init__(rows, capacity)
        self.posterior = np.ones(1)

    def _prior(self):
        return .96 * self.posterior + .04 / self.posterior.size

    def _predict(self, group, current):
        if not self.slots:
            return current
        prior = self._prior()
        result = current.copy()
        for weight, slot in zip(prior[1:], self.slots):
            result += weight * (slot.overlay(group, current) - current)
        return result

    def _route(self, predict, p_current):
        if not self.slots:
            return
        emissions = [p_current]
        emissions.extend(map(predict, self.slots))
        self.forecasts += len(self.slots)
        mass = self._prior() * np.maximum(emissions, _FLOOR)
        self.posterior = mass / mass.sum()

    def _append(self, slot):
        super()._append(slot)
        self.posterior = np.append(self.posterior, 0.)

    def _evict(self):
        super()._evict()
        self.posterior[0] += self.posterior[1]
        self.posterior = np.delete(self.posterior, 1)


def _array_bytes(value):
    """Numeric array payload only, not the Python objects around it."""
    if isinstance(value, np.ndarray):
        return value.nbytes
    if isinstance(value, (tuple, list)):
        return sum(map(_array_bytes, value))
    if hasattr(value, '__dict__'):
        return sum(map(_array_bytes, vars(value).values()))
    return 0


class Multi:
    """No-history mixture of fixed EMA rates .02, .04, .16 and .32.

    Before updating any track, reweight it by w**.9 * P_track(outcome),
    normalized in log space. Weights and tracks are local to (mode, route)
    for T and (mode, successor, terminal arm) for R. Censored observations
    do not age/update the affected group. Alarms do not alter fixed rates.
    """

    def __init__(self, initT, initR):
        t, r = adapt._initial_models(initT, initR)
        self._rates = np.array([.02, .04, .16, .32])
        n = len(self._rates)
        self._t = np.repeat(t.transpose(0, 2, 1, 3)[..., None], n, axis=-1)
        self._r = np.repeat(r[..., None], n, axis=-1)
        self._log_t = np.full((3, 3, n), -math.log(n))
        self._log_r = np.full((3, 3, 2, n), -math.log(n))
        self._forecasts_t = self._forecasts_r = 0

    @staticmethod
    def _reweight(log_weights, likelihoods):
        scores = .9 * log_weights + np.log(np.maximum(likelihoods, _FLOOR))
        log_weights[:] = scores - np.logaddexp.reduce(scores)

    def models(self, m):
        m = adapt._index(m, 3, 'm')
        t, r = self._t[m], self._r[m]
        # Reference-centered mixture keeps identical rows exactly unchanged,
        # even when an adjacent row's weights have moved.
        t0, r0 = t[..., 0], r[..., 0]
        return (t0.transpose(1, 0, 2) + np.einsum('ahki,ai->hak', t - t0[..., None], np.exp(self._log_t[m])),
                r0 + np.einsum('kbi,kbi->kb', r - r0[..., None], np.exp(self._log_r[m])))

    def observe(self, m, p, a, k, b, r, alarm=()):
        m, p, a, k, b, r = adapt._feedback(m, p, a, k, b, r)
        if k is None:
            return
        rows = self._t[m, a]
        self._reweight(self._log_t[m, a], p @ rows[:, k])
        step = p[:, None] * self._rates
        rows *= 1. - step[:, None, :]
        rows[:, k] += step
        self._forecasts_t += len(self._rates)
        if r is not None:
            means = self._r[m, k, b]
            self._reweight(self._log_r[m, k, b], means if r else 1. - means)
            means += self._rates * (r - means)
            self._forecasts_r += len(self._rates)

    def diagnostics(self):
        return dict(occupancy=0, created=0, evicted=0, retrievals=0,
                    retrieved_t=0, retrieved_r=0,
                    forecasts=self._forecasts_t + self._forecasts_r,
                    forecasts_t=self._forecasts_t, forecasts_r=self._forecasts_r,
                    hypotheses=self._log_t.size + self._log_r.size, bytes=_array_bytes(self))


class Bank:
    """Bounded episodic bank on top of a continuously updated SX02 estimator.

    Model queries never change state. Compare frozen historical laws with the
    current predictor on pre-update likelihoods; accumulate clipped discounted
    log ratios, then activate a copy or release it when its support drops.
    Unsupported rows always use the current predictor, itself a prequential
    blend of the base and a fast EMA. Consolidation uses a second EMA and
    bounded, decaying row support, never a boundary marker or regime ID.
    Capacity is per factor: at most that many dormant snapshots plus one live
    copy. Retrieval ties favor older slots and eviction is oldest-first.
    """

    def __init__(self, initT, initR, capacity=4, base='A3', variant='bank'):
        if variant not in ('bank', 'no_store', 'hmm'):
            raise ValueError(f'unknown memory variant {variant!r}')
        try:
            capacity = operator.index(capacity)
        except TypeError as exc:
            raise ValueError('capacity must be a nonnegative integer') from exc
        if capacity < 0:
            raise ValueError('capacity must be a nonnegative integer')
        capacity = 0 if variant == 'no_store' else capacity
        t, r = adapt._initial_models(initT, initR)
        self._base = Multi(t, r) if base == 'mix' else adapt.Learner(base, t, r)
        self._base_forecasts_t = self._base_forecasts_r = 0
        factor = _MarkovFactor if variant == 'hmm' else _Factor
        self._t = factor(t.transpose(0, 2, 1, 3).reshape(9, 4, 3), capacity)
        self._r = factor(r.reshape(9, 2), capacity)

    def models(self, m):
        m = adapt._index(m, 3, 'm')
        t, r = self._base.models(m)
        return self._t.models(m, t.transpose(1, 0, 2)).transpose(1, 0, 2), self._r.models(m, r)

    def observe(self, m, p, a, k, b, r, alarm=()):
        m, p, a, k, b, r = adapt._feedback(m, p, a, k, b, r)
        alarms = adapt._alarm_groups(alarm)
        if k is not None:
            base_t, base_r = self._base.models(m)
            if isinstance(self._base, adapt.Learner) and self._base.arm == 'A3':
                self._base_forecasts_t += len(self._base._t_runs[m][a].weights) + 1
                if r is not None:
                    self._base_forecasts_r += len(self._base._r_runs[m][k].weights) + 1
            self._t.observe(3 * m + a, base_t[:, a], k, p=p)
            if r is not None:
                self._r.observe(3 * m + k, base_r[k], r, b=b)
        self._base.observe(m, p, a, k, b, r, alarms)

    def recall(self):
        """Return defensive copies of live frozen laws (full T, R shapes).

        Predictions only use covered rows of these laws. A factor without a
        live copy returns None, even if its dormant store is nonempty.
        """
        t, r = self._t.active, self._r.active
        return (None if t is None else t.rows.reshape(3, 3, 4, 3).transpose(0, 2, 1, 3).copy(),
                None if r is None else r.rows.reshape(3, 3, 2).copy())

    def intervene(self, kind, seed=0):
        """Sham, delete dormant experts, or scramble their semantic labels.

        A shuffle uses a seeded, independent non-identity permutation of T
        outcomes per slot. The only non-identity R arm permutation is a swap
        (including its coverage mask). No live copy or estimator is edited.
        The HMM has no dormant predictions: all occupied states participate
        in its live mixture, so only sham is defined for that comparator.
        """
        if kind == 'sham':
            return
        if kind not in ('erase', 'shuffle'):
            raise ValueError(f'unknown intervention {kind!r}')
        if isinstance(self._t, _MarkovFactor):
            raise ValueError('the HMM has no dormant experts to intervene on')
        if kind == 'erase':
            self._t.slots.clear()
            self._r.slots.clear()
            return
        rng = np.random.default_rng(seed)
        permutations = ((1, 2, 0), (2, 0, 1))
        for slot in self._t.slots:
            slot.rows = slot.rows[..., permutations[rng.integers(len(permutations))]]
        for slot in self._r.slots:
            slot.rows = slot.rows[..., ::-1].copy()
            slot.covered = slot.covered[..., ::-1].copy()
        self._t._clear_evidence()
        self._r._clear_evidence()

    def diagnostics(self):
        """Current occupancy and numeric bytes; cumulative scalar likelihoods.

        Hypotheses counts retained base laws, two EMA laws per T/R group,
        and dormant/live snapshots (one law table per snapshot). Forecasts
        count pre-update likelihoods, including base filter components but
        excluding model queries and evaluator work.
        """
        base_t, base_r = self._base_forecasts_t, self._base_forecasts_r
        if isinstance(self._base, Multi):
            base_count = self._base._log_t.size + self._base._log_r.size
            base_t, base_r = self._base._forecasts_t, self._base._forecasts_r
        elif self._base.arm == 'A3':
            base_count = sum(len(run.weights) for grid in (self._base._t_runs, self._base._r_runs)
                             for mode in grid for run in mode)
        else:
            base_count = 18
        result = dict(
            bytes=_array_bytes(self),
            hypotheses=base_count + 36 + sum(len(f.slots) + (f.active is not None) for f in (self._t, self._r)),
            forecasts_t=self._t.forecasts + base_t,
            forecasts_r=self._r.forecasts + base_r,
        )
        result['forecasts'] = result['forecasts_t'] + result['forecasts_r']
        for key, getter in (('occupancy', lambda f: len(f.slots)), ('created', lambda f: f.created),
                            ('evicted', lambda f: f.evicted), ('retrieved', lambda f: f.retrieved),
                            ('released', lambda f: f.released)):
            t, r = getter(self._t), getter(self._r)
            result[f'{key}_t'], result[f'{key}_r'] = t, r
            result['retrievals' if key == 'retrieved' else key] = t + r
        return result
