"""SHIFT-X 03 recurring worlds. Only the evaluator receives ``life`` records.

Use the SHIFT-X 02 corpus, cue encoding, mode/action semantics and logged-feedback
contract. The schedule, laws, masks used for analysis, and scoring noise are hidden.
"""

import hashlib
from typing import Any

import numpy as np

from sx02 import world as prev

M, H, A, K, B = prev.M, prev.H, prev.A, prev.K, prev.B
SCENARIOS = ('stable', 'abrupt', 'exact', 'approximate', 'partial', 'false_familiar',
             'drift', 'mixed', 'pressure', 'novel', 'withheld')
DEV_SCENARIOS = tuple(s for s in SCENARIOS if s != 'withheld')


def key(split, i, stream):
    if split not in ('unit', 'development', 'calibration', 'calibration-v2', 'calibration-v3', 'confirm-v3'):
        raise ValueError(f'unknown SHIFT-X 03 split: {split!r}')
    data = f'shift-x-03/{split}/{i}/{stream}'.encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:8], 'big')


def instance(seed):
    """The base A law is available for pretraining through ``prev.corpus``."""
    return prev.instance(seed) | {'world_seed': seed}


def _fresh(spec, i) -> tuple[np.ndarray, np.ndarray]:
    # Separate from length, cue, exploration, availability and scoring streams.
    g = np.random.SeedSequence([spec['world_seed'], i], spawn_key=(3,))
    s = prev.instance(g)
    return np.asarray(s['T']), np.asarray(s['R'])


def _remap(t, r, modes, shifts, weight, *, transition=True, reward=True):
    """Keep exact anchors outside changed modes and mix toward remapped policies."""
    t, r = t.copy(), r.copy()
    for m in modes:
        if transition:
            t[m] = (1-weight)*t[m] + weight*np.roll(t[m], shifts[m], axis=-2)
        if reward:
            r[m] = (1-weight)*r[m] + weight*r[m, :, ::-1]
    return t, r


def _schedule(spec, g, scenario):
    base, b, c = (spec['T'], spec['R']), _fresh(spec, 1), _fresh(spec, 2)
    # Shared random path for paired targets, even when a scenario ignores A/B/C.
    pretrain, exposure, distractor, focal = g.integers([146, 224, 96, 176], [176, 289, 145, 225])
    mode, reward_changes = int(g.integers(M)), bool(g.integers(2))
    shifts = g.integers(1, A, M)
    weight = float(g.uniform(.70, .83))
    near = _remap(*b, (mode,), shifts, weight)
    # Partial and deceptive returns contain a fresh draw, not just a finite
    # catalogue of permutations that a law-aware agent could invert exactly.
    extra = _fresh(spec, 3)
    partial = _remap(*b, (mode,), shifts, 1., transition=not reward_changes, reward=reward_changes)
    j = int(reward_changes)
    partial[j][mode] = .80*partial[j][mode] + .20*extra[j][mode]
    false = tuple(.80*v + .20*x for v, x in zip(_remap(*b, range(M), shifts, 1.), extra))
    durations = [pretrain, exposure, distractor, focal]
    frames = ['base'] * 4
    prior, changed_mode, drift = None, None, False
    if scenario == 'stable':
        laws = [base] * 4
    elif scenario == 'abrupt':
        laws = [base, base, base, b]
    elif scenario == 'drift':
        laws = [base, base, base, b]
        drift = True
    elif scenario == 'novel':
        laws = [base, b, c, extra]
    elif scenario == 'mixed':
        middle = [c, b, extra] if g.integers(2) else [extra, b, c, extra]
        laws, prior, changed_mode = [base, b, *middle, near], 1, mode
        durations = [pretrain, exposure, *g.integers(80, 145, len(middle)), focal]
        frames = ['base'] * len(laws)
    elif scenario == 'pressure':
        count = int(g.integers(9, 11))
        prior = int(g.integers(1, count-7))  # Strictly outside the latest eight acquired laws.
        acquired = [b, c, extra, *(_fresh(spec, i) for i in range(4, count+1))]
        laws = [base, *acquired, acquired[prior-1]]
        durations = [pretrain, *g.integers(82, 113, count), focal]
        durations[prior] = exposure
        frames = ['base'] * len(laws)
    elif scenario == 'withheld':
        # Different forms as well as fresh parameters: previously unused stochastic
        # blends plus nonlinear held sensor families and an irregular visit pattern.
        novel = (.19*b[0] + .81*spec['novelT'], .17*c[1] + .83*spec['novelR'])
        middle = [c, b, extra] if g.integers(2) else [extra, c, b, c]
        laws, prior = [base, b, *middle, novel], 1
        durations = [pretrain, exposure, *g.integers(71, 160, len(middle)), focal]
        frames = ['base', *g.choice(prev.HELD_FRAMES, size=len(laws)-1)]
        frames[1] = 'envelope'
        frames[-1] = 'sine'
    else:
        target = {'exact': b, 'approximate': near, 'partial': partial, 'false_familiar': false}[scenario]
        laws, prior = [base, b, c, target], 1
        if scenario in ('approximate', 'partial'):
            changed_mode = mode
    if scenario in ('exact', 'approximate', 'partial', 'false_familiar', 'novel'):
        # B's recognizable frame returns in every matched alternative. It does
        # not tell the learner whether the dynamics, payoff law, both, or neither returned.
        frames[1] = frames[-1] = str(g.choice(prev.TRAIN_FRAMES[1:]))
    return laws, durations, frames, prior, changed_mode, drift


