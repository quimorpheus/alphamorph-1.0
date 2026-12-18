"""Paired block inference; independent unit is retraining + keyed test episodes."""
import argparse
import csv
import itertools
import json
from pathlib import Path
from statistics import NormalDist
import numpy as np
import shiftx as s
from run import summarize, sha, authorize, opening_record, OPENED, HOLDOUT

ROOT = Path(__file__).resolve().parent
BOOT = 20000
FIELDS = ('pre','early','mid','late','return_early','recovery','cumulative_reward','cumulative_regret',
          'dyn_post0','dyn_post1','rew_post0','rew_post1','dyn_alarms','rew_alarms')
BETWEEN = ('same','time','full','shuffle','half','random','adaptive','selective','reset','augment_noanchor','cross_noanchor')


def contrasts(conventional):
    return [(b,sc,m,d) for b in ('augment',conventional)
            for sc,m,d in [('perception','early',.03),('perception','early_minus_pre',.03),
                           ('reward','early',-.03),('reward','mid',-.03),
                           ('dynamics','early',-.03),('dynamics','mid',-.03)]]


def load(path):
    meta = json.loads((path/'complete.json').read_text())
    n = meta['n']
    arms, scenarios = meta['arms'],meta['scenarios']
    if len(arms) != len(set(arms)) or len(scenarios) != len(set(scenarios)) or meta['columns'] != list(s.COLUMNS):
        raise ValueError('bad schema')
    if meta['split'] not in ('holdout','calibration','development'):
        raise ValueError('unrecognized split')
    if path.resolve() == ROOT/HOLDOUT and meta['split'] != 'holdout':
        raise ValueError('canonical holdout directory has wrong split')
    if meta['split'] == 'holdout':
        cfg = authorize(n,path,scenarios)
        if json.loads((ROOT/OPENED).read_text()) != opening_record():
            raise ValueError('opening marker does not bind to reviewed freeze')
        if any(meta[q] != cfg[q] for q in ('n','arms','scenarios')) or meta['frozen_sha'] != sha(ROOT/'frozen.json'):
            raise ValueError('holdout does not match frozen protocol')
    files = {'units.csv','training.json'} | {f'block_{i:03}.npz' for i in range(n)}
    if set(meta['files']) != files or any(sha(path/f) != meta['files'][f] for f in files):
        raise ValueError('incomplete or corrupted raw files')
    with (path/'units.csv').open() as f:
        csv_rows = list(csv.DictReader(f))
    lookup = {(int(r['seed']),r['scenario'],r['arm']):r for r in csv_rows}
    expected = set(itertools.product(range(n),scenarios,arms))
    if set(lookup) != expected or len(csv_rows) != len(expected) or meta['rows'] != len(expected):
        raise ValueError('duplicate or missing units')
    records = {}
    for i in range(n):
        with np.load(path/f'block_{i:03}.npz',allow_pickle=False) as archive:
            if set(archive.files) != {f'{c}__{a}' for c,a in itertools.product(scenarios,arms)}:
                raise ValueError(f'wrong raw arm membership: {i}')
            for sc in scenarios:
                shared = None
                for a in arms:
                    arr = archive[f'{sc}__{a}']
                    if arr.ndim != 2 or arr.shape[1] != len(s.COLUMNS) or not np.isin(arr[:,0],[-1,1]).all() or not np.isin(arr[:,2:5],[0,1]).all():
                        raise ValueError('bad raw values')
                    if not np.allclose(arr[:,1],(1-arr[:,2])*(2*s.DY*s.RW),rtol=0,atol=1e-12):
                        raise ValueError('regret complement invalid')
                    if a == 'oracle' and (arr[:,2]!=1).any():
                        raise ValueError('full-information oracle did not solve')
                    if shared is None:
                        shared = arr[:,[3,4,-1]].copy()
                    if not np.array_equal(shared,arr[:,[3,4,-1]]):
                        raise ValueError('exogenous pairing broken')
                    raw_summary = summarize(i,sc,a,arr)
                    u = lookup[i,sc,a]
                    if not np.allclose([raw_summary[k] for k in FIELDS],[float(u[k]) for k in FIELDS],rtol=0,atol=1e-12,equal_nan=True):
                        raise ValueError('derived summary does not match raw records')
                    records[i,sc,a] = raw_summary
    training = json.loads((path/'training.json').read_text())
    if set(training) != {f'{i}/{a}' for i in range(n) for a in {s.source_arm(b) for b in arms}-{None}}:
        raise ValueError('training manifest mismatch')
    return meta,records,training


