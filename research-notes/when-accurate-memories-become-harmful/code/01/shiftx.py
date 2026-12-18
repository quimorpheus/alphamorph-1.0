"""SHIFT-X: matched minimal encoder/decision study; no AlphaMorph engine import."""
import hashlib
import numpy as np

D, H, K = 4, 12, 4
STEPS, BATCH = 360, 64
DY, RW = .88, .80
SCENARIOS = ('stable', 'perception', 'reward', 'dynamics', 'combined', 'partial', 'return', 'held', 'drop')
ARMS = ('augment', 'same', 'cross', 'time', 'full', 'shuffle', 'half', 'random',
        'adaptive', 'selective', 'reset', 'linear', 'moment08', 'moment16', 'moment30',
        'augment_noanchor', 'cross_noanchor', 'oracle', 'blind')
MOMENTS = {'moment08': .08, 'moment16': .16, 'moment30': .30}


def source_arm(arm):
    if arm in ('oracle', 'blind', *MOMENTS):
        return None
    if arm in ('adaptive', 'selective', 'reset', 'cross_noanchor'):
        return 'cross'
    return 'augment' if arm == 'augment_noanchor' else arm


COLUMNS = ('reward', 'regret', 'correct', 'mode', 'observed', 'dyn_mse', 'reward_mse',
           'dyn_score', 'reward_score', 'dyn_alarm', 'reward_alarm', 'step_from_switch')


def key(split, seed):
    if split not in ('unit', 'development', 'calibration', 'holdout-v2'):
        raise ValueError(split)
    return int.from_bytes(hashlib.sha256(f'shift-x-01/{split}/{seed}'.encode()).digest()[:8], 'big')


def view(x, frame, scale=None):
    out = np.array(x, dtype=float, copy=True)
    if frame == 'base':
        pass
    elif frame == 'drop':
        out[..., :2] = 0
    elif frame == 'shear':
        out[..., :2] += (1.25 if scale is None else scale) * out[..., 2:]
    elif frame == 'held':
        out[..., :2] = np.tanh((out[..., :2] + out[..., 2:] @ [[1.05, -.9], [.8, 1.05]]) * .8)
    else:
        raise ValueError(frame)
    return out


def outcome(s, a, d, w, ud, ur):
    y = a * d * s * np.where(ud < (1 + DY) / 2, 1, -1)
    return y, y * w * np.where(ur < (1 + RW) / 2, 1, -1)


def regime(scenario, phase):
    base = ('base', (1, 1), (1, 1))
    if phase == 0 or scenario == 'stable' or (scenario == 'return' and phase == 2):
        return base
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    frame = {'perception': 'shear', 'combined': 'shear', 'held': 'held', 'drop': 'drop'}.get(scenario, 'base')
    d = (-1, -1) if scenario in ('dynamics', 'return') else ((-1, 1) if scenario == 'partial' else (1, 1))
    w = (-1, -1) if scenario in ('reward', 'combined') else ((1, -1) if scenario == 'partial' else (1, 1))
    return frame, d, w


def init(rng):
    return rng.normal(0, .35, (D + 1, H)), rng.normal(0, .22, (H + 1, K))


def enc(x, E, F):
    h = np.tanh(x @ E[:-1] + E[-1])
    return h, np.tanh(h @ F[:-1] + F[-1])


def grad(x, h, z, F, dz):
    g = dz * (1 - z*z)
    v = (g @ F[:-1].T) * (1 - h*h)
    return np.vstack((x.T @ v, v.sum(0))), np.vstack((h.T @ g, g.sum(0)))


def fit_parameter_count():
    return (D+1)*H + (H+1)*K + 2*(K+1) + (K+1)*K + (K+1+3*K)*K


