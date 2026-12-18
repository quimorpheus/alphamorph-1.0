"""Development-only mechanism diagnosis; no original holdout files or keys read."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import harness03 as h
from memory03 import Bank, Multi
from sx02 import adapt, rep
import world03 as w


def devkey(i,purpose):
    return int.from_bytes(hashlib.sha256(f'shift-x-04/mechanism-dev/{i}/{purpose}'.encode()).digest()[:8],'big')


def episodes(i):
    spec=w.instance(devkey(i,'world')); c=h.prev.corpus(spec,devkey(i,'corpus'))
    T,R=h.priors(c); fit=rep.fit(c,devkey(i,'encoder'),'R0')
    for s in ('exact','abrupt','false_familiar','pressure'):
        d=w.life(spec,devkey(i,'return' if s in ('exact','false_familiar') else s),s)
        yield s,d,fit.encode(d['obs']),T,R


def trace(learner,d,P):
    log=h.feedback(d); target=d['target']; n=len(P)
    t=np.empty((n,4,3,3)); r=np.empty((n,3,2)); loss=np.full((n,2),np.nan); slow=np.full_like(loss,np.nan)
    recalls=[]
    for j,(m,a,k,b,y) in enumerate(log):
        t[j],r[j]=learner.models(m)
        if k>=0:
            loss[j,0]=-np.log(max(float(P[j]@t[j,:,a,k]),1e-12))
            if y>=0: loss[j,1]=-np.log(max(r[j,k,b] if y else 1-r[j,k,b],1e-12))
        if isinstance(learner,Multi):
            slow[j,0]=np.exp(learner._log_t[m,a,:2]).sum()
            if y>=0: slow[j,1]=np.exp(learner._log_r[m,k,b,:2]).sum()
        if isinstance(learner,Bank) and target<=j<target+48:
            for k0,field in enumerate(('T','R')):
                factor=learner._t if k0==0 else learner._r
                law=d[field][j,m] if k0 else d[field][j,m].transpose(1,0,2)
                sl=slice(3*m,3*m+3); base=t[j].transpose(1,0,2) if k0==0 else r[j]
                # Blinded bivariate evidence: does a useful dormant slot exist, and is it selected?
                mae=lambda slot:float(np.abs(law-slot.overlay(sl,base)).mean())
                active=None if factor.active is None else mae(factor.active)
                avail=[mae(s) for s in factor.slots]
                covered=float(factor.active.covered[sl].mean()) if factor.active is not None else None
                recalls.append((k0,active,min(avail,default=1.),covered))
        learner.observe(m,P[j],a,None if k<0 else k,None if b<0 else b,None if y<0 else y,())
    ii=np.arange(n); m=d['m']; scr=h.score(P,t,r,d['T'][ii,m],d['R'][ii,m],d['h'],d['u'])
    out=dict(first=float(scr[target,0]),early=float(scr[target:target+48,0].mean()),mid=float(scr[target+48:target+144,0].mean()),life_regret=float(scr[:,1].mean()))
    for field,v in [('nll',loss),('slow_share',slow)]:
        for window,a,b in [('pre',-48,0),('early',0,48),('mid',48,144)]:
            for k0 in range(2):
                take=v[target+a:target+b,k0]; good=take[np.isfinite(take)]
                out[f'{field}_{window}_{k0}']=float(good.mean()) if len(good) else None
    if recalls:
        for k0 in range(2):
            rows=[r[1:] for r in recalls if r[0]==k0]; act=[r for r in rows if r[0] is not None]
            out[f'dormant_useful_{k0}']=float(np.mean([r[1]<.16 for r in rows]))
            out[f'active_fraction_{k0}']=float(len(act)/len(rows))
            out[f'active_useful_{k0}']=float(np.mean([r[0]<.16 for r in act])) if act else None
            out[f'active_coverage_{k0}']=float(np.mean([r[2] for r in act])) if act else None
        out.update({k:learner.diagnostics()[k] for k in ('occupancy','evicted','forecasts')})
    return out


def run(n):
    blocks=[]
    for i in range(n):
        sb={}
        for s,d,P,T,R in episodes(i):
            fast=Multi(T,R); fast._rates[:2]=[.16,.32] # two copies each, identical hypothesis and forecast count
            arms={'a3':adapt.Learner('A3',T,R),'multi':Multi(T,R),'fast_multi_matched':fast,'bank2':Bank(T,R,2),'bank8':Bank(T,R,8)}
            sb[s]={a:trace(l,d,P) for a,l in arms.items()}
        blocks.append(sb)
    means={s:{a:{k:float(np.mean(good)) if (good:=[b[s][a][k] for b in blocks if b[s][a][k] is not None]) else None for k in q} for a,q in u.items()} for s,u in blocks[0].items()}
    return dict(split='mechanism-dev',n=n,means=means,blocks=blocks)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('n',type=int); p.add_argument('output',type=Path); a=p.parse_args()
    if not 1<=a.n<=32: p.error('requires 1 to 32 development blocks')
    result=run(a.n)
    with a.output.open('x') as out: json.dump(result,out,indent=2,allow_nan=False);out.write('\n')
