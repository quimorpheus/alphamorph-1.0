"""Frozen inference and development selection using stored events, never new worlds."""
import argparse
import json
from pathlib import Path
import statistics
from zipfile import BadZipFile
import numpy as np
import run03 as u
import harness03 as h

TESTS=(('persistence','exact','early_reward','bank','a3_exact',.015),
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
       ('generalization','withheld','early_reward','bank','ema_tuned',.015))


def expected(split):
    import world03 as w
    return (w.SCENARIOS if split=='holdout' else w.DEV_SCENARIOS,
            u.DEV_ARMS if split=='development' else u.ARM_LIST)


def load(p):
    m=json.loads((p/'complete.json').read_text()); n=m['n']; split=m['split']; sc,arms=expected(split)
    if list(sc)!=m['scenarios'] or list(arms)!=m['arms'] or list(u.COLS)!=m['columns'] or not 2<=n<=192:
        raise ValueError('bad manifest dimensions')
    if split=='holdout':
        cfg,marker=u.approved(n)
        unit=m['opening']['unit']
        if not isinstance(unit,str) or not unit.startswith('cpuguard-') or not unit.endswith('.scope'):
            raise ValueError('bad accounting scope provenance')
        marker=dict(marker,unit=unit)
        if m['selection']!=cfg['selection'] or m['namespace']!=u.HOLDOUT or p.resolve()!=u.ROOT/u.HOLDOUT or m['opening']!=marker or json.loads(u.OPENED.read_text())!=marker:
            raise ValueError('wrong holdout opening/provenance')
    elif split not in ('development','calibration','calibration-v2','calibration-v3') or m['namespace']!=split or m['opening'] is not None or p.resolve()==u.ROOT/u.HOLDOUT:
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


def valid_clock(s,c,j):
    if c.ndim!=1 or c.dtype.kind not in 'iu' or len(c)<5 or c[0]!=0 or j!=c[-2]: return False
    d=np.diff(c)
    if not (146<=d[0]<=175 and 176<=d[-1]<=224): return False
    if s=='pressure':
        k=[i for i in range(1,len(d)-1) if 224<=d[i]<=288]
        return (len(d) in (11,12) and len(k)==1 and 1<=k[0]<=len(d)-10
                and all(82<=d[i]<=112 for i in range(1,len(d)-1) if i!=k[0]))
    if not 224<=d[1]<=288: return False
    if s in ('mixed','withheld'):
        lo,hi=(80,144) if s=='mixed' else (71,159)
        return len(d) in (6,7) and all(lo<=x<=hi for x in d[2:-1])
    return len(d)==4 and 96<=d[2]<=144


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
    members={'diagnostics'}; diag=json.loads(z['diagnostics'].item()); q={}
    if set(diag)!={s+'/'+a for s in sc for a in arms}: raise ValueError('bad diagnostics membership')
    paired={}
    for s in sc:
        k=[s+'__'+field for field in ('cuts','target','affected','logged','changed_mode','obs_sha')]; members.update(k)
        c,j,d,f,cm,obs=(z[name] for name in k); n=int(c[-1]); j=int(j.item()); cm=int(cm.item())
        if not valid_clock(s,c,j):
            raise ValueError('bad focal clock')
        if d.shape!=(n,) or d.dtype.kind!='b' or f.shape!=(n,5) or f.dtype.kind not in 'iu': raise ValueError('bad log shape')
        m,a,y,b,r=f.T
        if cm not in (-1,0,1,2) or (cm>=0)!=(s in ('approximate','partial','mixed')) or not np.array_equal(d,(m==cm)&(np.arange(n)>=j)):
            raise ValueError('affected mask does not match registered mode')
        if s in ('exact','approximate','partial','false_familiar','novel'):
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
            if arm=='bank': ref,ref_policy=v.copy(),policy
            if arm in u.LESIONS:
                path=p+'__intervention'; members.add(path); a=z[path]
                if a.shape!=(2,126) or not np.isfinite(a).all() or not np.array_equal(*a): raise ValueError('lesion modified immediate models')
                if snap is None: snap=a[0]
                if not np.array_equal(snap,a[0]): raise ValueError('intervention arms do not share models')
                if ref is None or not np.array_equal(ref[:j+1,:6],v[:j+1,:6]) or not np.array_equal(ref_policy[:j+1],policy[:j+1]): raise ValueError('histories or first choices differ across lesions')
                if arm=='bank_sham' and (not np.array_equal(ref,v,equal_nan=True) or not np.array_equal(ref_policy,policy)): raise ValueError('sham altered behavior or tracked state')
            q[s][arm]=h.summarize(v,j,d)
    if paired:
        obs,c,f=paired['exact']
        if any(o!=obs or not np.array_equal(c,cs) or not np.array_equal(f,fs) for o,cs,fs in paired.values()):
            raise ValueError('focal return counterparts do not share observable prefix')
    if set(z.files)!=members: raise ValueError('bad archived member set')
    return q,diag


