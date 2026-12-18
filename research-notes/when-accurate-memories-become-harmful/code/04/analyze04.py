"""Frozen inference and development selection using stored events, never new worlds."""
import argparse
import json
import math
from pathlib import Path
import statistics
from zipfile import BadZipFile
import numpy as np
import run04 as u
import harness03 as h

TESTS=(('cumulative','mixed','reward','gate','REFERENCE',.010),
       ('arbitration','mixed','reward','share_matched','fixed',.004),
       ('arbitration','abrupt','mid_reward','gate','share_matched',.006),
       ('arbitration','exact','early_reward','gate','share_matched',-.015),
       ('robustness','abrupt','mid_reward','gate','a3_exact',-.022),
       ('robustness','false_familiar','early_reward','gate','a3_exact',-.020),
       ('robustness','stable','reward','gate','ema_tuned',-.020),
       ('robustness','drift','mid_reward','gate','ema_tuned',-.020),
       ('recurrence','exact','early_reward','gate','a3_exact',.015),
       ('recurrence','exact','early_reward','gate','multi',-.015),
       ('generalization','held_recur','reward','gate','REFERENCE',.005),
       ('generalization','held_novel','reward','gate','REFERENCE',.005),
       ('memory','mixed','reward','gate_memory','gate',.005),
       ('memory','exact','early_reward','gate_memory','gate',.010),
       ('memory','exact','early_reward','memory_sham','memory_erase',.010),
       ('memory','false_familiar','early_reward','gate_memory','gate',-.012))
MIXTURES={'recurrence_rich':dict(exact=.35,approximate=.20,partial=.20,mixed=.15,false_familiar=.10),
          'change_heavy':dict(abrupt=.30,drift=.20,novel=.20,false_familiar=.15,mixed=.15),
          'balanced_panel':dict.fromkeys(('stable','abrupt','drift','exact','approximate','partial','false_familiar','mixed','pressure','novel'),.10)}


def expected(split):
    import world04 as w
    return (w.SCENARIOS if split=='holdout' else w.DEV_SCENARIOS,
            u.DEV_ARMS if split=='development' else u.ARM_LIST)


def load(p):
    m=json.loads((p/'complete.json').read_text()); n=m['n']; split=m['split']; sc,arms=expected(split)
    if list(sc)!=m['scenarios'] or list(arms)!=m['arms'] or list(u.COLS)!=m['columns'] or not 2<=n<=256:
        raise ValueError('bad manifest dimensions')
    if split=='holdout':
        cfg,marker=u.approved(n)
        unit=m['opening']['unit']
        if not isinstance(unit,str) or not unit.startswith('cpuguard-') or not unit.endswith('.scope'):
            raise ValueError('bad accounting scope provenance')
        marker=dict(marker,unit=unit)
        if m['selection']!=cfg['selection'] or m['namespace']!=u.HOLDOUT or p.resolve()!=u.ROOT/u.HOLDOUT or m['opening']!=marker or json.loads(u.OPENED.read_text())!=marker:
            raise ValueError('wrong holdout opening/provenance')
    elif split not in ('development','calibration') or m['namespace']!=split or m['opening'] is not None or p.resolve()==u.ROOT/u.HOLDOUT:
        raise ValueError('bad study split')
    want={f'block_{i:03}.npz' for i in range(n)}
    if set(m['files'])!=want or {f.name for f in p.glob('block_*.npz')}!=want: raise ValueError('bad block membership')
    if split=='holdout': m['accounting']=u.postflight(m)
    rows=[]; dg=[]
    for fname in sorted(want):
        f=p/fname
        if u.sha(f)!=m['files'][fname]: raise ValueError('digest mismatch '+fname)
        with np.load(f,allow_pickle=False) as z:
            x,di=reduce_block(z,sc,arms)
            rows.append(x); dg.append(di)
    return m,rows,dg



