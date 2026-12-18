"""Procedurally keyed cue→route→successor→terminal-choice task.
Only the harness holds hidden cue signs, frame names, and structural laws.
"""
import hashlib
import numpy as np

M,H,A,K,B=3,4,3,3,2
TRAIN_FRAMES=('base','shear','quadratic','squash')
HELD_FRAMES=('sine','envelope')
SCENARIOS=('stable','observation','reward','transition','partial','combined','drift','return','held_sine','held_envelope','novel_joint','drop')
DEV_SCENARIOS=tuple(s for s in SCENARIOS if s not in ('held_sine','held_envelope','novel_joint'))


def key(split,i,stream):
    if split not in ('unit','development','development-v2','calibration','x02-confirm-v2'):
        raise ValueError(split)
    return int.from_bytes(hashlib.sha256(f'shift-x-02/{split}/{i}/{stream}'.encode()).digest()[:8],'big')


def raw_cues(h,rng):
    h=np.asarray(h)
    bits=np.stack((h//2,h%2),axis=-1)*2-1.
    raw=rng.uniform(-1,1,(*h.shape,2,4))
    raw[...,0]=bits+rng.uniform(-.24,.24,bits.shape)
    return raw.reshape((*h.shape,8))


def transform(frame,n,q):
    if frame=='base': return 0.,1.,0.
    if frame=='shear': return 1.35*n+.35*q,1.,0.
    if frame=='wide': return 1.75*n+.48*q,1.,0.
    if frame=='quadratic': return 1.28*(n*n-.3333)+.86*q,1.,0.
    if frame=='squash': return 1.18*n+.66*q,1.,.80
    if frame=='sine': return 1.45*np.sin(2.4*n)+.62*q,1.,.95
    if frame=='envelope': return 1.55*n*q+.77*q,1.+.62*n,.72
    raise ValueError(frame)


def render(raw,frame):
    x=np.array(raw,dtype=float,copy=True).reshape((*np.shape(raw)[:-1],2,4))
    if frame=='drop':
        x[...,0]=0.
    else:
        offset,scale,squash=transform(frame,x[...,1],x[...,2])
        z=x[...,0]*scale+offset
        x[...,0]=np.tanh(squash*z) if squash else z
    return x.reshape(np.shape(raw))


def reference_decode(obs,frame):
    if frame=='drop': raise ValueError('destroyed cues are not decodable')
    x=np.asarray(obs).reshape((*np.shape(obs)[:-1],2,4))
    offset,scale,squash=transform(frame,x[...,1],x[...,2])
    z=np.arctanh(x[...,0])/squash if squash else x[...,0]
    bits=(z-offset)/scale>0
    return 2*bits[...,0]+bits[...,1]


def sample_cat(p,u):
    return np.minimum(p.shape[-1]-1,(np.asarray(u)[...,None]>np.cumsum(p,axis=-1)).sum(axis=-1))


def instance(seed):
    g=np.random.default_rng(seed)
    # The true generator avoids an action-independent best route per mode and has no finite set of sign flips.
    perms=np.empty((M,H,A),dtype=int)
    for m in range(M):
        perms[m,:3]=np.stack([np.roll(np.arange(A),x) for x in g.permutation(A)])
        perms[m,:3]=g.permutation(A)[perms[m,:3]]
        perms[m,3]=g.permutation(A)
        perms[m]=perms[m,g.permutation(H)]
    probs=g.uniform(.76,.94,(M,H,A,1))
    T=np.eye(K)[perms]*probs+(1-np.eye(K)[perms])*(1-probs)/(K-1)
    high=g.integers(0,K,M)
    utility=g.uniform(.40,.66,(M,K))
    utility[np.arange(M),high]=g.uniform(.92,.98,M)
    bestb=np.stack([g.permutation([0,1,int(g.integers(2))]) for _ in range(M)])
    R=np.where(np.arange(B)==bestb[...,None],utility[...,None],g.uniform(.02,.24,(M,K,B)))
    # Replace route laws and reward preferences independently, with diverse category remappings.
    newperms=np.stack([np.stack([np.roll(row,int(g.integers(1,A))) if g.random()<.78 else row for row in mode]) for mode in perms])
    newprobs=g.uniform(.70,.93,(M,H,A,1))
    newT=np.eye(K)[newperms]*newprobs+(1-np.eye(K)[newperms])*(1-newprobs)/(K-1)
    n_high=(high+g.integers(1,K,M))%K
    n_util=g.uniform(.36,.64,(M,K)); n_util[np.arange(M),n_high]=g.uniform(.87,.98,M)
    n_best=(bestb+g.integers(0,2,(M,K)))%B
    newR=np.where(np.arange(B)==n_best[...,None],n_util[...,None],g.uniform(.04,.31,(M,K,B)))
    # Unseen transition form: stochastic blending followed by local route deterioration, not a permutation.
    noise=g.dirichlet([1.5,1.5,1.5],size=(M,H,A))
    novelT=.33*T+.67*noise
    novelR=np.clip(.15+.73*newR+g.normal(0,.09,R.shape),.03,.96)
    return dict(T=T,R=R,newT=newT,newR=newR,novelT=novelT,novelR=novelR,
                changed_mode=int(g.integers(M)),changed_action=int(g.integers(A)),changed_successor=int(g.integers(K)),
                frame=('wide','quadratic','squash')[g.integers(3)])


def regime(spec,s,phase,j):
    if s not in SCENARIOS: raise ValueError(s)
    T,R=spec['T'],spec['R']
    if phase==0 or s=='stable' or (s=='return' and phase==2): return 'base',T,R
    f='base'
    if s=='partial':
        T,R=T.copy(),R.copy()
        m,a,k=(spec[i] for i in ('changed_mode','changed_action','changed_successor'))
        T[m,:,a]=spec['newT'][m,:,a]
        R[m,k]=spec['newR'][m,k]
    if s in ('transition','combined','return'): T=spec['newT']
    if s in ('reward','combined'): R=spec['newR']
    if s=='drift':
        u=min(1.,(j+1)/185.) if phase==1 else 1.
        T=(1-u)*T+u*spec['newT']; R=(1-u)*R+u*spec['newR']
    if s in ('observation','combined'): f=spec['frame']
    if s=='held_sine': f='sine'
    if s=='held_envelope': f='envelope'
    if s=='novel_joint': f,T,R='sine',spec['novelT'],spec['novelR']
    if s=='drop': f='drop'
    return f,T,R


def corpus(spec,seed,n=4096):
    g=np.random.default_rng(seed)
    h=g.integers(H,size=n); m=g.integers(M,size=n); a=g.integers(A,size=n); b=g.integers(B,size=n)
    raw=raw_cues(h,g); x=render(raw,'base'); alt=x.copy()
    fs=g.integers(1,len(TRAIN_FRAMES),size=n)
    for i,f in enumerate(TRAIN_FRAMES[1:],1):
        sel=fs==i; alt[sel]=render(raw[sel],f)
    # h is the coincident canonical instructor's visibly decodable cue label, not a test input.
    h=reference_decode(x,'base')
    k=sample_cat(spec['T'][m,h,a],g.random(n)); r=(g.random(n)<spec['R'][m,k,b]).astype(int)
    nextx=np.zeros((n,8)); nextx[:,:3]=np.eye(K)[k]
    nextx+=g.uniform(-.10,.10,nextx.shape)
    nextalt=nextx+g.uniform(-.10,.10,nextx.shape)
    return dict(x=x,alt=alt,h=h,m=m,a=a,k=k,b=b,r=r,nextx=nextx,nextalt=nextalt)


def life(spec,seed,scenario):
    g=np.random.default_rng(seed)
    c1,c2=int(g.integers(146,175)),int(g.integers(190,221)); cuts=(0,c1,c1+c2,c1+c2+125)
    n=cuts[-1]
    h=g.integers(H,size=n); m=g.integers(M,size=n)
    raw=raw_cues(h,g); obs=raw.copy(); trans=np.empty((n,M,H,A,K)); rew=np.empty((n,M,K,B))
    frames=np.empty(n,dtype='U10')
    for phase in range(3):
        lo,hi=cuts[phase:phase+2]
        for i in range(lo,hi):
            frames[i],trans[i],rew[i]=regime(spec,scenario,phase,i-lo)
    for f in set(frames): obs[frames==f]=render(raw[frames==f],f)
    a=g.integers(A,size=n); b=g.integers(B,size=n)
    k=sample_cat(trans[np.arange(n),m,h,a],g.random(n)); r=(g.random(n)<rew[np.arange(n),m,k,b]).astype(int)
    sy=g.random(n)>=.10; ry=g.random(n)>=.14
    # Instrumented logged route/terminal decisions are common to all arms. Scored decisions send no feedback.
    return dict(obs=obs,m=m,h=h,frame=frames,cuts=cuts,T=trans,R=rew,a=a,b=b,k=k,r=r,sy=sy,ry=ry,
                u=g.random((n,4)),unchanged=(m!=spec['changed_mode']) if scenario=='partial' else np.zeros(n,dtype=bool))


def plan(p,T,R):
    return np.asarray(p) @ (T @ R.max(axis=-1)), np.argmax(R,axis=-1)


def route(p,T,R):
    return int(np.argmax(plan(p,T,R)[0]))


def value(Th,R,a,terminal):
    return float(Th[a] @ R[np.arange(K),terminal])


def reference_panel(n):
    out=np.zeros(5)
    for i in range(n):
        s=instance(key('unit',i,'necessity')); T,R=s['T'],s['R']
        for m in range(M):
            best_b=R[m].argmax(axis=-1)
            q=T[m]@R[m].max(axis=-1)
            route_constant=int(np.argmax(q.mean(0)))
            for h in range(H):
                # Give last-cue-only comparator the exact posterior and full law.
                a=int(np.argmax(q[[h%2,h%2+2]].mean(0)))
                # Strong no-successor comparator may jointly choose an optimal route and terminal action for known h.
                no_successor=(T[m,h]@R[m]).max()
                out[:4]+=q[h].max(),q[h,a],q[h,route_constant],no_successor
                # If only the changed mode has been relearned perfectly, global reset still loses all intact modes.
                if m!=s['changed_mode']:
                    out[4]+=q[h].max()-np.mean(T[m,h]@R[m],axis=(0,1))
    return dict(zip(('history','last_cue','myopic','no_successor','exact_partial_global_cost'),out/(n*M*H)))
