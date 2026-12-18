import unittest
import numpy as np
import harness03 as h

class Harness(unittest.TestCase):
    def test_decision_values_match_fixed_planner(self):
        n=101; g=np.random.default_rng(132)
        tt=g.dirichlet([1,1,1],(n,4,3)); rr=g.uniform(.05,.95,(n,3,2)); p=g.dirichlet(np.ones(4),n)
        truth=g.dirichlet([1,1,1],(n,4,3)); tar=g.uniform(.05,.95,(n,3,2)); idx=g.integers(0,4,n); u=g.random((n,4))
        x=h.score(p,tt,rr,truth,tar,idx,u)
        for i in range(n):
            v,terminal=h.prev.plan(p[i],tt[i],rr[i]); a=int(np.argmax(v)); k=int(h.prev.sample_cat(truth[i,idx[i],a],u[i,1]))
            self.assertEqual(x[i,3],a); self.assertEqual(x[i,4],terminal[k]); self.assertAlmostEqual(x[i,0],h.prev.value(truth[i,idx[i]],tar[i],a,terminal))
            self.assertGreaterEqual(x[i,1],0)

    def test_lesions_preserve_first_decision_model_snapshot(self):
        n=181; g=np.random.default_rng(463)
        T=g.dirichlet([1,1,1],(3,4,3)); R=g.uniform(.05,.95,(3,3,2)); p=g.dirichlet(np.ones(4),n)
        life={'m':g.integers(3,size=n),'target':40,'a':g.integers(3,size=n),'k':g.integers(3,size=n),'b':g.integers(2,size=n),'r':g.integers(2,size=n),'sy':np.ones(n,dtype=bool),'ry':np.ones(n,dtype=bool)}
        class Mock:
            def __init__(self): self.t=T.copy(); self.r=R.copy(); self.delivered=0; self.f=np.zeros(4)
            def models(self,m): return self.t[m],self.r[m]
            def intervene(self,kind,seed): self.f += 1
            def observe(self,m,p,a,k,b,r,_):
                self.t[m,:,a]=.8*self.t[m,:,a]+.2*np.eye(3)[k]; self.delivered+=1
        a=Mock(); b=Mock()
        x=h.model_trace(a,p,life,'erase',9,False)
        y=h.model_trace(b,p,life,'sham',9,False)
        np.testing.assert_array_equal(x[0],y[0]); np.testing.assert_array_equal(x[1],y[1]); np.testing.assert_array_equal(x[2][0],y[2][0]); self.assertEqual(a.delivered,n)

    def test_feedback_cutoff_stops_before_next_item(self):
        q=np.array([0,2,1,0,2,0,1,2]); self.assertEqual(h.evidence_window(q,3),3)
        self.assertEqual(h.evidence_window(q,4),4); self.assertEqual(h.evidence_window(q,0),1)

    def test_scenario_clocks_reject_common_wrong_focal_boundary_and_truncation(self):
        from analyze03 import valid_clock
        c=np.r_[0,np.cumsum([146,250,124,180])]
        self.assertTrue(valid_clock('exact',c,c[-2]))
        self.assertFalse(valid_clock('exact',c,c[1]))
        c[-1]-=5
        self.assertFalse(valid_clock('exact',c,c[-2]))
        h=np.r_[0,np.cumsum([146,250,93,89,82,185])]
        self.assertTrue(valid_clock('withheld',h,h[-2]))
        self.assertFalse(valid_clock('exact',h,h[-2]))

if __name__=='__main__': unittest.main()
