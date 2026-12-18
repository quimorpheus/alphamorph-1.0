"""Local unit fixtures only: no world, runner, keys, or study outputs."""

import unittest

import numpy as np

import adapt


P = np.array([.50, .25, .25, 0.])
T0 = np.broadcast_to([.70, .20, .10], (3, 4, 3, 3)).copy()
R0 = np.broadcast_to([.80, .30], (3, 3, 2)).copy()


class OnlineTests(unittest.TestCase):
    def test_equal_owned_initial_predictions(self):
        self.assertEqual(adapt.ADAPTS, ('A0', 'A1', 'A2', 'A3', 'A4', 'A5'))
        for arm in adapt.ADAPTS:
            with self.subTest(arm=arm):
                initial_t, initial_r = T0.copy(), R0.copy()
                learner = adapt.Learner(arm, initial_t, initial_r)
                initial_t.fill(0)
                initial_r.fill(0)
                for m in range(3):
                    t, r = learner.models(m)
                    np.testing.assert_array_equal(t, T0[m])
                    np.testing.assert_array_equal(r, R0[m])
                    t.fill(0)
                    r.fill(0)
                    np.testing.assert_array_equal(learner.models(m)[0], T0[m])
                    np.testing.assert_array_equal(learner.models(m)[1], R0[m])

    def test_soft_update_then_reward_updates_only_observed_entries(self):
        learner = adapt.Learner('A0', T0, R0, rate_scale=2.)
        learner.observe(1, P, 2, 1, None, None, ())
        expected = T0[1].copy()
        expected[:, 2] += (.08 * P[:, None]) * (np.array([0., 1., 0.]) - expected[:, 2])
        t, r = learner.models(1)
        np.testing.assert_allclose(t, expected)
        np.testing.assert_array_equal(r, R0[1])
        learner.observe(1, P, 0, 2, 1, 1, None)
        _, r = learner.models(1)
        expected_r = R0[1].copy()
        expected_r[2, 1] = .30 + .08 * (1 - .30)
        np.testing.assert_allclose(r, expected_r)
        np.testing.assert_array_equal(learner.models(0)[0], T0[0])
        np.testing.assert_array_equal(learner.models(2)[1], R0[2])

    def test_no_feedback_leaves_every_prediction_unchanged(self):
        for arm in adapt.ADAPTS:
            with self.subTest(arm=arm):
                learner = adapt.Learner(arm, T0, R0)
                learner.observe(0, P, 1, None, None, None, ())
                for m in range(3):
                    np.testing.assert_array_equal(learner.models(m)[0], T0[m])
                    np.testing.assert_array_equal(learner.models(m)[1], R0[m])

    def test_rejects_malformed_feedback_before_any_update(self):
        learner = adapt.Learner('A0', T0, R0)
        for args in [(0, P, 0, 0, None, 1), (0, P, 0, 0, 0, -1),
                     (0, P, -1, 0, 0, 0), (0, P * 2, 0, 0, 0, 0),
                     (0, P, 0, None, 0, 1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                learner.observe(*args, alarm=())
            np.testing.assert_array_equal(learner.models(0)[0], T0[0])
            np.testing.assert_array_equal(learner.models(0)[1], R0[0])


class ControlTests(unittest.TestCase):
    def test_global_reset_flattens_every_mode_and_model(self):
        learner = adapt.Learner('A1', T0, R0)
        learner.observe(2, P, 0, 0, 0, 1, None)
        learner.observe(1, P, 2, 1, 0, 0, ('T', 1, 2))
        for m in range(3):
            t, r = learner.models(m)
            np.testing.assert_array_equal(t, np.full((4, 3, 3), 1 / 3))
            np.testing.assert_array_equal(r, np.full((3, 2), .5))

    def test_selective_reset_keeps_unalarmed_groups_at_normal_update(self):
        selective, ordinary = [adapt.Learner(arm, T0, R0) for arm in ('A2', 'A0')]
        alarm = frozenset({('T', 1, 2), ('R', 1, 1)})
        for learner in (selective, ordinary):
            learner.observe(1, P, 0, 0, 0, 1, None)
            learner.observe(1, P, 2, 1, 0, 0, alarm)
        for m in range(3):
            t, r = ordinary.models(m)
            if m == 1:
                t[:, 2] = 1 / 3
                r[1] = .5
            np.testing.assert_array_equal(selective.models(m)[0], t)
            np.testing.assert_array_equal(selective.models(m)[1], r)

    def test_selective_reset_preserves_concurrent_unalarmed_reward_update(self):
        learner = adapt.Learner('A2', T0, R0)
        learner.observe(1, P, 2, 1, 0, 0, (('T', 1, 2),))
        self.assertAlmostEqual(learner.models(1)[1][1, 0], .80 * .96)

    def test_recency_control_uses_fast_rate_without_alarms(self):
        learner = adapt.Learner('A4', T0, R0)
        learner.observe(1, [1., 0, 0, 0], 0, 1, 0, 0, ('R', 1, 1))
        self.assertAlmostEqual(learner.models(1)[0][0, 0, 1], .20 + .16 * .80)
        self.assertAlmostEqual(learner.models(1)[1][1, 0], .80 * .84)

    def test_selective_fast_update_keeps_prior_and_expires_on_group_feedback(self):
        learner = adapt.Learner('A5', T0, R0)
        p = [1., 0, 0, 0]
        learner.observe(1, p, 0, 1, 0, 0, ('T', 1, 0))
        t, r = learner.models(1)
        self.assertAlmostEqual(t[0, 0, 1], 1 - .80 * .84)
        self.assertAlmostEqual(r[1, 0], .80 * .96)
        for _ in range(12):
            learner.observe(1, p, 0, None, None, None, ())
            learner.observe(1, p, 1, 1, None, None, ())
        for _ in range(7):
            learner.observe(1, p, 0, 1, None, None, ())
        self.assertAlmostEqual(learner.models(1)[0][0, 0, 1], 1 - .80 * .84 ** 8)
        learner.observe(1, p, 0, 1, None, None, ())
        self.assertAlmostEqual(learner.models(1)[0][0, 0, 1], 1 - .80 * .84 ** 8 * .96)

    def test_malformed_alarm_is_atomic(self):
        learner = adapt.Learner('A2', T0, R0)
        with self.assertRaises(ValueError):
            learner.observe(1, P, 2, 1, 0, 0, (('T', 1, 2), ('R', 3, 1)))
        np.testing.assert_array_equal(learner.models(1)[0], T0[1])


class RegimeTests(unittest.TestCase):
    def test_one_step_posterior_matches_hand_computed_hazard_mixture(self):
        learner = adapt.Learner('A3', T0, R0)
        learner.observe(1, P, 0, 1, 1, 1, (('T', 0, 1), ('R', 0, 1)))
        t, r = learner.models(1)
        # Prior per categorical row: 3 pseudo-observations. New segment: uniform.
        mass_t = np.array([.04 / 3, .96 * .20])
        new_t = (np.ones((4, 3)) + P[:, None] * [0, 1, 0]) / (3 + P[:, None])
        old_t = (3 * T0[1, :, 0] + P[:, None] * [0, 1, 0]) / (3 + P[:, None])
        np.testing.assert_allclose(t[:, 0], (mass_t[0] * new_t + mass_t[1] * old_t) / mass_t.sum())
        np.testing.assert_array_equal(t[:, 1:], T0[1, :, 1:])
        # Independent Beta pseudo-counts per terminal action, with a joint group reset.
        mass_r = np.array([.04 * .50, .96 * .30])
        new_r, old_r = [.50, 2 / 3], [.80, (2 * .30 + 1) / 3]
        np.testing.assert_allclose(r[1], (mass_r @ [new_r, old_r]) / mass_r.sum())
        np.testing.assert_array_equal(r[[0, 2]], R0[1, [0, 2]])
        np.testing.assert_array_equal(learner.models(0)[0], T0[0])
        np.testing.assert_array_equal(learner.models(0)[1], R0[0])

    def test_posteriors_stay_bounded_normalized_and_reproducible(self):
        learners = [adapt.Learner('A3', T0, R0) for _ in range(2)]
        for i in range(120):
            for learner in learners:
                learner.observe(0, P, 2, 1, i % 2, int(i < 60), ())
        t, r = learners[0].models(0)
        np.testing.assert_allclose(t.sum(axis=-1), 1.)
        self.assertTrue(np.all((r >= 0.) & (r <= 1.)))
        for learner in learners:
            for group in (learner._t_runs[0][2], learner._r_runs[0][1]):
                self.assertLessEqual(len(group.weights), 32)
                self.assertAlmostEqual(group.weights.sum(), 1.)
                self.assertTrue(np.isfinite(group.weights).all())
        for x, y in zip(learners[0].models(0), learners[1].models(0)):
            np.testing.assert_array_equal(x, y)


class DetectorTests(unittest.TestCase):
    def test_simultaneous_alarms_are_ordered_and_equivalent_across_arms(self):
        t = np.broadcast_to([.9, .1, 0.], T0.shape)
        r = np.full(R0.shape, .1)
        traces = []
        for arm in ('A1', 'A2', 'A5'):
            detector, learner = adapt.Detector(t, r), adapt.Learner(arm, t, r)
            trace = []
            for _ in range(24):
                sample = (2, [1., 0, 0, 0], 0, 1, 1, 1)
                alarm = detector.observe(*sample)
                learner.observe(*sample, alarm)
                trace.append(alarm)
            self.assertIn((('T', 2, 0), ('R', 2, 1)), trace)
            self.assertEqual(trace[0], ())
            self.assertTrue(all(not alarms or alarms == (('T', 2, 0), ('R', 2, 1))
                                for alarms in trace))
            traces.append(trace)
        self.assertEqual(traces[0], traces[1])
        self.assertEqual(traces[1], traces[2])

    def test_no_feedback_does_not_change_alarm_sequence(self):
        direct, interrupted = [adapt.Detector(T0, R0) for _ in range(2)]
        event = (0, P, 1, 2, None, None)
        for _ in range(24):
            self.assertEqual(interrupted.observe(0, P, 1, None, None, None), ())
            alarms = interrupted.observe(*event)
            self.assertEqual(alarms, direct.observe(*event))
            self.assertTrue(all(alarm == ('T', 0, 1) for alarm in alarms))

    def test_expected_feedback_does_not_alarm_on_deterministic_stationary_fixture(self):
        t = np.broadcast_to([1., 0, 0], T0.shape)
        r = np.broadcast_to([0., 1.], R0.shape)
        detector = adapt.Detector(t, r)
        for i in range(36):
            self.assertEqual(detector.observe(i % 3, P, (i // 3) % 3, 0, i % 2, i % 2), ())


if __name__ == '__main__':
    unittest.main()
