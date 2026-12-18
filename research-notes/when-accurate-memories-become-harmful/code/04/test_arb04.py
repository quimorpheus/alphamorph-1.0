"""Local, hand-written feedback fixtures; no study data or runners."""

import pickle
from copy import deepcopy

import numpy as np
import unittest
from functools import partial
from numpy.testing import assert_allclose, assert_array_equal

from memory03 import Multi
from sx02.adapt import Learner

T0 = np.full((3, 4, 3, 3), 1 / 3)
R0 = np.full((3, 3, 2), .5)
P = np.array([1., 0., 0., 0.])


def test_fixed_is_convex_blend_of_exact_experts():
    from arb04 import Fusion

    weight = .37
    learner = Fusion(T0, R0, 'fixed', weight)
    fast, multi = Learner('A3', T0, R0), Multi(T0, R0)
    for i, k in enumerate((0, 0, None, 1, 0, 2, 2, 2, 0)):
        m = i % 2
        for actual, a3, mix in zip(learner.models(m), fast.models(m), multi.models(m)):
            assert_allclose(actual, a3 + weight * (mix - a3), rtol=0, atol=1e-15)
        args = (m, [.2, .5, .3, 0.], i % 3, k, i % 2 if k is not None else None,
                None if k is None or i % 3 == 0 else i % 2, (('T', m, 0),))
        for model in (learner, fast, multi):
            model.observe(*args)
    for m in range(3):
        for actual, a3, mix in zip(learner.models(m), fast.models(m), multi.models(m)):
            assert_allclose(actual, a3 + weight * (mix - a3), rtol=0, atol=1e-15)


def test_fixed_share_matches_preupdate_scalar_filter(rate):
    from arb04 import Fusion

    learner = Fusion(T0, R0, 'share', rate)
    fast, multi = Learner('A3', T0, R0), Multi(T0, R0)
    wt, wr = {}, {}
    p = np.array([.15, .55, .30, 0.])

    def step(weight, a3, mix):
        joint = weight * mix
        posterior = joint / (joint + (1 - weight) * a3)
        return (1 - rate) * posterior + rate / 2

    for i, (m, a, k, b, r) in enumerate([
        (0, 0, 0, 0, 0), (0, 0, 0, 0, 0), (0, 0, 0, 1, 1),
        (0, 0, 0, 0, None), (0, 1, 0, 0, 1), (0, 1, 1, 0, 0),
        (1, 0, 1, 0, 0), (0, 0, 0, 1, 1), (0, 0, None, None, None),
        (0, 0, 0, 0, 1), (0, 1, 2, 1, 1), (0, 1, 0, 1, 1),
    ] * 4):
        t, q = fast.models(m)
        mt, mq = multi.models(m)
        got_t, got_r = learner.models(m)
        for route in range(3):
            w = wt.get((m, route), .5)
            assert_allclose(got_t[:, route], (1 - w) * t[:, route] + w * mt[:, route])
        for successor, arm in np.ndindex(q.shape):
            w = wr.get((m, successor, arm), .5)
            assert_allclose(got_r[successor, arm], (1 - w) * q[successor, arm] + w * mq[successor, arm])
        if k is not None:
            wt[m, a] = step(wt.get((m, a), .5), p @ t[:, a, k], p @ mt[:, a, k])
        if r is not None:
            wr[m, k, b] = step(wr.get((m, k, b), .5), q[k, b] if r else 1 - q[k, b],
                              mq[k, b] if r else 1 - mq[k, b])
        for model in (learner, fast, multi):
            model.observe(m, p, a, k, b, r, (('R', m, 0),) if i % 2 else ())


def _feed(learner, k, n=1, *, m=0, a=0, b=None, r=None):
    for _ in range(n):
        learner.observe(m, P, a, k, b, r)