def select(meta,rows):
    if meta['split']!='development': raise ValueError('selection only on development')
    sc=('stable','abrupt','exact','approximate','partial','false_familiar','drift','mixed','pressure','novel')
    def utility(arm):
        return float(np.mean([.45*r[s][arm]['early_reward']+.55*r[s][arm]['mid_reward'] for s in sc for r in rows]))
    groups=(('ema_008','ema_012','ema_024','ema_036'),('bank2','bank4','bank8'),('hmm2','hmm4','hmm8'))
    scores={name:utility(name) for g in groups for name in g}
    a,b,c=(max(g,key=lambda x:scores[x]) for g in groups)
    return {'ema_tuned':a,'bank_capacity':int(b[-1]),'hmm_capacity':int(c[-1]),'utilities':scores}


def classify(seq):
    if all(t['passes'] for t in seq): return 'Supported'
    if any(t['rules_out'] for t in seq): return 'Unsupported'
    return 'Inconclusive'


def analyze(meta,rows,diag):
    if len(rows)<meta['n'] or len(diag)<meta['n']:
        return dict(split=meta['split'],status='INCOMPLETE',n=len(rows),verdicts=None)
    if len(rows)!=meta['n'] or len(diag)!=meta['n']:
        return dict(split=meta['split'],status='INVALID',n=len(rows),verdicts=None)
    if meta['split']=='development': return {'split':'development','n':len(rows),'selection':select(meta,rows)}
    n=len(rows); sc,arms=meta['scenarios'],meta['arms']; res={}; desc=[]; rng=np.random.default_rng(1168447202)
    bootstrap=rng.integers(0,n,(16000,n)); tail=.05/(2*len(TESTS))
    def v(s,k,a): return np.array([r[s][a][k] for r in rows],dtype=float)
    def contrast(s,k,a,b,margin,alpha):
        d=v(s,k,a)-v(s,k,b)
        if not np.isfinite(d).all(): raise ValueError('missing primary block')
        lo,hi=np.quantile(d[bootstrap].mean(1),[alpha,1-alpha]); sd=float(d.std(ddof=1))
        allo=(statistics.NormalDist().inv_cdf(1-alpha)+statistics.NormalDist().inv_cdf(.8))*sd/np.sqrt(n)
        return dict(scenario=s,metric=k,arm=a,comparator=b,margin=margin,delta=float(d.mean()),lo=float(lo),hi=float(hi),sd=sd,
                    power_allowance=float(allo),passes=bool(lo>margin),rules_out=bool(hi<margin))
    for g,s,k,a,b,margin in TESTS:
        if s in sc: res.setdefault(g,[]).append(contrast(s,k,a,b,margin,tail))
    if 'exact' in sc:
        desc.extend(contrast('exact','early_reward','bank',q,0.,.025) for q in ('bank_no_store','bank_shuffle','bank_multi','hmm'))
    for s in ('approximate','partial','pressure','novel'):
        if s in sc: desc.extend(contrast(s,'early_reward','bank',a,0.,.025) for a in ('a3_exact','ema_tuned','bank_erase'))
    def mean(z):
        vals=[x for x in z if x is not None and np.isfinite(x)]; return float(np.mean(vals)) if vals else None
    summary={s:{a:{k:mean(r[s][a][k] for r in rows) for k in rows[0][s][a]} for a in arms} for s in sc}
    diagnostics={s:{a:{k:mean(d[s+'/'+a].get(k) for d in diag) for k in diag[0][s+'/'+a]} for a in arms} for s in sc}
    diagnostics_only={'stable_tuned_reward':float(v('stable','reward','ema_tuned').mean()),'exact_oracle_regret':float(v('exact','total_regret','oracle').max())}
    return dict(split=meta['split'],status='COMPLETE',n=n,accounting=meta.get('accounting'),checks=diagnostics_only,primary=res,exploratory=desc,summary=summary,diagnostics=diagnostics,
                verdicts={g:classify(x) for g,x in res.items()} if meta['split']=='holdout' else None)


def evaluate(p):
    if p.resolve()!=u.ROOT/u.HOLDOUT: return analyze(*load(p))
    n=len(list(p.glob('block_*.npz')))
    if not (p/'complete.json').exists():
        return dict(split='holdout',status='INCOMPLETE',n=n,verdicts=None)
    try: return analyze(*load(p))
    except (ValueError,OSError,EOFError,KeyError,TypeError,IndexError,BadZipFile) as e:
        return dict(split='holdout',status='INVALID',n=n,reason=str(e),verdicts=None)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('raw',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    r=evaluate(a.raw); payload=r.get('selection',r)
    with a.output.open('x') as out: json.dump(payload,out,indent=2,allow_nan=False); out.write('\n')
    print(json.dumps({k:r[k] for k in ('n','status','selection','checks','verdicts','primary') if k in r}))

    if r.get('status') in ('INCOMPLETE','INVALID'): raise SystemExit(2)