def life(spec, seed, scenario) -> dict[str, Any]:
    """Generate evaluator records; ``target`` indexes the last phase's start.

    ``prior_*`` refer to the first acquisition of the comparison candidate, if
    one exists. ``factor_match`` denotes exact whole-factor equality at target.
    ``affected`` marks focal trials of a localized intervention's changed mode.
    """
    if scenario not in SCENARIOS:
        raise ValueError(f'unknown SHIFT-X 03 scenario: {scenario!r}')
    schedule, visible, logging, scoring = (
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(4)
    )
    laws, durations, frames, prior, changed_mode, drift = _schedule(spec, schedule, scenario)
    cuts = np.r_[0, np.cumsum(durations, dtype=int)]
    n, target = int(cuts[-1]), int(cuts[-2])
    # Exact uniform independent mode, cue, and logged exploration choices.
    # Alternatives with matched cuts use the same raw cues and random draws.
    m, h, a, b = visible.integers([M, H, A, B], size=(n, 4)).T
    raw = prev.raw_cues(h, visible)
    frame = np.repeat(frames, durations)
    obs = np.empty_like(raw)
    for f in set(frames):
        mask = frame == f
        obs[mask] = prev.render(raw[mask], f)
    t = np.repeat(np.stack([v[0] for v in laws]), durations, axis=0)
    r = np.repeat(np.stack([v[1] for v in laws]), durations, axis=0)
    if drift or scenario=='mixed':
        # Mixed drifts in one middle phase and still returns approximately at the focal event.
        j=len(laws)-1 if drift else 2
        lo,hi=int(cuts[j]),int(cuts[j+1])
        alpha=np.linspace(0.,1.,hi-lo)
        for arr,old,new in zip((t,r),laws[j-1],laws[j]):
            weight=alpha.reshape((-1,)+(1,)*old.ndim)
            arr[lo:hi]=(1.-weight)*old+weight*new
    ids = np.arange(n)
    log_u = logging.random((n, 4))
    k = prev.sample_cat(t[ids, m, h, a], log_u[:, 0])
    reward = (log_u[:, 1] < r[ids, m, k, b]).astype(int)
    prior_start = None if prior is None else int(cuts[prior])
    prior_t, prior_r = (None, None) if prior is None else laws[prior]
    match = np.array([prior is not None and np.array_equal(arr[target], p)
                      for arr, p in ((t, prior_t), (r, prior_r))])
    affected = (m == changed_mode) & (ids >= target) if changed_mode is not None else np.zeros(n, dtype=bool)
    return dict(obs=obs, m=m, h=h, frame=frame, T=t, R=r, cuts=cuts, a=a, b=b, k=k,
                r=reward, sy=log_u[:, 2] >= .10, ry=log_u[:, 3] >= .14,
                u=scoring.random((n, 4)), log_u=log_u, target=target, affected=affected,
                changed_mode=changed_mode, factor_match=match, prior_start=prior_start,
                prior_T=prior_t, prior_R=prior_r)


def _policy_value(t, r, model_t, model_r):
    """Per-(mode,cue) true EV of a policy fitted to the supplied model laws."""
    terminal = model_r.argmax(axis=-1)
    q = np.einsum('mhak,mk->mha', model_t, model_r.max(axis=-1))
    route = q.argmax(axis=-1)
    chosen = t[np.arange(M)[:, None], np.arange(H), route]
    rewards = r[np.arange(M)[:, None], np.arange(K), terminal]
    return (chosen*rewards[:, None, :]).sum(axis=-1)


def _log_kl(t, r, u, s):
    """D(true || alternative) per logged opportunity, given exact cue decoding."""
    kl_t = (t*np.log(t/u)).sum(axis=-1)
    kl_r = (r*np.log(r/s) + (1-r)*np.log((1-r)/(1-s))).mean(axis=-1)
    return float((.90*kl_t + .90*.86*(t*kl_r[:, None, None, :]).sum(axis=-1)).mean())


