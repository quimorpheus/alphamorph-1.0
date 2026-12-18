"""One fixed-panel runner: no adaptation rule receives world labels or timing."""
import argparse
import hashlib
import json
import math
import shutil
from pathlib import Path
import os
import time
import numpy as np
import harness03 as h
from sx02 import rep, adapt

ROOT=Path(__file__).resolve().parent
HOLDOUT='sx04-confirm-v1'
OPENED=ROOT/(HOLDOUT+'.opened.json')
LOCK_FD=9
ANALYSIS_WALL=180
CPU=3
PREDECESSORS={'shift-x-01/holdout-v2':'withheld (unpublished private record)',
              'shift-x-02/x02-confirm-v2':'withheld (unpublished private record)',
              'shift-x-03/confirm-v3':'withheld (unpublished private record)'}
PREVIOUS_LEDGER_DIGESTS={'shift-x-01':'withheld (unpublished private record)',
                         'shift-x-02':'withheld (unpublished private record)',
                         'shift-x-03':'withheld (unpublished private record)'}
REFS=('a3_exact','multi','ema_tuned','fixed','share','legacy_bank','legacy_bank_multi','legacy_hmm')
DEV_ARMS=('a3_exact','multi','legacy_bank','legacy_bank_multi','legacy_hmm','share_matched','oracle',
          'ema_008','ema_012','ema_024','ema_036','fixed_25','fixed_50','fixed_75','share_04','share_10','share_22',
          'gate_08','gate_14','gate_22')
ARM_LIST=(*REFS,'share_matched','legacy_no_store','gate','gate_memory','memory_sham','memory_erase','memory_content','oracle')
SOURCES=('run04.py','analyze04.py','world04.py','arb04.py','harness03.py','memory03.py','world03.py','audit04.py',
         'test_arb04.py','test_world04.py','test_study04.py','sx02/adapt.py','sx02/rep.py','sx02/world.py','PROTOCOL.md','run-on-vps.sh','run-dev-vps.sh','AUDIT.md','verify04.py',
         'selection.json','calibration/development-complete.json','calibration/calibration-complete.json','calibration/calibration-analysis.json')
LESIONS={'memory_sham':'sham','memory_erase':'erase','memory_content':'content'}
COLS=h.COLUMNS


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def approved(n):
    p=ROOT/'frozen.json'; f=json.loads(p.read_text()); q=ROOT/'QA.md'; s=sha(p)
    import world04 as w
    if f['n']!=n or f['namespace']!=HOLDOUT or f['arms']!=list(ARM_LIST) or f['scenarios']!=list(w.SCENARIOS):
        raise ValueError('frozen dimensions mismatch')
    if set(f['sources'])!=set(SOURCES) or any(sha(ROOT/k)!=v for k,v in f['sources'].items()):
        raise ValueError('frozen source digest mismatch')
    if f['selection']!=json.loads((ROOT/'selection.json').read_text()):
        raise ValueError('frozen selection differs from development record')
    marker={'namespace':HOLDOUT,'frozen_sha':s,'qa_sha':sha(q)}
    if q.read_text().splitlines()[:1]!=[f'APPROVE {s}'] or json.loads((ROOT/'approval.json').read_text())!=dict(marker,verdict='APPROVE'):
        raise ValueError('review must explicitly approve this exact freeze')
    return f,marker


def live_helpers():
    p=ROOT/'accounting'
    return p/'cpu_ledger_run.py',p/'cpu_budget_guard.py'


def require_study_lock():
    try:
        lock=(ROOT/'study.lock').stat(); fd=os.fstat(LOCK_FD)
        info=Path(f'/proc/self/fdinfo/{LOCK_FD}').read_text().splitlines()
        if ((lock.st_dev,lock.st_ino)==(fd.st_dev,fd.st_ino)
                and any(line.startswith('lock:') and line.split()[2:5]==['FLOCK','ADVISORY','WRITE'] for line in info)):
            return
    except OSError: pass
    raise ValueError('guarded process must own the study lock on its inherited descriptor')


