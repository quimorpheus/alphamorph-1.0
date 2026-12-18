import itertools
import unittest
import numpy as np
import shiftx as s


class Environment(unittest.TestCase):
    def test_invertible_frames_and_information_loss(self):
        x = np.array(list(itertools.product([-1., 1.], repeat=4)))
        for frame in ('base', 'shear', 'held'):
            y = s.view(x, frame)
            self.assertEqual(len(np.unique(y, axis=0)), 16)
        y = s.view(x, 'drop')
        self.assertEqual(len(np.unique(y, axis=0)), 4)
        for row in np.unique(y, axis=0):
            np.testing.assert_array_equal(x[(y == row).all(axis=1), :2].mean(0), [0, 0])

    def test_reward_vs_dynamics_and_action(self):
        y, r = s.outcome(1, 1, 1, 1, .5, .5)
        self.assertEqual((y, r), (1, 1))
        self.assertEqual(s.outcome(1, -1, 1, 1, .5, .5), (-1, -1))
        self.assertEqual(s.outcome(1, 1, -1, 1, .5, .5), (-1, -1))
        self.assertEqual(s.outcome(1, 1, 1, -1, .5, .5), (1, -1))

    def test_partitions_and_return(self):
        self.assertNotEqual(s.key('development', 0), s.key('calibration', 0))
        self.assertNotEqual(s.key('calibration', 0), s.key('unit', 0))
        self.assertEqual(s.regime('return', 0), s.regime('return', 2))
        self.assertNotEqual(s.regime('return', 0), s.regime('return', 1))
        before, after = s.regime('partial', 0), s.regime('partial', 1)
        self.assertEqual(before[1][1], after[1][1])
        self.assertEqual(before[2][0], after[2][0])


class Mechanism(unittest.TestCase):
    def test_matched_budgets_and_noncollapse(self):
        for arm in ('augment', 'same', 'cross', 'time', 'full', 'shuffle', 'half'):
            fit = s.fit(242, arm)
            self.assertEqual(fit['steps'], s.STEPS)
            self.assertEqual(fit['params'], s.fit_parameter_count())
            self.assertGreater(fit['diagnostics']['rank'], 1.01)
            self.assertGreater(fit['diagnostics']['probe_base'], .57)

    def test_no_evaluation_inputs_are_privileged(self):
        fit = s.fit(12, 'cross')
        a = s.Agent(fit, 'cross')
        x = np.array([-.3, .7, .15, -.5])
        w = a.E.copy()
        for _ in range(10):
            action, z, p = a.act(x, 0, .7)
            a.observe(x, 0, action, z, p, 1, -1)
        np.testing.assert_array_equal(w, a.E)
        self.assertLess(a.R[0], 0)
        self.assertGreater(a.R[1], 0)

    def test_anchor_equivalence_and_unanchored_inputs(self):
        for a in (-1, 1):
            for i in (.01, .5, .99):
                y, r = s.outcome(1, a, 1, 1, i, 1-i)
                yp, rp = s.outcome(1, a, -1, -1, i, 1-i)
                self.assertEqual((y, r), (-yp, rp))
        fit = s.fit(14, 'cross')
        agent = s.Agent(fit, 'cross_noanchor')
        x = np.array([-.3, .7, .15, -.5])
        w, r = agent.W.copy(), agent.R.copy()
        a, z, p = agent.act(x, 0, .7)
        agent.observe(x, 0, a, z, p, None, -1)
        self.assertFalse(np.array_equal(w, agent.W))
        np.testing.assert_array_equal(r, agent.R)
        self.assertFalse(np.isfinite(s.episode(2, 'perception', 'cross_noanchor', fit)[:,5]).any())

    def test_moment_control_can_adapt_to_shear_and_reversal(self):
        ag = s.Agent(None, 'moment08')
        rng = np.random.default_rng(42)
        for _ in range(140):
            bit = 2*rng.integers(0,2,2)-1
            x = s.view(np.r_[bit, rng.normal(size=2)], 'shear')
            a,z,p = ag.act(x,0,.7)
            ag.observe(x,0,a,z,p,-a*bit[0],-a*bit[0])
        self.assertGreater(ag.beta[0], .8)
        a,z,p = ag.act(np.array([1.,0.,0.,0.]),0,.7)
        self.assertEqual(a,-1)
        self.assertLess(ag.b[0,0],.1)
        self.assertGreater(ag.b[1,0],.9)

    def test_reproducibility_and_exact_expected_regret(self):
        fit = s.fit(13, 'augment')
        d1 = s.episode(80, 'reward', 'augment', fit)
        d2 = s.episode(80, 'reward', 'augment', fit)
        np.testing.assert_array_equal(d1, d2)
        self.assertEqual(d1.shape[1], len(s.COLUMNS))
        for scenario in s.SCENARIOS:
            oracle = s.episode(81, scenario, 'oracle', None)
            self.assertTrue(np.all(oracle[:, s.COLUMNS.index('regret')] == 0))