def test_gate_responds_to_newborn_on_next_prediction_then_releases_locally():
    from arb04 import Fusion

    gate, share = Fusion(T0, R0, 'gate', .14), Fusion(T0, R0)
    fast, multi = Learner('A3', T0, R0), Multi(T0, R0)
    for i in range(90):
        for model in (gate, share, multi):
            _feed(model, 0, b=0, r=1)
        fast.observe(0, P, 0, 0, 0, 1, ())
    for x, y in zip(gate.models(0), share.models(0)):
        assert_array_equal(x, y)

    # The successor changes first. Existing A3's newborn becomes probable;
    # only the next predictions for this route lean more toward A3.
    for learner in (gate, share, multi):
        _feed(learner, 1)
    fast.observe(0, P, 0, 1, None, None, ())
    assert fast._t_runs[0][0].weights[0] >= .14
    gt, gr = gate.models(0)
    st, sr = share.models(0)
    ft, _ = fast.models(0)
    assert_allclose(gt[:, 0], st[:, 0] + .75 * (ft[:, 0] - st[:, 0]))
    assert abs(gt[0, 0, 1] - ft[0, 0, 1]) < abs(st[0, 0, 1] - ft[0, 0, 1])
    assert_array_equal(gt[:, 1:], st[:, 1:])
    assert_array_equal(gr, sr)
    for learner in (gate, share, multi):
        _feed(learner, None, n=12)
        _feed(learner, 0, n=12, a=1)
    for _ in range(12):
        fast.observe(0, P, 1, 0, None, None, ())
    assert_array_equal(gate.models(0)[0][:, 0], gt[:, 0])

    for _ in range(12):
        for learner in (gate, share, multi):
            _feed(learner, 1)
        fast.observe(0, P, 0, 1, None, None, ())
        for expert, oracle in ((gate._a3, fast), (gate._multi, multi)):
            for x, y in zip(expert.models(0), oracle.models(0)):
                assert_array_equal(x, y)
    for x, y in zip(gate.models(0), share.models(0)):
        assert_array_equal(x, y)

    # Reward surprise gates only the chosen terminal arm, not T or adjacent R.
    for learner in (gate, share):
        _feed(learner, 0, a=1, b=0, r=0)
    gt, gr = gate.models(0)
    st, sr = share.models(0)
    assert_array_equal(gt, st)
    assert_array_equal(gr[:, 1], sr[:, 1])
    assert_array_equal(gr[1:], sr[1:])
    assert gr[0, 0] < sr[0, 0]


def test_memory_is_matched_until_retrieval_then_overlays_only_covered_rows():
    from arb04 import Fusion

    base, bank = Fusion(T0, R0, 'gate'), Fusion(T0, R0, 'gate', capacity=2)
    for k in (0, 1):
        for model in (base, bank):
            _feed(model, k, n=72, b=0, r=1 - k)
        for x, y in zip(base.models(0), bank.models(0)):
            assert_array_equal(x, y)
    assert base.recall() == bank.recall() == (None, None)
    for _ in range(8):
        for model in (base, bank):
            _feed(model, 0)
        live_t, live_r = bank.recall()
        if live_t is not None:
            break
    assert live_t is not None and live_t.shape == T0.shape
    assert live_r is None
    t, r = bank.models(0)
    bt, br = base.models(0)
    assert_array_equal(t[0, 0], live_t[0, 0, 0])
    assert t[0, 0, 0] > bt[0, 0, 0]
    assert_array_equal(t[1:], bt[1:])
    assert_array_equal(t[:, 1:], bt[:, 1:])
    assert_array_equal(r, br)
    live_t.fill(0.)
    assert_array_equal(bank.models(0)[0], t)
    for bare, stored in ((base._t, bank._t), (base._r, bank._r)):
        for name in ('fast', 'steady', 'support'):
            assert_array_equal(getattr(bare, name), getattr(stored, name))
        assert bare.ticks == stored.ticks
        assert not bare.slots and bare.active is None and bare.forecasts == 0
        assert 0 < len(stored.slots) <= 2