def verdict(items):
    if all(x['passes'] for x in items):
        return 'Supported'
    if all(x['passes'] for x in items[:6]):
        return 'Partially supported'
    if any(x['rules_out'] for x in items):
        return 'Unsupported'
    return 'Inconclusive'


def mean_or_none(values):
    v = np.asarray(values,dtype=float)
    return float(v[np.isfinite(v)].mean()) if np.isfinite(v).any() else None


def analyze(path, conventional):
    meta,r,t = load(path)
    n = meta['n']
    if meta['split'] == 'holdout' and conventional != json.loads((ROOT/'frozen.json').read_text())['conventional']:
        raise ValueError('holdout comparator is frozen')
    def v(arm,sc,metric):
        if metric == 'early_minus_pre':
            return v(arm,sc,'early')-v(arm,sc,'pre')
        return np.array([r[i,sc,arm][metric] for i in range(n)])
    out = {'meta':{k:v for k,v in meta.items() if k != 'files'}, 'conventional':conventional}
    if meta['split'] == 'development':
        out['development_baseline_scores'] = {a:float(np.mean([v(a,c,m).mean() for c,m in
            [('perception','early'),('reward','mid'),('dynamics','mid')]])) for a in ('linear',*s.MOMENTS)}
    rng = np.random.default_rng(s.key('unit',64291))
    boot = rng.integers(0,n,(BOOT,n))
    families = contrasts(conventional)
    inner = .05/(2*len(families))
    primary = []
    for a,c,m,d in families:
        delta = v('cross',c,m)-v(a,c,m)
        q = np.quantile(delta[boot].mean(axis=1),[inner,1-inner])
        sd = float(delta.std(ddof=1))
        primary.append(dict(comparator=a,scenario=c,metric=m,threshold=d,delta=float(delta.mean()),
                            lo=float(q[0]),hi=float(q[1]),sd=sd,passes=bool(q[0]>d),rules_out=bool(q[1]<d),
                            planning_allowance_n96=float(sd*(NormalDist().inv_cdf(1-inner)+NormalDist().inv_cdf(.8))/np.sqrt(96))))
    out['primary'] = primary
    if meta['split'] == 'holdout':
        # Gates do not assume the aligned arm works. They qualify the task and execution.
        valid = (.44 <= v('blind','drop','early').mean() <= .56
                 and v('augment','stable','pre').mean() >= .80)
        out['collapsed_cross_fits'] = sum(t[f'{i}/cross']['rank']<=1.01 or t[f'{i}/cross']['var']<=1e-4 for i in range(n))
        out['valid'] = bool(valid)
        out['verdict'] = verdict(primary) if valid else 'Inconclusive'
    out['means'] = {c:{a:{m:mean_or_none(v(a,c,m)) for m in FIELDS} for a in meta['arms']} for c in meta['scenarios']}
    out['fit_diagnostics'] = {a:{k:mean_or_none([t[f'{i}/{a}'][k] for i in range(n)]) for k in
        ('rank','var','pair_mse','probe_base','probe_shear','cpu_s','params','steps')} for a in sorted({s.source_arm(b) for b in meta['arms']}-{None})}
    # Exploratory effect estimates, not part of the six-decision family.
    diag = {}
    for c in meta['scenarios']:
        m = 'mid' if c in ('reward','dynamics') else 'early'
        pairs = [('cross',a) for a in ('augment',conventional,*BETWEEN)]
        pairs += [('full','time'),('cross_noanchor','augment_noanchor'),('selective','reset')]
        if c == 'return':
            m = 'return_early'
        for a,b in pairs:
            ds = v(a,c,m)-v(b,c,m)
            q = np.quantile(ds[boot].mean(axis=1),[.025,.975])
            diag[f'{c}/{m}/{a}-{b}'] = [float(ds.mean()),float(q[0]),float(q[1])]
    out['exploratory_paired'] = diag
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('run',type=Path)
    ap.add_argument('conventional',choices=['linear',*s.MOMENTS])
    ap.add_argument('output',type=Path)
    args = ap.parse_args()
    out = analyze(args.run,args.conventional)
    with args.output.open('x') as out_file:
        json.dump(out,out_file,allow_nan=False,indent=2)
        out_file.write('\n')
    print(json.dumps({k:out[k] for k in ('verdict','primary','development_baseline_scores') if k in out}))
