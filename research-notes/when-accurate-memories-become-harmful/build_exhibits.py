#!/usr/bin/env python3
"""Validate byte-pinned aggregate exhibits and render tables, not new results."""
import argparse
import csv
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
E = ROOT/'evidence'

def load(p):
    return json.loads(p.read_bytes(), parse_float=D)

def fmt(v, places=2):
    v = v*100
    return format(v, f'+.{places}f') if v else f'{0:+.{places}f}'

def derive():
    m=load(E/'MANIFEST.json')
    rows=[]
    for sid, study in m['studies'].items():
        for name, info in study['aggregate_copies'].items():
            assert sha256((E/sid/name).read_bytes()).hexdigest()==info['sha256'], (sid,name)
        for name, digest in study['code_files'].items():
            assert sha256((ROOT/'code'/sid/name).read_bytes()).hexdigest()==digest, (sid,name)
        a=load(E/sid/'analysis.json')
        if sid=='01':
            frozen=[('aligned',dict(q, arm='cross', margin=q['threshold'])) for q in a['primary']]
        else:
            frozen=[(g,q) for g, items in a['primary'].items() for q in items]
        assert len(frozen)==study['frozen_contrasts']
        bands={'01':'12 adjusted','02':'9 adjusted','03':'12 adjusted','04':'12 base adjusted'}
        for g,q in frozen:
            rows.append(dict(study=sid,kind='Frozen',group=g,interval='4 memory adjusted' if sid=='04' and g=='memory' else bands[sid],**{k:q[k] for k in ('scenario','metric','arm','comparator','margin','delta','lo','hi','passes','rules_out')}))
        if sid in ('02','03','04'):
            for q in a['exploratory']:
                rows.append(dict(study=sid,kind='Exploratory',group='descriptive contrast',interval='95% pointwise',**{k:q[k] for k in ('scenario','metric','arm','comparator','delta','lo','hi')},margin='',passes='',rules_out=''))
    assert sum(q['kind']=='Frozen' for q in rows)==49
    assert sum(q['kind']=='Exploratory' for q in rows)==54
    assert all(q['lo']<=q['hi'] for q in rows)
    for q in rows:
        if q['kind']=='Frozen':
            assert q['passes']==(q['lo']>q['margin']) and q['rules_out']==(q['hi']<q['margin'])
    return m, rows

def select(rows, sid, scenario, metric, arm, comparator, kind='Frozen'):
    q,=[q for q in rows if (q['study'],q['scenario'],q['metric'],q['arm'],q['comparator'],q['kind'])==(sid,scenario,metric,arm,comparator,kind)]
    return q

def build(check=False):
    m,rows=derive()
    cumulative=select(rows,'04','mixed','reward','gate','a3_exact')
    exact=select(rows,'04','exact','early_reward','memory_sham','memory_content','Exploratory')
    false=select(rows,'04','false_familiar','early_reward','memory_sham','memory_content','Exploratory')
    assert cumulative['hi']==D('0.00015268136880227965') and fmt(cumulative['hi'])=='+0.02'
    assert [fmt(exact[k]) for k in ('delta','lo','hi')]==['+5.39','+4.57','+6.22']
    assert [fmt(false[k]) for k in ('delta','lo','hi')]==['-4.59','-5.31','-3.88']
    out=io.StringIO(newline='')
    csvw=csv.DictWriter(out,fieldnames=list(rows[0]), lineterminator='\n')
    csvw.writeheader(); csvw.writerows(rows)
    lines=['# Frozen outcomes and selected exploratory contrasts','','All differences are arm minus comparator. Display in percentage points (pp), rounded once from the archived proportion scale. Below, “Unresolved” means the interval crosses or touches the margin; “Ruled out” means the upper endpoint is below it. An improvement/non-inferiority rule is met only if the lower endpoint exceeds the margin. See [the report](TECHNICAL-REPORT.md) for estimands and [the exact-scale table](evidence/effects.csv) for unrounded entries. Study 01 exploratory contrasts are in its pinned [analysis](evidence/01/analysis.json).','','## Frozen tests']
    for sid in m['studies']:
        a=load(E/sid/'analysis.json'); v=a['verdict'] if sid=='01' else '; '.join(f'{k}: {val}' for k,val in a['verdicts'].items())
        lines += ['',f'### SHIFT-X {sid}','','**Verdicts:** '+v+'.','', '| Group | Condition / metric | Arm − comparator | Estimate | Adjusted interval | Margin | Result |','|---|---|---|---:|---:|---:|---|']
        for q in rows:
            if q['study']!=sid or q['kind']!='Frozen': continue
            result='Met' if q['passes'] else 'Ruled out' if q['rules_out'] else 'Unresolved'
            places = 4 if sid=='02' and q['group'] in ('aligned','temporal') else 2
            lines.append(f"| {q['group']} | `{q['scenario']}` / `{q['metric']}` | `{q['arm']}` − `{q['comparator']}` | {fmt(q['delta'], places)} | [{fmt(q['lo'], places)}, {fmt(q['hi'], places)}] | {fmt(q['margin'])} | {result} |")
    lines += ['','## Exploratory content perturbation (SHIFT-X 04)','','Arm = `memory_sham`, comparator = `memory_content`. Early expected reward through opportunity 48, equal block weights, pointwise 95% paired intervals, not a promotion criterion or a memory-disabled comparison. All six archived scenarios are shown.','', '| Condition | Difference (pp) | Pointwise interval (pp) |','|---|---:|---:|']
    for q in rows:
        if q['study']=='04' and q['comparator']=='memory_content':
            lines.append(f"| `{q['scenario']}` | {fmt(q['delta'])} | [{fmt(q['lo'])}, {fmt(q['hi'])}] |")
    lines.extend(['','All 54 archived non-primary contrasts for 02–04 are in [the exact-scale CSV](evidence/effects.csv). The 144 separately archived SHIFT-X 01 exploratory contrasts are in [their own exact-scale table](evidence/01/exploratory.csv).'])
    extra=load(E/'01/analysis.json')['exploratory_paired']
    assert len(extra)==144
    e01=io.StringIO(newline='')
    export=csv.writer(e01,lineterminator='\n')
    export.writerow(('scenario','metric','contrast','estimate','lo','hi','interval'))
    for key,(delta,lo,hi) in extra.items():
        assert lo<=hi
        export.writerow((*key.split('/'),delta,lo,hi,'95% pointwise; exploratory'))
    outputs={E/'effects.csv':out.getvalue(), E/'01/exploratory.csv':e01.getvalue(), ROOT/'EFFECTS.md':'\n'.join(lines)+'\n'}
    for p,s in outputs.items():
        if check: assert p.read_bytes()==s.encode(), p.name
        else: p.write_bytes(s.encode())
    print('Archive checks passed; 49 frozen and 54 exploratory (02–04) rows. No raw-data access.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify byte-identical exhibits without writes')
    build(parser.parse_args().check)
