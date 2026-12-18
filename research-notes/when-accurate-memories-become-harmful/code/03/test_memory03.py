import numpy as np
import unittest
from numpy.testing import assert_allclose, assert_array_equal

from sx02.adapt import Learner

P = np.array([1., 0., 0., 0.])
T0 = np.full((3, 4, 3, 3), 1 / 3)
R0 = np.full((3, 3, 2), .5)


def feed(learner, k, n=1, *, m=0, a=0, b=None, r=None, p=P):
    for _ in range(n):
        learner.observe(m, p, a, k, b, r)


def test_factorized_bank_recalls_a_learned_transition_law():
    from memory03 import Bank

    bank = Bank(T0, R0)
    assert bank.recall() == (None, None)
    assert bank.diagnostics()['occupancy'] == 0
    assert_array_equal(bank.models(0)[0], T0[0])
    feed(bank, 0, 72)
    feed(bank, 1, 72)
    assert bank.diagnostics()['occupancy_t'] >= 2
    assert bank.diagnostics()['occupancy_r'] == 0
    assert bank.recall()[0] is None
    feed(bank, 0, 3)
    t, r = bank.recall()
    assert t[0, 0, 0, 0] > .8
    assert bank.models(0)[0][0, 0, 0] > .8
    assert r is None
    assert_array_equal(bank.models(0)[1], R0[0])


def _with_history():
    from memory03 import Bank

    bank = Bank(T0, R0)
    feed(bank, 0, 72, b=0, r=1)
    feed(bank, 1, 72, b=1, r=0)
    feed(bank, 0, 3)
    assert bank.recall()[0] is not None
    assert bank.diagnostics()['occupancy_t'] == bank.diagnostics()['occupancy_r'] == 2
    return bank


def test_lesions_preserve_everything_outside_dormant_store(kind):
    import copy
    import pickle

    original = _with_history()
    treated = copy.deepcopy(original)

    def without_slots(learner):
        clone = copy.deepcopy(learner)
        clone._t.slots.clear()
        clone._r.slots.clear()
        return pickle.dumps(clone)

    treated.intervene(kind, seed=7)
    assert without_slots(treated) == without_slots(original)
    for mode in range(3):
        for left, right in zip(treated.models(mode), original.models(mode)):
            assert_array_equal(left, right)
    if kind == 'erase':
        assert treated.diagnostics()['occupancy'] == 0
    elif kind == 'sham':
        assert pickle.dumps(treated) == pickle.dumps(original)
        for bank in treated, original:
            feed(bank, 2, 9)
        assert pickle.dumps(treated) == pickle.dumps(original)
    else:
        repeated = copy.deepcopy(original)
        repeated.intervene('shuffle', seed=7)
        assert pickle.dumps(treated) == pickle.dumps(repeated)
        for factor, before in ((treated._t, original._t), (treated._r, original._r)):
            assert len(factor.slots) == len(before.slots)
            for slot, previous in zip(factor.slots, before.slots):
                assert not np.array_equal(slot.rows, previous.rows)
                assert_array_equal(np.sort(slot.rows, axis=-1), np.sort(previous.rows, axis=-1))
                assert slot.evidence == 0.
        for slot, fixed in zip(treated._t.slots, original._t.slots):
            assert_array_equal(slot.covered, fixed.covered)
        for slot, fixed in zip(treated._r.slots, original._r.slots):
            assert_array_equal(slot.covered, fixed.covered[..., ::-1])


def test_erasure_prevents_immediate_retrieval_but_not_new_consolidation():
    import copy

    intact = _with_history()
    feed(intact, 1, 30)  # Release the live copy first.
    assert intact.recall()[0] is None
    erased = copy.deepcopy(intact)
    erased.intervene('erase')
    for learner in intact, erased:
        feed(learner, 0, 3)
    assert intact.recall()[0] is not None
    assert erased.recall()[0] is None
    feed(erased, 0, 72)
    assert erased.diagnostics()['occupancy_t'] > 0


def test_sticky_markov_predictions_match_scalar_bayes_filter():
    from memory03 import Bank

    hmm = Bank(T0, R0, variant='hmm')
    current = Bank(T0, R0, capacity=0)
    feed(hmm, 0, 24)
    feed(current, 0, 24)
    assert hmm.diagnostics()['occupancy_t'] == 1
    frozen = (1 - .88 ** 24) * np.array([1., 0., 0.]) + .88 ** 24 * T0[0, 0, 0]
    posterior = 0.  # The just-created state has no historical posterior mass.
    for outcome in (0, 1, 2, 0, 2, 0, 0):
        predictive_mass = .96 * posterior + .04 / 2
        online = current.models(0)[0][0, 0]
        expected = (1 - predictive_mass) * online + predictive_mass * frozen
        assert_allclose(hmm.models(0)[0][0, 0], expected)
        posterior = predictive_mass * frozen[outcome] / expected[outcome]
        feed(hmm, outcome)
        feed(current, outcome)
    assert hmm.recall() == (None, None)  # Soft posterior, no hard live copy.
    assert_array_equal(hmm.models(0)[1], R0[0])
    with unittest.TestCase().assertRaisesRegex(ValueError,'dormant'):
        hmm.intervene('erase')


