"""Read and validate stored panels. No model fitting or holdout key derivation."""
import argparse
import json
from pathlib import Path
import numpy as np
import run as u
import world as w
import adapt

# Indexed in verdict groups. Margins are expected reward per opportunity.
TESTS=(('aligned','observation','frozen_reward','R2-*','R0-*',.015),
       ('temporal','stable','frozen_routing','R3-*','R0-*',.008),
       ('temporal','observation','frozen_routing','R3-*','R0-*',.012),
       ('selective','partial','unchanged_early','R0-A2','R0-A1',.025),
       ('selective','partial','changed_mid','R0-A2','R0-A1',-.025),
       ('probabilistic','drift','mid_reward','R0-A3','R0-A4',.015),
       ('probabilistic','transition','mid_reward','R0-A3','R0-A4',-.025),
       ('generalization','novel_joint','mid_reward','R0-A3','R0-A4',.015),
       ('generalization','novel_joint','mid_reward','R0-A3','R0-A2',-.025))
EXPLORE=(('observation','first_reward','R2-*','R0-*'),('observation','frozen_reward','R2-*','R1-*'),
         ('observation','frozen_reward','R3-*','R0-*'),('observation','frozen_reward','R4-*','R2-*'),
         ('stable','frozen_reward','R2-*','R0-*'),('transition','mid_reward','R3-*','R0-*'),
         ('partial','unchanged_mid','R0-A5','R0-A1'),('partial','unchanged_mid','R0-A5','R0-A2'),
         ('partial','changed_mid','R0-A5','R0-A1'),('partial','unchanged_early','R0-A2','R0-A0'),
         ('partial','unchanged_early','R2-A2','R2-A1'),('partial','unchanged_early','R2-A2|R2-A1','R0-A2|R0-A1'),
         ('return','return_early','R0-A3','R0-A4'),('combined','early_reward','R0-A3','R0-A4'),
         ('stable','overall_reward','R0-A3','R0-A4'),('held_sine','frozen_reward','R2-*','R0-*'),
         ('held_envelope','frozen_reward','R2-*','R0-*'),('held_sine','frozen_reward','R2-A3','C0-A3'),
         ('held_envelope','frozen_reward','R2-A3','C0-A3'),('novel_joint','mid_reward','R0-A3','C0-A3'))


def load(p):
    m=json.loads((p/'complete.json').read_text()); n=m['n']; arms=list(u.ARMS)
    hold=m['split']=='holdout'; expected_sc=list(w.SCENARIOS if hold else w.DEV_SCENARIOS)
    if m['split'] not in ('development','calibration','holdout') or not 2<=n<=192:
        raise ValueError('bad split or block count')
    if m['scenarios']!=expected_sc or m['arms']!=arms or m['metrics']!=list(u.METRICS) or m['columns']!=list(u.COLS):
        raise ValueError('bad manifest dimensions')
    if hold:
        cfg,marker=u.approved(n)
        if m['namespace']!=u.HOLDOUT or p.resolve()!=u.ROOT/u.HOLDOUT or m['opening']!=marker or json.loads(u.OPENED.read_text())!=marker:
            raise ValueError('holdout opening mismatch')
    elif m['namespace']!=('development-v2' if m['split']=='development' else m['split']) or m['opening'] is not None or p.resolve()==u.ROOT/u.HOLDOUT:
        raise ValueError('bad development manifest identity')
    names=[f'block_{i:03}.npz' for i in range(n)]; data=[]; reps=[]
    if set(m['files'])!=set(names): raise ValueError('bad block membership')
    for name in names:
        f=p/name
        if u.sha(f)!=m['files'][name]: raise ValueError('file digest mismatch '+name)
        with np.load(f,allow_pickle=False) as archive:
            data.append(validate_block(archive,expected_sc,arms))
            reps.append(json.loads(archive['representation_json'].item()))
    return m,np.asarray(data),reps


