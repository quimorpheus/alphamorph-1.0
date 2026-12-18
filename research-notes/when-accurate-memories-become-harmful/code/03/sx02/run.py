"""SHIFT-X 02 experiment: paired logs, live decisions, isolated frozen probes.
Uses existing CPU guard externally; no I/O outside the study paths.
"""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import time
import numpy as np
import world as w
import rep
import adapt

ROOT=Path(__file__).resolve().parent
HOLDOUT='x02-confirm-v2'
OPENED=ROOT/(HOLDOUT+'.opened.json')
ARMS=tuple(f'{r}-{a}' for r,a in itertools.product(rep.FITS,adapt.ADAPTS))+('C0-A3','C0-A4','oracle','last','myopic','blind')
METRICS=('first_reward','first_routing','first_regret','frozen_reward','frozen_routing','frozen_regret',
         'pre_reward','early_reward','mid_reward','late_reward','overall_regret','overall_reward','realized_reward',
         'unchanged_early','changed_early','unchanged_mid','changed_mid','return_early','recovery_rounds','recovery_feedback',
         'alarms','early_regret','mid_regret','unchanged_frozen','first_realized','frozen_realized','changed_frozen','first_action','first_terminal_action')
COLS=('reward','regret','routing','realized','a','b','alarms','feedback')
FROZEN_SOURCES={'world.py','test_world.py','rep.py','test_rep.py','adapt.py','test_adapt.py','run.py','test_run.py','analysis.py','PROTOCOL.md','run-on-vps.sh'}


def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()


def approved(n):
    p=ROOT/'frozen.json'; cfg=json.loads(p.read_text()); h=sha(p)
    if n!=cfg['n'] or cfg['arms']!=list(ARMS) or cfg['scenarios']!=list(w.SCENARIOS) or cfg['namespace']!=HOLDOUT:
        raise ValueError('holdout does not match frozen dimensions')
    if set(cfg['sources'])!=FROZEN_SOURCES or any(sha(ROOT/f)!=digest for f,digest in cfg['sources'].items()):
        raise ValueError('frozen source hashes mismatch')
    review=ROOT/'QA.md'; approval=json.loads((ROOT/'approval.json').read_text())
    if approval!={'verdict':'APPROVE','frozen_sha':h,'qa_sha':sha(review)} or review.read_text().splitlines()[:1]!=[f'APPROVE {h}']:
        raise ValueError('review must explicitly approve exact freeze')
    return cfg,{'frozen_sha':h,'qa_sha':sha(review),'namespace':HOLDOUT}


def preflight(ledger_helper, guard_helper):
    cfg=json.loads((ROOT/'frozen.json').read_text())
    approved(cfg['n'])
    ledger=ROOT/'cpu-ledger.json'
    expected={'ledger_start_sha':sha(ledger),'ledger_helper_sha':sha(ledger_helper),'cpu_guard_sha':sha(guard_helper)}
    if cfg['accounting']!=expected:
        raise ValueError('starting ledger or guard does not match frozen hashes')
    k=len(json.loads(ledger.read_text())['runs'])
    paths=(ROOT/HOLDOUT,OPENED,ROOT/'confirm-analysis.json',ROOT/'cpu-ledger.json.tmp',
           *(ROOT/f'cpu-ledger.json.run{k}.json{s}' for s in ('','.final','.tmp')))
    if any(v.exists() or v.is_symlink() for v in paths):
        raise FileExistsError('confirmation or accounting destination is not empty')
    return cfg['n']


