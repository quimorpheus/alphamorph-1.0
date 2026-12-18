"""One fixed panel per split. Store individual step records, never overwrite a run."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import time
import numpy as np
import shiftx as s

ROOT = Path(__file__).resolve().parent
HOLDOUT = 'holdout-v2'
OPENED = f'{HOLDOUT}.opened.json'


def timeline(arr):
    clock = arr[:,-1]
    p = np.flatnonzero(clock == 0)
    if len(p) != 3 or p[0] != 0:
        raise ValueError('bad timeline boundaries')
    sizes = np.diff(np.r_[p,len(clock)])
    if not (150 <= sizes[0] <= 210 and 150 <= sizes[1] <= 210 and sizes[2] == 125):
        raise ValueError('bad timeline segment lengths')
    if not np.array_equal(clock, np.concatenate([np.arange(k) for k in sizes])):
        raise ValueError('bad timeline within segment')
    return p


def summarize(i, scenario, arm, arr):
    p = timeline(arr)
    c = arr[:,2]
    early = c[p[1]:p[1]+24].mean()
    post = c[p[1]:p[2]]
    recover = len(post)
    for j in range(len(post)-23):
        if post[j:j+24].mean() >= .85:
            recover = j+24
            break
    post_rows = arr[p[1]:p[1]+24]
    m0, m1 = (post_rows[post_rows[:,3]==j] for j in range(2))
    def factor(m, j):
        return float(m[:,j].mean()) if len(m) else float('nan')
    return dict(seed=i,scenario=scenario,arm=arm,pre=float(c[p[1]-24:p[1]].mean()),
        early=float(early),mid=float(c[p[1]+24:p[1]+72].mean()),late=float(c[p[2]-48:p[2]].mean()),
        return_early=float(c[p[2]:p[2]+24].mean()),recovery=recover,cumulative_reward=int(arr[:,0].sum()),
        cumulative_regret=float(arr[:,1].sum()),dyn_post0=factor(m0,7),dyn_post1=factor(m1,7),
        rew_post0=factor(m0,8),rew_post1=factor(m1,8),dyn_alarms=int(arr[:,9].sum()),rew_alarms=int(arr[:,10].sum()))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def authorize(n, out, scenarios):
    config = json.loads((ROOT/'frozen.json').read_text())
    if out.resolve() != ROOT/HOLDOUT:
        raise SystemExit('holdout output has a fixed one-run path')
    if n != config['n'] or list(s.ARMS) != config['arms'] or list(scenarios) != config['scenarios']:
        raise SystemExit('frozen configuration mismatch')
    if set(config['sources']) != {'shiftx.py','run.py','test_shiftx.py','analyze.py','PROTOCOL.md'}:
        raise SystemExit('incomplete source manifest')
    for f,h in config['sources'].items():
        if sha(ROOT/f) != h:
            raise SystemExit(f'frozen source mismatch: {f}')
    freeze_sha = sha(ROOT/'frozen.json')
    approval = json.loads((ROOT/'approval.json').read_text())
    if approval.get('verdict') != 'APPROVE' or approval.get('frozen_sha') != freeze_sha:
        raise SystemExit('independent review does not approve this freeze')
    qa = ROOT/'QA.md'
    if (approval.get('qa_sha') != sha(qa)
            or qa.read_text().split('\n',1)[0] != f'APPROVE {freeze_sha}'):
        raise SystemExit('review record does not explicitly approve this freeze')
    return config


def opening_record():
    return dict(frozen_sha=sha(ROOT/'frozen.json'),qa_sha=sha(ROOT/'QA.md'),path=HOLDOUT)


def mark_opening():
    # Exclusive and independent of the output directory. Failure after this point burns the run.
    with (ROOT/OPENED).open('x') as f:
        json.dump(opening_record(),f,indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(ROOT,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(split, n, out):
    held = split == 'holdout'
    scenarios = s.SCENARIOS if held else tuple(x for x in s.SCENARIOS if x != 'held')
    config = authorize(n,out,scenarios) if held else None
    if held and out.exists():
        raise FileExistsError(out)
    if held:
        mark_opening()
    out.mkdir(parents=False, exist_ok=False)
    t0, c0 = time.monotonic(), time.process_time()
    summary_path = out/'units.csv'
    fields = ['seed','scenario','arm','pre','early','mid','late','return_early','recovery','cumulative_reward',
              'cumulative_regret','dyn_post0','dyn_post1','rew_post0','rew_post1','dyn_alarms','rew_alarms']
    train = {}
    with summary_path.open('x') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for i in range(n):
            # Independent block = independently trained weights AND evaluation RNG streams.
            seeds = [s.key(HOLDOUT if held else split,i*100+j) for j in range(len(s.SCENARIOS)+1)]
            raw = {}
            fits = {}
            for arm in s.ARMS:
                source = s.source_arm(arm)
                if source is None:
                    continue
                if source not in fits:
                    ct = time.process_time()
                    fits[source] = s.fit(seeds[0],source)
                    train[f'{i}/{source}'] = fits[source]['diagnostics'] | {'cpu_s':time.process_time()-ct,
                                    'params':fits[source]['params'], 'steps':fits[source]['steps']}
            for scenario in scenarios:
                for arm in s.ARMS:
                    source = s.source_arm(arm)
                    arr = s.episode(seeds[1+s.SCENARIOS.index(scenario)],scenario,arm,fits.get(source))
                    raw[f'{scenario}__{arm}'] = arr
                    writer.writerow(summarize(i,scenario,arm,arr))
            np.savez_compressed(out/f'block_{i:03}.npz',**raw)
            f.flush()
    (out/'training.json').write_text(json.dumps(train,sort_keys=True,indent=2)+'\n')
    expected_files = ['units.csv','training.json'] + [f'block_{i:03}.npz' for i in range(n)]
    meta = dict(files={f:sha(out/f) for f in expected_files}, split=split, n=n, scenarios=scenarios, arms=s.ARMS, columns=s.COLUMNS, rows=n*len(scenarios)*len(s.ARMS),
                process_cpu_s=time.process_time()-c0, wall_s=time.monotonic()-t0,
                frozen_sha=hashlib.sha256((ROOT/'frozen.json').read_bytes()).hexdigest() if config else None,
                numpy=np.__version__)
    (out/'complete.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps({k:v for k,v in meta.items() if k != 'files'}))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('split', choices=['development','calibration','holdout'])
    p.add_argument('n',type=int)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.n < 2 or a.n > 128:
        p.error('requires 2 <= n <= 128')
    run(a.split,a.n,a.out)