def archived_ledger(f):
    path=ROOT/'accounting/start-ledger.json'
    if not path.is_file() or sha(path)!=f['accounting']['ledger']:
        raise ValueError('archived starting accounting missing or mismatched')
    return path


def predecessor_usage(home):
    total=0.
    for prefix,h in PREVIOUS_LEDGER_DIGESTS.items():
        p=home/prefix/'cpu-ledger.json'
        if sha(p)!=h: raise ValueError('predecessor CPU ledger changed')
        total+=sum(row['cpu_s'] for row in json.loads(p.read_bytes())['runs'])
    # SX03 analyzer ran outside its guard under a separately timed ceiling.
    time=dict(x.split() for x in (home/'shift-x-03/confirm-analysis.time').read_text().splitlines())
    return (total+float(time['user'])+float(time['sys']))/3600

def preflight(ledger_helper, cpu_guard, *, active=False):
    f=json.loads((ROOT/'frozen.json').read_text()); approved(f['n']); ledger=ROOT/'cpu-ledger.json'
    require_study_lock()
    archived_ledger(f)
    if shutil.disk_usage(ROOT).free < 4000*1024**2: raise ValueError('insufficient free disk')
    for path,digest in PREDECESSORS.items():
        if sha(Path.home()/path/'complete.json')!=digest: raise ValueError('predecessor manifest mismatch')
    if not math.isclose(predecessor_usage(Path.home()), f['predecessor_cpu_hours'], rel_tol=0, abs_tol=1e-9):
        raise ValueError('frozen predecessor budget mismatch')
    expected={'ledger':sha(ledger),'ledger_helper':sha(ledger_helper),'cpu_guard':sha(cpu_guard)}
    if expected!=f['accounting']: raise ValueError('ledger or guard digest mismatch')
    r=json.loads(ledger.read_text())['runs']; j=len(r); prefix=f'cpu-ledger.json.run{j}.json'
    dest=[HOLDOUT,OPENED.name,'confirm-analysis.json','confirm-analysis.time','cpu-ledger.json.tmp',prefix+'.final']
    if not active: dest.extend((prefix,prefix+'.tmp'))
    if any((ROOT/d).exists() or (ROOT/d).is_symlink() for d in dest): raise FileExistsError('confirmation destination occupied')
    cap=float(f['working_cpu_hours']); wall=f['wall_seconds']; prior=sum(row['cpu_s'] for row in r)
    if any(not (row['status']==('COMPLETED' if row['rc']==0 else f"FAILED_rc{row['rc']}") and math.isfinite(row['cpu_s']) and row['cpu_s']>0) for row in r):
        raise ValueError('invalid starting accounting')
    if not 0<cap<=4 or not 0<=f['predecessor_cpu_hours']<=12-cap or not isinstance(wall,int) or wall<=0 or wall+prior+ANALYSIS_WALL+2>=3600*cap:
        raise ValueError('invalid allocation at frozen single-core wall ceiling')
    return f['n'],cap,wall,f['namespace']


def usage(file):
    return next(int(x.split()[1])/1e6 for x in file.read_text().splitlines() if x.split()[:1]==['usage_usec'])


def guarded_context(state, remaining):
    group=next(x[3:] for x in Path('/proc/self/cgroup').read_text().splitlines() if x.startswith('0::'))
    unit=Path(group).name
    if os.sched_getaffinity(0)!={CPU} or not unit.startswith('cpuguard-') or not unit.endswith('.scope'):
        raise ValueError('expected affined CPU guard scope')
    t=time.monotonic()+3
    while not state.exists() and time.monotonic()<t: time.sleep(.05)
    st=json.loads(state.read_text())
    live=usage(Path('/sys/fs/cgroup')/group.lstrip('/')/'cpu.stat')
    if (st['unit']!=unit or st['status']!='running' or st['terminated'] or abs(st['limit_cpu_s']-remaining)>.01
            or not 0<st['cpu_s']<=live+.001 or live>=remaining):
        raise ValueError('active CPU accounting does not match frozen launch')
    return unit