def mark(opening):
    with OPENED.open('x') as f:
        json.dump(opening,f,sort_keys=True); f.write('\n'); f.flush(); os.fsync(f.fileno())
    fd=os.open(ROOT,os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


def priors(c):
    T=np.full((3,4,3,3),.75); W=np.full((3,3,2),1.5); R=np.full((3,3,2),.75)
    np.add.at(T,(c['m'],c['h'],c['a'],c['k']),1)
    np.add.at(W,(c['m'],c['k'],c['b']),1)
    np.add.at(R,(c['m'],c['k'],c['b']),c['r'])
    return T/T.sum(-1,keepdims=True),R/W


def polynomial(x):
    v=np.asarray(x).reshape((-1,2,4)); z,n,q=v[...,0],v[...,1],v[...,2]
    return np.stack((z,n,q,n*n,q*q,n*q,n*z,q*z,z**3,np.ones_like(z)),axis=-1)


def ridge(c):
    x=polynomial(np.concatenate([c['x'],c['alt']]))
    h=np.tile(c['h'],2); y=np.stack((h//2,h%2),-1)*2.-1
    coef=np.stack([np.linalg.solve(x[:,i].T@x[:,i]+np.eye(x.shape[-1])*6,x[:,i].T@y[:,i]) for i in range(2)])
    def encode(v):
        g=np.sum(polynomial(v)*coef,axis=-1)
        z=1/(1+np.exp(np.clip(-5*g,-30,30)))
        a,b=z[:,0],z[:,1]
        return np.stack(((1-a)*(1-b),(1-a)*b,a*(1-b),a*b),axis=-1)
    return encode


def score(p,T,R,trueT,trueR,h,u,explore=False,force=None,terminal=None):
    q,bt=w.plan(p,T,R)
    a=int(np.argmax(q)) if force is None else int(force)
    if explore and u[0]<.025: a=int(u[0]*3/.025)
    if terminal is not None: bt=terminal
    k=int(w.sample_cat(trueT[h,a],u[1])); b=bt[k]
    ev=float(trueT[h,a]@trueR[np.arange(3),bt]); opt=float((trueT[h]@trueR.max(-1)).max())
    route=float(trueT[h,a]@trueR.max(-1)); realized=float(u[2]<trueR[k,b])
    return ev,max(opt-ev,0.),route,realized,a,int(b)


def scenario_score(arm,P,Ppro,data,probe,initT,initR,alarms):
    c1,c2=data['cuts'][1:3]; n=len(data['m']); size=len(probe['m'])
    tr=np.zeros((n,len(COLS))); fr=np.empty((size,6)); root,_,method=arm.partition('-')
    agent=adapt.Learner(method,initT,initR) if method else None
    # Frozen encoders were batch-evaluated. Only model predictions are snapshotted.
    frozen=None
    for t,(m,h) in enumerate(zip(data['m'],data['h'])):
        if agent is not None:
            if t==c1:
                frozen=[tuple(v.copy() for v in agent.models(i)) for i in range(3)]
            T,R=agent.models(m)
            tr[t,:6]=score(P[t],T,R,data['T'][t,m],data['R'][t,m],h,data['u'][t])
            al,k,b,r=alarms[t]
            agent.observe(m,P[t],int(data['a'][t]),k,b,r,al if t>=c1 else ())
            tr[t,6:]=len(al),int(k is not None)+int(r is not None)
        else:
            tr[t,:6]=reference_score(arm,data,t)
    for t,(m,h) in enumerate(zip(probe['m'],probe['h'])):
        if frozen is None:
            fr[t]=reference_score(arm,probe,t)
        else:
            T,R=frozen[m]
            fr[t]=score(Ppro[t],T,R,probe['T'][t,m],probe['R'][t,m],h,probe['u'][t])
    return tr,fr


def reference_score(arm,d,t):
    m,h=d['m'][t],d['h'][t]; T,R=d['T'][t,m],d['R'][t,m]; u=d['u'][t]
    frame=d['frame'][t]; p=np.full(4,.25)
    force=terminal=None
    if frame!='drop' and arm in ('last','oracle'):
        decoded=int(w.reference_decode(d['obs'][t],frame))
        p=np.eye(4)[decoded] if arm=='oracle' else np.eye(4)[[decoded%2,decoded%2+2]].mean(0)
    if arm=='myopic': p=np.full(4,.25)
    if arm=='blind':
        p=np.full(4,.25); force=int(u[0]*3); terminal=np.full(3,int(u[3]*2))
    return score(p,T,R,T,R,h,u,force=force,terminal=terminal)


def alarm_code(alarms):
    return sum(1 << (9*(kind=='R')+3*m+j) for kind,m,j in alarms)


def shared_alarms(data,P,initT,initR):
    det=adapt.Detector(initT,initR); out=[]; trace=np.zeros((len(data['m']),6),dtype=np.int32)
    for i,m in enumerate(data['m']):
        a=int(data['a'][i]); k=int(data['k'][i]) if data['sy'][i] else None
        b=int(data['b'][i]) if k is not None and data['ry'][i] else None
        r=int(data['r'][i]) if b is not None else None
        alarm=det.observe(m,P[i],a,k,b,r)
        out.append((alarm,k,b,r))
        trace[i]=(m,a,-1 if k is None else k,-1 if b is None else b,-1 if r is None else r,alarm_code(alarm))
    return out,trace


def verify_trace(s,trace,p,mode,pm,mask,pmask,T,R):
    if np.shape(mode)!=() or np.asarray(mode).dtype.kind not in 'iu' or int(mode) not in range(3):
        raise ValueError('bad changed mode')
    if trace.shape!=(len(mask),6) or trace.dtype.kind not in 'iu' or p.shape!=(len(mask),4):
        raise ValueError('bad trace dimensions')
    if pm.shape!=(len(pmask),) or pm.dtype.kind not in 'iu' or not np.isin(pm,[0,1,2]).all():
        raise ValueError('bad frozen-probe modes')
    m,a,k,b,r,ac=trace.T
    if not (np.isin(m,[0,1,2]).all() and np.isin(a,[0,1,2]).all()
            and np.isin(k,[-1,0,1,2]).all() and np.isin(b,[-1,0,1]).all() and np.isin(r,[-1,0,1]).all()
            and np.array_equal(b!=-1,r!=-1) and not ((k==-1)&(r!=-1)).any()
            and ((0<=ac)&(ac<(1<<18))).all()):
        raise ValueError('bad logged event')
    if s=='partial':
        if not (np.array_equal(mask,m!=mode) and np.array_equal(pmask,pm!=mode)):
            raise ValueError('unaffected mask does not match modes')
    elif mask.any() or pmask.any():
        raise ValueError('nonpartial mask')
    det=adapt.Detector(T,R)
    for i,(m,a,k,b,r,encoded) in enumerate(trace):
        al=det.observe(m,p[i],a,*[None if ix==-1 else int(ix) for ix in (k,b,r)])
        if alarm_code(al)!=encoded:
            raise ValueError('alarm identity differs from logged detector replay')
    return (trace[:,2]!=-1).astype(int)+(trace[:,4]!=-1),np.asarray([int(x).bit_count() for x in ac])


def summarize(data,probe,tr,fr):
    c1,c2=data['cuts'][1:3]; d=data['unchanged']; early=tr[c1:c1+32]; mid=tr[c1+32:c1+128]
    stop=c2-c1
    for j in range(stop-23):
        if tr[c1+j:c1+j+24,1].mean()<=.10: stop=j+24; break
    def subset(arr,mask): return float(arr[mask].mean()) if mask.any() else np.nan
    partial=d.any(); ud=d[c1:c1+32]; md=d[c1+32:c1+128]; pd=probe['unchanged']
    return [tr[c1,0],tr[c1,2],tr[c1,1],*fr[:,[0,2,1]].mean(0),tr[c1-32:c1,0].mean(),
            early[:,0].mean(),mid[:,0].mean(),tr[c2-48:c2,0].mean(),tr[:,1].mean(),tr[:,0].mean(),tr[:,3].mean(),
            subset(early[:,0],ud),subset(early[:,0],~ud) if partial else np.nan,
            subset(mid[:,0],md),subset(mid[:,0],~md) if partial else np.nan,
            tr[c2:c2+32,0].mean(),stop,tr[c1:c1+stop,7].sum(),tr[:,6].sum(),early[:,1].mean(),mid[:,1].mean(),
            subset(fr[:,0],pd),tr[c1,3],fr[:,3].mean(),subset(fr[:,0],~pd) if partial else np.nan,tr[c1,4],tr[c1,5]]


def probe_panel(spec,seed,scenario):
    d=w.life(spec,seed,scenario)
    lo=d['cuts'][1]; hi=lo+96
    return {f:v[lo:hi] for f,v in d.items() if isinstance(v,np.ndarray)}


def run(split,n,out):
    held=split=='holdout'; scenarios=w.SCENARIOS if held else w.DEV_SCENARIOS
    if held:
        if out.resolve()!=ROOT/HOLDOUT or out.exists(): raise ValueError('wrong/existing holdout path')
        cfg,opening=approved(n); mark(opening)
    else:
        if out.resolve()==ROOT/HOLDOUT: raise ValueError('holdout path is reserved')
        opening=None
    out.mkdir(exist_ok=False)
    namespace=HOLDOUT if held else ('development-v2' if split=='development' else split)
    t0,c0=time.monotonic(),time.process_time()
    for i in range(n):
        spec=w.instance(w.key(namespace,i,'world')); c=w.corpus(spec,w.key(namespace,i,'corpus'))
        T,R=priors(c); models={}; diag={}
        for arm in rep.FITS:
            st=time.process_time(); f=rep.fit(c,w.key(namespace,i,'init'),arm); models[arm]=f.encode
            diag[arm]=dict(f.diagnostics,fit_cpu_s=time.process_time()-st)
        models['C0']=ridge(c)
        panel={'initT':T,'initR':R,'changed_mode':np.asarray(spec['changed_mode'])}; sums=np.empty((len(scenarios),len(ARMS),len(METRICS)))
        for j,s in enumerate(scenarios):
            life=w.life(spec,w.key(namespace,i,'episode/'+s),s); pr=probe_panel(spec,w.key(namespace,i,'probe/'+s),s)
            enc={name:(f(life['obs']),f(pr['obs'])) for name,f in models.items()}
            alarms,trace=shared_alarms(life,enc['R0'][0],T,R)
            panel[s+'__trace']=trace; panel[s+'__detector_p']=enc['R0'][0]; panel[s+'__probe_mode']=pr['m']
            panel[s+'__times']=np.asarray(life['cuts']); panel[s+'__unchanged']=life['unchanged']; panel[s+'__probe_unchanged']=pr['unchanged']
            for k,arm in enumerate(ARMS):
                t,f=scenario_score(arm,*enc.get(arm.split('-')[0],(None,None)),life,pr,T,R,alarms)
                t,f=t.astype(np.float32),f.astype(np.float32)
                panel[f'{s}__{arm}__live']=t; panel[f'{s}__{arm}__frozen']=f
                sums[j,k]=summarize(life,pr,t,f)
        panel['summaries']=sums
        panel['representation_json']=np.asarray(json.dumps(diag,sort_keys=True,allow_nan=False))
        np.savez_compressed(out/f'block_{i:03}.npz',**panel)
        if (i+1)%8==0: print('complete blocks:',i+1,flush=True)
    meta=dict(split=split,namespace=namespace,n=n,scenarios=scenarios,arms=ARMS,metrics=METRICS,columns=COLS,
              opening=opening,numpy=np.__version__,process_cpu_s=time.process_time()-c0,wall_s=time.monotonic()-t0,
              files={f'block_{i:03}.npz':sha(out/f'block_{i:03}.npz') for i in range(n)})
    with (out/'complete.json').open('x') as f: json.dump(meta,f,indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in meta.items() if k!='files'}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('split',choices=['development','calibration','holdout']); p.add_argument('n',type=int); p.add_argument('out',type=Path); a=p.parse_args()
    if not 2<=a.n<=192: p.error('requires 2 <= n <= 192')
    run(a.split,a.n,a.out)