def scoring_context(x,n):
    if x.shape!=(n,17) or x.dtype!=np.float64 or not np.isfinite(x).all() or (x<0).any() or (x>1).any() or (x[:,15:]>=1).any():
        raise ValueError('bad scoring-input domain')
    trans=x[:,:9].reshape(n,3,3); payoff=x[:,9:15].reshape(n,3,2)
    if not np.allclose(trans.sum(axis=-1),1.,rtol=0,atol=1e-10):
        raise ValueError('non-normalized scoring transition')
    values=np.einsum('nrs,ns->nr',trans,np.maximum(payoff[:,:,0],payoff[:,:,1]))
    return trans,payoff,values.max(axis=1),x[:,15:]


def verify_payoff(context,v,policy):
    trans,payoff,best,draws=context
    n=len(v); i=np.arange(n)
    if policy.shape!=(n,3) or policy.dtype.kind not in 'iu' or not np.isin(policy,[0,1]).all():
        raise ValueError('invalid recorded terminal policy')
    p=trans[i,v[:,3].astype(int)]
    q=np.take_along_axis(payoff,policy[:,:,None],axis=-1)[:,:,0]
    reward=np.einsum('ni,ni->n',p,q); regret=np.maximum(best-reward,0)
    k=(draws[:,0]>p[:,0]).astype(int)+(draws[:,0]>(p[:,0]+p[:,1])).astype(int)
    if (not np.allclose(v[:,0],reward,rtol=0,atol=2e-6) or not np.allclose(v[:,1],regret,rtol=0,atol=2e-6)
            or not np.array_equal(v[:,4],policy[i,k]) or not np.array_equal(v[:,2],draws[:,1]<q[i,k])):
        raise ValueError('archived score differs from independently replayed decision payoff')


def reduce_block(z,sc,arms):
    from world04 import validate_clock, MATCHED
    members={'diagnostics'}; diag=json.loads(z['diagnostics'].item()); q={}
    if not isinstance(diag,dict) or set(diag)!={s+'/'+a for s in sc for a in arms}:
        raise ValueError('bad diagnostics membership')
    if any(not isinstance(record,dict) for record in diag.values()):
        raise ValueError('diagnostics records must be JSON objects')
    paired={}
    for s in sc:
        k=[s+'__'+field for field in ('cuts','target','affected','logged','changed_mode','obs_sha')]; members.update(k)
        c,j,d,f,cm,obs=(z[name] for name in k); n=int(c[-1]); j=int(j.item()); cm=int(cm.item())
        if not validate_clock(s,c,j):
            raise ValueError('bad focal clock')
        if d.shape!=(n,) or d.dtype.kind!='b' or f.shape!=(n,5) or f.dtype.kind not in 'iu': raise ValueError('bad log shape')
        m,a,y,b,r=f.T
        if cm not in (-1,0,1,2) or not np.array_equal(d,(m==cm)&(np.arange(n)>=j)):
            raise ValueError('affected mask does not match registered mode')
        if s in MATCHED:
            paired[s]=(obs.item(),c.copy(),f[:j].copy())
        if not (np.isin(m,[0,1,2]).all() and np.isin(a,[0,1,2]).all() and np.isin(y,[-1,0,1,2]).all() and np.isin(b,[-1,0,1]).all() and np.isin(r,[-1,0,1]).all() and np.array_equal(b!=-1,r!=-1) and not ((y==-1)&(r!=-1)).any()): raise ValueError('bad visible feedback')
        ft=(y!=-1).astype(int)+(r!=-1); q[s]={}; ref=None; ref_policy=None; snap=None
        path=s+'__score_inputs'; members.add(path); context=scoring_context(z[path],n)
        oracle=context[2]
        for arm in arms:
            p=s+'__'+arm; member=p+'_policy'; members.update((p,member)); v=z[p]
            if v.shape!=(n,len(u.COLS)) or not np.isfinite(v[:,:6]).all() or not ((-.00001<=v[:,:2])&(v[:,:2]<=1.00001)).all() or not np.isin(v[:,2],(0,1)).all() or not np.isin(v[:,3],(0,1,2)).all() or not np.isin(v[:,4],(0,1)).all():
                raise ValueError('bad score domain')
            if not np.array_equal(ft,v[:,5]): raise ValueError('shared feedback mismatch')
            if arm=='oracle' and (np.abs(v[:,1])>1e-6).any(): raise ValueError('oracle control failed')
            if not np.allclose(v[:,0].astype(float)+v[:,1],oracle,rtol=0,atol=2e-6):
                raise ValueError('reward plus regret differs from shared oracle value')
            policy=z[member]
            verify_payoff(context,v,policy)
            if arm=='gate_memory': ref,ref_policy=v.copy(),policy
            if arm in u.LESIONS:
                path=p+'__intervention'; members.add(path); a=z[path]
                if a.shape!=(2,126) or not np.isfinite(a).all() or not np.array_equal(*a): raise ValueError('lesion modified immediate models')
                if snap is None: snap=a[0]
                if not np.array_equal(snap,a[0]): raise ValueError('intervention arms do not share models')
                if ref is None or not np.array_equal(ref[:j+1,:6],v[:j+1,:6]) or not np.array_equal(ref_policy[:j+1],policy[:j+1]): raise ValueError('histories or first choices differ across lesions')
                if arm=='memory_sham' and (not np.array_equal(ref,v,equal_nan=True) or not np.array_equal(ref_policy,policy)): raise ValueError('sham altered behavior or tracked state')
            q[s][arm]=h.summarize(v,j,d)
    if paired:
        obs,c,f=paired['exact']
        if any(o!=obs or not np.array_equal(c,cs) or not np.array_equal(f,fs) for o,cs,fs in paired.values()):
            raise ValueError('focal return counterparts do not share observable prefix')
    if set(z.files)!=members: raise ValueError('bad archived member set')
    return q,diag


