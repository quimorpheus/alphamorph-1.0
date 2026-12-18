"""SHIFT-X 02 history encoder and matched-budget representation arms.

Every arm gives both current views equal weight in the supervised history
loss. Current-view auxiliaries match the four history probabilities to a
stop-gradient EMA encoder for either the same view (R1) or its aligned other
view (R2/R4). The shared instructor loss anchors those probabilities.

The temporal head predicts fixed features of the uncued successor sensor in
its own view, conditioned on the history probabilities, task mode and route.
The target uses an orthogonal transform, so distinct observable successor
vectors cannot be collapsed by learning. This is predictive feature training,
not a replication of JEPA; neither categorical successor labels nor trainable
successor targets are needed. Only current sensor vectors enter ``encode``.
"""

import numpy as np

FITS = ('R0', 'R1', 'R2', 'R3', 'R4')
# Same-view, aligned cross-view, temporal. All arms instantiate and run all
# paths; only the gradient weights differ.
_WEIGHTS = dict(zip(FITS, ((0., 0., 0.), (.75, 0., 0.), (0., .75, 0.),
                          (0., 0., .75), (0., .75, .75))))
_BATCH_SIZE = 64
_EPOCHS = 8
_WIDTH = 16
_LR = .008
_EMA_RATE = .03
_TERMS = ('supervised', 'same_view', 'cross_view', 'temporal')


def _observations(data, name, n=None):
    arr = np.asarray(data, dtype=np.float64)
    if n is None:
        valid_shape = arr.ndim in (1, 2) and arr.shape[-1] == 8
    else:
        valid_shape = arr.shape == (n, 8)
    if not valid_shape:
        raise ValueError(f'{name} has invalid shape {arr.shape}; expected 8 features')
    if not np.isfinite(arr).all():
        raise ValueError(f'{name} must be finite')
    return arr


def _categories(corpus, name, n, size):
    arr = np.asarray(corpus[name])
    if (arr.shape != (n,) or arr.dtype.kind not in 'iu'
            or np.any((arr < 0) | (arr >= size))):
        raise ValueError(f'{name} must contain {n} integers in 0..{size - 1}')
    return arr.astype(np.intp, copy=False)


def _successor_features(x):
    left, right = x[..., :4], x[..., 4:]
    return np.concatenate((left + right, left - right), axis=-1) / np.sqrt(2.)


class _Batch:
    def __init__(self, corpus):
        x = _observations(corpus['x'], 'x')
        if x.ndim != 2 or not len(x):
            raise ValueError('x must be a nonempty (n, 8) training matrix')
        n = len(x)
        self.x = np.stack((x, _observations(corpus['alt'], 'alt', n)), axis=1)
        self.h = _categories(corpus, 'h', n, 4)
        m = _categories(corpus, 'm', n, 3)
        a = _categories(corpus, 'a', n, 3)
        self.route = np.eye(9)[3 * m + a]
        successors = np.stack([_observations(corpus[key], key, n)
                               for key in ('nextx', 'nextalt')], axis=1)
        self.target = _successor_features(successors)


def _initial_params(rng):
    return [rng.normal(0., 1 / np.sqrt(8), (8, _WIDTH)), np.zeros(_WIDTH),
            rng.normal(0., 1 / np.sqrt(_WIDTH), (_WIDTH, 4)), np.zeros(4),
            rng.normal(0., .1, (36, 8))]


def _forward(x, encoder):
    w1, b1, w2, b2 = encoder
    hidden = np.tanh(x @ w1 + b1)
    logits = hidden @ w2 + b2
    logits -= logits.max(axis=-1, keepdims=True)
    exp_logits = np.exp(logits)
    denom = exp_logits.sum(axis=-1, keepdims=True)
    return hidden, exp_logits / denom, logits - np.log(denom)


class _Representation:
    def __init__(self, encoder, diagnostics):
        self._encoder = encoder
        self.diagnostics = diagnostics

    def encode(self, x):
        """Return history probabilities for an (8,) vector or (n, 8) batch."""
        return _forward(_observations(x, 'x'), self._encoder)[1]


