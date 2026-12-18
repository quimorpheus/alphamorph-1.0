"""Independently verify the nine frozen contrasts from the preserved raw panel.
No simulation, seed generation, imports from the experiment, or file writes.
Usage: python3 -B verify_results.py /path/to/x02-confirm-v2 confirm-analysis.json
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np


def verify(raw, result):
    m=json.loads((raw/'complete.json').read_text()); x=json.loads(result.read_text())
    expected=[f'block_{i:03}.npz' for i in range(128)]
    assert m['n']==x['n']==128 and set(m['files'])==set(expected)
    assert set(p.name for p in raw.glob('block_*.npz'))==set(expected)
    arms=m['arms']; tests=[(g,t) for g,rs in x['primary'].items() for t in rs]
    assert len(arms)==36 and len(m['scenarios'])==12 and len(tests)==9
    assert len(set(arms))==36 and len(set(m['scenarios']))==12
    ds=[[] for _ in tests]; gaps={'stable':[],'observation':[]}
    for name in expected:
        f=raw/name
        assert hashlib.sha256(f.read_bytes()).hexdigest()==m['files'][name]
        with np.load(f,allow_pickle=False) as z:
            def v(sc, metric, arm):
                if '*' in arm:
                    return float(np.mean([v(sc,metric,arm.replace('*',a)) for a in ('A0','A1','A2','A3','A4','A5')]))
                if metric in ('frozen_reward','frozen_routing'):
                    q=0 if metric=='frozen_reward' else 2
                    # Vectorized mean matches stored protocol to float32 roundoff.
                    return float(z[f'{sc}__{arm}__frozen'].mean(axis=0)[q])
                c1=z[sc+'__times'][1]; a=z[f'{sc}__{arm}__live']; changed=~z[sc+'__unchanged']
                if metric=='unchanged_early': return float(a[c1:c1+32,0][~changed[c1:c1+32]].mean())
                if metric=='changed_mid': return float(a[c1+32:c1+128,0][changed[c1+32:c1+128]].mean())
                if metric=='mid_reward': return float(a[c1+32:c1+128,0].mean())
                raise ValueError(metric)
            for i,(_,t) in enumerate(tests):
                s,k=t['scenario'],t['metric']
                ds[i].append(v(s,k,t['arm'])-v(s,k,t['comparator']))
            for sc in gaps:
                gaps[sc].append(v(sc,'frozen_routing','oracle')-v(sc,'frozen_routing','R0-*'))
    # Reconstruct the frozen resampling seed by literal documented namespace only.
    seed=int.from_bytes(hashlib.sha256(b'shift-x-02/unit/0/inference').digest()[:8],'big')
    idx=np.random.default_rng(seed).integers(0,128,(16000,128)); bounds=[.05/18,1-.05/18]
    groups={}
    for (g,t),d in zip(tests,ds):
        d=np.asarray(d); lo,hi=np.quantile(d[idx].mean(1),bounds)
        assert np.allclose([d.mean(),lo,hi],[t['delta'],t['lo'],t['hi']],rtol=0,atol=2e-7)
        assert bool(lo>t['margin'])==t['passes'] and bool(hi<t['margin'])==t['rules_out']
        groups.setdefault(g,[]).append((lo>t['margin'],hi<t['margin']))
    check={g:'Supported' if all(a for a,b in q) else 'Unsupported' if any(b for a,b in q) else 'Inconclusive' for g,q in groups.items()}
    assert x['valid'] is True and check==x['verdicts']
    return {'verified_blocks':len(expected),'verified_contrasts':len(tests),'verdicts':check,
            'oracle_routing_headroom':{sc:float(np.mean(d)) for sc,d in gaps.items()}}

def cumulative(raw):
    m=json.loads((raw/'complete.json').read_text())
    scenarios,arms=m['scenarios'],m['arms']
    totals=np.zeros((len(scenarios),len(arms),3))
    for key in sorted(m['files']):
        with np.load(raw/key,allow_pickle=False) as z:
            for i,s in enumerate(scenarios):
                for j,a in enumerate(arms):
                    values=z[f'{s}__{a}__live']
                    totals[i,j]+=[values[:,k].sum(dtype=float) for k in (1,0,3)]
    fields=('cumulative_expected_regret','cumulative_expected_reward','cumulative_realized_reward')
    return {s:{a:dict(zip(fields,(totals[i,j]/m['n']).tolist())) for j,a in enumerate(arms)} for i,s in enumerate(scenarios)}


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('raw',type=Path); p.add_argument('result',type=Path)
    p.add_argument('--check-totals',type=Path); a=p.parse_args()
    result=verify(a.raw,a.result)
    if a.check_totals:
        assert cumulative(a.raw)==json.loads(a.check_totals.read_text())
        result['cumulative_totals_match']=True
    print(json.dumps(result,indent=2))
