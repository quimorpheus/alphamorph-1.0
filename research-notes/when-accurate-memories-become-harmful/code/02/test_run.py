import itertools
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import tempfile
from pathlib import Path
import numpy as np
import run as u
import analysis as an
import world as w

class Harness(unittest.TestCase):
    def test_scorer_oracle_and_information_loss(self):
        spec=w.instance(19)
        for sc in ('stable','drop'):
            d=w.life(spec,71,sc)
            scores=np.array([u.reference_score('oracle',d,i) for i in range(len(d['m']))])
            c=d['cuts'][1]
            if sc=='stable': self.assertLess(float(scores[:,1].max()),1e-12)
            else: self.assertGreater(float(scores[c:,1].mean()),.075)
        self.assertEqual(len(u.ARMS),36)

    def test_frozen_probe_cannot_update_and_first_use_precedes_update(self):
        spec=w.instance(33); life=w.life(spec,19,'partial'); pr=u.probe_panel(spec,21,'partial')
        P=np.tile([.25]*4,(len(life['m']),1)); Q=np.tile([.25]*4,(len(pr['m']),1))
        T,R=spec['T'], spec['R']; at=life['cuts'][1]
        mask=[((),1,0,0) if t==at else ((),None,None,None) for t in range(len(P))]
        counts=[]
        class Mock:
            def __init__(self,*args): self.updates=0
            def models(self,m): return (T[m],R[m] if not self.updates else R[m]*0+np.array([.1,.85]))
            def observe(self,m,p,a,k,b,r,alarm):
                counts.append((m,k)); self.updates+=int(k is not None)
        with patch.object(u.adapt,'Learner',Mock):
            t,f=u.scenario_score('R0-A0',P,Q,life,pr,T,R,mask)
        self.assertEqual(len(counts),len(P))
        m,h=life['m'][at],life['h'][at]
        np.testing.assert_allclose(t[at,:6],u.score(P[at],T[m],R[m],T[m],R[m],h,life['u'][at]))
        for i,(m,h) in enumerate(zip(pr['m'],pr['h'])):
            np.testing.assert_allclose(f[i],u.score(Q[i],T[m],R[m],pr['T'][i,m],pr['R'][i,m],h,pr['u'][i]))

    def test_reset_arms_share_preswitch_state_and_no_preswitch_disposition(self):
        spec=w.instance(29); life=w.life(spec,31,'partial'); pr=u.probe_panel(spec,23,'partial')
        P=np.tile([1.,0.,0.,0.],(len(life['m']),1)); Q=np.tile([1.,0.,0.,0.],(len(pr['m']),1))
        at=life['cuts'][1]
        alarm=[((('T',0,0),),int(life['k'][i]),int(life['b'][i]),int(life['r'][i])) for i in range(len(P))]
        a,af=u.scenario_score('R0-A1',P,Q,life,pr,spec['T'],spec['R'],alarm)
        b,bf=u.scenario_score('R0-A2',P,Q,life,pr,spec['T'],spec['R'],alarm)
        np.testing.assert_array_equal(a[:at+1],b[:at+1]); np.testing.assert_array_equal(af,bf)
        self.assertGreater(float(np.abs(a[at+1:,0]-b[at+1:,0]).sum()),.1)

    def test_trace_rejects_bad_modes_feedback_and_alarm(self):
        spec=w.instance(29); life=w.life(spec,31,'partial'); pr=u.probe_panel(spec,23,'partial')
        p=np.tile([1.,0.,0.,0.],(len(life['m']),1))
        alarms,trace=u.shared_alarms(life,p,spec['T'],spec['R'])
        mask=life['unchanged']; pm=pr['unchanged']; mode=int(spec['changed_mode']); q=pr['m']
        u.verify_trace('partial',trace,p,mode,q,mask,pm,spec['T'],spec['R'])
        with self.assertRaisesRegex(ValueError,'mask'):
            u.verify_trace('partial',trace,p,mode,q,~mask,pm,spec['T'],spec['R'])
        for column,value in ((3,5),(5,1<<18)):
            bad=trace.copy(); bad[0,column]=value
            with self.assertRaises(ValueError):
                u.verify_trace('partial',bad,p,mode,q,mask,pm,spec['T'],spec['R'])

    def test_opening_is_exclusive_independent_of_output(self):
        with tempfile.TemporaryDirectory() as k:
            p=Path(k).resolve()
            with patch.object(u,'ROOT',p), patch.object(u,'OPENED',p/'opening'):
                u.mark({'fixture': True})
                self.assertEqual((p/'opening').read_text().strip(),'{"fixture": true}')
                with self.assertRaises(FileExistsError): u.mark({'fixture':True})

    def test_validity_uses_full_timeline_and_raw_records(self):
        times=np.array([0,151,344,469]); t=np.zeros((469,8),dtype=np.float32); f=np.zeros((96,6),dtype=np.float32)
        md=np.zeros(469,dtype=bool); pm=np.zeros(96,dtype=bool)
        arr=u.summarize({'cuts':times,'unchanged':md},{'unchanged':pm},t,f)
        spec=w.instance(19)
        trace=np.full((469,6),-1,dtype=int); trace[:,[0,1,5]]=0
        p=np.full((469,4),.25)
        d={'stable__times':times,'stable__unchanged':md,'stable__probe_unchanged':pm,
           'stable__trace':trace,'stable__detector_p':p,'stable__probe_mode':np.zeros(96,dtype=int),
           'stable__oracle__live':t,'stable__oracle__frozen':f,'summaries':np.array([[arr]]),'representation_json':np.array('{}'),
           'initT':spec['T'],'initR':spec['R'],'changed_mode':np.array(spec['changed_mode'])}
        class Fixture(dict):
            @property
            def files(self): return list(self)
        s=Fixture(d)
        an.validate_block(s,['stable'],['oracle'])
        t[0,1]=.9
        with self.assertRaisesRegex(ValueError,'oracle'): an.validate_block(s,['stable'],['oracle'])
        t[0,1]=0; times[3]-=1
        with self.assertRaisesRegex(ValueError,'clock'): an.validate_block(s,['stable'],['oracle'])

    def test_launcher_preflight_rejects_destination_and_guard_drift(self):
        with tempfile.TemporaryDirectory() as k:
            p=Path(k).resolve()
            (p/'ledger.py').write_text('fixture')
            (p/'guard.py').write_text('fixture')
            (p/'cpu-ledger.json').write_text('{"runs":[]}')
            d={'ledger_start_sha':u.sha(p/'cpu-ledger.json'),'ledger_helper_sha':u.sha(p/'ledger.py'),'cpu_guard_sha':u.sha(p/'guard.py')}
            (p/'frozen.json').write_text(json.dumps({'n':128,'accounting':d}))
            with patch.object(u,'ROOT',p), patch.object(u,'OPENED',p/'opening'), patch.object(u,'approved'):
                self.assertEqual(u.preflight(p/'ledger.py',p/'guard.py'),128)
                (p/'confirm-analysis.json').touch()
                with self.assertRaises(FileExistsError): u.preflight(p/'ledger.py',p/'guard.py')
                self.assertFalse((p/'opening').exists())
                (p/'confirm-analysis.json').unlink(); (p/'guard.py').write_text('changed')
                with self.assertRaisesRegex(ValueError,'ledger or guard'): u.preflight(p/'ledger.py',p/'guard.py')

    def test_verdicts_independent_and_exhaustive(self):
        for states in itertools.product((0,1,2),repeat=3):
            xs=[{'passes':x==0,'rules_out':x==1} for x in states]
            want='Supported' if all(x==0 for x in states) else 'Unsupported' if 1 in states else 'Inconclusive'
            self.assertEqual(an.classify(xs),want)

if __name__=='__main__': unittest.main()