def _loss_and_grad(params, ema, batch, weights, rows=slice(None)):
    x = batch.x[rows].reshape(-1, 8)
    h = batch.h[rows].repeat(2)
    idx = np.arange(len(x))
    hidden, p, log_p = _forward(x, params[:-1])
    supervised = -log_p[idx, h].mean()
    teacher = _forward(x, ema)[1]
    paired_teacher = teacher.reshape(-1, 2, 4)[:, ::-1].reshape(-1, 4)
    same_error, cross_error = p - teacher, p - paired_teacher

    # Give each task-mode/route pair its own linear map from the posterior.
    route = batch.route[rows].repeat(2, axis=0)
    gated = (route[:, :, None] * p[:, None, :]).reshape(-1, 36)
    temporal_head = params[-1]
    temporal_error = gated @ temporal_head - batch.target[rows].reshape(-1, 8)
    errors = same_error, cross_error, temporal_error
    losses = np.array([supervised, *(np.square(err).mean() for err in errors)])

    ds, dc, dt = (2 * w / err.size * err for w, err in zip(weights, errors))
    d_gated = (dt @ temporal_head.T).reshape(-1, 9, 4)
    d_p = ds + dc + (d_gated * route[:, :, None]).sum(axis=1)
    d_logits = p * (d_p - (d_p * p).sum(axis=1, keepdims=True))
    d_supervised = p.copy()
    d_supervised[idx, h] -= 1.
    d_logits += d_supervised / len(x)
    d_hidden = (d_logits @ params[2].T) * (1. - hidden * hidden)
    grads = [x.T @ d_hidden, d_hidden.sum(axis=0), hidden.T @ d_logits,
             d_logits.sum(axis=0), gated.T @ dt]
    return losses, grads


def fit(corpus, seed, arm):
    """Fit one arm deterministically; diagnostics are numeric training summaries.

    Losses are record-weighted means over pre-update minibatches, including
    unweighted inactive terms. Initial losses describe the first minibatch
    before any updates. ``examples_seen`` counts records, not views.
    """
    if arm not in FITS:
        raise ValueError(f'unknown representation arm: {arm!r}')
    batch = _Batch(corpus)
    n = len(batch.h)
    rng = np.random.default_rng(seed)
    params = _initial_params(rng)
    ema = [p.copy() for p in params[:-1]]
    first_moment = [np.zeros_like(p) for p in params]
    second_moment = [np.zeros_like(p) for p in params]
    weights = _WEIGHTS[arm]
    sums = np.zeros(len(_TERMS))
    initial_losses = np.zeros_like(sums)
    updates = seen = 0
    for _ in range(_EPOCHS):
        order = rng.permutation(n)
        for start in range(0, n, _BATCH_SIZE):
            rows = order[start:start + _BATCH_SIZE]
            losses, grads = _loss_and_grad(params, ema, batch, weights, rows)
            if not updates:
                initial_losses = losses
            sums += losses * len(rows)
            seen += len(rows)
            updates += 1
            correction1 = 1. - .9 ** updates
            correction2 = 1. - .999 ** updates
            for p, m, v, g in zip(params, first_moment, second_moment, grads):
                m *= .9
                m += .1 * g
                v *= .999
                v += .001 * g * g
                p -= _LR * (m / correction1) / (np.sqrt(v / correction2) + 1e-8)
            for target, online in zip(ema, params):
                target += _EMA_RATE * (online - target)

    means = sums / seen
    diagnostics = dict(n_records=n, batch_size=_BATCH_SIZE, updates=updates,
                       examples_seen=seen, n_params=sum(p.size for p in params),
                       loss=float(means[0] + np.dot(weights, means[1:])))
    for term, initial, mean in zip(_TERMS, initial_losses, means):
        diagnostics[f'initial_{term}_loss'] = float(initial)
        diagnostics[f'{term}_loss'] = float(mean)
    for term, w in zip(_TERMS[1:], weights):
        diagnostics[f'{term}_weight'] = w
    return _Representation(tuple(params[:-1]), diagnostics)
