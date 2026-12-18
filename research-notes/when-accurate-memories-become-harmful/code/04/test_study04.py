import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import analyze04 as a
import run04 as r


class Study(unittest.TestCase):
    def test_paired_reward_regret_tamper_is_rejected(self):
        T=np.eye(3); R=np.array([[.9,.7],[.3,.4],[.65,.6]]); x=np.r_[T.reshape(-1),R.reshape(-1),.31,.1][None,:]
        v=np.array([[.7,.2,1.,0.,1.,0.]])
        policy=np.array([[1,1,1]],dtype=np.int8); d=a.scoring_context(x,1)
        a.verify_payoff(d,v,policy)
        v[0,:2]+=[.03,-.03]
        with self.assertRaisesRegex(ValueError,'decision payoff'):
            a.verify_payoff(d,v,policy)

    def test_incomplete_emits_no_primary_or_verdict(self):
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            with patch.object(r,'ROOT',root):
                out=a.evaluate(root/r.HOLDOUT)
        self.assertEqual(out['status'],'INCOMPLETE')
        self.assertIsNone(out['verdicts']);self.assertNotIn('primary',out)

    def test_declared_families(self):
        self.assertEqual(len([s for s,*_ in a.TESTS if s!='memory']),12)
        self.assertEqual(len([s for s,*_ in a.TESTS if s=='memory']),4)
        self.assertTrue(all(abs(sum(d.values())-1)<1e-14 for d in a.MIXTURES.values()))
        self.assertEqual(a.classify([{'passes':False,'rules_out':False}]),'Inconclusive')

    def test_winner_selected_only_on_development(self):
        with self.assertRaisesRegex(ValueError,'only on development'):
            a.select({'split':'calibration'},[])
        arms=list(r.DEV_ARMS)
        q={a:{'reward':i/100,'mid_reward':.91} for i,a in enumerate(arms)}
        q['gate_22']['mid_reward']=.20
        s=a.select({'split':'development'},[dict(mixed=q,abrupt=q)])
        self.assertEqual(s['gate'],'gate_14')
        self.assertEqual(s['reference'],'share')

    def test_namespace_marker_and_direct_opening_fail_closed(self):
        self.assertEqual(r.OPENED,r.ROOT/(r.HOLDOUT+'.opened.json'))
        with TemporaryDirectory() as d:
            root=Path(d).resolve(); marker=root/r.OPENED.name
            with patch.object(r,'ROOT',root),patch.object(r,'OPENED',marker):
                with self.assertRaises((ValueError,OSError)):
                    r.run('holdout',224,root/r.HOLDOUT)
                self.assertFalse(marker.exists())
                self.assertFalse((root/r.HOLDOUT).exists())

    def test_missing_cost_cannot_flip_memory_retention(self):
        n=224
        scenarios=tuple(sorted({q[1] for q in a.TESTS} | {s for mix in a.MIXTURES.values() for s in mix}))
        arms=r.ARM_LIST
        meta={'split':'holdout','n':n,'scenarios':scenarios,'arms':arms,'selection':{'reference':'a3_exact'}}
        means={'gate':.55,'gate_memory':.57,'memory_sham':.57,'memory_erase':.55}
        outcomes={s:{arm:{k:means.get(arm,.50) for k in ('reward','early_reward','mid_reward')} for arm in arms} for s in scenarios}
        diagnostics=[{s+'/'+arm:{'cpu_s':1.249 if (s,arm)==('mixed','gate_memory') else 1.} for s in scenarios for arm in arms} for _ in range(n)]
        outlier=diagnostics[-1]['mixed/gate_memory']; outlier['cpu_s']=1.60
        good=a.analyze(meta,[outcomes]*n,diagnostics)
        self.assertEqual(good['verdicts']['memory'],'Supported')
        self.assertGreater(good['memory_mixed_cpu_ratio'],1.25)
        self.assertIs(good['retain_memory'],False)
        del outlier['cpu_s']
        with TemporaryDirectory() as d:
            root=Path(d).resolve(); raw=root/r.HOLDOUT; raw.mkdir(); (raw/'complete.json').touch()
            with patch.object(r,'ROOT',root),patch.object(a,'load',return_value=(meta,[outcomes]*n,diagnostics)):
                for invalid in (None, float('nan'), float('inf'), 0, -.1, True, '1.60'):
                    with self.subTest(invalid=invalid):
                        if invalid is not None: outlier['cpu_s']=invalid
                        result=a.evaluate(raw)
                        self.assertEqual(result['status'],'INVALID')
                        self.assertIsNone(result['verdicts']);self.assertNotIn('retain_memory',result)
                        self.assertNotIn('primary',result)

    def test_non_object_cost_records_emit_invalid_without_results(self):
        meta={'split':'holdout','n':2}
        with TemporaryDirectory() as d:
            root=Path(d).resolve(); raw=root/r.HOLDOUT; raw.mkdir(); (raw/'complete.json').touch()
            for arm in ('gate','gate_memory'):
                for invalid in (None, [], False, 2, 'cpu_s'):
                    with self.subTest(arm=arm,invalid=invalid):
                        blocks=[{'mixed/gate':{'cpu_s':1.},'mixed/gate_memory':{'cpu_s':1.}} for _ in range(2)]
                        blocks[-1]['mixed/'+arm]=invalid
                        with patch.object(r,'ROOT',root),patch.object(a,'load',return_value=(meta,[{},{}],blocks)):
                            result=a.evaluate(raw)
                        self.assertEqual(result['status'],'INVALID')
                        self.assertIsNone(result['verdicts'])
                        self.assertNotIn('primary',result)
                        self.assertNotIn('retain_memory',result)
