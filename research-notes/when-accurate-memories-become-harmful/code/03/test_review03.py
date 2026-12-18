import json
import os
import sys
import fcntl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import analyze03 as a
import run03 as u


class Archive(dict):
    @property
    def files(self): return list(self)


class ReviewRegression(unittest.TestCase):
    def test_direct_holdout_refuses_before_opening(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            with patch.object(u,'ROOT',root), patch.object(u,'approved',return_value=({'selection':{}},{})), patch.object(u,'mark',side_effect=AssertionError('reached opening marker without preflight')):
                with self.assertRaises((ValueError,RuntimeError,OSError)):
                    u.run('holdout',160,root/u.HOLDOUT)

    def test_corrupted_reward_is_rejected_against_oracle(self):
        c=np.r_[0,np.cumsum([146,250,124,180])]; n=int(c[-1]); j=int(c[-2]); sc=('stable',); arms=('ema_tuned','oracle')
        z=Archive({'stable__cuts':c,'stable__target':np.array(j),'stable__affected':np.zeros(n,dtype=bool),'stable__logged':np.zeros((n,5),dtype=np.int8),'stable__changed_mode':np.array(-1),'stable__obs_sha':np.array('0'*64),'diagnostics':np.array(json.dumps({f'stable/{arm}':{} for arm in arms}))})
        for arm in arms:
            v=np.zeros((n,len(u.COLS)),dtype=np.float32); v[:,5]=2
            v[:,:2]=(.7,.1) if arm=='ema_tuned' else (.8,0)
            z['stable__'+arm]=v
        lawT=np.broadcast_to(np.eye(3),(n,3,3)); lawR=np.broadcast_to([[.8,.7],[.6,.6],[.5,.5]],(n,3,2))
        z['stable__score_inputs']=np.column_stack((lawT.reshape(n,9),lawR.reshape(n,6),np.zeros((n,2))))
        z['stable__ema_tuned_policy']=np.tile([1,0,0],(n,1)).astype(np.int8)
        z['stable__oracle_policy']=np.zeros((n,3),dtype=np.int8)
        for arm in arms:
            z['stable__'+arm][:,2]=1
            z['stable__'+arm][:,4]=z['stable__'+arm+'_policy'][:,0]
        a.reduce_block(z,sc,arms)
        z['stable__ema_tuned'][j,0]=.8
        with self.assertRaisesRegex(ValueError,'oracle value'):
            a.reduce_block(z,sc,arms)
        z['stable__ema_tuned'][j,:2]=(.73,.07)
        with self.assertRaisesRegex(ValueError,'decision payoff'):
            a.reduce_block(z,sc,arms)

    def test_missing_and_invalid_records_have_no_verdict(self):
        self.assertEqual(a.analyze({'split':'holdout','n':160},[],[]),{'split':'holdout','status':'INCOMPLETE','n':0,'verdicts':None})
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(); (root/'complete.json').write_text('not json')
            with patch.object(u,'ROOT',root.parent), patch.object(u,'HOLDOUT',root.name):
                result=a.evaluate(root)
            self.assertEqual(result['status'],'INVALID')
            self.assertIsNone(result['verdicts'])
            self.assertNotIn('primary',result)

    def test_pressure_exposure_must_be_outside_recent_eight(self):
        c=np.r_[0,np.cumsum([146,90,90,90,90,250,90,90,90,90,180])]
        self.assertFalse(a.valid_clock('pressure',c,c[-2]))
        c=np.r_[0,np.cumsum([146,250,90,90,90,90,90,90,90,90,180])]
        self.assertTrue(a.valid_clock('pressure',c,c[-2]))

    def test_zero_or_missing_accounting_cannot_qualify(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json'
            p.write_text(json.dumps({'cpu_s':0,'status':'COMPLETED','terminated':False,'limit_cpu_s':5000,'unit':'cpuguard-test.scope'}))
            entry={'cpu_s':0,'status':'COMPLETED','rc':0,'label':'confirm-v2'}
            with self.assertRaisesRegex(ValueError,'accounting'):
                u.final_accounting(p,entry,'confirm-v2',100)
            p.write_text(json.dumps({'cpu_s':110,'status':'COMPLETED','terminated':False,'limit_cpu_s':5000,'unit':'cpuguard-test.scope'}))
            entry['cpu_s']=110
            with self.assertRaisesRegex(ValueError,'accounting'):
                u.final_accounting(p,entry,'confirm-v2',100)
            p.with_suffix('.json.final').write_text('usage_usec 110000000\n')
            self.assertAlmostEqual(u.final_accounting(p,entry,'confirm-v2',100),110)

    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux fdinfo proof')
    def test_lock_requires_own_open_file_description(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(); p=root/'study.lock'
            with p.open('w') as held, p.open('r') as unrelated:
                fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with patch.object(u,'ROOT',root),patch.object(u,'LOCK_FD',unrelated.fileno(),create=True):
                    with self.assertRaisesRegex(ValueError,'own the study lock'):
                        u.require_study_lock()
                with patch.object(u,'ROOT',root),patch.object(u,'LOCK_FD',held.fileno(),create=True):
                    u.require_study_lock()
                    fcntl.flock(held,fcntl.LOCK_UN)
                    with self.assertRaisesRegex(ValueError,'own the study lock'):
                        u.require_study_lock()

    def test_missing_or_different_archive_ledger_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(); saved=root/'accounting/v3/cpu-ledger.json'
            saved.parent.mkdir(parents=True); live=root/'cpu-ledger.json'; live.write_text('{"original": true}')
            args={'accounting':{'ledger':u.sha(live)}}
            with patch.object(u,'ROOT',root):
                with self.assertRaisesRegex(ValueError,'archived starting accounting'):
                    u.archived_ledger(args)
                saved.write_text('{}')
                with self.assertRaisesRegex(ValueError,'archived starting accounting'):
                    u.archived_ledger(args)
                saved.write_bytes(live.read_bytes())
                self.assertEqual(u.archived_ledger(args),saved)