def test_lesions_preserve_base_and_live_state(kind):
    from arb04 import Fusion

    bank = Fusion(T0, R0, 'gate', capacity=2)
    _feed(bank, 0, 72, b=0, r=1)
    _feed(bank, 1, 72, b=0, r=0)
    for _ in range(8):
        _feed(bank, 0)
        if bank.recall()[0] is not None:
            break
    assert bank.recall()[0] is not None
    assert bank._t.slots and bank._r.slots
    for factor in (bank._t, bank._r):
        factor.slots[0].evidence = .7  # Make evidence-preservation non-vacuous.
    original = deepcopy(bank)
    same_seed = deepcopy(bank)
    identities = [[id(s) for s in f.slots] for f in (bank._t, bank._r)]

    def without_slots(model):
        clone = deepcopy(model)
        clone._t.slots.clear()
        clone._r.slots.clear()
        return pickle.dumps(clone)

    bank.intervene(kind, seed=7)
    same_seed.intervene(kind, seed=7)
    assert pickle.dumps(bank) == pickle.dumps(same_seed)
    assert without_slots(bank) == without_slots(original)
    for m in range(3):
        for x, y in zip(bank.models(m), original.models(m)):
            assert_array_equal(x, y)
    if kind == 'erase':
        assert not bank._t.slots and not bank._r.slots
    elif kind == 'sham':
        assert pickle.dumps(bank) == pickle.dumps(original)
    else:
        assert identities == [[id(s) for s in f.slots] for f in (bank._t, bank._r)]
        for factor, before in ((bank._t, original._t), (bank._r, original._r)):
            for slot, old in zip(factor.slots, before.slots):
                assert slot.evidence == old.evidence
                mask = old.covered
                assert_array_equal(slot.covered, mask)
                assert_array_equal(slot.rows[~mask], old.rows[~mask])
                if factor.transition:
                    assert_array_equal(np.sort(slot.rows[mask], axis=-1), np.sort(old.rows[mask], axis=-1))
                    assert np.all(np.any(slot.rows[mask] != old.rows[mask], axis=-1))
                else:
                    assert_array_equal(slot.rows[mask], 1 - old.rows[mask])
    for model in (bank, original):
        _feed(model, 2, 30, b=1, r=1)
    for attr in ('_a3', '_multi', '_wt', '_wr', '_guard_t', '_guard_r'):
        assert pickle.dumps(getattr(bank, attr)) == pickle.dumps(getattr(original, attr))
    if kind == 'sham':
        assert pickle.dumps(bank) == pickle.dumps(original)


def test_diagnostics_count_prequential_work_not_queries(kind, capacity, extra):
    from arb04 import Fusion

    model = Fusion(T0, R0, kind, capacity=capacity)
    empty = model.diagnostics()
    assert empty['forecasts'] == empty['occupancy'] == empty['evicted'] == 0
    assert empty['hypotheses'] == 126 + (36 if kind == 'gate' else 0)
    assert empty['bytes'] > 0
    _feed(model, 0, b=1, r=0)
    after_one = model.diagnostics()
    assert after_one['forecasts_t'] == after_one['forecasts_r'] == 2 + 4 + extra
    _feed(model, 0, b=1)  # Scores just T: one newborn and two continuations.
    after_two = model.diagnostics()
    assert after_two['forecasts_t'] - after_one['forecasts_t'] == 3 + 4 + extra
    assert after_two['forecasts_r'] == after_one['forecasts_r']
    assert after_two['forecasts'] == after_two['forecasts_t'] + after_two['forecasts_r']
    assert after_two['hypotheses'] == empty['hypotheses'] + 3
    assert after_two['bytes'] > empty['bytes']
    before = pickle.dumps(model)
    _feed(model, None, n=20)
    before_reward = model.models(0)[1]
    t, r = model.models(0)
    t.fill(0.)
    r.fill(0.)
    assert_array_equal(model.models(0)[1], before_reward)
    assert model.diagnostics() == after_two
    assert pickle.dumps(model) == before