def fit(seed, arm):
    # Paired arms also see identical RNG draws when a loss is disabled.
    rng = np.random.default_rng(seed)
    E, F = init(rng)
    U, V = E.copy(), F.copy()
    xtx = np.broadcast_to(np.eye(D+1)*.25, (2,D+1,D+1)).copy()
    xty = np.zeros((2,D+1))
    W = rng.normal(0, .25, (2, K+1))
    P = rng.normal(0, .22, (K+1, K))
    T = rng.normal(0, .14, (K+1+3*K, K))
    pair_weight = .75 if arm in ('same', 'cross', 'full', 'shuffle', 'half') else 0.
    time_weight = .75 if arm in ('time', 'full') else 0.
    zs = np.ones((BATCH * 2, 1))
    idx = np.arange(BATCH * 2)
    for i in range(STEPS):
        s = 2*rng.integers(0, 2, (BATCH, 2))-1
        n = rng.normal(size=(BATCH, 2))
        x = np.concatenate((s, n), axis=1)
        scales = rng.uniform(.25, 1.0, (BATCH, 1))
        m = rng.integers(0, 2, BATCH)
        a = 2*rng.integers(0, 2, BATCH)-1
        y, _ = outcome(s[np.arange(BATCH), m], a, 1, 1, rng.random(BATCH), rng.random(BATCH))
        ns = s.copy()
        ns[np.arange(BATCH), m] = y
        nx = np.concatenate((ns, rng.normal(size=(BATCH, 2))), axis=1)
        x0 = np.concatenate((x, view(x, 'shear', scales)))
        n0 = np.concatenate((nx, view(nx, 'shear', scales)))
        mm = np.tile(m, 2)
        aa = np.tile(a, 2)
        yy = np.tile(a*y, 2)
        shuffled = rng.permutation(BATCH)
        pair_mask = rng.random(BATCH) < .5
        if arm == 'linear':
            b = np.hstack((x0, zs))
            for k in range(2):
                bx = b[mm == k]
                xtx[k] += bx.T @ bx
                xty[k] += bx.T @ yy[mm == k]
            continue
        h, z = enc(x0, E, F)
        zb = np.hstack((z, zs))
        _, zz = enc(x0, U, V)
        _, nz = enc(n0, U, V)
        opposite = (idx + BATCH) % (2 * BATCH)
        if arm == 'same':
            target = zz
        elif arm == 'shuffle':
            target = zz[np.concatenate((BATCH + shuffled, shuffled))]
        else:
            target = zz[opposite]
        # Half arm replaces missing correspondences with same-view targets;
        # same number of loss terms and optimizer steps.
        if arm == 'half':
            target = np.where(np.tile(pair_mask, 2)[:, None], target, zz)
        p = zb @ P
        factors = np.stack((aa, mm * 2 - 1, aa * (mm * 2 - 1)), axis=1)
        tb = np.hstack((zb, *(factors[:, j:j+1] * z for j in range(3))))
        t = tb @ T
        d = (np.sum(zb * W[mm], axis=1) - yy) / len(idx)
        dp = pair_weight * (p-target) / (len(idx)*K)
        dt = time_weight * (t-nz) / (len(idx)*K)
        dz = d[:, None] * W[mm, :-1] + dp @ P[:-1].T + dt @ T[:K].T
        for j in range(3):
            dz += (dt @ T[K+1+j*K:K+1+(j+1)*K].T) * factors[:, j:j+1]
        gE, gF = grad(x0, h, z, F, dz)
        for k in range(2):
            W[k] -= .16 * (d[mm == k] @ zb[mm == k])
        if arm != 'random':
            E -= .16 * gE
            F -= .16 * gF
        P -= .16 * zb.T @ dp
        T -= .16 * tb.T @ dt
        U += .03 * (E-U)
        V += .03 * (F-V)
    if arm == 'linear':
        W = np.stack([np.linalg.solve(xtx[k],xty[k]) for k in range(2)])
    return dict(E=E, F=F, W=W, steps=STEPS, params=2*(D+1) if arm == 'linear' else fit_parameter_count(),
                diagnostics=diagnostics(E, F, seed))


def diagnostics(E, F, seed):
    rng = np.random.default_rng(seed ^ 172341)
    s = 2*rng.integers(0,2,(1024,2))-1
    x = np.hstack((s,rng.normal(size=s.shape)))
    z = enc(x,E,F)[1]
    v = np.linalg.svd(z-z.mean(0),compute_uv=False)**2
    q = v / max(v.sum(),1e-12)
    rank = np.exp(-np.dot(q,np.log(np.maximum(q,1e-12)))) if v.sum() > 1e-12 else 0.
    coef = np.linalg.lstsq(np.c_[z[:512],np.ones(512)], s[:512], rcond=None)[0]
    alt = enc(view(x,'shear'),E,F)[1]
    def probe(f):
        return np.mean(np.sign(np.c_[f[512:],np.ones(512)]@coef)==s[512:])
    return dict(rank=float(rank), var=float(v.sum()/len(z)), pair_mse=float(np.mean((alt-z)**2)),
                probe_base=float(probe(z)), probe_shear=float(probe(alt)))


