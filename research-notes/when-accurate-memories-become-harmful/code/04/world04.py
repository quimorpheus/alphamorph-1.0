"""SHIFT-X 04 evaluator worlds, with the SHIFT-X 03 logged-feedback contract.

Only the evaluator receives ``life`` records. The learner receives the same
observations and logged action/available outcome sequence as in SHIFT-X 03.
"""

import hashlib
from typing import Any

import numpy as np

import world03 as prior_world
from sx02 import world as prev

M, H, A, K, B = prev.M, prev.H, prev.A, prev.K, prev.B
MATCHED = ('exact', 'approximate', 'partial', 'false_familiar', 'novel')
DEV_SCENARIOS = ('stable', 'abrupt', 'drift', *MATCHED, 'mixed', 'pressure')
SCENARIOS = (*DEV_SCENARIOS, 'held_recur', 'held_novel')

# Half-open visit-duration ranges shared by generation and clock validation.
_FOUR_PHASE = ((146, 176), (224, 289), (96, 145), (176, 225))
_MIXED_PHASE = (146, 226)
_PRESSURE_SHORT = (82, 113)
_HELD_RECUR_LONG = (148, 193)
_HELD_RECUR_SHORT = (62, 121)
_HELD_NOVEL_VISIT = (118, 182)


def validate_clock(s, c, target):
    """Check evaluator clock structure and ranges without reconstructing the life.

    Return True on success, otherwise raise ValueError. Laws, labels and the
    random seed are not needed. ``c`` contains both 0 and the exclusive end.
    """
    if s not in SCENARIOS:
        raise ValueError(f'unknown SHIFT-X 04 scenario: {s!r}')
    try:
        cuts = tuple(c)
    except TypeError as exc:
        raise ValueError('cuts must be a sequence of integer boundaries') from exc
    if not all(isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))
               for x in (*cuts, target)):
        raise ValueError('cuts and target must be integer trial indices')
    if len(cuts) < 3 or cuts[0] != 0 or cuts[-2] != target:
        raise ValueError('clock must start at zero and target must start the final phase')
    durations = [int(hi)-int(lo) for lo, hi in zip(cuts[:-1], cuts[1:])]
    if min(durations) <= 0 or durations[-1] < 48+96:
        raise ValueError('phases must increase and the final one must cover both analysis windows')

    count = len(durations)
    if s == 'mixed':
        limits = [_MIXED_PHASE]*count if 4 <= count <= 8 else []
    elif s == 'pressure':
        acquired = durations[1:-1]
        long_visits = [i for i, d in enumerate(acquired) if _FOUR_PHASE[1][0] <= d < _FOUR_PHASE[1][1]]
        limits = []
        if 10 <= len(acquired) <= 12 and len(long_visits) == 1 and long_visits[0] < len(acquired)-8:
            middle = [_FOUR_PHASE[1] if i == long_visits[0] else _PRESSURE_SHORT
                      for i in range(len(acquired))]
            limits = [_FOUR_PHASE[0], *middle, _FOUR_PHASE[-1]]
    elif s == 'held_recur':
        limits = [_FOUR_PHASE[0], *([_HELD_RECUR_LONG]*2), *([_HELD_RECUR_SHORT]*(count-4)),
                  _FOUR_PHASE[-1]] if 7 <= count <= 9 else []
    elif s == 'held_novel':
        limits = [_FOUR_PHASE[0], *([_HELD_NOVEL_VISIT]*(count-2)),
                  _FOUR_PHASE[-1]] if 5 <= count <= 7 else []
    else:
        limits = _FOUR_PHASE
    if len(limits) != count or any(not lo <= d < hi for d, (lo, hi) in zip(durations, limits)):
        raise ValueError(f'invalid {s!r} phase count or duration')
    return True


def key(split, i, stream):
    if split not in ('unit', 'development', 'calibration', 'sx04-confirm-v1'):
        raise ValueError(f'unknown SHIFT-X 04 split: {split!r}')
    return int.from_bytes(hashlib.sha256(f'shift-x-04/{split}/{i}/{stream}'.encode()).digest()[:8], 'big')