def preopen(n):
    f,marker=approved(n)
    preflight(*live_helpers(),active=True)
    r=json.loads((ROOT/'cpu-ledger.json').read_text())['runs']
    st=ROOT/f'cpu-ledger.json.run{len(r)}.json'
    unit=guarded_context(st,f['working_cpu_hours']*3600-sum(x['cpu_s'] for x in r))
    import resource
    ceiling=f['wall_seconds']
    resource.setrlimit(resource.RLIMIT_CPU,(ceiling,ceiling+1))
    return f,dict(marker,unit=unit)


def final_accounting(state,entry,namespace,process_cpu,unit=None):
    try:
        st=json.loads(state.read_text()); total=usage(state.with_suffix('.json.final'))
        billed=entry['cpu_s']
        valid=(entry['label']==namespace and entry['rc']==0 and entry['status']==st['status']=='COMPLETED'
               and not st['terminated'] and (unit is None or st['unit']==unit)
               and math.isfinite(billed) and math.isfinite(process_cpu) and 0<process_cpu<=billed
               and 0<total<st['limit_cpu_s'] and abs(billed-total)<=.002 and abs(billed-st['cpu_s'])<=.002)
        if valid: return billed
    except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError): pass
    raise ValueError('missing or inconsistent final CPU accounting')


def postflight(meta):
    f,_=approved(meta['n']); original=archived_ledger(f)
    old=json.loads(original.read_text()); live=json.loads((ROOT/'cpu-ledger.json').read_text()); runs=old['runs']; j=len(runs)
    if (len(live['runs'])!=j+1 or live['runs'][:j]!=runs or float(live['total_cpu_hours'])!=f['working_cpu_hours']
            or not math.isfinite(meta['wall_s']) or not 0<meta['wall_s']<=f['wall_seconds']):
        raise ValueError('accounting history or wall bound mismatch')
    used=final_accounting(ROOT/f'cpu-ledger.json.run{j}.json',live['runs'][j],HOLDOUT,meta['cpu_s'],meta['opening']['unit'])
    prior=sum(r['cpu_s'] for r in runs)
    if prior+used+ANALYSIS_WALL+1>=3600*f['working_cpu_hours']: raise ValueError('accounting cap exceeded')
    return {'prior_cpu_s':prior,'guarded_cpu_s':used,'single_core_analysis_reserve_s':ANALYSIS_WALL}


