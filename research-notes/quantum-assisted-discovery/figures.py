#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 AlphaMorph Research
"""Build the figures and the replay data of "From Classical Discovery to Quantum Computation" from the public data/.

    python3 -B figures.py           # writes figures/*.svg and figures/replay.json (needs NumPy only)
    python3 -B figures.py --check   # rebuilds in memory and fails if any committed output differs

Every number drawn comes from data/ (see DATA-DICTIONARY.md). Figure 4 is a conceptual diagram, not data.
"""
import csv, json, math, os, sys
from html import escape
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, 'data'); F = os.path.join(HERE, 'figures')
INK, MUTED, GRID = '#172d39', '#5b6f7a', '#dfe6e9'
C_CLASS, C_QSIM, C_HW, C_CTRL, C_HIST = '#1e587a', '#7b4bb0', '#c0561a', '#8c9aa3', '#2a7f62'
FONT = "font-family='system-ui,-apple-system,Segoe UI,Roboto,sans-serif'"
rd = lambda f: list(csv.DictReader(open(os.path.join(D, f))))


def svg(w, h, body, title, desc):
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' width='%d' height='%d' role='img' "
            "aria-labelledby='t d' %s>\n<title id='t'>%s</title>\n<desc id='d'>%s</desc>\n"
            "<rect width='100%%' height='100%%' fill='#ffffff'/>\n%s\n</svg>\n") % (w, h, w, h, FONT, escape(title), escape(desc), body)


def text(x, y, s, size=13, fill=INK, anchor='start', weight='normal', italic=False):
    st = " font-style='italic'" if italic else ''
    return "<text x='%.1f' y='%.1f' font-size='%s' fill='%s' text-anchor='%s' font-weight='%s'%s>%s</text>" % (
        x, y, size, fill, anchor, weight, st, escape(s))


def boot_ci(v, seed):
    rng = np.random.default_rng(seed); v = np.asarray(v)
    m = v[rng.integers(0, len(v), (20000, len(v)))].mean(1)
    return [float(x) for x in np.percentile(m, [2.5, 97.5])]


# ------------------------------------------------------------------------------------------- data
pw = rd('qwarm1_per_world.csv')
worlds = sorted({r['world'] for r in pw})
V = {(r['world'], r['arm']): float(r['confirm8_mean']) for r in pw}
amean = lambda a: float(np.mean([V[(w, a)] for w in worlds]))


