import itertools
import unittest

import numpy as np

from sx02 import adapt
from sx02 import world as prev
import world03 as w


class WorldTests(unittest.TestCase):
    def test_exact_recalls_acquired_law_not_pretraining(self):
        s = w.instance(w.key('unit', 0, 'instance'))
        seed = w.key('unit', 0, 'life')
        d = w.life(s, seed, 'exact')
        self.assertEqual(len(d['cuts']), 5)
        a, b, c, target, end = d['cuts']
        self.assertEqual((a, target, end), (0, d['target'], len(d['m'])))
        self.assertGreaterEqual(target-c, 64)
        self.assertGreaterEqual(end-target, 144)
        self.assertGreaterEqual(c-b, 192)
        self.assertEqual(d['prior_start'], b)
        self.assertEqual(d['factor_match'].tolist(), [True, True])
        for factor in ('T', 'R'):
            np.testing.assert_array_equal(d[factor][a], s[factor])
            np.testing.assert_array_equal(d[factor][target], d[factor][b])
            np.testing.assert_array_equal(d['prior_'+factor], d[factor][b])
            self.assertFalse(np.array_equal(d[factor][a], d[factor][b]))
            self.assertFalse(np.array_equal(d[factor][c], d[factor][b]))
        self.assertEqual(prev.corpus(s, seed, 10)['x'].shape, (10, 8))
        again = w.life(s, seed, 'exact')
        for f in ('obs', 'cuts', 'T', 'R', 'u', 'k', 'r'):
            np.testing.assert_array_equal(d[f], again[f])
        self.assertFalse(np.array_equal(w.life(s, seed+1, 'exact')['cuts'], d['cuts']))

    def test_keys_are_domain_separated(self):
        args = list(itertools.product(('unit', 'development', 'calibration'), range(5), ('instance', 'life')))
        keys = [w.key(*x) for x in args]
        self.assertEqual(len(set(keys)), len(args))
        self.assertNotEqual(w.key('unit', 1, 'life'), prev.key('unit', 1, 'life'))
        with self.assertRaises(ValueError):
            w.key('x02-confirm-v2', 0, 'life')

    def test_matched_schedule_and_visible_inputs(self):
        s = w.instance(10)
        ds = [w.life(s, 42, name) for name in ('exact', 'approximate', 'partial', 'false_familiar', 'novel')]
        for d in ds[1:]:
            for k in ('cuts', 'h', 'm', 'obs', 'a', 'b', 'sy', 'ry', 'u'):
                np.testing.assert_array_equal(ds[0][k], d[k])
            at = d['target']
            self.assertEqual(ds[0]['target'], at)
            for k in ('T', 'R', 'k', 'r'):
                np.testing.assert_array_equal(ds[0][k][:at], d[k][:at])
        target = ds[0]['target']
        for f in ('T', 'R'):
            self.assertFalse(np.array_equal(ds[0][f][target], ds[3][f][target]))
        np.testing.assert_array_equal(ds[3]['obs'], ds[4]['obs'])
        np.testing.assert_array_equal(ds[3]['factor_match'], [False, False])
        start = ds[3]['prior_start']
        self.assertNotEqual(ds[3]['frame'][start], ds[3]['frame'][target-1])
        self.assertEqual(ds[3]['frame'][start], ds[3]['frame'][target])

    def test_existing_learner_consumes_only_the_same_logged_interface(self):
        spec = w.instance(10)
        ds = [w.life(spec, 42, name) for name in ('exact', 'false_familiar')]
        agents = [adapt.Learner('A4', spec['T'], spec['R']) for _ in ds]
        # Same prefix and same first focal observation; truth is needed only
        # here to build an exact-decoding fixture, never passed to .observe.
        for d, agent in zip(ds, agents):
            at = d['target']
            for i in range(at):
                cue = prev.reference_decode(d['obs'][i], d['frame'][i])
                k = int(d['k'][i]) if d['sy'][i] else None
                reward_seen = k is not None and d['ry'][i]
                b = int(d['b'][i]) if reward_seen else None
                r = int(d['r'][i]) if reward_seen else None
                agent.observe(int(d['m'][i]), np.eye(prev.H)[cue], int(d['a'][i]), k, b, r, ())
        for m in range(prev.M):
            for left, right in zip(agents[0].models(m), agents[1].models(m)):
                np.testing.assert_array_equal(left, right)

    def test_approximate_and_partial_factor_interventions(self):
        seen = set()
        for i in range(12):
            s = w.instance(w.key('unit', i, 'instance'))
            for name in ('approximate', 'partial'):
                d = w.life(s, w.key('unit', i, 'life'), name)
                at, mode = d['target'], d['changed_mode']
                same = tuple(np.array_equal(d[f][at], d['prior_'+f]) for f in ('T', 'R'))
                self.assertEqual(same, tuple(d['factor_match']))
                if name == 'partial':
                    seen.add(same)
                    self.assertEqual(sum(same), 1)
                else:
                    self.assertEqual(same, (False, False))
                for f, matches in zip(('T', 'R'), same):
                    if not matches:
                        other = np.arange(prev.M) != mode
                        np.testing.assert_array_equal(d[f][at, other], d['prior_'+f][other])
                self.assertFalse(d['affected'][:at].any())
                np.testing.assert_array_equal(d['affected'][at:], d['m'][at:] == mode)
        self.assertEqual(seen, {(True, False), (False, True)})

    def test_stability_abrupt_drift_pressure_and_withheld(self):
        s = w.instance(95)
        for name in w.SCENARIOS:
            d = w.life(s, 31, name)
            n = len(d['m'])
            self.assertEqual(d['obs'].shape, (n, 8))
            self.assertEqual(d['T'].shape, (n, prev.M, prev.H, prev.A, prev.K))
            self.assertEqual(d['R'].shape, (n, prev.M, prev.K, prev.B))
            self.assertEqual(d['u'].shape, (n, 4))
            self.assertEqual(d['cuts'].ndim, 1)
            self.assertTrue(np.all(np.diff(d['cuts']) > 0))
            self.assertTrue(np.allclose(d['T'].sum(axis=-1), 1))
            self.assertTrue(np.all((d['R'] > 0) & (d['R'] < 1)))
            at = d['target']
            self.assertIn(at, d['cuts'])
            self.assertGreaterEqual(n-at, 144)
            for f in set(d['frame']):
                ix = d['frame'] == f
                np.testing.assert_array_equal(prev.reference_decode(d['obs'][ix], f), d['h'][ix])
            if name in ('stable', 'abrupt'):
                self.assertEqual(np.array_equal(d['T'][at-1], d['T'][at]), name == 'stable')
                self.assertTrue(np.all(d['T'][at:] == d['T'][at]))
            if name == 'drift':
                np.testing.assert_array_equal(d['T'][at-1], d['T'][at])
                self.assertGreater(np.max(np.abs(d['T'][at+1]-d['T'][at])), 0.)
            if name == 'pressure':
                rows = [d['T'][j].tobytes() for j in d['cuts'][1:-2]]
                self.assertGreater(len(set(rows)), 8)
                np.testing.assert_array_equal(d['T'][at], d['prior_T'])
            if name == 'withheld':
                self.assertTrue(set(prev.HELD_FRAMES) <= set(d['frame']))
            else:
                self.assertTrue(set(d['frame']).isdisjoint(prev.HELD_FRAMES))
        self.assertNotIn('withheld', w.DEV_SCENARIOS)

    def test_feedback_masks_and_score_noise(self):
        d = w.life(w.instance(11), 33, 'pressure')
        ids = np.arange(len(d['m']))
        p = d['T'][ids, d['m'], d['h'], d['a']]
        q = d['R'][ids, d['m'], d['k'], d['b']]
        np.testing.assert_array_equal(d['k'], prev.sample_cat(p, d['log_u'][:, 0]))
        np.testing.assert_array_equal(d['r'], d['log_u'][:, 1] < q)
        np.testing.assert_array_equal(d['sy'], d['log_u'][:, 2] >= .10)
        np.testing.assert_array_equal(d['ry'], d['log_u'][:, 3] >= .14)
        self.assertFalse(np.array_equal(d['log_u'], d['u']))
        self.assertEqual(set(d['a']), set(range(prev.A)))
        self.assertEqual(set(d['b']), set(range(prev.B)))

    def test_decision_values_against_independent_policy_enumeration(self):
        d = w.life(w.instance(17), 40, 'partial')
        at = d['target']
        t, r = d['T'][at], d['R'][at]
        got = w._policy_value(t, r, d['prior_T'], d['prior_R'])
        for m in range(prev.M):
            for h in range(prev.H):
                def ev(a, actions, t_, r_):
                    return sum(t_[m, h, a, k]*r_[m, k, actions[k]] for k in range(prev.K))
                choices = list(itertools.product(range(prev.A), itertools.product(range(prev.B), repeat=prev.K)))
                a, bs = max(choices, key=lambda x: ev(*x, d['prior_T'], d['prior_R']))
                self.assertAlmostEqual(got[m, h], ev(a, bs, t, r))

    def test_evidence_has_no_false_signal_when_laws_match(self):
        d = w.life(w.instance(13), 23, 'exact')
        at = d['target']
        t, r = d['T'][at], d['R'][at]
        self.assertAlmostEqual(w._log_kl(t, r, t, r), 0.)
        # Bernoulli-only change: equal successor law, fixed reward per successor
        # and terminal action. Missing data contribute zero information.
        p, q = .8, .2
        expected = .90*.86*(p*np.log(p/q)+(1-p)*np.log((1-p)/(1-q)))
        self.assertAlmostEqual(w._log_kl(t, r*0+p, t, r*0+q), expected)
        tv = w._log_tv(t, r*0+p, t, r*0+q)
        self.assertAlmostEqual(tv, .90*.86*abs(p-q))

    def test_independent_necessity_diagnostics_on_design_keys(self):
        out = w.diagnostics(24, split='unit')
        self.assertEqual(out['n_keys'], 24)
        self.assertEqual(out['split'], 'unit')
        self.assertAlmostEqual(out['stable_placebo_regret'], 0.)
        self.assertGreater(out['exact_reuse_vs_stale'], .10)
        self.assertGreater(out['approximate_unchanged_reuse_vs_stale'], .10)
        self.assertGreater(out['approximate_affected_refresh_vs_whole_reuse'], .10)
        for changed in ('T', 'R'):
            cell = out['partial'][changed]
            self.assertGreater(cell['n_keys'], 0)
            self.assertGreater(cell['refresh_vs_whole_reuse'], .03)
            self.assertGreater(cell['correct_factor_reuse_vs_discard'], .015)
            self.assertGreater(cell['kl_from_candidate'], .02)
        self.assertGreater(out['false_familiar_whole_reuse_regret'], .10)
        self.assertGreater(out['pressure_min_acquired'], 8)
        self.assertGreater(out['pressure_reuse_vs_best_single_recent8'], .03)
        self.assertGreater(out['exact_vs_false_familiar_log_tv'], .10)
        self.assertLess(out['exact_vs_false_familiar_log_tv'], .90)
        self.assertGreater(out['exact_recent_kl_from_target'], .10)
        self.assertGreater(out['min_expected_complete_feedback_in_focal32'], 20.)
        # Design diagnostic is deliberately not callable on confirmation keys.
        with self.assertRaises(ValueError):
            w.diagnostics(24, split='confirm-v3')