def test_memory_diagnostics_bound_slots_and_account_for_active_law():
    from arb04 import Fusion

    model = Fusion(T0, R0, 'gate', capacity=2)
    for k in (0, 1):
        _feed(model, k, 72, b=0, r=1)
    for _ in range(8):
        _feed(model, 0)
        if model.recall()[0] is not None:
            break
    d = model.diagnostics()
    assert d['occupancy_t'] == 2 and d['occupancy_r'] <= 2
    assert d['active_t'] == d['retrieved_t'] == 1
    assert d['active_r'] == 0
    model.intervene('erase')
    e = model.diagnostics()
    assert e['occupancy'] == 0 and e['active'] == d['active'] == 1
    assert e['hypotheses'] == d['hypotheses'] - d['occupancy']
    assert e['forecasts'] == d['forecasts'] and e['bytes'] < d['bytes']
    _feed(model, 1, n=24)
    assert model.diagnostics()['released_t'] >= 1
    _feed(model, 2, n=72)
    _feed(model, 0, n=72)
    _feed(model, 1, n=72)
    d = model.diagnostics()
    assert d['occupancy_t'] == 2 and d['evicted_t'] >= 1


def test_reward_recall_is_group_local_and_holds_during_reward_censoring():
    from arb04 import Fusion

    base, bank = Fusion(T0, R0, 'gate'), Fusion(T0, R0, 'gate', capacity=2)
    for r in (1, 0):
        for model in (base, bank):
            _feed(model, 0, 72, b=1, r=r)
    for _ in range(8):
        for model in (base, bank):
            _feed(model, 0, b=1, r=1)
        if bank.recall()[1] is not None:
            break
    live_t, live_r = bank.recall()
    assert live_t is None and live_r is not None and live_r.shape == R0.shape
    t, r = bank.models(0)
    bt, br = base.models(0)
    assert_array_equal(t, bt)
    assert_array_equal(r[:, 0], br[:, 0])
    assert r[0, 1] == live_r[0, 0, 1] > br[0, 1]
    recall = live_r.copy()
    live_r.fill(0.)
    _feed(bank, 0, n=12, b=1)
    assert_array_equal(bank.recall()[1], recall)


def test_invalid_options_are_rejected(kwargs):
    from arb04 import Fusion

    with unittest.TestCase().assertRaises(ValueError):
        Fusion(T0, R0, **kwargs)


def test_slow_ablation_emits_exact_a3_and_keeps_multi_current():
    from arb04 import Fusion

    learner = Fusion(T0, R0, 'slow_ablate')
    fast, multi = Learner('A3', T0, R0), Multi(T0, R0)
    for i in range(10):
        args = (0, P, 0, i % 3, 0, i % 2, ())
        for model in (learner, fast, multi):
            model.observe(*args)
    for x, y in zip(learner.models(0), fast.models(0)):
        assert_array_equal(x, y)
    for x, y in zip(learner._multi.models(0), multi.models(0)):
        assert_array_equal(x, y)


def test_models_normalizes_integer_mode_like_the_experts():
    from arb04 import Fusion

    class Mode:
        def __index__(self):
            return 1

    learner = Fusion(T0, R0, 'gate')
    _feed(learner, 0, m=1, b=1, r=1)
    for x, y in zip(learner.models(Mode()), learner.models(1)):
        assert_array_equal(x, y)


def load_tests(loader, tests, pattern):
    variants={
        'test_fixed_share_matches_preupdate_scalar_filter': [0.0, 0.1, 0.22],
        'test_lesions_preserve_base_and_live_state': ['sham', 'erase', 'content'],
        'test_diagnostics_count_prequential_work_not_queries': [('fixed', 0, 0), ('share', 0, 2), ('gate', 0, 2), ('gate', 2, 2)],
        'test_invalid_options_are_rejected': [dict(kind='typo'), dict(parameter=float('nan')), dict(parameter=-0.1), dict(parameter=1.1), dict(capacity=2), dict(kind='gate', capacity=1), dict(kind='gate', capacity=2.0)],
    }
    for name,value in sorted(globals().items()):
        if not name.startswith('test_'): continue
        for i,args in enumerate(variants.get(name,[()])):
            if not isinstance(args,tuple): args=(args,)
            cb=partial(value,*args)
            cb.__name__=f'{name}[{i}]'
            tests.addTest(unittest.FunctionTestCase(cb))
    return tests