def fig1():
    """Acquired history vs random and shuffled history: per-world paired dots + means."""
    W, H = 760, 450; L, R, T, B = 70, 30, 70, 90
    arms = [('B_rand', 'Random starting\nlibraries', C_CTRL), ('C_shuf', 'Shuffled history\n(shuffled-label control)', C_CTRL),
            ('C_sa', 'Acquired history\n(history-informed)', C_HIST)]
    ymin, ymax = 10, 48
    sx = lambda i: L + 90 + i * (W - L - R - 180) / 2
    sy = lambda v: T + (H - T - B) * (ymax - v) / (ymax - ymin)
    b = [text(L - 52, 26, 'Q-WARM1 · 18 synthetic worlds · registered primary endpoint', 15, INK, weight='600'),
         text(L - 52, 46, 'Verified discoveries on 48 held-out problems after 8 evaluations (mean of 3 search seeds per world)', 12.5, MUTED)]
    for v in range(10, 49, 5 if False else 10):
        b.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, W - R, sy(v), sy(v), GRID))
        b.append(text(L - 8, sy(v) + 4, str(v), 12, MUTED, 'end'))
    b.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-dasharray='4 3'/>" % (L, W - R, sy(48), sy(48), MUTED))
    b.append(text(W - R, sy(48) - 6, 'maximum 48', 11, MUTED, 'end'))
    for w in worlds:  # paired lines
        pts = ' '.join('%.1f,%.1f' % (sx(i), sy(V[(w, a)])) for i, (a, _, _) in enumerate(arms))
        b.append("<polyline points='%s' fill='none' stroke='#c9d3d8' stroke-width='1'/>" % pts)
    rng = np.random.default_rng(7)
    for i, (a, lab, col) in enumerate(arms):
        for w in worlds:
            b.append("<circle cx='%.1f' cy='%.1f' r='3.6' fill='%s' fill-opacity='0.75'/>" % (sx(i) + rng.uniform(-9, 9), sy(V[(w, a)]), col))
        m = amean(a); lo, hi = boot_ci([V[(w, a)] for w in worlds], 11 + i)
        b.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2.5'/>" % (sx(i) + 26, sx(i) + 26, sy(lo), sy(hi), INK))
        b.append("<rect x='%.1f' y='%.1f' width='10' height='10' fill='%s' stroke='%s'/>" % (sx(i) + 21, sy(m) - 5, col, INK))
        b.append(text(sx(i) + 36, sy(m) + 5, '%.2f' % m, 14, INK, weight='700'))
        for k, ln in enumerate(lab.split('\n')):
            b.append(text(sx(i), H - B + 26 + 16 * k, ln, 12.5 if k == 0 else 11.5, INK if k == 0 else MUTED, 'middle', '600' if k == 0 else 'normal'))
    b.append(text(L - 52, H - 24, 'Dots: individual worlds; grey lines join the same world. Squares: means; bars: 95% bootstrap intervals over worlds.', 11, MUTED))
    b.append(text(L - 52, H - 8, 'Acquired history scored higher than both controls in 18 of 18 worlds.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 1. Acquired history versus random and shuffled history',
               'Mean verified held-out discoveries at 8 evaluations: acquired history 42.37, random starting libraries 27.48, '
               'shuffled history 25.56, out of 48; 18 synthetic worlds; history higher in all 18 worlds against both controls.')


def fig2():
    """Retention of the ideal energy improvement on hardware, per instance."""
    R0 = rd('qhw1_instance_results.csv')
    W, H = 760, 490; L, Rm, T, B = 70, 30, 76, 106
    groups = [('kingston', '16', 'IBM Kingston\n16 variables'), ('fez', '16', 'IBM Fez\n16 variables'), ('kingston', '12', 'IBM Kingston\n12 variables')]
    ymin, ymax = -0.4, 1.1
    gw = (W - L - Rm) / 3
    sy = lambda v: T + (H - T - B) * (ymax - v) / (ymax - ymin)
    b = [text(L - 52, 26, 'Q-HW1 · physical IBM Heron r2 processors · no error mitigation', 15, INK, weight='600'),
         text(L - 52, 46, 'Share of the ideal (noiseless) improvement over random guessing that survived on hardware', 12.5, MUTED),
         text(L - 52, 62, 'retention = (uniform mean energy − hardware mean energy) ÷ (uniform mean energy − ideal mean energy)', 11.5, MUTED)]
    for v in (-0.25, 0, 0.25, 0.5, 0.75, 1.0):
        b.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'%s/>" % (L, W - Rm, sy(v), sy(v), GRID if v not in (0, 1) else MUTED,
                                                                              " stroke-dasharray='4 3'" if v in (0, 1) else ''))
        b.append(text(L - 8, sy(v) + 4, ('%.2f' % v).rstrip('0').rstrip('.') if v not in (0, 1) else str(int(v)), 12, MUTED, 'end'))
    b.append(text(L + 6, sy(1) - 6, '1 = all of the ideal improvement', 11, MUTED))
    b.append(text(L + 6, sy(0) + 15, '0 = no better than random guessing', 11, MUTED))
    for g, (bk, M, lab) in enumerate(groups):
        rows = sorted([r for r in R0 if r['backend'] == bk and r['M'] == M], key=lambda r: r['instance'])
        x0 = L + g * gw
        for k, r in enumerate(rows):
            x = x0 + gw * (0.2 + 0.2 * k)
            lo, hi, v = float(r['retention_ci95_low']), float(r['retention_ci95_high']), float(r['retention'])
            b.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2'/>" % (x, x, sy(lo), sy(hi), C_HW))
            b.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s'/>" % (x, sy(v), C_HW))
            b.append(text(x, H - B + 16, r['instance'].split('-')[1], 11, MUTED, 'middle'))
        med = float(np.median([float(r['retention']) for r in rows]))
        b.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2' stroke-dasharray='6 3'/>" % (
            x0 + gw * 0.1, x0 + gw * 0.9, sy(med), sy(med), INK))
        b.append(text(x0 + gw * 0.5, sy(med) - 9 if med > 0.7 else sy(med) - 9, 'median %.2f' % med, 13, INK, 'middle', '700'))
        for k2, ln in enumerate(lab.split('\n')):
            b.append(text(x0 + gw * 0.5, H - B + 38 + 15 * k2, ln, 12.5 if k2 == 0 else 11.5, INK if k2 == 0 else MUTED, 'middle', '600' if k2 == 0 else 'normal'))
    b.append(text(L - 52, H - 24, 'Dots: individual synthetic instances (a–d); bars: 95% shot-bootstrap intervals; dashed line: median.', 11, MUTED))
    b.append(text(L - 52, H - 8, 'Instances c and d at 12 variables had small ideal-versus-uniform gaps, which made their ratios unstable.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 2. Ideal optimization improvement retained on IBM Kingston and IBM Fez',
               'Median retention 0.81 on IBM Kingston and 0.62 on IBM Fez for 16-variable instances, and 0.62 on IBM Kingston for '
               '12-variable instances, where two instances were unstable. 1 means all of the ideal noiseless improvement over '
               'random guessing survived; 0 means none.')


def fig3():
    """Candidate-selection methods: classical vs simulated quantum (Q-WARM1 arm means, descriptive intervals)."""
    arms = [('C_shuf', 'Shuffled history (control)', C_CTRL), ('E_qaoa1_raw', 'Simulated QAOA p=1, first 8 samples', C_QSIM),
            ('B_rand', 'Random starting libraries', C_CTRL), ('A_conv', 'Conventional default library', C_CTRL),
            ('B2u_randfilt', 'Uniform samples, best 8 by score', C_CTRL), ('E_qaoa1', 'Simulated QAOA p=1, best 8 by score', C_QSIM),
            ('C_sa', 'Simulated annealing on history score', C_CLASS), ('E_qaoa3', 'Simulated QAOA p=3, best 8', C_QSIM),
            ('B2_randfilt', 'Random right-size subsets, best 8', C_CLASS), ('B3_relax', 'Classical relaxation samples, best 8', C_CLASS),
            ('X_exact', 'Exact optimization (8 best)', C_CLASS), ('E_wsqaoa1', 'Simulated warm-start QAOA p=1', C_QSIM),
            ('D_sb', 'Simulated bifurcation (quantum-inspired)', C_CLASS)]
    W, H = 760, 560; L, Rm, T, B = 300, 40, 74, 70
    xmin, xmax = 20, 48
    sx = lambda v: L + (W - L - Rm) * (v - xmin) / (xmax - xmin)
    rowh = (H - T - B) / len(arms)
    b = [text(14, 26, 'Q-WARM1 · how the 8 starting libraries were chosen (all simulated; same downstream search)', 15, INK, weight='600'),
         text(14, 46, 'Mean verified held-out discoveries after 8 evaluations, of 48 · 18 worlds · 95% bootstrap intervals (descriptive)', 12.5, MUTED)]
    for v in range(20, 49, 4):
        b.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s'/>" % (sx(v), sx(v), T - 6, H - B, GRID))
        b.append(text(sx(v), H - B + 16, str(v), 12, MUTED, 'middle'))
    for i, (a, lab, col) in enumerate(arms):
        y = T + rowh * (i + 0.5); m = amean(a); lo, hi = boot_ci([V[(w, a)] for w in worlds], 100 + i)
        b.append(text(L - 12, y + 4, lab, 12.5, INK, 'end'))
        b.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2'/>" % (sx(lo), sx(hi), y, y, col))
        b.append("<circle cx='%.1f' cy='%.1f' r='5.5' fill='%s'/>" % (sx(m), y, col))
        b.append(text(sx(hi) + 8, y + 4, '%.2f' % m, 12, INK))
    lx = 14
    for lab, col in (('classical method', C_CLASS), ('simulated quantum (noiseless statevector)', C_QSIM), ('control / baseline', C_CTRL)):
        b.append("<circle cx='%d' cy='%d' r='5' fill='%s'/>" % (lx + 6, H - 34, col)); b.append(text(lx + 16, H - 30, lab, 12, INK)); lx += 22 + 7.2 * len(lab)
    b.append(text(14, H - 10, 'Plotted intervals are descriptive arm intervals; see H1–H5 for the registered paired contrasts. '
                  'Some arms had < 8 distinct starts.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 3. Quantum and classical candidate-selection methods in simulation',
               'Arm means: simulated bifurcation 46.00, warm-start QAOA 45.70, exact optimization 45.50, classical relaxation 45.15, '
               'random right-size subsets 43.17, QAOA p=3 42.94, simulated annealing on history 42.37, QAOA p=1 40.80, uniform samples '
               '36.65, conventional default 31.91, random 27.48, QAOA first samples 27.31, shuffled history 25.56.')


def fig4():
    """Conceptual: a policy that chooses a computational resource, with costs. Not data; not implemented."""
    W, H = 760, 470
    b = [text(20, 28, 'Conceptual illustration — not a measured result and not part of AlphaMorph 2.0', 15, INK, weight='600'),
         text(20, 48, 'How choosing a computational resource could become one learned decision inside an evolving discovery system', 12.5, MUTED)]

    def box(x, y, w, h, title, sub, col, dash=False):
        o = ["<rect x='%d' y='%d' width='%d' height='%d' rx='10' fill='#fff' stroke='%s' stroke-width='2'%s/>" % (
            x, y, w, h, col, " stroke-dasharray='6 4'" if dash else '')]
        o.append(text(x + w / 2, y + 24, title, 13.5, col, 'middle', '700'))
        for k, s in enumerate(sub):
            o.append(text(x + w / 2, y + 44 + 16 * k, s, 11.5, MUTED, 'middle'))
        return o

    def arrow(x1, y1, x2, y2, col=MUTED):
        return ["<line x1='%d' y1='%d' x2='%d' y2='%d' stroke='%s' stroke-width='1.8' marker-end='url(#ah)'/>" % (x1, y1, x2, y2, col)]
    b.append("<defs><marker id='ah' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
             "<path d='M0,0 L10,5 L0,10 z' fill='%s'/></marker></defs>" % MUTED)
    b += box(20, 150, 170, 90, 'Acquired history', ['results of earlier', 'discovery attempts'], C_HIST)
    b += box(240, 150, 170, 90, 'Resource policy', ['chooses a method and', 'pays its cost'], INK, dash=True)
    ys = [70, 150, 230, 310]
    opts = [('Exact classical solver', 'highest or tied in Q-HW1', C_CLASS), ('Classical heuristics', 'annealing, bifurcation', C_CLASS),
            ('Quantum simulation', 'noiseless, small sizes', C_QSIM), ('Quantum processor', 'measured cost, noisy', C_HW)]
    for (t, s, c), y in zip(opts, ys):
        b += box(470, y, 175, 62, t, [s], c)
        b += arrow(410, 195, 468, y + 31)
    b += arrow(190, 195, 238, 195)
    b += box(660, 150, 90, 90, 'Search', ['verified', 'discoveries'], C_HIST)
    for y in ys:
        b += arrow(645, y + 31, 658, 195)
    b.append("<path d='M705,240 L705,398 L105,398 L105,244' fill='none' stroke='%s' stroke-width='1.5' stroke-dasharray='5 4' marker-end='url(#ah)'/>" % MUTED)
    b.append(text(405, 391, 'outcomes feed back into the history (an open research question)', 11.5, MUTED, 'middle', italic=True))
    b.append(text(20, H - 28, 'Not part of the studies reported here, and nothing shown here runs in production.', 11, MUTED))
    b.append(text(20, H - 12, 'The results reported here suggest such a policy should usually avoid the quantum options at this problem scale.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 4. Conceptual illustration of resource selection',
               'Diagram: acquired history feeds a resource policy that could choose between an exact classical solver, classical '
               'heuristics, quantum simulation and a quantum processor, each with a cost; the search returns verified discoveries '
               'that feed back into the history. Conceptual only; not part of the reported studies and not in production.')


def replay():
    """Energy distributions per instance: uniform and ideal (exact, all 2^M states) with the recorded hardware mean energy."""
    inst = json.load(open(os.path.join(D, 'qhw1_instances.json')))['instances']
    hwm = {(r['backend'], r['instance'], r['circuit']): float(r['mean_energy']) for r in rd('qhw1_hardware_mean_energies.csv')}
    out = {'note': 'Replay of recorded results only. Uniform and ideal distributions are exact over all 2^M states; '
                   'hardware is shown only as its recorded mean energy (no hardware sample distribution is published). Generated by figures.py '
                   'from data/qhw1_instances.json and data/qhw1_hardware_mean_energies.csv.',
           'instances': []}
    for I in inst:
        M = I['M']; idx = np.arange(1 << M)
        X = ((idx[:, None] >> np.arange(M)[None, :]) & 1).astype(float)
        E = I['qubo']['c'] + X @ np.asarray(I['qubo']['h']) + np.einsum('bi,ij,bj->b', X, np.triu(np.asarray(I['qubo']['J_upper']), 1), X)
        en = (E - E.min()) / (E.max() - E.min()); g, be = I['qaoa_params_real']
        psi = np.exp(-1j * g * en) / math.sqrt(1 << M); c, s = math.cos(be), -1j * math.sin(be)
        for q in range(M):
            v = psi.reshape((1 << (M - 1 - q), 2, 1 << q)); a0, a1 = v[:, 0, :].copy(), v[:, 1, :].copy()
            v[:, 0, :] = c * a0 + s * a1; v[:, 1, :] = s * a0 + c * a1
        p = np.abs(psi) ** 2
        lo, hi = float(E.min()), float(np.percentile(E, 99.5)); nb = 36
        edges = np.linspace(lo, hi, nb + 1)
        def hist(vals, w=None):
            hcount, _ = np.histogram(np.clip(vals, lo, hi), bins=edges, weights=w)
            return [round(float(x), 6) for x in hcount / (hcount.sum() if hcount.sum() else 1)]
        rec = {'label': I['label'], 'M': M, 'edges': [round(float(x), 4) for x in edges], 'min_energy': round(float(E.min()), 4),
               'uniform': {'mean': round(float(E.mean()), 4), 'hist': hist(E)},
               'ideal': {'mean': round(float(p @ E), 4), 'hist': hist(E, p)}, 'hardware': {}}
        for (bk, lab, tag), mh in sorted(hwm.items()):
            if lab == I['label'] and tag == 'REAL':
                rec['hardware'][bk] = {'mean': round(mh, 4), 'shots': 2048,
                                       'retention': (I['mean_energy_uniform'] - mh) / (I['mean_energy_uniform'] - I['mean_energy_ideal'])}
        out['instances'].append(rec)
    return json.dumps(out, separators=(',', ':'), sort_keys=True) + '\n'


OUT = {'fig-1-acquired-history.svg': fig1, 'fig-2-hardware-retention.svg': fig2, 'fig-3-selection-methods.svg': fig3,
       'fig-4-resource-selection-concept.svg': fig4, 'replay.json': replay}
if __name__ == '__main__':
    chk = '--check' in sys.argv; bad = []
    os.makedirs(F, exist_ok=True)
    for name, fn in OUT.items():
        s = fn(); p = os.path.join(F, name)
        if chk:
            if not os.path.exists(p) or open(p).read() != s:
                bad.append(name)
        else:
            open(p, 'w').write(s)
    print(('FIGURES DIFFER: %s' % bad) if bad else ('figures %s' % ('match' if chk else 'written')))
    sys.exit(1 if bad else 0)
