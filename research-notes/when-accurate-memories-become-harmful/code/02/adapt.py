"""SHIFT-X 02 online models. Inputs are visible mode, decoded belief and feedback.

Each learner owns its model, and every arm starts with the same predictions.
``models(m)`` returns copies. ``observe`` takes an optional semantic successor
``k`` and, when available, the chosen terminal action ``b`` and binary reward
``r``. An alarm is a ('T', mode, route) or ('R', mode, successor) triple;
``alarm`` may be None, a single triple, or a collection of triples. The caller
must share the detector's rule, not the learners' model state.
"""

import math
import operator

import numpy as np


ADAPTS = ('A0', 'A1', 'A2', 'A3', 'A4', 'A5')
_BASE_RATE = .04
_FAST_RATE = .16
_FAST_STEPS = 8
_HAZARD = .04
_MAX_HYPOTHESES = 32


def _index(value, upper, name):
    try:
        value = operator.index(value)
    except TypeError as exc:
        raise ValueError(f'{name} must be an integer in [0, {upper})') from exc
    if not 0 <= value < upper:
        raise ValueError(f'{name} must be an integer in [0, {upper})')
    return value


def _simplex(value):
    return (np.isfinite(value).all() and (value >= 0).all()
            and np.allclose(value.sum(axis=-1), 1., rtol=0., atol=1e-7))


def _initial_models(initT, initR):
    t, r = np.array(initT, dtype=float, copy=True), np.array(initR, dtype=float, copy=True)
    if t.shape != (3, 4, 3, 3) or not _simplex(t):
        raise ValueError('initT must contain categorical laws of shape (3, 4, 3, 3)')
    if r.shape != (3, 3, 2) or not np.isfinite(r).all() or ((r < 0) | (r > 1)).any():
        raise ValueError('initR must contain Bernoulli means of shape (3, 3, 2)')
    return t, r


def _feedback(m, p, a, k, b, r):
    m, a = _index(m, 3, 'm'), _index(a, 3, 'a')
    p = np.asarray(p, dtype=float)
    if p.shape != (4,) or not _simplex(p):
        raise ValueError('p must be a probability vector of shape (4,)')
    k = None if k is None else _index(k, 3, 'k')
    b = None if b is None else _index(b, 2, 'b')
    if k is None and b is not None:
        raise ValueError('a terminal action requires a successor')
    if r is not None:
        if k is None or b is None or r not in (0, 1):
            raise ValueError('reward requires a successor, terminal action and binary outcome')
        r = int(r)
    return m, p, a, k, b, r


def _update_transition(rows, belief, successor, rate):
    # Fractional eligibility by the decoded belief; unassigned rows do not move.
    step = rate * belief
    rows *= (1. - step[:, None])
    rows[:, successor] += step


def _alarm_groups(alarm):
    if alarm is None:
        return ()
    signals = tuple(alarm)
    if len(signals) == 3 and isinstance(signals[0], str):
        signals = (signals,)
    result = []
    for kind, m, j in signals:
        if kind not in ('T', 'R'):
            raise ValueError(f'unknown alarm kind {kind!r}')
        result.append((kind, _index(m, 3, 'alarm mode'), _index(j, 3, 'alarm group')))
    return result


class Detector:
    """Common two-rate, predictive log-likelihood CUSUM, one per T/R group.

    The slow (.02) and fast (.25) shadows begin at the same pretrained means.
    Score = max(0, score + log(P_fast(y)/P_slow(y)) - .03), using the
    predictions *before* either shadow sees y. On firing, re-anchor only the
    affected slow group to its updated fast shadow, and zero its score. Missing
    observations neither score nor age a group. The default threshold (2.5
    nats) is a configurable starting value, not a calibrated false-alarm rate.
    Each policy needs its own detector instance over its own visible history.
    """

    def __init__(self, initT, initR, *, threshold=2.5):
        self._slow_t, self._slow_r = _initial_models(initT, initR)
        self._fast_t, self._fast_r = self._slow_t.copy(), self._slow_r.copy()
        self._t_score, self._r_score = np.zeros((3, 3)), np.zeros((3, 3))
        self._threshold = float(threshold)
        if not math.isfinite(self._threshold) or self._threshold <= 0.:
            raise ValueError('threshold must be positive and finite')

    def _fire(self, scores, m, j, slow, fast):
        ratio = max(fast, 1e-12) / max(slow, 1e-12)
        score = max(0., scores[m, j] + math.log(ratio) - .03)
        fired = score >= self._threshold
        scores[m, j] = 0. if fired else score
        return fired

    def observe(self, m, p, a, k, b, r):
        """Consume visible feedback and return triples, transition before reward."""
        m, p, a, k, b, r = _feedback(m, p, a, k, b, r)
        if k is None:
            return ()
        alarms = []
        slow_t, fast_t = self._slow_t[m, :, a], self._fast_t[m, :, a]
        fire_t = self._fire(self._t_score, m, a, p @ slow_t[:, k], p @ fast_t[:, k])
        _update_transition(slow_t, p, k, .02)
        _update_transition(fast_t, p, k, .25)
        if fire_t:
            slow_t[:] = fast_t
            alarms.append(('T', m, a))
        if r is not None:
            slow_r, fast_r = self._slow_r[m, k], self._fast_r[m, k]
            slow, fast = slow_r[b], fast_r[b]
            fire_r = self._fire(self._r_score, m, k, slow if r else 1 - slow,
                                fast if r else 1 - fast)
            slow_r[b] += .02 * (r - slow)
            fast_r[b] += .25 * (r - fast)
            if fire_r:
                slow_r[:] = fast_r
                alarms.append(('R', m, k))
        return tuple(alarms)


