#!/usr/bin/env python3
"""Draw static publication figures using aggregate evidence only; no dependencies."""
import argparse
import csv
from decimal import Decimal as D
from html import escape
from io import StringIO
from pathlib import Path
from build_exhibits import derive, select, load, fmt, ROOT

BLUE='#245778'; ORANGE='#a14d29'; INK='#142b36'; MUTED='#465c67'; GRID='#d4dee2'
WIDTH=1080

class SVG:
    def __init__(self,title,desc,height):
        self.parts=[f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}">', f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',f'<rect width="{WIDTH}" height="{height}" rx="12" fill="#fcfdfd"/>']
        self.label(32,46,title,28,INK,bold=True)
    def label(self,x,y,s,size=17,fill=INK,bold=False,anchor='start'):
        self.parts.append(f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" fill="{fill}" font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(s)}</text>')
    def line(self,x,y,x2,y2,c=GRID,w=1,dash=False):
        self.parts.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}"'+(' stroke-dasharray="6 5"' if dash else '')+'/>')
    def point(self,x,y,color,open_=False):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{"#fcfdfd" if open_ else color}" stroke="{color}" stroke-width="2"/>')
    def output(self): return '\n'.join(self.parts+['</svg>',''])

DATA=[]
def panel(svg, name, group, x, top, width, left, domain, ticks, entries, *, dash=False, precision=2):
    svg.label(x,top,group,19,INK,True)
    u=x+left; v=x+width-10
    low,high=domain
    def px(t): return round(u+(float(t)-low)*(v-u)/(high-low),3)
    bottom=top+len(entries)*59+13
    for t in ticks:
        svg.line(px(t),top+22,px(t),bottom, MUTED if t==0 else GRID, 1.65 if t==0 else 1)
        svg.label(px(t),bottom+23,f'{t:g}'.replace('-','−'),15,MUTED,anchor='middle')
    svg.line(u,bottom,v,bottom)
    for i,(label,q) in enumerate(entries):
        y=top+49+i*59
        col=ORANGE if q['kind']=='Exploratory' else BLUE
        delta,lo,hi=[q[k]*100 for k in ('delta','lo','hi')]
        svg.label(x,y-4,label,17,INK,True)
        svg.label(x,y+17,(f'{fmt(q["delta"],precision)} [{fmt(q["lo"],precision)}, {fmt(q["hi"],precision)}]').replace('-','−'),14,MUTED)
        assert all(low<=float(z)<=high for z in (delta,lo,hi))
        svg.line(px(lo),y,px(hi),y,col,3)
        for k in (lo,hi):svg.line(px(k),y-6,px(k),y+6,col,1.7)
        svg.point(px(delta),y,col,q['kind']=='Exploratory')
        if dash:
            margin=q['margin']*100
            svg.line(px(margin),y-18,px(margin),y+18,ORANGE,1.5,True)
        DATA.append([name,label,q['study'],q['kind'],q['scenario'],q['metric'],q['arm'],q['comparator'],delta,lo,hi,q['interval']])
    svg.label((u+v)/2,bottom+47,'Arm minus comparator (percentage points)',14,MUTED,anchor='middle')