def test_multi_uses_preupdate_evidence_and_updates_only_observed_rows():
    from memory03 import Multi

    learner = Multi(T0, R0)
    rates = np.array([.02, .04, .16, .32])
    tracks = np.broadcast_to(T0[0, 0, 0], (len(rates), 3)).copy()
    weights = np.full(len(rates), 1 / len(rates))
    for k in (0, 0, 1, 0, 2):
        t, r = learner.models(0)
        assert_allclose(t[0, 0], weights @ tracks)
        assert_array_equal(t[1:], T0[0, 1:])
        assert_array_equal(r, R0[0])
        weights = weights ** .9 * tracks[:, k]
        weights /= weights.sum()
        tracks *= 1 - rates[:, None]
        tracks[:, k] += rates
        feed(learner, k)
    assert_allclose(learner.models(0)[0][0, 0], weights @ tracks)
    assert learner.diagnostics()['occupancy'] == 0
    assert learner.diagnostics()['forecasts'] == 5 * len(rates)


def test_bounded_store_and_exact_base_over_a_stream():
    from memory03 import Bank

    reference = Learner('A3', T0, R0)
    bank = Bank(T0, R0, capacity=2)
    hmm = Bank(T0, R0, capacity=2, variant='hmm')
    control = Bank(T0, R0, variant='no_store')
    for phase in range(9):
        k, reward = phase % 3, phase % 2
        for i in range(72):
            args = (0, P, 0, k, i % 2, reward, ())
            for learner in (bank, hmm, control, reference):
                learner.observe(*args)
        for learner in (bank, hmm, control):
            for mode in range(3):
                for x, y in zip(learner._base.models(mode), reference.models(mode)):
                    assert_array_equal(x, y)
            diag = learner.diagnostics()
            assert diag['occupancy_t'] <= 2 and diag['occupancy_r'] <= 2
            assert diag['forecasts'] > 0 and diag['bytes'] > 0 and diag['hypotheses'] > 0
    assert bank.diagnostics()['evicted_t'] > 0
    assert hmm.diagnostics()['evicted_t'] > 0
    assert control.diagnostics()['created'] == 0
    assert control.recall() == (None, None)


def test_reward_retrieval_and_release_do_not_switch_transition_context():
    from memory03 import Bank

    bank = Bank(T0, R0)
    t_only = Bank(T0, R0)
    for reward, n in ((1, 72), (0, 72), (1, 3)):
        feed(bank, 2, n, m=1, a=2, b=1, r=reward)
        feed(t_only, 2, n, m=1, a=2)
    live_t, live_r = bank.recall()
    assert live_t is None and live_r is not None
    assert live_r[1, 2, 1] > .9
    assert bank.models(1)[1][2, 1] > .9
    assert bank.models(1)[1][2, 0] == bank._base.models(1)[1][2, 0]  # No R coverage on this arm.
    live_r.fill(0.)  # The diagnostic cannot modify the learner.
    before = bank.diagnostics()['forecasts_r']
    for learner in (bank, t_only):
        feed(learner, 2, 30, m=1, a=2)  # No R evidence, including no release.
    assert bank.diagnostics()['forecasts_r'] == before
    assert bank.recall()[1][1, 2, 1] > .9
    assert_array_equal(bank.models(1)[0], t_only.models(1)[0])
    feed(bank, 2, 3, m=1, a=2, b=1, r=0)
    assert bank.recall() == (None, None)
    assert bank.diagnostics()['released_r'] == 1


def test_censored_feedback_and_model_queries_do_not_age_estimators(which):
    import pickle
    from memory03 import Bank, Multi

    learner = Multi(T0, R0) if which == 'mix' else Bank(T0, R0, variant=which)
    # Censoring alone cannot make a pretrained prior into a historical expert.
    before = pickle.dumps(learner)
    feed(learner, None, 100)
    t, r = learner.models(0)
    t.fill(0.)
    r.fill(0.)
    assert pickle.dumps(learner) == before
    assert learner.diagnostics()['occupancy'] == 0


def test_multi_uses_same_feedback_contract_as_bank():
    from memory03 import Bank, Multi

    direct = Multi(T0, R0)
    wrapped = Bank(T0, R0, base='mix', variant='no_store')
    belief = np.array([.2, .3, .5, 0.])
    for outcome in (0, 0, 1, 0, 1, 1, 1, 1):
        for learner in (direct, wrapped):
            feed(learner, 1, m=2, a=1, b=1, r=outcome, p=belief)
    t, r = direct.models(2)
    assert_array_equal(t[3], T0[2, 3])
    assert_allclose(t.sum(axis=-1), 1.)
    assert r[1, 1] > .5 and r[1, 0] == .5
    for a, b in zip(direct.models(2), wrapped._base.models(2)):
        assert_array_equal(a, b)


def load_tests(loader, tests, pattern):
    from functools import partial
    for name,value in sorted(globals().items()):
        if not name.startswith('test_'): continue
        variants={'test_lesions_preserve_everything_outside_dormant_store':('sham','erase','shuffle'),
                  'test_censored_feedback_and_model_queries_do_not_age_estimators':('bank','hmm','mix')}.get(name)
        for v in variants or (None,):
            cb=value if v is None else partial(value,v)
            if v is not None: cb.__name__=f'{name}[{v}]'
            tests.addTest(unittest.FunctionTestCase(cb))
    return tests