class _RunMixture:
    """Bounded online changepoint posterior for a group of categorical laws.

    Each observed group tick has constant hazard. Continuations predict from
    their posterior counts; the newborn predicts from a flat law (one count
    per outcome). Form masses with these pre-update predictives, add the
    current observation to every survivor, and mix their posterior means.
    Keep the newborn plus the 31 largest continuation masses (newer wins
    exact ties). Time is observed feedback per group, not wall-clock rounds.

    For T, predict by mixing over decoded p, then add fractional counts p;
    this is a soft-count approximation, not exact inference over latent h.
    For R the chosen b is observed (one-hot eligibility; binary outcomes).
    """

    def __init__(self, means, hazard):
        self._hazard = hazard
        self._flat = np.ones_like(means)
        self._counts = (means * means.shape[-1])[None, ...]
        self._means = means[None, ...].copy()
        self.weights = np.ones(1)

    def observe(self, eligibility, outcome):
        continuation = (1. - self._hazard) * self.weights * (self._means[:, :, outcome] @ eligibility)
        keep = np.arange(len(continuation))
        if len(keep) >= _MAX_HYPOTHESES:
            keep = np.sort(np.argsort(-continuation, kind='stable')[:_MAX_HYPOTHESES - 1])
        self.weights = np.concatenate(([self._hazard / self._flat.shape[-1]], continuation[keep]))
        self.weights /= self.weights.sum()
        self._counts = np.concatenate((self._flat[None, ...], self._counts[keep]), axis=0)
        self._counts[:, :, outcome] += eligibility
        self._means = self._counts / self._counts.sum(axis=-1, keepdims=True)
        return np.einsum('i,ijk->jk', self.weights, self._means)


class Learner:
    """A0 mild EMA; A1 global reset; A2 selective reset; A3 regime mixture;
    A4 higher-recency EMA; A5 selective fast EMA without erasure.

    A1/A2 reset to exactly flat *after* the triggering feedback, thereby
    discarding that datum from reset groups only. A5 uses the fast rate for
    eight observed updates in each alarmed group, counting the triggering
    update if present; subsequent alarms refresh that group's window.
    ``rate_scale`` multiplies EMA rates (capped at 1) or A3 hazard (capped
    at .5), and never changes the independent alarm rule.
    """

    def __init__(self, arm, initT, initR, rate_scale=1.):
        if arm not in ADAPTS:
            raise ValueError(f'unknown adaptation arm {arm!r}')
        self.arm = arm
        self._t, self._r = _initial_models(initT, initR)
        scale = float(rate_scale)
        if not math.isfinite(scale) or scale <= 0.:
            raise ValueError('rate_scale must be positive and finite')
        self._base_rate = min(1., _BASE_RATE * scale)
        self._fast_rate = min(1., _FAST_RATE * scale)
        self._boost = {}
        if arm == 'A3':
            hazard = min(.5, max(np.finfo(float).tiny, _HAZARD * scale))
            self._t_runs = [[_RunMixture(self._t[m, :, a], hazard)
                             for a in range(3)] for m in range(3)]
            self._r_runs = [[_RunMixture(np.stack((1 - self._r[m, k], self._r[m, k]), axis=-1), hazard)
                             for k in range(3)] for m in range(3)]

    def models(self, m):
        m = _index(m, 3, 'm')
        return self._t[m].copy(), self._r[m].copy()

    def _rate(self, group):
        if self.arm == 'A4':
            return self._fast_rate
        steps = self._boost.get(group, 0)
        if steps:
            if steps == 1:
                del self._boost[group]
            else:
                self._boost[group] = steps - 1
            return self._fast_rate
        return self._base_rate

    def observe(self, m, p, a, k, b, r, alarm):
        m, p, a, k, b, r = _feedback(m, p, a, k, b, r)
        groups = _alarm_groups(alarm)
        if self.arm == 'A3':
            if k is not None:
                self._t[m, :, a] = self._t_runs[m][a].observe(p, k)
            if r is not None:
                assert k is not None and b is not None  # enforced by _feedback
                self._r[m, k] = self._r_runs[m][k].observe((1 - b, b), r)[:, 1]
            return
        if self.arm == 'A5':
            for group in groups:
                self._boost[group] = _FAST_STEPS
        if k is not None:
            _update_transition(self._t[m, :, a], p, k, self._rate(('T', m, a)))
        if r is not None:
            self._r[m, k, b] += self._rate(('R', m, k)) * (r - self._r[m, k, b])
        if groups and self.arm == 'A1':
            self._t.fill(1 / 3)
            self._r.fill(.5)
        elif self.arm == 'A2':
            for kind, mode, group in groups:
                if kind == 'T':
                    self._t[mode, :, group] = 1 / 3
                else:
                    self._r[mode, group] = .5