def main(check=False):
    _, rows=derive()
    def q(*args):return select(rows,*args)
    figures={}
    s=SVG('01  ·  Auxiliary training diagnostic and frozen decisions','Successor-feature training loss of a trained auxiliary head versus an untrained head (neither read by the policy), and separate frozen behaviour comparisons against augmentation.',353)
    s.label(32,78,'SHIFT-X 02 · Training diagnostic and frozen decisions',17,MUTED)
    s.label(32,111,'Successor-feature prediction loss',19,INK,True)
    s.label(32,136,'Descriptive training diagnostic; lower is better',15,MUTED)
    rep=load(ROOT/'evidence/02/analysis.json')['representation']
    for i,(arm,lab) in enumerate([('R0','R0 · head untrained (weight 0)'),('R3','R3 · head trained')]):
        y=166+i*65; val=rep[arm]['temporal_loss']
        s.label(32,y,lab,17,INK,True)
        s.parts.append(f'<rect x="32" y="{y+9}" width="{float(val)/.15*285:.3f}" height="14" fill="{BLUE if i else MUTED}" rx="2"/>')
        s.label(320,y+22,f'{val:.5f}',15,MUTED)
        DATA.append(['01-prediction',lab,'02','Descriptive','','temporal_loss',arm,'',val,'','',''])
    panel(s,'01-prediction','Frozen observation-shift effects',425,111,622,240,(-.2,1.65),[0,.5,1,1.5],[('Aligned R2 · reward',q('02','observation','frozen_reward','R2-*','R0-*')),('Temporal R3 · routing',q('02','observation','frozen_routing','R3-*','R0-*'))],dash=True,precision=4)
    s.label(32,325,'Right: adjusted intervals; short dashed ticks mark the prespecified improvement targets.',15,MUTED)
    figures['01-prediction']=s.output()
    s=SVG('02  ·  The value of dormant history depends on what returned','Erasure reduced reward on exact return. In exploratory content-only perturbations the effect reversed under false familiarity.',374)
    s.label(32,78,'First 48 focal opportunities · Expected reward · Paired independent blocks',17,MUTED)
    panel(s,'02-memory','Retained minus erased · Frozen',32,112,495,197,(-7,7),[-6,-3,0,3,6],[('03 · Exact return',q('03','exact','early_reward','bank_sham','bank_erase')),('04 · Exact return',q('04','exact','early_reward','memory_sham','memory_erase'))])
    panel(s,'02-memory','Unperturbed minus perturbed · Exploratory',545,112,502,198,(-7,7),[-6,-3,0,3,6],[('04 · Exact return',q('04','exact','early_reward','memory_sham','memory_content','Exploratory')),('04 · False familiarity',q('04','false_familiar','early_reward','memory_sham','memory_content','Exploratory'))])
    s.label(32,335,'Left: family-adjusted intervals. Right: pointwise intervals; same storage, altered contents.',15,MUTED)
    figures['02-memory']=s.output()
    s=SVG('03  ·  Local improvements did not carry over to mixed lives','Local contrasts across stages are separated from whole-life mixed effects.',642)
    s.label(32,78,'Expected reward differences · Each comparison retains its original window and baseline',17,MUTED)
    panel(s,'03-adaptation','Local adaptation and recurrence',32,115,1015,455,(-24,15),[-20,-10,0,10],[('02 · A3 vs fast EMA · abrupt mid',q('02','transition','mid_reward','R0-A3','R0-A4')),('03 · Multi vs A3 · abrupt mid',q('03','abrupt','mid_reward','multi','a3_exact')),('04 · Guard vs matched share · abrupt mid',q('04','abrupt','mid_reward','gate','share_matched')),('04 · Guard + memory vs guard · exact return early',q('04','exact','early_reward','gate_memory','gate'))])
    panel(s,'03-adaptation','SHIFT-X 04 · Mixed whole-life reward',32,451,1015,455,(-.4,.15),[-.4,-.3,-.2,-.1,0,.1],[('Guard vs A3',q('04','mixed','reward','gate','a3_exact')),('Guard + memory vs guard',q('04','mixed','reward','gate_memory','gate'))])
    figures['03-adaptation']=s.output().replace('0 0 1080 642','0 0 1080 660').replace('height="642"','height="660"')
    export=StringIO(newline=''); writer=csv.writer(export,lineterminator='\n'); writer.writerow(['figure','label','study','evidence_class','condition','metric','arm','comparator','estimate_as_plotted','lo_as_plotted','hi_as_plotted','interval']);writer.writerows(DATA)
    files={**{ROOT/'figures'/f'{k}.svg':v for k,v in figures.items()}, ROOT/'figures'/'figure-data.csv':export.getvalue()}
    for path,text in files.items():
        if check: assert path.read_bytes()==text.encode(), path
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(text.encode())
    print('3 SVGs and plot-data CSV checked' if check else '3 SVGs and plot-data CSV written from archived summaries')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');main(parser.parse_args().check)
