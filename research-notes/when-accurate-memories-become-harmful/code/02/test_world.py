import itertools
import unittest
import numpy as np
import world as w

class WorldTests(unittest.TestCase):
    def test_action_and_history_have_decision_value(self):
        x = w.reference_panel(8)
        self.assertGreater(x['history']-x['last_cue'], .10)
        self.assertGreater(x['history']-x['myopic'], .14)
        self.assertGreater(x['history']-x['no_successor'], .03)
        self.assertGreater(x['exact_partial_global_cost'], .03)

    def test_sensor_roundtrips_and_destroyed_signs(self):
        rng = np.random.default_rng(42)
        h = np.tile(np.arange(4),32)
        raw = w.raw_cues(h,rng)
        for f in w.TRAIN_FRAMES+w.HELD_FRAMES+('wide',):
            v = w.render(raw,f)
            np.testing.assert_array_equal(w.reference_decode(v,f),h)
        after = w.render(raw,'drop')
        before = w.render(raw,'base')
        np.testing.assert_array_equal(after[:,[1,2,3,5,6,7]],before[:,[1,2,3,5,6,7]])
        np.testing.assert_array_equal(after[:,[0,4]],0)

    def test_shift_independence_and_return(self):
        spec = w.instance(19)
        T,R = spec['T'],spec['R']
        for c in w.SCENARIOS:
            ft,tt,rr = w.regime(spec,c,0,20)
            np.testing.assert_array_equal(T,tt); np.testing.assert_array_equal(R,rr)
            f,t,r = w.regime(spec,c,1,100)
            np.testing.assert_allclose(t.sum(-1),1)
            self.assertTrue(((0<r)&(r<1)).all())
            self.assertEqual(not np.array_equal(t,T),c in ('transition','partial','combined','drift','return','novel_joint'))
            self.assertEqual(not np.array_equal(r,R),c in ('reward','partial','combined','drift','novel_joint'))
        f,t,r=w.regime(spec,'return',2,0)
        self.assertEqual(f,'base'); np.testing.assert_array_equal(t,T); np.testing.assert_array_equal(r,R)
        _,t,r=w.regime(spec,'partial',1,100)
        self.assertGreater(np.count_nonzero(np.isclose(t,T)), t.size//2)
        self.assertGreater(np.count_nonzero(np.isclose(r,R)), r.size//2)

    def test_corpus_and_chronology(self):
        spec = w.instance(92)
        c = w.corpus(spec,77,2048)
        self.assertEqual(c['x'].shape,(2048,8))
        self.assertEqual(c['nextx'].shape,(2048,8))
        np.testing.assert_array_equal(w.reference_decode(c['x'],'base'),c['h'])
        self.assertEqual(set(c['a']),{0,1,2})
        life = w.life(spec,30,'partial')
        self.assertTrue((life['obs'][:life['cuts'][1]]!=0).any())
        self.assertEqual(life['T'].shape[0],len(life['obs']))
        self.assertTrue(np.all(life['unchanged'][life['cuts'][1]:] == (life['m'][life['cuts'][1]:] != spec['changed_mode'])))

    def test_exact_value(self):
        T=np.eye(3)[np.tile(np.arange(3),(4,1))]
        R=np.array([[.2,.3],[.99,.2],[.4,.7]])
        self.assertEqual(w.route([.25]*4,T,R),1)
        self.assertAlmostEqual(w.value(T[2],R,1,np.argmax(R,axis=1)), .99)
        self.assertAlmostEqual(w.value(T[2],R,1,np.zeros(3,dtype=int)), .99)
        self.assertNotEqual(w.value(T[2],R,0,np.zeros(3,dtype=int)),.99)

if __name__ == '__main__': unittest.main()