def select(meta,rows):
    if meta['split']!='development': raise ValueError('selection only on development')
    def utility(arm):
        return float(np.mean([r['mixed'][arm]['reward'] for r in rows]))
    def abrupt(arm):
        return float(np.mean([r['abrupt'][arm]['mid_reward']-r['abrupt']['a3_exact']['mid_reward'] for r in rows]))
    groups={'ema_tuned':('ema_008','ema_012','ema_024','ema_036'),
            'fixed':('fixed_25','fixed_50','fixed_75'),'share':('share_04','share_10','share_22'),
            'gate':('gate_08','gate_14','gate_22')}
    selection={}
    for key,arms in groups.items():
        if key=='gate': arms=tuple(arm for arm in arms if abrupt(arm)>=-.022) or arms
        selection[key]=max(arms,key=utility)
    ref_scores={a:utility(selection.get(a,a)) for a in u.REFS}
    selection['reference']=max(u.REFS,key=ref_scores.__getitem__)
    selection['utilities']={a:utility(a) for a in u.DEV_ARMS if a!='oracle'}
    selection['abrupt_gate']={a:abrupt(a) for a in groups['gate']}
    return selection


def classify(seq):
    if all(t['passes'] for t in seq): return 'Supported'
    if any(t['rules_out'] for t in seq): return 'Unsupported'
    return 'Inconclusive'


def memory_cpu_ratio(diag):
    samples={arm:[] for arm in ('gate','gate_memory')}
    for i,block in enumerate(diag):
        for arm,values in samples.items():
            record=block.get('mixed/'+arm) if isinstance(block,dict) else None
            if not isinstance(record,dict):
                raise ValueError(f'invalid mixed/{arm} diagnostics object in block {i}')
            value=record.get('cpu_s')
            if type(value) not in (int,float) or not 0<value or not math.isfinite(value):
                raise ValueError(f'invalid mixed/{arm} CPU timing in block {i}')
            values.append(value)
    ratio=float(np.mean(samples['gate_memory'])/np.mean(samples['gate']))
    if not math.isfinite(ratio) or ratio<=0: raise ValueError('invalid memory CPU ratio')
    return ratio