def instance(seed):
    return prior_world.instance(seed)


def _matched_laws(spec, rng, scenario, base):
    b, c = (prior_world._fresh(spec, i) for i in (1, 2))
    mode, comparison = None, 1
    if scenario == 'exact':
        target = b
    elif scenario == 'novel':
        target, comparison = prior_world._fresh(spec, 3), None
    elif scenario == 'false_familiar':
        fresh = prior_world._fresh(spec, 3)
        shifts = rng.integers(1, A, M)
        weight = rng.uniform(.72, .90)
        remapped = prior_world._remap(*b, range(M), shifts, 1.)
        target = tuple(weight*x + (1.-weight)*y for x, y in zip(remapped, fresh))
    else:
        mode = int(rng.integers(M))
        shifts = rng.integers(1, A, M)
        weight = rng.uniform(.48, .85)
        if scenario == 'approximate':
            target = prior_world._remap(*b, (mode,), shifts, weight)
        else:
            changed = int(rng.integers(2))  # T or R, never both.
            target = prior_world._remap(*b, (mode,), shifts, weight,
                                        transition=changed == 0, reward=changed == 1)
            mix = rng.uniform(.08, .20)
            fresh = prior_world._fresh(spec, 3)
            target[changed][mode] = (1.-mix)*target[changed][mode] + mix*fresh[changed][mode]
    return [base, b, c, target], comparison, mode


def _mixed(spec, rng, base):
    count = int(rng.integers(4, 9))
    # All visits, including the focal one, draw from the same clock law. Neither
    # the sensor nor the duration flags novel, recurrent, or gradual changes.
    durations = rng.integers(*_MIXED_PHASE, size=count)
    gradual = int(rng.integers(1, count))
    identities = [0]
    stationary = {0: 0}
    laws = [base]
    for phase in range(1, count):
        candidates = sorted(stationary.keys() - {identities[-1]})
        if phase != gradual and candidates and rng.random() < .32:
            identity = int(rng.choice(candidates))
            laws.append(laws[stationary[identity]])
        else:
            identity = phase
            laws.append(prior_world._fresh(spec, identity))
            if phase != gradual:
                stationary[identity] = phase
        identities.append(identity)
    comparison = stationary.get(identities[-1])
    if comparison == count-1:
        comparison = None
    return laws, durations, ['base']*count, comparison, None, (gradual,)


def _pressure(spec, rng, base, ends):
    count = int(rng.integers(10, 13))
    comparison = int(rng.integers(1, count-7))
    laws = [base, *(prior_world._fresh(spec, i) for i in range(1, count+1))]
    durations = [ends[0], *rng.integers(*_PRESSURE_SHORT, size=count), ends[-1]]
    durations[comparison] = ends[1]
    return [*laws, laws[comparison]], durations, ['base']*(count+2), comparison, None, ()


def _held(spec, rng, scenario, base, ends):
    recurrent = scenario == 'held_recur'
    count = int(rng.integers(7, 10) if recurrent else rng.integers(5, 8))
    laws = [base]
    comparison = None
    if recurrent:
        # Two long acquisitions, then short visits with multiple old-law returns.
        ids = [0, 1, 2, int(rng.integers(1, 3))]
        for phase in range(4, count):
            candidates = sorted(set(ids[1:]) - {ids[-1]})
            returns = phase == count-1 or rng.random() < .72
            ids.append(int(rng.choice(candidates)) if returns else phase)
        for phase, identity in enumerate(ids[1:], 1):
            laws.append(prior_world._fresh(spec, identity) if identity == phase else laws[identity])
        comparison = ids[-1]
        durations = [ends[0], *rng.integers(*_HELD_RECUR_LONG, size=2),
                     *rng.integers(*_HELD_RECUR_SHORT, size=count-4), ends[-1]]
    else:
        # Each post-base law is fresh and uses the stochastic, non-permutation
        # transition form rather than just relabelling a familiar law.
        for phase in range(1, count):
            s = prev.instance(np.random.SeedSequence([spec['world_seed'], phase], spawn_key=(4,)))
            wt, wr = rng.uniform(.72, .93, 2)
            laws.append(((1.-wt)*s['T'] + wt*s['novelT'], (1.-wr)*s['R'] + wr*s['novelR']))
        durations = [ends[0], *rng.integers(*_HELD_NOVEL_VISIT, size=count-2), ends[-1]]
    # Both held sensors occur, but assignment does not use law identities.
    probabilities = (.25, .75) if recurrent else (.75, .25)
    sensors = [*prev.HELD_FRAMES, *rng.choice(prev.HELD_FRAMES, count-3, p=probabilities)]
    rng.shuffle(sensors)
    return laws, durations, ['base', *sensors], comparison, None, ()


