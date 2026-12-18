"""SHIFT-X 03 runner kernels; SX02 planner and logged observations unchanged."""
import numpy as np
from sx02 import world as prev
from sx02 import adapt

COLUMNS=('expected_reward','expected_regret','realized_reward','route','terminal','feedback',
         'retrieved_T','retrieved_R','correct_T','correct_R','occupancy','evictions',
         'matched_prior_T','matched_prior_R')


def priors(c):
    # Exact SHIFT-X 02 table initialization, copied from the frozen runner.
    T=np.full((3,4,3,3),.75); W=np.full((3,3,2),1.5); R=np.full((3,3,2),.75)
    np.add.at(T,(c['m'],c['h'],c['a'],c['k']),1)
    np.add.at(W,(c['m'],c['k'],c['b']),1)
    np.add.at(R,(c['m'],c['k'],c['b']),c['r'])
    return T/T.sum(-1,keepdims=True),R/W


def score(p,T,R,trueT,trueR,h,u,archive_policy=False):
    # Batched exact equivalent of SX02 score minus its unused exploration branch.
    i=np.arange(len(p)); j=np.arange(3)
    bt=np.argmax(R,axis=-1)
    a=np.argmax(np.sum(p[:,:,None]*(T@R.max(-1)[:,None,:,None]).squeeze(-1),axis=1),axis=-1)
    outcomes=trueT[i,h,a]; k=prev.sample_cat(outcomes,u[:,1]); b=bt[i,k]
    ev=np.sum(outcomes*trueR[i[:,None],j,bt],axis=1)
    opt=np.max(np.sum(trueT[i,h]*trueR.max(-1)[:,None,:],axis=-1),axis=-1)
    score=np.column_stack((ev,np.maximum(opt-ev,0),u[:,2]<trueR[i,k,b],a,b))
    return (score,bt.astype(np.int8)) if archive_policy else score


def feedback(d):
    k=np.where(d['sy'],d['k'],-1); br=d['sy']&d['ry']
    b=np.where(br,d['b'],-1); r=np.where(br,d['r'],-1)
    return np.column_stack((d['m'],d['a'],k,b,r)).astype(np.int8)


def model_trace(learner,P,d,intervention=None,seed=0,diagnostic=True):
    f=feedback(d); n=len(f)
    T=np.empty((n,4,3,3)); R=np.empty((n,3,2)); stat=np.full((n,8),np.nan,dtype=np.float32)
    target=int(d['target']); audit=None
    # Read prior models immediately before and after the externally applied lesion.
    for i,(m,a,k,b,r) in enumerate(f):
        if i==target and intervention is not None:
            before=[tuple(x.copy() for x in learner.models(j)) for j in range(3)]
            learner.intervene(intervention,seed)
            after=[learner.models(j) for j in range(3)]
            if not all(np.array_equal(x,y) for bs,cs in zip(before,after) for x,y in zip(bs,cs)):
                raise ValueError(f'{intervention} intervention changed active predictions')
            audit=np.stack((np.concatenate([t.ravel() for q in before for t in q]),
                            np.concatenate([t.ravel() for q in after for t in q])))
        T[i],R[i]=learner.models(m)
        if diagnostic and hasattr(learner,'recall'):
            t,rh=learner.recall()
            stat[i,0]=int(t is not None); stat[i,1]=int(rh is not None)
            for k0,rv,name in ((0,t,'T'),(1,rh,'R')):
                if rv is None: continue
                if rv.shape==d[name].shape[1:]: rv=rv[m]
                # Predictive-law proximity, not direct claims that the true regime identity was inferred.
                abs_err=float(np.abs(rv-d[name][i,m]).mean()); stat[i,2+k0]=int(abs_err<.16)
                prior=np.asarray(d.get('prior_'+name))
                if prior.shape==d[name].shape[1:]:
                    stat[i,6+k0]=int(float(np.abs(rv-prior[m]).mean())<.16)
            if i%16==0:
                q=learner.diagnostics(); stat[i,4]=q['occupancy']; stat[i,5]=q['evicted']
        learner.observe(m,P[i],a,None if k<0 else k,None if b<0 else b,None if r<0 else r,())
    return T,R,(stat,audit)


