"""SHIFT-X 04 causal arbitration over the unchanged SX02 A3 and SX03 Multi."""

import operator

import numpy as np

from memory03 import Multi, _Factor, _Snapshot, _array_bytes, _FAST, _CONSOLIDATION, _INTERVAL
from sx02 import adapt


GATE_THRESHOLDS = (.08, .14, .22)
_SHARE_MATCHED = .10
_GATE_TICKS = 6
_GATE_PEAK = .75


class _Overlay(_Factor):
    """SX03 snapshot routing against the unmodified gated base predictor."""

    def __init__(self, rows, capacity):
        super().__init__(rows, capacity)
        del self.gain  # No fast-vs-base evidence or arbitration here.

    def observe(self, group, base, outcome, *, p=None, b=None):
        if self.active is not None or self.slots:
            if self.transition:
                col = base[:, outcome]
                current = float(p @ col)

                def predict_t(slot):
                    return float(p @ np.where(slot.covered[group], slot.rows[group, :, outcome], col))

                predict = predict_t
            else:
                current = float(base[b] if outcome else 1 - base[b])

                def predict(slot):
                    if not slot.covered[group, b]:
                        return current
                    mean = slot.rows[group, b]
                    return mean if outcome else 1 - mean

            self.forecasts += 1  # Likelihood under the gated base.
            self._route(predict, current)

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
        if self.ticks % _INTERVAL == 0:
            self._consolidate()

    def _consolidate(self):
        # Same SX03 proposal and novelty tests. Even the no-store gate
        # evaluates coverage on the same clock, but cannot admit a proposal.
        covered = (self.support >= 1.5) & (self._distance(self.fast, self.steady) <= .18)
        if not covered.any() or not self.capacity:
            return
        for slot in self.slots:
            close = self._distance(self.steady, slot.rows) < .22
            if np.all(~covered | (slot.covered & close)):
                return
        if len(self.slots) == self.capacity:
            self._evict()
            self.evicted += 1
        self._append(_Snapshot(self.steady.copy(), covered))
        self.created += 1


