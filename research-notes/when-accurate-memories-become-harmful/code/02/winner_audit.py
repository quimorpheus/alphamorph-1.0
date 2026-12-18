"""Fresh-key ablations of the SHIFT-X 01 moment16 control; no SHIFT-X 01 reads."""
import argparse
import json
from pathlib import Path
import numpy as np
import world as w

ARMS=('original','no_covariance','ema_instead_of_filter','no_hazard','weaker_initial_prior',
      'slow_ema','pool_modes','no_anchor')
SC=('stable','perception','reward','dynamics','partial','combined','outside_flip_model')

def paired_lives(n,scenario):
    g=np.random.default_rng(w.key('development',n,'winner-audit-'+scenario))
    h=2*g.integers(2,size=(360,n,2))-1
    nuis=g.normal(size=h.shape); obs=h.astype(float)+g.normal(0,.09,h.shape)
    modes=g.integers(0,2,size=(360,n)); reveal=g.random((360,n))>.15
    d=np.ones((360,n,2)); p=d.copy()
    if scenario in ('perception','combined'): obs[140:]+=1.25*nuis[140:]
    if scenario in ('reward','combined'): p[140:]*=-1
    if scenario=='dynamics': d[140:]*=-1
    if scenario=='partial': d[140:,:,0]*=-1; p[140:,:,1]*=-1
    if scenario=='outside_flip_model':
        obs[140:]+=1.05*np.sin(1.7*nuis[140:])+1.15*nuis[140:,:,::-1]
        d[140:,:,0]=-.38; d[140:,:,1]=.42; p[140:,:,1]=-.45
    # Structural outcomes are invariant to the scored action after multiplication by the logged action.
    y=np.where(g.random((360,n,2))<(1+.88*d)/2,1,-1)*h
    rr=np.where(g.random((360,n,2))<(1+.80*p)/2,1,-1)
    return h,obs,nuis,modes,reveal,d,p,y,rr,g.random((360,n))

def replay(data,arm):
    h,obs,nuis,modes,reveal,d,p,y,rr,u=data
    n=h.shape[1]; ix=np.arange(n)
    cov=np.zeros((n,2)); var=np.ones_like(cov)
    b=np.full((n,2,2),.60 if arm=='weaker_initial_prior' else .97)
    R=np.full((n,2),.80); ema=np.ones_like(b)*.8
    accuracy=[]; regret=[]
    for t in range(len(h)):
        m=modes[t]; q=ix[reveal[t]]; k=m[reveal[t]]
        z=np.clip(obs[t,ix,m]-(0 if arm=='no_covariance' else (cov/np.maximum(var,.20))[ix,m])*nuis[t,ix,m],-1,1)
        coef=ema[ix,0,m] if arm in ('ema_instead_of_filter','slow_ema') else .8*(2*b[ix,0,m]-1)
        a=(1-2*(u[t]<.03))*np.where(z*coef*R[ix,m]>=0,1,-1)
        objective=h[t,ix,m]*d[t,ix,m]*p[t,ix,m]
        accuracy.append(a*objective>0); regret.append(.704*(np.abs(objective)-a*objective))
        cov+=.16*(obs[t]*nuis[t]-cov); var+=.16*(nuis[t]**2-var)
        dy=y[t,q,k]*z[reveal[t]]; rw=rr[t,q,k]
        if arm in ('ema_instead_of_filter','slow_ema'):
            rate=.30 if arm=='ema_instead_of_filter' else .055
            ema[q,0,k]+=rate*(dy-ema[q,0,k]); ema[q,1,k]+=rate*(rw-ema[q,1,k]); R=ema[:,1]
            continue
        hazard=0. if arm=='no_hazard' else .013
        b=hazard+(1-2*hazard)*b
        factors=[(0,.8*dy),(1,.8*rw)]
        if arm=='no_anchor': factors=[(0,.65*dy*rw)]
        if arm=='pool_modes': k=np.zeros_like(k)
        for f,e in factors:
            old=b[q,f,k]; v=old*(1+e); b[q,f,k]=v/(v+(1-old)*(1-e))
        if arm=='pool_modes': b[:,:,1]=b[:,:,0]
        R=.8*(2*b[:,1]-1) if arm!='no_anchor' else np.ones_like(R)
    a=np.asarray(accuracy); r=np.asarray(regret)
    return np.stack((a[116:140].mean(0),a[140:164].mean(0),a[164:212].mean(0),r.sum(0)),axis=-1)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('out',type=Path); p.add_argument('--n',type=int,default=128); a=p.parse_args()
    metrics=('pre_accuracy','early_accuracy','mid_accuracy','total_expected_regret')
    result={'n':a.n,'metrics':metrics,'scenarios':{}}
    for c in SC:
        data=paired_lives(a.n,c); root=replay(data,'original')
        arm_results={}
        for arm in ARMS:
            out=replay(data,arm); diff=out-root
            # Block-level output permits recomputation; differences share draws.
            arm_results[arm]={'means':dict(zip(metrics,out.mean(0).tolist())),
                              'delta':diff.mean(0).tolist(),'paired_mcse':(diff.std(0,ddof=1)/np.sqrt(a.n)).tolist(),
                              'block_metrics':out.tolist()}
        result['scenarios'][c]=arm_results
    with a.out.open('x') as f: json.dump(result,f,indent=1); f.write('\n')
