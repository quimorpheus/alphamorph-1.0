"""Local unit fixtures for the representation arms; no world or experiment keys."""

import unittest

import numpy as np

import rep


def fixture(n=137):
    rng = np.random.default_rng(902)
    h = np.arange(n) % 4
    m = rng.integers(3, size=n)
    a = rng.integers(3, size=n)
    k = (h + 2 * a + m) % 3
    eye = np.eye(4)
    x = np.concatenate((eye[h], eye[(h + 1) % 4]), axis=1)
    alt = x[:, [1, 0, 3, 2, 6, 7, 4, 5]]
    successor = np.concatenate((eye[k], np.zeros((n, 4))), axis=1)
    return dict(x=x, alt=alt, h=h, m=m, a=a, k=k,
                nextx=successor + rng.normal(0, .02, x.shape),
                nextalt=successor[:, ::-1] + rng.normal(0, .02, x.shape))


class RepresentationTests(unittest.TestCase):
    def test_normalized_probabilities_for_vectors_and_batches(self):
        data = fixture()
        self.assertEqual(rep.FITS, ('R0', 'R1', 'R2', 'R3', 'R4'))
        for arm in rep.FITS:
            with self.subTest(arm=arm):
                model = rep.fit(data, 23, arm)
                pred = model.encode(data['x'][:5])
                self.assertEqual(pred.shape, (5, 4))
                self.assertTrue(np.all(np.isfinite(pred) & (pred >= 0)))
                np.testing.assert_allclose(pred.sum(axis=1), 1.)
                self.assertEqual(model.encode(data['x'][0]).shape, (4,))
                np.testing.assert_allclose(model.encode(data['x'][0]), pred[0])
                self.assertEqual(model.encode(data['x'][:0]).shape, (0, 4))

    def test_supervised_baseline_learns_both_views(self):
        data = fixture(256)
        model = rep.fit(data, 23, 'R0')
        for name in ('x', 'alt'):
            np.testing.assert_array_equal(model.encode(data[name]).argmax(1), data['h'])

    def test_matching_budget_and_objective_weights(self):
        data = fixture()
        diagnostics = [rep.fit(data, 23, arm).diagnostics for arm in rep.FITS]
        baseline = diagnostics[0]
        for d, active in zip(diagnostics, [(0, 0, 0), (1, 0, 0), (0, 1, 0),
                                           (0, 0, 1), (0, 1, 1)]):
            for k in ('n_params', 'n_records', 'batch_size', 'updates', 'examples_seen',
                      'initial_supervised_loss'):
                self.assertEqual(d[k], baseline[k], k)
            self.assertTrue(all(np.isfinite(v) for v in d.values()))
            self.assertEqual(d['batch_size'], 64)
            self.assertEqual(d['n_records'], len(data['h']))
            self.assertEqual(d['examples_seen'] % len(data['h']), 0)
            self.assertEqual(d['updates'], 3 * (d['examples_seen'] // len(data['h'])))
            terms = ('same_view', 'cross_view', 'temporal')
            weights = [d[f'{term}_weight'] for term in terms]
            self.assertEqual(tuple(w > 0 for w in weights), active)
            self.assertAlmostEqual(d['loss'], d['supervised_loss'] + sum(
                w * d[f'{term}_loss'] for w, term in zip(weights, terms)))

    def test_repeated_fits_are_deterministic_without_mutating_corpus(self):
        data = fixture()
        snapshot = {name: v.copy() for name, v in data.items()}
        p = rep.fit(data, 23, 'R4')
        q = rep.fit(data, 23, 'R4')
        self.assertEqual(p.diagnostics, q.diagnostics)
        np.testing.assert_array_equal(p.encode(data['alt']), q.encode(data['alt']))
        for name, original in snapshot.items():
            np.testing.assert_array_equal(data[name], original)

    def test_current_auxiliaries_use_distinct_aligned_targets(self):
        data = fixture()
        preds = [rep.fit(data, 23, arm).encode(data['x']) for arm in ('R0', 'R1', 'R2')]
        for i, j in ((0, 1), (0, 2), (1, 2)):
            self.assertFalse(np.allclose(preds[i], preds[j]))
        model = rep.fit(data, 23, 'R2')
        self.assertEqual(model.diagnostics['initial_same_view_loss'], 0.)
        self.assertGreater(model.diagnostics['initial_cross_view_loss'], 0.)
        same = dict(data, alt=data['x'], nextalt=data['nextx'])
        p = rep.fit(same, 23, 'R1')
        q = rep.fit(same, 23, 'R2')
        np.testing.assert_array_equal(p.encode(data['x']), q.encode(data['x']))

    def test_temporal_arms_use_both_uncued_successor_views_and_routes(self):
        data = fixture()
        for field in ('nextx', 'nextalt', 'a'):
            changed = dict(data, **{field: np.roll(data[field], 1, axis=0)})
            for arm in rep.FITS:
                with self.subTest(field=field, arm=arm):
                    p = rep.fit(data, 23, arm).encode(data['x'])
                    q = rep.fit(changed, 23, arm).encode(data['x'])
                    self.assertEqual(np.array_equal(p, q), arm in ('R0', 'R1', 'R2'))

    def test_temporal_target_preserves_distinct_observable_tokens(self):
        x = np.eye(8)[:3]
        target = rep._successor_features(x)
        self.assertFalse(np.array_equal(target, x))
        np.testing.assert_allclose(target @ target.T, x @ x.T, atol=1e-14)
        data = fixture()
        p = rep.fit(data, 23, 'R3')
        q = rep.fit(dict(data, k=(data['k'] + 1) % 3), 23, 'R3')
        np.testing.assert_array_equal(p.encode(data['x']), q.encode(data['x']))

    def test_combination_adds_both_auxiliary_gradients(self):
        data = fixture(64)
        batch = rep._Batch(data)
        params = rep._initial_params(np.random.default_rng(23))
        ema = [v.copy() for v in params[:-1]]
        _, grads = zip(*(rep._loss_and_grad(params, ema, batch, rep._WEIGHTS[arm])
                         for arm in ('R0', 'R2', 'R3', 'R4')))
        for g0, g2, g3, g4 in zip(*grads):
            np.testing.assert_allclose(g4, g2 + g3 - g0, atol=1e-14)

    def test_gradients_match_finite_differences_with_frozen_ema(self):
        data = fixture(7)
        batch = rep._Batch(data)
        rng = np.random.default_rng(82)
        params = rep._initial_params(rng)
        ema = rep._initial_params(rng)[:-1]
        for arm in ('R1', 'R4'):
            with self.subTest(arm=arm):
                weights = rep._WEIGHTS[arm]
                _, grad = rep._loss_and_grad(params, ema, batch, weights)
                directions = [rng.normal(size=p.shape) for p in params]
                eps = 1e-6
                totals = []
                for sign in (-1, 1):
                    perturbed = [p + sign * eps * d for p, d in zip(params, directions)]
                    loss, _ = rep._loss_and_grad(perturbed, ema, batch, weights)
                    totals.append(loss[0] + np.dot(weights, loss[1:]))
                manual = sum(np.sum(g * d) for g, d in zip(grad, directions))
                self.assertAlmostEqual((totals[1] - totals[0]) / (2 * eps), manual, places=7)

    def test_rejects_bad_arm_or_shape(self):
        data = fixture()
        with self.assertRaisesRegex(ValueError, 'arm'):
            rep.fit(data, 23, 'not-an-arm')
        with self.assertRaisesRegex(ValueError, 'alt'):
            rep.fit(dict(data, alt=data['alt'][:, :7]), 23, 'R0')
        with self.assertRaisesRegex(ValueError, 'shape'):
            rep.fit(data, 23, 'R0').encode(np.zeros((1, 1, 8)))


if __name__ == '__main__':
    unittest.main()