class Agent:
    def __init__(self, fit, arm):
        self.arm = arm
        self.noanchor = arm.endswith('_noanchor')
        self.moment = MOMENTS.get(arm, 0.)
        self.beta = np.zeros(2)
        self.cov, self.var = np.zeros(2), np.ones(2)
        self.b = np.full((2,2), .97)
        if not self.moment:
            self.E, self.F, self.W = (fit[k].copy() for k in ('E','F','W'))
        self.R = np.full(2, RW)
        self.det = np.zeros((2,2))
        self.alarm = np.zeros(2,dtype=int)

    def act(self, x, m, u):
        if self.moment:
            residual = float(x[m] - self.beta[m]*x[m+2])
            g = float(np.clip(residual, -1, 1))
            p = g * .8*(2*self.b[0,m]-1)
            a = (1 if u >= .03 else -1) * (1 if p*self.R[m] >= 0 else -1)
            return a, g, p
        z = x if self.arm == 'linear' else enc(x,self.E,self.F)[1]
        p = float(z @ self.W[m,:-1] + self.W[m,-1])
        a = (1 if u >= .03 else -1) * (1 if p*self.R[m] >= 0 else -1)
        return a, z, p

    def observe(self, x, m, a, z, p, y, r):
        self.alarm[:] = 0
        if self.moment:
            self.cov += self.moment*(x[:2]*x[2:]-self.cov)
            self.var += self.moment*(x[2:]**2-self.var)
            self.beta = self.cov / np.maximum(self.var,.2)
            self.b = .013 + .974*self.b
            if y is not None:
                # Approximate binary context filter; transition evidence shrinks when the decoded sign is uncertain.
                evidence = np.array([a*y*z*.8, r*y*.8])
                old = self.b[:,m]
                q = old*(1+evidence)
                self.b[:,m] = q/(q + (1-old)*(1-evidence))
            self.R = .8*(2*self.b[1]-1)
            return
        if self.noanchor:
            if r is not None:
                update = .055*(a*r-p)
                self.W[m,:-1] += update*z
                self.W[m,-1] += update
            return
        if y is None:
            return
        target = y*a
        old_w = self.W[m,:-1].copy()
        clipped = np.clip(p,-1.,1.)
        # Two-channel Page-style CUSUM on wrong-sign prediction frequencies.
        if self.arm in ('selective','reset'):
            increments = np.array([.50-target*np.sign(clipped), .50-r*y*np.sign(self.R[m])])
            self.det[:,m] = np.maximum(0,self.det[:,m]+increments)
            self.alarm[:] = (self.det[:,m] >= 6.)
            if self.alarm.any():
                if self.arm == 'reset':
                    self.W[:]=0; self.R[:]=0; self.det[:]=0
                    p=0
                else:
                    if self.alarm[0]:
                        self.W[m] *= -1; p *= -1
                    if self.alarm[1]:
                        self.R[m] *= -1
                    self.det[self.alarm.astype(bool),m]=0
        err = target - p
        eta = .055 if self.arm != 'linear' else .04
        self.W[m,:-1] += eta*err*z
        self.W[m,-1] += eta*err
        self.R[m] += .085 * (r*y-self.R[m])
        if self.arm == 'adaptive':
            h, zz = enc(x[None],self.E,self.F)
            ge,gf = grad(x[None],h,zz,self.F,-err*old_w[None])
            self.E -= .013*ge; self.F -= .013*gf


def episode(seed, scenario, arm, fit, missing=.15):
    rng = np.random.default_rng(seed)
    c1, c2 = rng.integers(150,211,size=2)
    end = int(c1+c2+125)
    s = 2*rng.integers(0,2,(end,2))-1
    x = np.hstack((s,rng.normal(size=(end,2))))
    m = rng.integers(0,2,end)
    ud, ur, uact, uf = rng.random((4,end))
    obs_noise = rng.normal(0,.09,size=(end,D))
    phases = [regime(scenario,i) for i in range(3)]
    obs = [view(x,f) + obs_noise for f,_,_ in phases]
    ag = None if arm in ('oracle','blind') else Agent(fit,arm)
    data = np.zeros((end,len(COLUMNS)))
    data[:,5:9] = np.nan
    for t in range(end):
        start = 0 if t < c1 else (c1 if t < c1+c2 else c1+c2)
        phase = 0 if start == 0 else (1 if start == c1 else 2)
        _, ds, ws = phases[phase]
        k = m[t]; d = ds[k]; w = ws[k]; sign = s[t,k]
        best = int(sign*d*w)
        if arm == 'oracle':
            a = best
        elif arm == 'blind':
            a = 1 if uact[t] >= .5 else -1
        else:
            assert ag is not None
            a,z,p = ag.act(obs[phase][t], k, uact[t])
        y,r = outcome(sign,a,d,w,ud[t],ur[t])
        revealed = uf[t] >= missing
        data[t,:5] = [r, (1-a*best)*DY*RW, int(a==best), k, int(revealed)]
        data[t,-1] = t - start
        if ag is not None:
            if not ag.noanchor:
                data[t,5:9] = [(np.clip(p,-1.,1.)-a*y)**2,(ag.R[k]-r*y)**2,
                               np.clip(p,-1.,1.)*sign*d, ag.R[k]*w]
            ag.observe(obs[phase][t], k, a, z, p, int(y) if revealed and not ag.noanchor else None,
                       int(r) if revealed else None)
            data[t,9:11] = ag.alarm
    return data
