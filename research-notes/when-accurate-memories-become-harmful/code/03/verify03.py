"""Read-only arithmetic verification: no learner, evaluator, or key generator imports."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

CONTRASTS=(
    ('persistence','exact','early_reward','bank','a3_exact',.015),
    ('persistence','exact','early_reward','bank','ema_tuned',.015),
    ('persistence','exact','early_reward','bank','multi',.015),
    ('causal_reuse','exact','early_reward','bank_sham','bank_erase',.012),
    ('robustness','abrupt','mid_reward','bank','a3_exact',-.025),
    ('robustness','stable','reward','bank','ema_tuned',-.022),
    ('robustness','drift','mid_reward','bank','ema_tuned',-.025),
    ('robustness','false_familiar','early_reward','bank','a3_exact',-.025),
    ('timescales','drift','mid_reward','multi','ema_tuned',.012),
    ('timescales','abrupt','mid_reward','multi','a3_exact',-.025),
    ('generalization','withheld','early_reward','bank','a3_exact',.015),
    ('generalization','withheld','early_reward','bank','ema_tuned',.015),
)


def need(ok,reason):
    if not ok: raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(path):
    return json.loads(path.read_text())


def verify(study,evidence):
    frozen=study/'frozen.json'; f=data(frozen); raw=evidence/f['namespace']; n=f['n']
    need(all(digest(study/name)==h for name,h in f['sources'].items()),'source provenance')
    approval=data(study/'approval.json'); opening=data(evidence/(f['namespace']+'.opened.json'))
    need(opening==dict(namespace=f['namespace'],frozen_sha=digest(frozen),qa_sha=digest(study/'QA.md'),unit=opening['unit']),'opening provenance')
    need(approval==dict({k:v for k,v in opening.items() if k!='unit'},verdict='APPROVE'),'approval provenance')
    meta=data(raw/'complete.json'); analysis=data(evidence/'confirm-analysis.json')
    need(meta['split']=='holdout' and meta['opening']==opening and meta['n']==n and meta['arms']==f['arms'] and meta['scenarios']==f['scenarios'] and meta['selection']==f['selection'],'manifest provenance')
    need(analysis['n']==n and analysis['status']=='COMPLETE','analysis completion')
    old=study/'accounting/v3/cpu-ledger.json'; need(digest(old)==f['accounting']['ledger'],'starting ledger hash')
    base=data(old)['runs']; ledger=data(evidence/'cpu-ledger.json'); final=ledger['runs'][-1]; need(ledger['runs'][:-1]==base,'ledger prefix')
    state=evidence/f'cpu-ledger.json.run{len(base)}.json'; s=data(state)
    actual=int(state.with_suffix('.json.final').read_text().split()[1])/1e6
    time_used=dict(x.split() for x in (evidence/'confirm-analysis.time').read_text().splitlines())
    extra=float(time_used['user'])+float(time_used['sys']); cpu=sum(x['cpu_s'] for x in ledger['runs'])+extra
    need(final['status']==s['status']=='COMPLETED' and final['rc']==0 and final['label']==f['namespace'] and opening['unit']==s['unit'],'final scope status')
    need(abs(actual-final['cpu_s'])<=.002 and meta['cpu_s']<=actual and cpu<3600*f['working_cpu_hours'],'independent CPU ledger reconciliation')
    need(float(time_used['real'])<=181 and 0<meta['wall_s']<=f['wall_seconds'],'wall ceilings')
    paths=sorted(raw.glob('block_*.npz')); want={f'block_{i:03}.npz' for i in range(n)}
    need({p.name for p in paths}==set(meta['files'])==want,'block membership')
    observations={c:[] for c in CONTRASTS}; cumulative={}; decisions=0
    for p in paths:
        need(digest(p)==meta['files'][p.name],f'checksum: {p.name}')
        means={}
        with np.load(p,allow_pickle=False) as z:
            for scenario in f['scenarios']:
                design=z[scenario+'__score_inputs']; start=int(z[scenario+'__target']); m=len(design)
                t=design[:,:9].reshape(m,3,3); r=design[:,9:15].reshape(m,3,2); ii=np.arange(m)
                best=(t*r.max(axis=2)[:,None,:]).sum(axis=2).max(axis=1)
                for arm in f['arms']:
                    v=z[scenario+'__'+arm]; b=z[scenario+'__'+arm+'_policy']; route=v[:,3].astype(int)
                    x=t[ii,route]; q=np.where(b,r[:,:,1],r[:,:,0]); score=(x*q).sum(axis=1); regret=np.maximum(best-score,0)
                    need(np.allclose(score,v[:,0],rtol=0,atol=2e-6) and np.allclose(regret,v[:,1],rtol=0,atol=2e-6),f'score replay {p.name} {scenario} {arm}')
                    # Original analysis reduces float32 opportunities before the paired contrast.
                    means[scenario,arm]={'early_reward':float(v[start:start+48,0].mean()),'mid_reward':float(v[start+48:start+144,0].mean()),'reward':float(v[:,0].mean())}
                    out=cumulative.setdefault(scenario,{}).setdefault(arm,{'expected_reward':0.,'realized_reward':0,'regret':0.,'opportunities':0})
                    out['expected_reward']+=float(score.sum()); out['realized_reward']+=int(v[:,2].sum()); out['regret']+=float(regret.sum()); out['opportunities']+=m
                    decisions+=m
        for c in CONTRASTS:
            _,s,k,a,b,_=c
            observations[c].append(means[s,a][k]-means[s,b][k])
    indices=np.random.default_rng(1168447202).integers(0,n,(16000,n)); tail=.05/24
    official={}
    for g,items in analysis['primary'].items():
        for x in items: official[g,x['scenario'],x['metric'],x['arm'],x['comparator'],x['margin']]=x
    need(set(official)==set(CONTRASTS),'primary family identity')
    calls={}; checked=[]
    for c,values in observations.items():
        margin=c[-1]; x=np.array(values); d=x.mean(); low,high=np.quantile(x[indices].mean(axis=1),[tail,1-tail]); expected=official[c]
        need(np.allclose([d,low,high,x.std(ddof=1)],[expected[k] for k in ('delta','lo','hi','sd')],rtol=0,atol=1e-12),f'contrast {c}')
        ok=bool(low>margin); ruled=bool(high<margin)
        need([ok,ruled]==[expected['passes'],expected['rules_out']],f'margin decisions {c}')
        calls.setdefault(c[0],[]).append((ok,ruled)); checked.append({'contrast':c,'delta':float(d),'lo':float(low),'hi':float(high)})
    verdicts={g:'Supported' if all(x for x,_ in v) else 'Unsupported' if any(y for _,y in v) else 'Inconclusive' for g,v in calls.items()}
    need(verdicts==analysis['verdicts'],'verdict reproduction')
    return dict(blocks=n,arm_scenarios=n*len(f['arms'])*len(f['scenarios']),scored_decisions=decisions,verified_contrasts=checked,verdicts=verdicts,
                prior_cpu_s=sum(x['cpu_s'] for x in base),guarded_cpu_s=final['cpu_s'],analysis_cpu_s=extra,cumulative_cpu_s=cpu,
                manifest_sha256=digest(raw/'complete.json'),analysis_sha256=digest(evidence/'confirm-analysis.json'),ledger_sha256=digest(evidence/'cpu-ledger.json'),cumulative=cumulative)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('evidence',type=Path); p.add_argument('output',type=Path); args=p.parse_args()
    r=verify(Path(__file__).resolve().parent,args.evidence)
    with args.output.open('x') as out: json.dump(r,out,indent=2,allow_nan=False); out.write('\n')
    print({k:v for k,v in r.items() if k not in ('cumulative','verified_contrasts')})
