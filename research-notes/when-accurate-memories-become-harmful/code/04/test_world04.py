"""Local unit/development fixtures; never open a registered panel."""

import unittest

import numpy as np

import world04 as w
import world03 as prior
from sx02 import world as base


def fixture(i, scenario, split='unit'):
    spec = w.instance(w.key(split, i, 'instance'))
    return w.life(spec, w.key(split, i, 'life'), scenario)


class WorldTests(unittest.TestCase):
    def test_stable_retains_world03_record_contract(self):
        spec = w.instance(w.key('unit', 0, 'instance'))
        seed = w.key('unit', 0, 'life')
        d = w.life(spec, seed, 'stable')
        self.assertEqual(d.keys(), prior.life(spec, seed, 'stable').keys())
        self.assertEqual(d['prior_start'], None)
        self.assertEqual(d['factor_match'].tolist(), [False, False])
        self.assertFalse(d['affected'].any())
        for f in ('T', 'R'):
            np.testing.assert_array_equal(d[f], np.broadcast_to(spec[f], d[f].shape))
        self.assertEqual(base.corpus(spec, seed, 10)['x'].shape, (10, 8))

    def test_seed_domains_and_repeatability(self):
        keys = {w.key(split, i, stream) for split in ('unit', 'development')
                for i in range(5) for stream in ('instance', 'life')}
        self.assertEqual(len(keys), 20)
        self.assertNotEqual(w.key('unit', 0, 'instance'), prior.key('unit', 0, 'instance'))
        with self.assertRaises(ValueError):
            w.key('unknown-split', 0, 'life')
        d, again = fixture(2, 'stable'), fixture(2, 'stable')
        for f in d:
            np.testing.assert_array_equal(d[f], again[f])
        self.assertFalse(np.array_equal(d['obs'], fixture(3, 'stable')['obs']))

    def test_log_draws_feedback_masks_and_score_noise(self):
        d = fixture(1, 'stable')
        i = np.arange(len(d['m']))
        p = d['T'][i, d['m'], d['h'], d['a']]
        k = (d['log_u'][:, 0, None] > p.cumsum(axis=-1)).sum(axis=-1)
        np.testing.assert_array_equal(d['k'], k)
        np.testing.assert_array_equal(d['r'], d['log_u'][:, 1] < d['R'][i, d['m'], k, d['b']])
        np.testing.assert_array_equal(d['sy'], d['log_u'][:, 2] >= .10)
        np.testing.assert_array_equal(d['ry'], d['log_u'][:, 3] >= .14)
        self.assertEqual(d['u'].shape, (len(i), 4))
        self.assertFalse(np.array_equal(d['u'], d['log_u']))
        self.assertEqual(set(d['a']), set(range(base.A)))
        self.assertEqual(set(d['b']), set(range(base.B)))
        np.testing.assert_array_equal(base.reference_decode(d['obs'], 'base'), d['h'])

    def test_matched_alternatives_have_identical_prefocal_history(self):
        self.assertEqual(set(w.MATCHED), {'exact', 'approximate', 'partial', 'false_familiar', 'novel'})
        exact = fixture(5, 'exact')
        at = exact['target']
        for name in w.MATCHED:
            with self.subTest(scenario=name):
                d = fixture(5, name)
                self.assertEqual(at, d['target'])
                for f in ('cuts', 'obs', 'frame', 'm', 'h', 'a', 'b', 'sy', 'ry', 'log_u', 'u'):
                    np.testing.assert_array_equal(exact[f], d[f])
                for f in ('T', 'R', 'k', 'r'):
                    np.testing.assert_array_equal(exact[f][:at], d[f][:at])
        a, b, c, at, _ = exact['cuts']
        self.assertEqual(exact['prior_start'], b)
        self.assertEqual(exact['frame'][b], exact['frame'][at])
        self.assertNotEqual(exact['frame'][c], exact['frame'][at])
        for f in ('T', 'R'):
            np.testing.assert_array_equal(exact[f][at], exact[f][b])
            self.assertFalse(np.array_equal(exact[f][b], exact[f][a]))
            self.assertFalse(np.array_equal(exact[f][b], exact[f][c]))
            self.assertTrue(np.all(exact[f][at:] == exact[f][at]))

    def test_partial_and_approximate_reuse_only_the_unchanged_factors_or_modes(self):
        partial = set()
        for i in range(12):
            for name in ('partial', 'approximate'):
                d = fixture(i, name)
                at, mode = d['target'], d['changed_mode']
                other = np.arange(base.M) != mode
                self.assertIsNotNone(mode)
                same = tuple(np.array_equal(d[f][at], d['prior_'+f]) for f in ('T', 'R'))
                self.assertEqual(tuple(d['factor_match']), same)
                if name == 'partial':
                    partial.add(same)
                    self.assertEqual(sum(same), 1)
                else:
                    self.assertEqual(same, (False, False))
                for f in ('T', 'R'):
                    np.testing.assert_array_equal(d[f][at, other], d['prior_'+f][other])
                self.assertFalse(d['affected'][:at].any())
                np.testing.assert_array_equal(d['affected'][at:], d['m'][at:] == mode)
        self.assertEqual(partial, {(True, False), (False, True)})

    def test_familiar_frame_does_not_imply_a_return(self):
        false, novel = fixture(6, 'false_familiar'), fixture(6, 'novel')
        at, b = false['target'], false['prior_start']
        self.assertEqual(false['frame'][at], false['frame'][b])
        self.assertEqual(false['factor_match'].tolist(), [False, False])
        self.assertIsNone(novel['prior_start'])
        for f in ('T', 'R'):
            self.assertTrue(np.all(np.any(false[f][at] != false['prior_'+f], axis=tuple(range(1, false[f][at].ndim)))))
            for d in (false, novel):
                for j in d['cuts'][:-2]:
                    self.assertFalse(np.array_equal(d[f][at], d[f][j]))

    def test_abrupt_and_drift_share_endpoints_but_not_trajectories(self):
        abrupt, drift = fixture(7, 'abrupt'), fixture(7, 'drift')
        at = abrupt['target']
        np.testing.assert_array_equal(abrupt['cuts'], drift['cuts'])
        for f in ('obs', 'a', 'b', 'log_u', 'u'):
            np.testing.assert_array_equal(abrupt[f], drift[f])
        for f in ('T', 'R'):
            np.testing.assert_array_equal(abrupt[f][:at], drift[f][:at])
            np.testing.assert_array_equal(drift[f][at], drift[f][at-1])
            np.testing.assert_array_equal(drift[f][-1], abrupt[f][at])
            self.assertFalse(np.array_equal(abrupt[f][at-1], abrupt[f][at]))
            self.assertTrue(np.all(abrupt[f][at:] == abrupt[f][at]))
            i = at + 17
            weight = 17 / (len(drift[f])-at-1)
            np.testing.assert_allclose(drift[f][i], (1-weight)*drift[f][at] + weight*abrupt[f][at])

    def test_mixed_has_variable_clocks_and_no_sensor_boundary_markers(self):
        phase_counts, focal_types, recurrence_counts = set(), set(), set()
        for i in range(32):
            d = fixture(i, 'mixed', split='development')
            cuts = d['cuts']
            phase_counts.add(len(cuts)-1)
            self.assertEqual(set(d['frame']), {'base'})
            np.testing.assert_array_equal(base.reference_decode(d['obs'], 'base'), d['h'])
            types, prior_laws = [], set()
            for lo, hi in zip(cuts[:-1], cuts[1:]):
                start = d['T'][lo]
                end = d['T'][hi-1]
                if not np.array_equal(start, end):
                    types.append('drift')
                    np.testing.assert_array_equal(start, d['T'][lo-1])
                else:
                    types.append('recur' if end.tobytes() in prior_laws else 'novel')
                prior_laws.add(end.tobytes())
            self.assertIn('drift', types)
            self.assertGreaterEqual(types.count('novel'), 2)
            recurrence_counts.add(types.count('recur'))
            focal_types.add(types[-1])
            if types[-1] == 'recur':
                self.assertEqual(d['factor_match'].tolist(), [True, True])
                self.assertLess(d['prior_start'], d['target'])
            else:
                self.assertIsNone(d['prior_start'])
        self.assertGreater(len(phase_counts), 2)
        self.assertIn(0, recurrence_counts)
        self.assertEqual(focal_types, {'novel', 'recur', 'drift'})

    def test_pressure_returns_to_a_law_outside_last_eight_acquisitions(self):
        d = fixture(8, 'pressure')
        acquired = d['cuts'][1:-2]
        at = d['target']
        self.assertGreater(len(acquired), 8)
        self.assertIn(d['prior_start'], acquired[:-8])
        self.assertEqual(d['factor_match'].tolist(), [True, True])
        for f in ('T', 'R'):
            self.assertEqual(len({x.tobytes() for x in d[f][acquired]}), len(acquired))
            np.testing.assert_array_equal(d[f][at], d[f][d['prior_start']])

    def test_held_families_use_unseen_sensors_and_different_law_sequences(self):
        self.assertEqual(set(w.SCENARIOS)-set(w.DEV_SCENARIOS), {'held_recur', 'held_novel'})
        self.assertEqual(len(w.SCENARIOS), 12)
        for i in range(8):
            recur, novel = fixture(i, 'held_recur'), fixture(i, 'held_novel')
            for d in (recur, novel):
                self.assertEqual(set(d['frame']), {'base', *base.HELD_FRAMES})
                for f in base.HELD_FRAMES:
                    mask = d['frame'] == f
                    np.testing.assert_array_equal(base.reference_decode(d['obs'][mask], f), d['h'][mask])
            self.assertEqual(recur['factor_match'].tolist(), [True, True])
            self.assertIsNone(novel['prior_start'])
            for f in ('T', 'R'):
                rows = recur[f][recur['cuts'][:-1]]
                self.assertGreaterEqual(len(rows) - len({x.tobytes() for x in rows}), 2)
                np.testing.assert_array_equal(recur[f][recur['target']], recur[f][recur['prior_start']])
                rows = novel[f][novel['cuts'][:-1]]
                self.assertEqual(len({x.tobytes() for x in rows}), len(rows))
            self.assertTrue((novel['T'][novel['target']].max(axis=-1) < .70).any())

    def test_clock_and_probability_contract_for_every_scenario(self):
        for name in w.SCENARIOS:
            with self.subTest(scenario=name):
                d = fixture(9, name)
                n = len(d['m'])
                self.assertTrue(w.validate_clock(name, d['cuts'], d['target']))
                self.assertEqual((d['cuts'][0], d['cuts'][-2], d['cuts'][-1]), (0, d['target'], n))
                self.assertGreaterEqual(n-d['target'], 48+96)
                self.assertEqual(d['obs'].shape, (n, 8))
                self.assertEqual(d['T'].shape, (n, base.M, base.H, base.A, base.K))
                self.assertEqual(d['R'].shape, (n, base.M, base.K, base.B))
                self.assertTrue(np.all(d['T'] > 0))
                np.testing.assert_allclose(d['T'].sum(axis=-1), 1.)
                self.assertTrue(np.all((d['R'] > 0) & (d['R'] < 1)))
                if name in w.DEV_SCENARIOS:
                    self.assertTrue(set(d['frame']).isdisjoint(base.HELD_FRAMES))

    def test_clock_validation_rejects_malformed_or_wrong_scenario_schedule(self):
        def cuts(durations):
            return np.r_[0, np.cumsum(durations)]

        good = cuts([146, 224, 96, 176])
        late_exposure = cuts([146] + [92]*9 + [224, 176])
        cases = (
            ('unknown', good, good[-2]),
            ('exact', good, good[-2]+1),
            ('exact', good, float(good[-2])),
            ('exact', good+1, good[-2]+1),
            ('exact', good.astype(float), good[-2]),
            ('exact', [False, *good[1:]], good[-2]),
            ('exact', good.reshape(1, -1), good[-2]),
            ('exact', [0, 146, 146, 242, 418], 242),
            ('exact', good[:-1], good[-3]),
            ('exact', cuts([146, 223, 96, 176]), 465),
            ('exact', cuts([146, 224, 96, 143]), 466),
            ('exact', cuts([146, 224, 96, 225]), 466),
            ('mixed', good, good[-2]),
            ('pressure', late_exposure, late_exposure[-2]),
            ('held_recur', good, good[-2]),
            ('held_novel', good, good[-2]),
        )
        for scenario, clock, target in cases:
            with self.subTest(scenario=scenario, clock=clock, target=target):
                with self.assertRaises(ValueError):
                    w.validate_clock(scenario, clock, target)