class Fusion:
    """Fixed mixture, Fixed Share, or Fixed Share + newborn guard.

    ``parameter`` is the Multi weight (fixed), the symmetric share rate
    (share), or the A3 newborn-posterior threshold (gate). Each T (m,a) or
    R (m,k,b) starts equally weighted in the adaptive variants. Update
    the Multi weight by Bayes on both pre-update emissions, then mix that
    weight with 1/2 by the share rate. Gate always uses share .10.

    Gate uses A3's exact newborn mass after the observed update to set a
    six-feedback-tick countdown for that group. Predictions multiply the
    Multi weight by 1 - .75 * remaining / 6; further threshold crossings
    refresh the countdown. This never changes the underlying share or
    expert updates. Unseen groups and censored items do not age.
    ``slow_ablate`` predicts with A3 alone while continuing to update Multi.
    Gate supports no dormant storage (capacity 0) or two slots per factor.
    Both gates run the same consolidation shadows; snapshots can overlay
    only covered rows and never change the base learners or arbitration.
    """

    def __init__(self, T, R, kind='share', parameter=.10, capacity=0):
        if kind not in ('fixed', 'share', 'gate', 'slow_ablate'):
            raise ValueError(f'unknown arbitration kind {kind!r}')
        try:
            parameter = float(parameter)
            capacity = operator.index(capacity)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError('parameter must be a probability and capacity an integer') from exc
        if not 0 <= parameter <= 1:
            raise ValueError('parameter must be in [0, 1]')
        if capacity not in (0, 2) or (capacity and kind != 'gate'):
            raise ValueError('capacity must be 0, or 2 for gate')
        if kind == 'slow_ablate':
            kind, parameter = 'fixed', 0.
        self._kind = kind
        self._parameter = parameter
        self._a3 = adapt.Learner('A3', T, R)
        self._multi = Multi(T, R)
        self._a3_forecasts = [0, 0]
        if kind != 'fixed':
            self._wt = np.full((3, 3), .5)
            self._wr = np.full((3, 3, 2), .5)
        if kind == 'gate':
            self._guard_t = np.zeros_like(self._wt, dtype=np.int8)
            self._guard_r = np.zeros_like(self._wr, dtype=np.int8)
            self._t = _Overlay(self._a3._t.transpose(0, 2, 1, 3).reshape(9, 4, 3), capacity)
            self._r = _Overlay(self._a3._r.reshape(9, 2), capacity)
        else:
            self._t = self._r = None

    def _weights(self, m):
        wt, wr = self._wt[m], self._wr[m]
        if self._kind == 'gate':
            wt = wt * (1 - (_GATE_PEAK / _GATE_TICKS) * self._guard_t[m])
            wr = wr * (1 - (_GATE_PEAK / _GATE_TICKS) * self._guard_r[m])
        return wt[None, :, None], wr

    def models(self, m):
        m = adapt._index(m, 3, 'm')
        a3_t, a3_r = self._a3.models(m)
        multi_t, multi_r = self._multi.models(m)
        wt, wr = ((self._parameter, self._parameter) if self._kind == 'fixed' else self._weights(m))
        t, r = a3_t + wt * (multi_t - a3_t), a3_r + wr * (multi_r - a3_r)
        if self._t is not None and self._r is not None:
            span = slice(3 * m, 3 * m + 3)
            t = self._t._predict(span, t.transpose(1, 0, 2)).transpose(1, 0, 2)
            r = self._r._predict(span, r)
        return t, r

    @staticmethod
    def _share(weight, a3, multi, rate):
        # If both weighted emissions are zero the observation cannot adjudicate.
        mass = weight * multi
        total = mass + (1 - weight) * a3
        posterior = mass / total if total else weight
        return (1 - rate) * posterior + rate / 2

    def observe(self, m, p, a, k, b, r, alarm=()):
        m, p, a, k, b, r = adapt._feedback(m, p, a, k, b, r)
        alarms = adapt._alarm_groups(alarm)
        if k is None:
            return
        if self._kind != 'fixed':
            rate = _SHARE_MATCHED if self._kind == 'gate' else self._parameter
            t, q = self._a3.models(m)
            u, v = self._multi.models(m)
            if self._t is not None and self._r is not None:
                wt, wr = self._weights(m)
                base_t = t[:, a] + wt[0, a, 0] * (u[:, a] - t[:, a])
                self._t.observe(3 * m + a, base_t, k, p=p)
                if r is not None:
                    base_r = q[k] + wr[k] * (v[k] - q[k])
                    self._r.observe(3 * m + k, base_r, r, b=b)
            self._wt[m, a] = self._share(self._wt[m, a], p @ t[:, a, k], p @ u[:, a, k], rate)
            if r is not None:
                x, y = q[k, b], v[k, b]
                self._wr[m, k, b] = self._share(self._wr[m, k, b], x if r else 1 - x,
                                                y if r else 1 - y, rate)
        self._a3_forecasts[0] += len(self._a3._t_runs[m][a].weights) + 1
        if r is not None:
            self._a3_forecasts[1] += len(self._a3._r_runs[m][k].weights) + 1
        self._a3.observe(m, p, a, k, b, r, alarms)
        self._multi.observe(m, p, a, k, b, r, alarms)
        if self._kind == 'gate':
            self._guard(self._guard_t, (m, a), self._a3._t_runs[m][a])
            if r is not None:
                self._guard(self._guard_r, (m, k, b), self._a3._r_runs[m][k])

    def _guard(self, clocks, group, run):
        # SX02 prepends and always keeps the newborn; no other slot has a fixed age.
        clocks[group] = (_GATE_TICKS if run.weights[0] >= self._parameter
                         else max(0, clocks[group] - 1))

    def recall(self):
        """Independent copies of live law tables, or None for inactive factors."""
        t = None if self._t is None else self._t.active
        r = None if self._r is None else self._r.active
        return (None if t is None else t.rows.reshape(3, 3, 4, 3).transpose(0, 2, 1, 3).copy(),
                None if r is None else r.rows.reshape(3, 3, 2).copy())

    def intervene(self, kind, seed=0):
        """Preserve the live state; erase or perturb only dormant slots.

        Content uses a seeded 3-cycle per covered T row and exchanges the
        two Bernoulli outcomes of each covered R row (not the arms).
        """
        if kind == 'sham':
            return
        if kind not in ('erase', 'content'):
            raise ValueError(f'unknown intervention {kind!r}')
        if self._t is None or self._r is None:
            return
        if kind == 'erase':
            self._t.slots.clear()
            self._r.slots.clear()
            return
        rng = np.random.default_rng(seed)
        for slot in self._t.slots:
            rows = slot.rows[slot.covered]
            shifts = rng.integers(1, 3, (len(rows), 1))
            columns = (np.arange(3) + shifts) % 3
            slot.rows[slot.covered] = np.take_along_axis(rows, columns, axis=-1)
        for slot in self._r.slots:
            slot.rows[slot.covered] = 1 - slot.rows[slot.covered]

    def diagnostics(self):
        """Numeric array payload, retained laws and scored pre-update likelihoods.

        Hypotheses include A3 run lengths, Multi tracks, both consolidation
        shadows per group, and each dormant/live snapshot. Forecasts include
        component, share and memory-routing emissions, not model queries.
        """
        result = dict(bytes=_array_bytes(self), hypotheses=0)
        stats = ('created', 'evicted', 'retrieved', 'released')
        for i, (name, factor, runs, weights, forecasts) in enumerate((
                ('t', self._t, self._a3._t_runs, self._multi._log_t, self._multi._forecasts_t),
                ('r', self._r, self._a3._r_runs, self._multi._log_r, self._multi._forecasts_r))):
            count = sum(len(run.weights) for row in runs for run in row) + weights.size
            occupancy = 0 if factor is None else len(factor.slots)
            active = int(factor is not None and factor.active is not None)
            if factor is not None:
                count += 2 * len(factor.fast) + occupancy + active
            scored = self._a3_forecasts[i] + forecasts
            if self._kind != 'fixed':
                scored += 2 * (forecasts // len(self._multi._rates))
            result['hypotheses'] += count
            result[f'forecasts_{name}'] = scored + (0 if factor is None else factor.forecasts)
            result[f'occupancy_{name}'], result[f'active_{name}'] = occupancy, active
            for key in stats:
                result[f'{key}_{name}'] = 0 if factor is None else getattr(factor, key)
        for key in ('forecasts', 'occupancy', 'active', *stats):
            result['retrievals' if key == 'retrieved' else key] = result[f'{key}_t'] + result[f'{key}_r']
        return result