def _log_tv(t, r, u, s):
    """One-event variation distance including the identical no-successor atom."""
    only_successor = np.abs(t-u).sum(axis=-1)*(.90*.14)
    true_joint = t[..., None, None]*np.stack((1-r, r), axis=-1)[:, None, None]
    alt_joint = u[..., None, None]*np.stack((1-s, s), axis=-1)[:, None, None]
    full = np.abs(true_joint-alt_joint).sum(axis=(-3, -2, -1))*(.90*.86/B)
    return float(.5*(only_successor+full).mean())


def diagnostics(n=32, *, split='development'):
    """Privileged design-only checks, not competitor scores or a run gate.

    Compare population expected payoffs (uniform mode, cue) and exact single-log
    emissions, independently of learner code, realized outcomes and detector rules.
    Assumes knowledge of true candidate laws and canonical decoding; these checks
    do not establish how fast a learner can acquire or discriminate the laws.
    """
    if type(n) is not int or n < 1:
        raise ValueError('n must be a positive integer')
    if split not in ('unit', 'development'):
        raise ValueError('diagnostics only accepts unit and development keys')
    rows = {}
    partial = {'T': [], 'R': []}

    def record(name, value):
        rows.setdefault(name, []).append(value)

    for i in range(n):
        spec = instance(key(split, i, 'necessity-instance'))
        seed = key(split, i, 'necessity-life')
        for scenario in ('stable', 'exact', 'approximate', 'partial', 'false_familiar', 'pressure'):
            d = life(spec, seed, scenario)
            j = d['target']
            t, r = d['T'][j], d['R'][j]
            recent = d['T'][j-1], d['R'][j-1]
            best = _policy_value(t, r, t, r)
            latest = _policy_value(t, r, *recent)
            record('complete_feedback_in_focal32', (d['sy'][j:j+32] & d['ry'][j:j+32]).sum())
            if scenario == 'stable':
                record('stable_placebo_regret', (best-latest).mean())
                continue
            old_t, old_r = d['prior_T'], d['prior_R']
            reuse = _policy_value(t, r, old_t, old_r)
            if scenario == 'exact':
                record('exact_reuse_vs_stale', (reuse-latest).mean())
                record('exact_recent_kl_from_target', _log_kl(t, r, *recent))
            elif scenario == 'approximate':
                m = d['changed_mode']
                other = np.arange(M) != m
                record('approximate_unchanged_reuse_vs_stale', (reuse-latest)[other].mean())
                record('approximate_affected_refresh_vs_whole_reuse', (best-reuse)[m].mean())
                record('approximate_log_kl_from_candidate', _log_kl(t, r, old_t, old_r))
            elif scenario == 'partial':
                m = d['changed_mode']
                t_matches = d['factor_match'][0]
                refreshed = _policy_value(t, r, old_t if t_matches else t, r if t_matches else old_r)
                discarded = _policy_value(t, r, recent[0] if t_matches else t, r if t_matches else recent[1])
                partial['R' if t_matches else 'T'].append((
                    (refreshed-reuse)[m].mean(), (refreshed-discarded)[m].mean(),
                    _log_kl(t, r, old_t, old_r),
                ))
            elif scenario == 'false_familiar':
                record('false_familiar_whole_reuse_regret', (best-reuse).mean())
                record('exact_vs_false_familiar_log_tv', _log_tv(old_t, old_r, t, r))
            else:  # pressure: the best single law from the eight most recent visits
                acquired = d['cuts'][1:-2]
                distinct = {(d['T'][k].tobytes(), d['R'][k].tobytes()) for k in acquired}
                record('pressure_acquired', len(distinct))
                benchmark = max(_policy_value(t, r, d['T'][k], d['R'][k]).mean() for k in acquired[-8:])
                record('pressure_reuse_vs_best_single_recent8', reuse.mean()-benchmark)

    out: dict[str, Any] = {k: float(np.mean(v)) for k, v in rows.items()}
    out.update(split=split, n_keys=n, pressure_min_acquired=min(rows['pressure_acquired']),
               min_expected_complete_feedback_in_focal32=32*.90*.86,
               partial={factor: dict(n_keys=len(cells), **dict(zip(
                   ('refresh_vs_whole_reuse', 'correct_factor_reuse_vs_discard', 'kl_from_candidate'),
                   np.mean(cells, axis=0).tolist() if cells else [None]*3,
               ))) for factor, cells in partial.items()})
    return out