def analyze(meta,rows,diag):
    if len(rows)<meta['n'] or len(diag)<meta['n']:
        return dict(split=meta['split'],status='INCOMPLETE',n=len(rows),verdicts=None)
    if len(rows)!=meta['n'] or len(diag)!=meta['n']:
        return dict(split=meta['split'],status='INVALID',n=len(rows),verdicts=None)
    if meta['split']=='development': return {'split':'development','n':len(rows),'selection':select(meta,rows)}
    cost_ratio=memory_cpu_ratio(diag)
    n=len(rows); sc,arms=meta['scenarios'],meta['arms']; res={}; desc=[]; rng=np.random.default_rng(1168447202)
    bootstrap=rng.integers(0,n,(16000,n)); reference=meta['selection']['reference']
    def v(s,k,a): return np.array([r[s][a][k] for r in rows],dtype=float)
    def contrast(s,k,a,b,margin,alpha):
        d=v(s,k,a)-v(s,k,b)
        if not np.isfinite(d).all(): raise ValueError('missing primary block')
        lo,hi=np.quantile(d[bootstrap].mean(1),[alpha,1-alpha]); sd=float(d.std(ddof=1))
        allo=(statistics.NormalDist().inv_cdf(1-alpha)+statistics.NormalDist().inv_cdf(.8))*sd/np.sqrt(n)
        return dict(scenario=s,metric=k,arm=a,comparator=b,margin=margin,delta=float(d.mean()),lo=float(lo),hi=float(hi),sd=sd,
                    power_allowance=float(allo),passes=bool(lo>margin),rules_out=bool(hi<margin))
    for g,s,k,a,b,margin in TESTS:
        if b=='REFERENCE': b=reference
        if s in sc: res.setdefault(g,[]).append(contrast(s,k,a,b,margin,.05/(2*(4 if g=='memory' else 12))))
    for s in ('exact','approximate','partial','pressure','false_familiar','novel'):
        if s in sc:
            desc.extend(contrast(s,'early_reward',a,b,0.,.025) for a,b in (('gate_memory','gate'),('memory_sham','memory_content'),('gate','a3_exact')))
    mixtures={name:{a:float(sum(w*v(s,'reward',a).mean() for s,w in mix.items())) for a in arms} for name,mix in MIXTURES.items()}
    def mean(z):
        vals=[x for x in z if x is not None and np.isfinite(x)]; return float(np.mean(vals)) if vals else None
    summary={s:{a:{k:mean(r[s][a][k] for r in rows) for k in rows[0][s][a]} for a in arms} for s in sc}
    diagnostics={s:{a:{k:mean(d[s+'/'+a].get(k) for d in diag) for k in diag[0][s+'/'+a]} for a in arms} for s in sc}
    verdicts={g:classify(x) for g,x in res.items()} if meta['split']=='holdout' else None
    decision=None; keep=None
    if verdicts is not None:
        keep=verdicts['memory']=='Supported' and cost_ratio<=1.25
        core=all(verdicts[g]=='Supported' for g in ('cumulative','robustness'))
        discovery=core and all(verdicts[g]=='Supported' for g in ('arbitration','recurrence','generalization'))
        decision='A' if discovery else ('B' if core else 'C')
    return dict(split=meta['split'],status='COMPLETE',n=n,accounting=meta.get('accounting'),reference=reference,primary=res,
                exploratory=desc,summary=summary,diagnostics=diagnostics,mixtures=mixtures,verdicts=verdicts,
                memory_mixed_cpu_ratio=cost_ratio,retain_memory=keep,founder_decision=decision)


def evaluate(p):
    if p.resolve()!=u.ROOT/u.HOLDOUT: return analyze(*load(p))
    n=len(list(p.glob('block_*.npz')))
    if not (p/'complete.json').exists():
        return dict(split='holdout',status='INCOMPLETE',n=n,verdicts=None)
    try: return analyze(*load(p))
    except (ValueError,OSError,EOFError,KeyError,TypeError,IndexError,OverflowError,BadZipFile) as e:
        return dict(split='holdout',status='INVALID',n=n,reason=str(e),verdicts=None)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('raw',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    r=evaluate(a.raw); payload=r.get('selection',r)
    with a.output.open('x') as out: json.dump(payload,out,indent=2,allow_nan=False); out.write('\n')
    print(json.dumps({k:r[k] for k in ('n','status','selection','reference','verdicts','founder_decision','primary') if k in r}))

    if r.get('status') in ('INCOMPLETE','INVALID'): raise SystemExit(2)