def validate_block(archive,sc,arms):
    paths={'summaries','representation_json','initT','initR','changed_mode'}
    T,R,mode=(archive[x] for x in ('initT','initR','changed_mode'))
    small=archive['summaries']; nout=np.empty((len(sc),len(arms),len(u.METRICS)))
    if small.shape!=nout.shape: raise ValueError('bad summary shape')
    for j,c in enumerate(sc):
        suffix=[c+'__'+ext for ext in ('times','unchanged','probe_unchanged','trace','detector_p','probe_mode')]; paths.update(suffix)
        cuts,mask,pmask,trace,p,pm=(archive[x] for x in suffix)
        if cuts.shape!=(4,) or cuts.dtype.kind not in 'iu' or cuts[0]!=0 or not 146<=cuts[1]<=174 or not 190<=cuts[2]-cuts[1]<=220 or cuts[3]-cuts[2]!=125:
            raise ValueError('bad episode clock')
        if mask.dtype.kind!='b' or pmask.dtype.kind!='b' or mask.shape!=(cuts[-1],) or pmask.shape!=(96,):
            raise ValueError('bad unaffected masks')
        feedback,alarms=u.verify_trace(c,trace,p,mode,pm,mask,pmask,T,R)
        candidates={}
        for k,arm in enumerate(arms):
            a,b=f'{c}__{arm}__live',f'{c}__{arm}__frozen'; paths.update((a,b)); t,fr=archive[a],archive[b]
            if t.shape!=(cuts[-1],len(u.COLS)) or fr.shape!=(96,6): raise ValueError('bad trial/probe shape')
            for v in (t,fr):
                if not np.isfinite(v).all() or not ((0<=v[:,:4])&(v[:,:4]<=1.00001)).all() or not np.isin(v[:,3],[0,1]).all() or not np.isin(v[:,4],[0,1,2]).all() or not np.isin(v[:,5],[0,1]).all():
                    raise ValueError('bad raw field')
                if not (v[:,2]+1e-6>=v[:,0]).all(): raise ValueError('routing value below actual value')
            if '-' in arm:
                if not np.array_equal(feedback,t[:,7]) or not np.array_equal(alarms,t[:,6]): raise ValueError('paired exposure or detector differs')
                r,method=arm.split('-')
                if method in ('A1','A2','A5') and r.startswith('R'):
                    if r not in candidates:
                        candidates[r]=(t[:cuts[1]+1].copy(),fr.copy())
                    elif not (np.array_equal(candidates[r][0],t[:cuts[1]+1]) and np.array_equal(candidates[r][1],fr)):
                        raise ValueError('pre-switch adaptation differs in reset contrast')
            if c!='drop' and arm=='oracle' and (np.max(t[:,1])>1e-6 or np.max(fr[:,1])>1e-6): raise ValueError('oracle control failed')
            nout[j,k]=u.summarize({'cuts':cuts,'unchanged':mask},{'unchanged':pmask},t,fr)
    if set(archive.files)!=paths or not np.allclose(nout,small,rtol=0,atol=1e-8,equal_nan=True): raise ValueError('raw/summary reconciliation failed')
    return nout


def classify(xs):
    if all(x['passes'] for x in xs): return 'Supported'
    if any(x['rules_out'] for x in xs): return 'Unsupported'
    return 'Inconclusive'


def analyze(meta,data,reps):
    sc,arms=meta['scenarios'],meta['arms']; n=len(data); hold=meta['split']=='holdout'
    def v(c,a,k):
        if '|' in a:
            x,y=a.split('|'); return v(c,x,k)-v(c,y,k)
        sels=[arms.index(a)] if '*' not in a else [arms.index(a.replace('*',d)) for d in adapt.ADAPTS]
        return data[:,sc.index(c),sels,u.METRICS.index(k)].mean(axis=1)
    rng=np.random.default_rng(w.key('unit',0,'inference'))
    b=rng.integers(0,n,(16000,n)); tail=.05/(2*len(TESTS))
    def result(c,k,a,g,m,tail):
        d=v(c,a,k)-v(c,g,k); d=d[np.isfinite(d)]
        if len(d)<2:return None
        draws=b if len(d)==n else rng.integers(0,len(d),(16000,len(d)))
        lo,hi=np.quantile(d[draws].mean(1),[tail,1-tail]); avg=float(d.mean())
        return dict(scenario=c,metric=k,arm=a,comparator=g,delta=avg,lo=float(lo),hi=float(hi),margin=m,
                    sd=float(d.std(ddof=1)),n=int(len(d)),passes=bool(lo>m),rules_out=bool(hi<m))
    tests={}
    for g,c,k,a,j,margin in TESTS:
        if c in sc: tests.setdefault(g,[]).append(result(c,k,a,j,margin,tail))
    baseline=v('stable','R0-A0','pre_reward').mean(); oracle=v('stable','oracle','pre_reward').mean()
    valid=bool(baseline>=.72 and oracle-v('stable','last','pre_reward').mean()>=.075 and oracle-v('stable','myopic','pre_reward').mean()>=.11)
    if hold and any(t is None or t['n']!=n for v_ in tests.values() for t in v_): valid=False
    def means(a):
        return {k:float(np.mean(z)) if len(z) else None for k,x in zip(u.METRICS,a.T) for z in [x[np.isfinite(x)]]}
    ranking={a:float(np.mean([v(c,a,'mid_reward').mean() for c in ('reward','transition','partial','combined','drift')])) for a in arms if '-' in a}
    out=dict(split=meta['split'],n=n,valid=valid,primary=tests,
             verdicts={g:classify(x) if valid else 'Inconclusive' for g,x in tests.items()} if hold else None,
             gates={'stable_baseline':float(baseline),'history_over_last':float(oracle-v('stable','last','pre_reward').mean()),'history_over_no_plan':float(oracle-v('stable','myopic','pre_reward').mean())},
             per_scenario={c:{a:means(data[:,sc.index(c),arms.index(a)]) for a in arms} for c in sc},
             descriptive_rank=ranking,
             exploratory=[result(c,k,a,g,0.,.025) for c,k,a,g in EXPLORE if c in sc],
             representation={a:{k:float(np.mean([r[a][k] for r in reps])) for k in reps[0][a]} for a in reps[0]})
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('input',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    r=analyze(*load(a.input));
    with a.output.open('x') as f: json.dump(r,f,indent=2,allow_nan=False); f.write('\n')
    print(json.dumps({k:r[k] for k in ('n','valid','gates','verdicts','primary')}))