def _schedule(spec, rng, scenario):
    base = spec['T'], spec['R']
    if scenario == 'mixed':
        return _mixed(spec, rng, base)
    durations = rng.integers(*zip(*_FOUR_PHASE))
    if scenario == 'pressure':
        return _pressure(spec, rng, base, durations)
    if scenario in ('held_recur', 'held_novel'):
        return _held(spec, rng, scenario, base, durations)
    if scenario == 'stable':
        return [base]*4, durations, ['base']*4, None, None, ()
    if scenario in ('abrupt', 'drift'):
        changed = prior_world._fresh(spec, 1)
        return [base]*3 + [changed], durations, ['base']*4, None, None, (3,) if scenario == 'drift' else ()
    if scenario in MATCHED:
        familiar = str(rng.choice(prev.TRAIN_FRAMES[1:]))
        laws, comparison, mode = _matched_laws(spec, rng, scenario, base)
        return laws, durations, ['base', familiar, 'base', familiar], comparison, mode, ()
    raise ValueError(f'unknown SHIFT-X 04 scenario: {scenario!r}')


def life(spec, seed, scenario) -> dict[str, Any]:
    """Generate evaluator-only arrays; ``target`` starts the final phase."""
    schedule, visible, logging, scoring = (
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(4)
    )
    laws, durations, frames, comparison, changed_mode, drift = _schedule(spec, schedule, scenario)
    cuts = np.r_[0, np.cumsum(durations, dtype=int)]
    n, target = int(cuts[-1]), int(cuts[-2])
    validate_clock(scenario, cuts, target)
    m, h, a, b = visible.integers([M, H, A, B], size=(n, 4)).T
    raw = prev.raw_cues(h, visible)
    frame = np.repeat(frames, durations)
    obs = np.empty_like(raw)
    for f in set(frames):
        mask = frame == f
        obs[mask] = prev.render(raw[mask], f)

    t, r = (np.repeat(np.stack(rows), durations, axis=0) for rows in zip(*laws))
    for phase in drift:
        lo, hi = cuts[phase:phase+2]
        alpha = np.linspace(0., 1., hi-lo)
        for arr, old, new in zip((t, r), laws[phase-1], laws[phase]):
            weight = alpha.reshape((-1,) + (1,)*old.ndim)
            arr[lo:hi] = (1.-weight)*old + weight*new
    ids = np.arange(n)
    log_u = logging.random((n, 4))
    k = prev.sample_cat(t[ids, m, h, a], log_u[:, 0])
    reward = (log_u[:, 1] < r[ids, m, k, b]).astype(int)
    prior_start = None if comparison is None else int(cuts[comparison])
    prior_t, prior_r = (None, None) if comparison is None else laws[comparison]
    match = np.array([comparison is not None and np.array_equal(arr[target], p)
                      for arr, p in ((t, prior_t), (r, prior_r))])
    affected = (m == changed_mode) & (ids >= target) if changed_mode is not None else np.zeros(n, dtype=bool)
    return dict(obs=obs, m=m, h=h, frame=frame, T=t, R=r, cuts=cuts, a=a, b=b, k=k,
                r=reward, sy=log_u[:, 2] >= .10, ry=log_u[:, 3] >= .14,
                u=scoring.random((n, 4)), log_u=log_u, target=target, affected=affected,
                changed_mode=changed_mode, factor_match=match, prior_start=prior_start,
                prior_T=prior_t, prior_R=prior_r)