class ReviewGate(unittest.TestCase):
    def test_decision_partition(self):
        from analyze import verdict
        yes = {'passes':True,'rules_out':False}
        no = {'passes':False,'rules_out':True}
        ambiguous = {'passes':False,'rules_out':False}
        self.assertEqual(verdict([yes]*12),'Supported')
        self.assertEqual(verdict([yes]*6+[no]*6),'Partially supported')
        self.assertEqual(verdict([ambiguous,no]+[yes]*10),'Unsupported')
        self.assertEqual(verdict([ambiguous]+[yes]*11),'Inconclusive')

    def test_holdout_refuses_a_mismatched_review_before_opening(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import run
        with TemporaryDirectory() as d:
            p = Path(d).resolve()
            sources = {'shiftx.py','run.py','test_shiftx.py','analyze.py','PROTOCOL.md'}
            for f in sources:
                (p/f).write_text('fixture')
            (p/'frozen.json').write_text(json.dumps(dict(n=96,arms=list(s.ARMS),scenarios=list(s.SCENARIOS),
                    sources={f:run.sha(p/f) for f in sources})))
            with patch.object(run,'ROOT',p):
                out = p/run.HOLDOUT
                h = run.sha(p/'frozen.json')
                for name in ('frozen_sha','qa_sha'):
                    (p/'QA.md').write_text(f'APPROVE {h}\nfixture')
                    a = dict(verdict='APPROVE',frozen_sha=run.sha(p/'frozen.json'),qa_sha=run.sha(p/'QA.md'))
                    a[name]='wrong'
                    (p/'approval.json').write_text(json.dumps(a))
                    with self.assertRaises(SystemExit):
                        run.authorize(96,out,s.SCENARIOS)
                    self.assertFalse(out.exists())
                (p/'approval.json').write_text(json.dumps(dict(verdict='APPROVE',frozen_sha=run.sha(p/'frozen.json'),qa_sha=run.sha(p/'QA.md'))))
                self.assertEqual(run.authorize(96,out,s.SCENARIOS)['n'],96)
                run.mark_opening()
                with self.assertRaises(FileExistsError):
                    run.mark_opening()  # no output dir exists, yet the opening cannot be repeated
                self.assertFalse(out.exists())
                (p/'QA.md').write_text(f'CHANGES_REQUIRED {h}\nfixture')
                (p/'approval.json').write_text(json.dumps(dict(verdict='APPROVE',frozen_sha=h,qa_sha=run.sha(p/'QA.md'))))
                with self.assertRaisesRegex(SystemExit,'does not explicitly approve'):
                    run.authorize(96,out,s.SCENARIOS)
                (p/'QA.md').write_text(f'APPROVE {h}\nfixture')
                (p/'approval.json').write_text(json.dumps(dict(verdict='APPROVE',frozen_sha=h,qa_sha=run.sha(p/'QA.md'))))
                with self.assertRaises(SystemExit):
                    run.authorize(96,p/'other',s.SCENARIOS)
                (p/'shiftx.py').write_text('different fixture')
                with self.assertRaises(SystemExit):
                    run.authorize(96,out,s.SCENARIOS)

    def test_timeline_rejects_truncation_and_scrambled_steps(self):
        from run import timeline
        a = np.concatenate([np.arange(k) for k in (150,210,125)])[:,None]
        np.testing.assert_array_equal(timeline(a),[0,150,360])
        for b in (a[:-1], np.delete(a,5,axis=0), np.concatenate((a[:100],a[101:102],a[101:]))):
            with self.assertRaisesRegex(ValueError,'timeline'):
                timeline(b)


if __name__ == '__main__':
    unittest.main()