def mark(opening):
    with OPENED.open('x') as out:
        json.dump(opening,out,sort_keys=True); out.write('\n'); out.flush(); os.fsync(out.fileno())
    fd=os.open(OPENED.parent,os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


class ExactReadout:
    """Count reference work without changing a single learner input or prediction."""
    def __init__(self, base):
        self.base=base
        self.forecasts=0
    def models(self,m): return self.base.models(m)
    def observe(self,m,p,a,k,b,r,alarm):
        if k is not None:
            if self.base.arm=='A3':
                self.forecasts+=len(self.base._t_runs[m][a].weights)+1
                if r is not None: self.forecasts+=len(self.base._r_runs[m][k].weights)+1
            # EMA uses no pre-update likelihood scoring; its updates are timed.
        self.base.observe(m,p,a,k,b,r,alarm)
    def diagnostics(self):
        from memory03 import _array_bytes
        sizes=18 if self.base.arm!='A3' else sum(len(q.weights) for g in (self.base._t_runs,self.base._r_runs) for mode in g for q in mode)
        return dict(forecasts=self.forecasts,hypotheses=sizes,bytes=_array_bytes(self.base),occupancy=0,evicted=0)


def build(arm,T,R,cfg):
    import memory03 as b
    from arb04 import Fusion
    if arm=='oracle': return None
    if arm=='a3_exact': return ExactReadout(adapt.Learner('A3',T,R))
    if arm=='multi': return b.Multi(T,R)
    if arm=='legacy_bank': return b.Bank(T,R,2)
    if arm=='legacy_bank_multi': return b.Bank(T,R,2,base='mix')
    if arm=='legacy_hmm': return b.Bank(T,R,2,variant='hmm')
    if arm=='legacy_no_store': return b.Bank(T,R,2,variant='no_store')
    if arm in ('ema_tuned','fixed','share'): arm=cfg[arm]
    if arm.startswith('ema_'): return ExactReadout(adapt.Learner('A4',T,R,int(arm[-3:])/16))
    if arm=='share_matched': return Fusion(T,R,kind='share',parameter=.10)
    if arm.startswith(('fixed_','share_','gate_')) and arm!='gate_memory':
        kind,num=arm.split('_'); return Fusion(T,R,kind=kind,parameter=int(num)/100)
    if arm in ('gate','gate_memory',*LESIONS):
        return Fusion(T,R,kind='gate',parameter=int(cfg['gate'].split('_')[1])/100,capacity=0 if arm=='gate' else 2)
    raise ValueError(arm)


def run(split,n,out):
    import world04 as w
    hold=split=='holdout'
    if hold:
        if out.resolve()!=ROOT/HOLDOUT or out.exists(): raise ValueError('wrong/existing holdout target')
        f,opening=preopen(n); cfg=f['selection']; mark(opening); ns=HOLDOUT
    else:
        if out.resolve()==ROOT/HOLDOUT: raise ValueError('reserved holdout target')
        ns=split; opening=None
        cfg=json.loads((ROOT/'selection.json').read_text()) if split.startswith('calibration') else None
    arms=DEV_ARMS if split=='development' else ARM_LIST
    sc=w.SCENARIOS if hold else w.DEV_SCENARIOS
    out.mkdir(exist_ok=False)
    c0,t0=time.process_time(),time.monotonic()
    for i in range(n):
        spec=w.instance(w.key(ns,i,'world')); c=h.prev.corpus(spec,w.key(ns,i,'corpus'))
        T,R=h.priors(c); fit=rep.fit(c,w.key(ns,i,'representation'),'R0')
        block={}; finals={}
        for s in sc:
            life_key='matched-return' if s in w.MATCHED else s
            d=w.life(spec,w.key(ns,i,'life/'+life_key),s); p=fit.encode(d['obs'])
            target=int(d['target']); mask=np.asarray(d['affected'],dtype=bool)
            if mask.shape!=(len(p),): raise ValueError('bad affected field')
            block[s+'__cuts']=np.asarray(d['cuts']); block[s+'__target']=np.array(target); block[s+'__affected']=mask
            block[s+'__logged']=h.feedback(d)
            block[s+'__score_inputs']=h.scoring_inputs(d)
            block[s+'__changed_mode']=np.array(-1 if d['changed_mode'] is None else d['changed_mode'],dtype=np.int8)
            # Hash the paired input stream without retaining hidden cue state in the policy trace.
            xp=np.ascontiguousarray(d['obs'])
            block[s+'__obs_sha']=np.array(hashlib.sha256(xp.tobytes()).hexdigest())
            for a in arms:
                c1=time.process_time(); L=build(a,T,R,cfg)
                r,lesion,diag,policy=h.episode(d,p,L,LESIONS.get(a),w.key(ns,i,'intervention/'+s),archive_policy=True)
                block[s+'__'+a]=r
                block[s+'__'+a+'_policy']=policy
                if lesion is not None: block[s+'__'+a+'__intervention']=lesion
                finals[s+'/'+a]=dict(diag,cpu_s=time.process_time()-c1)
        block['diagnostics']=np.array(json.dumps(finals,allow_nan=False))
        np.savez_compressed(out/f'block_{i:03}.npz',**block)
        if (i+1)%4==0: print('complete blocks:',i+1,flush=True)
    meta=dict(split=split,namespace=ns,opening=opening,n=n,scenarios=sc,arms=arms,selection=cfg,columns=COLS,numpy=np.__version__,
              cpu_s=time.process_time()-c0,wall_s=time.monotonic()-t0,
              files={f'block_{i:03}.npz':sha(out/f'block_{i:03}.npz') for i in range(n)})
    with (out/'complete.json').open('x') as f: json.dump(meta,f,indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in meta.items() if k!='files'}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('split',choices=['development','calibration','holdout']); p.add_argument('n',type=int); p.add_argument('out',type=Path); a=p.parse_args()
    if not 2<=a.n<=256: p.error('requires 2 <= n <= 256')
    run(a.split,a.n,a.out)