def scoring_inputs(d):
    """Evaluator-only truth for replay of all scored policies, not passed to learners."""
    n=len(d['m']); i=np.arange(n)
    t=d['T'][i,d['m'],d['h']]; r=d['R'][i,d['m']]
    return np.column_stack((t.reshape(n,9),r.reshape(n,6),d['u'][:,1:3]))


def episode(d,P,learner,intervention=None,seed=0,archive_policy=False):
    i=np.arange(len(P)); m,h=d['m'],d['h']; F=feedback(d); ft=(F[:,2]>=0).astype(int)+(F[:,4]>=0)
    S,D=d['T'][i,m],d['R'][i,m]
    if learner is None:
        prob=np.eye(4)[h].copy(); prob[d['frame']=='drop']=.25
        core=score(prob,S,D,S,D,h,d['u'],archive_policy); st=np.full((len(P),8),np.nan); audit=None; fin={}
    else:
        T,R,(st,audit)=model_trace(learner,P,d,intervention,seed)
        core=score(P,T,R,S,D,h,d['u'],archive_policy); fin=learner.diagnostics() if hasattr(learner,'diagnostics') else {}
    if archive_policy: core,policy=core
    rows=np.column_stack((core,ft,st)).astype(np.float32)
    return (rows,audit,fin,policy) if archive_policy else (rows,audit,fin)


def evidence_window(feedback,n):
    # End at the first event that reaches the budget (exclude it if feedback jumps past it).
    # Reward at that event is measured before those feedback items enter the learner.
    q=np.cumsum(feedback)
    i=int(np.searchsorted(q,n,side='left'))
    return min(len(q), max(1,i+int(i<len(q) and q[i]==n)))


def summarize(arr,target,affected):
    right=len(arr)-target; after=arr[target:]; early=after[:48]; mid=after[48:144]; mask=affected[target:target+48]
    limit=right; hit=False
    for j in range(right-23):
        if after[j:j+24,1].mean()<=.10:
            limit=j+24; hit=True; break
    def avg(a): return float(a.mean()) if len(a) else None
    episode_regret=arr[:,1].sum(dtype=float)
    def diag(a):
        x=a[np.isfinite(a)]; return avg(x)
    received=np.flatnonzero(after[:,5]>0)
    unupdated=1+int(received[0]) if len(received) else len(after)
    out=dict(first_reward=float(after[0,0]),first_regret=float(after[0,1]),
           no_new_feedback_reward=avg(after[:unupdated,0]),no_new_feedback_count=unupdated,
           early_reward=avg(early[:,0]),early_regret=avg(early[:,1]),early_total_regret=float(early[:,1].sum(dtype=float)),
           mid_reward=avg(mid[:,0]),mid_regret=avg(mid[:,1]),reward=avg(arr[:,0]),realized_reward=float(arr[:,2].sum()),
           total_regret=float(episode_regret),post_target_regret=float(after[:,1].sum(dtype=float)),
           recovery_opportunities=limit,recovery_feedback=int(after[:limit,5].sum()),recovered=hit,
           unaffected_early=avg(early[~mask,0]),affected_early=avg(early[mask,0]),
           retrieve_T_early=diag(early[:,6]),retrieve_R_early=diag(early[:,7]),
           correct_T_early=diag(early[:,8]),correct_R_early=diag(early[:,9]),
           prior_T_early=diag(early[:,12]),prior_R_early=diag(early[:,13]))
    for lo,hi in ((0,16),(16,32),(32,64),(64,96),(96,144),(144,None)):
        out[f'regret_curve_{lo}_{hi}']=avg(after[lo:hi,1])
    for n in (16,32,64):
        e=evidence_window(after[:,5],n)
        out[f'reward_through_{n}_items']=avg(after[:e,0])
    for kind,j in [('T',8),('R',9)]:
        # Diagnostic capped run length of initially incorrect *retrieved* predictions.
        z=after[:,j]; xx=np.flatnonzero(z!=0)
        out[f'first_incorrect_{kind}_duration']=int(xx[0]) if len(xx) else len(z)
    return out
