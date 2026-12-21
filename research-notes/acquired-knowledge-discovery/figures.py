#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 AlphaMorph Research
"""Build the figures of "Does Acquired Knowledge Improve Computational Discovery? A Qualified Synthetic Test (Q-DS1)" (Q-DS1) from the public data/.

    python3 -B figures.py           # writes figures/*.svg (needs NumPy only)
    python3 -B figures.py --check   # rebuilds in memory and fails if any committed figure differs

Every number drawn comes from data/ (see DATA-DICTIONARY.md). Figure 2 draws the registered intervals and Figure 3
the reported equal-CPU intervals, both as published in data/; no random numbers are drawn here.
"""
import csv, os, sys, textwrap
from html import escape
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, 'data'); F = os.path.join(HERE, 'figures')
INK, MUTED, GRID = '#172d39', '#5b6f7a', '#dfe6e9'
FONT = "font-family='system-ui,-apple-system,Segoe UI,Roboto,sans-serif'"
rd = lambda f: list(csv.DictReader(open(os.path.join(D, f))))
QUAL = "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."
CUTS = [8, 16, 32, 64, 128]
STYLE = {  # arm: (label, colour, dash)
    'C_strong': ('SB warm start on aligned history (C_strong)', '#2a7f62', ''),
    'X_exact': ('Exact top-8 on aligned history (X_exact)', '#1e587a', '6 3'),
    'E_qaoa1': ('Simulated ideal QAOA p = 1 (E_qaoa1)', '#7b4bb0', ''),
    'E_hwmodel': ('QAOA through a noise model (E_hwmodel)', '#7b4bb0', '5 3'),
    'B2u': ('Uniform samples, matched null (B2u)', '#a58bc7', '2 3'),
    'B_rand': ('Random libraries (B_rand)', '#8c9aa3', ''),
    'C_shuf_sb': ('SB warm start on shuffled history (C_shuf_sb)', '#8c9aa3', '6 3'),
    'A_default': ('Conventional default library (A_default)', '#c0561a', ''),
}
COMP = ('Required qualifications: The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.')


def svg(w, h, body, title, desc):
    # every standalone figure carries the mandatory qualification, verbatim, visibly and in its accessible description
    ql = textwrap.wrap(QUAL, 122, break_on_hyphens=False)
    assert ' '.join(ql) == QUAL
    band = [line(14, h + 4, w - 14, h + 4, MUTED, 1),
            text(14, h + 22, 'Mandatory qualification (verbatim; it must accompany every use of these results):', 11, INK, weight='600')]
    band += [text(14, h + 22 + 14 * (i + 1), s, 10.5, MUTED) for i, s in enumerate(ql)]
    cl = textwrap.wrap(COMP, 128, break_on_hyphens=False)
    assert ' '.join(cl) == COMP
    y0 = h + 22 + 14 * len(ql) + 8
    band += [text(14, y0 + 13 * (i + 1), s, 10, MUTED) for i, s in enumerate(cl)]
    body = body + '\n' + '\n'.join(band)
    h = h + 36 + 14 * len(ql) + 8 + 13 * len(cl)
    desc = desc + ' ' + COMP + ' Mandatory qualification (verbatim): ' + QUAL
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' width='%d' height='%d' role='img' "
            "aria-labelledby='t d' %s>\n<title id='t'>%s</title>\n<desc id='d'>%s</desc>\n"
            "<rect width='100%%' height='100%%' fill='#ffffff'/>\n%s\n</svg>\n") % (w, h, w, h, FONT, escape(title), escape(desc), body)


def text(x, y, s, size=13, fill=INK, anchor='start', weight='normal'):
    return "<text x='%.1f' y='%.1f' font-size='%s' fill='%s' text-anchor='%s' font-weight='%s'>%s</text>" % (
        x, y, size, fill, anchor, weight, escape(s))


def line(x1, y1, x2, y2, col=GRID, w=1, dash=''):
    d = " stroke-dasharray='%s'" % dash if dash else ''
    return "<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='%s' stroke-width='%s'%s/>" % (x1, y1, x2, y2, col, w, d)


runs = rd('qds1_runs.csv')
worlds = sorted({q['world'] for q in runs})
R = {(q['world'], q['arm'], int(q['run'])): q for q in runs}


def fig1():
    W, H = 760, 560; L, Rm, T, B = 62, 24, 70, 196
    ymin, ymax = 24, 50
    sx = lambda c: L + (W - L - Rm) * (np.log2(c) - 3) / 4
    sy = lambda v: T + (H - T - B) * (ymax - v) / (ymax - ymin)
    b = [text(14, 26, 'Q-DS1 · 24 sealed synthetic worlds · registered equal-evaluation budgets', 15, INK, weight='600'),
         text(14, 46, 'Mean verified held-out discoveries (CONFIRM, of 48 targets) of the library ranked best on SELECT so far', 12.5, MUTED)]
    for v in range(24, 49, 4):
        b += [line(L, sy(v), W - Rm, sy(v)), text(L - 8, sy(v) + 4, str(v), 12, MUTED, 'end')]
    b.append(line(L, sy(48), W - Rm, sy(48), MUTED, 1))
    b.append(text(L + 4, sy(48) - 6, 'maximum 48', 11, MUTED))
    for c in CUTS:
        b += [line(sx(c), T, sx(c), H - B, GRID), text(sx(c), H - B + 18, str(c), 12, MUTED, 'middle')]
    b.append(text((L + W - Rm) / 2, H - B + 38, 'evaluation budget (number of library evaluations; logarithmic axis)', 12, INK, 'middle'))
    oracle = np.mean([int(w['ref_oracle_confirm']) for w in rd('qds1_worlds.csv')])
    b.append(line(L, sy(oracle), W - Rm, sy(oracle), MUTED, 1, '2 4'))
    b.append(text(W - Rm - 4, sy(48) - 6, 'dotted: oracle reference %.2f (true building blocks; not a ceiling)' % oracle, 11, MUTED, 'end'))
    order = ['C_strong', 'X_exact', 'E_qaoa1', 'E_hwmodel', 'B2u', 'B_rand', 'C_shuf_sb', 'A_default']
    for a in reversed(order):
        lab, col, dash = STYLE[a]
        m = [np.mean([int(R[(w, a, r)]['confirm_%d' % c]) for w in worlds for r in (1, 2)]) for c in CUTS]
        pts = ' '.join('%.1f,%.1f' % (sx(c), sy(v)) for c, v in zip(CUTS, m))
        d = " stroke-dasharray='%s'" % dash if dash else ''
        b.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='2.4'%s/>" % (pts, col, d))
        for c, v in zip(CUTS, m):
            b.append("<circle cx='%.1f' cy='%.1f' r='3.2' fill='%s'/>" % (sx(c), sy(v), col))
    ly = H - B + 64
    for i, a in enumerate(order):
        lab, col, dash = STYLE[a]
        x = 24 + (i % 2) * 372; y = ly + (i // 2) * 22
        d = " stroke-dasharray='%s'" % dash if dash else ''
        b.append("<line x1='%d' y1='%d' x2='%d' y2='%d' stroke='%s' stroke-width='2.6'%s/>" % (x, y - 4, x + 30, y - 4, col, d))
        b.append(text(x + 38, y, lab, 12, INK))
    b.append(text(14, H - 14, 'Each point: mean over 24 worlds × 2 runs. SB = simulated bifurcation (classical). Every quantum arm is a classical simulation.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 1. Held-out discoveries versus evaluation budget, per arm',
               'Mean CONFIRM count (of 48) at budgets 8, 16, 32, 64 and 128 evaluations. The SB warm start on aligned history starts at 45.08 '
               'and the exact top-8 arm at 45.33; the conventional default starts at 31.23 and reaches 39.44 at 128; shuffled-history SB and '
               'random libraries start near 26 and approach 45 by 128. At 128 evaluations the non-default arms range from 45.29 to 46.17.')


def fig2():
    W, H = 760, 650
    hyp = {('%s/%s' % (r['hypothesis'], r['endpoint'])): r for r in rd('qds1_registered_hypotheses.csv')}
    lab = {'DS-H1': ('DS-H1', 'SB warm start vs default library'), 'DS-H2': ('DS-H2', 'ideal QAOA vs its matched null'),
           'DS-H3': ('DS-H3', 'ideal QAOA vs SB warm start'), 'DS-H4': ('DS-H4', 'noise-model QAOA vs matched null'),
           'DS-H5': ('DS-H5', 'aligned vs shuffled history (SB)')}
    word = {'SUPPORTED': 'Supported', 'NOT_SUPPORTED': 'Not supported', 'REVERSED': 'Reversed (nominal)'}
    b = [text(14, 26, 'Registered hypotheses: mean paired difference over 24 worlds with 95% bootstrap interval', 15, INK, weight='600'),
         text(14, 46, 'Positive = the first-named arm is better. Dashed line: registered practical threshold δ. Holm over all 10 tests.', 12.5, MUTED)]
    panels = [('auc', 'AUC: anytime held-out discovery (fraction of 48, mean over 5 budgets)', -0.10, 0.35, [-0.1, 0, 0.1, 0.2, 0.3], 82),
              ('ttd', 'TTD: evaluations saved to reach the oracle-level SELECT count (censored at 129)', -40, 110, [-40, -20, 0, 20, 40, 60, 80, 100], 340)]
    L, Rm = 250, 150
    for ep, title, lo, hi, ticks, top in panels:
        h = 200
        sx = lambda v: L + (W - L - Rm) * (v - lo) / (hi - lo)
        b.append(text(14, top, title, 12.5, INK, weight='600'))
        y0 = top + 18
        for t in ticks:
            b += [line(sx(t), y0, sx(t), y0 + h, GRID), text(sx(t), y0 + h + 16, ('%+g' % t) if t else '0', 11, MUTED, 'middle')]
        b.append(line(sx(0), y0, sx(0), y0 + h, MUTED, 1.2))
        for i, hid in enumerate(['DS-H1', 'DS-H2', 'DS-H3', 'DS-H4', 'DS-H5']):
            r = hyp['%s/%s' % (hid, ep)]
            y = y0 + 22 + i * 38
            m, cl, ch, dl = float(r['mean_difference']), float(r['ci95_low']), float(r['ci95_high']), float(r['delta'])
            col = {'SUPPORTED': '#2a7f62', 'NOT_SUPPORTED': '#8c9aa3', 'REVERSED': '#c0561a'}[r['verdict']]
            b.append(text(14, y + 4, lab[hid][0], 12.5, INK, weight='600'))
            b.append(text(64, y + 4, lab[hid][1], 12, INK))
            if dl > 0:
                b.append(line(sx(dl), y - 12, sx(dl), y + 12, INK, 1.2, '3 2'))
            b.append(line(sx(cl), y, sx(ch), y, col, 3))
            b.append("<circle cx='%.1f' cy='%.1f' r='5.5' fill='%s' stroke='%s'/>" % (sx(m), y, col, INK))
            fmt = '%+.3f' if ep == 'auc' else '%+.1f'
            b.append(text(W - Rm + 10, y - 1, fmt % m, 12, INK, weight='600'))
            b.append(text(W - Rm + 10, y + 13, word[r['verdict']], 11, col if r['verdict'] != 'NOT_SUPPORTED' else MUTED))
    b.append(text(14, H - 48, 'Intervals: unadjusted 95% bootstrap intervals; support is decided by Holm-adjusted p over the 10 tests.', 11, MUTED))
    b.append(text(14, H - 30, 'δ = 0.04 AUC (about 2 of 48 targets) and 8 evaluations for DS-H1 and DS-H5; δ = 0 for the quantum contrasts (DS-H2 to DS-H4).', 11, MUTED))
    b.append(text(14, H - 12, 'Reversed: the two-sided interval lies below 0 (unadjusted, nominal). Not supported means not demonstrated, not absent.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 2. Registered effects on both endpoints',
               'DS-H1 +0.246 AUC and +87.1 evaluations saved, supported; DS-H2 +0.020 and +7.0, not supported; DS-H3 -0.047 and -17.2, '
               'reversed (nominal); DS-H4 +0.018 and +6.1, not supported; DS-H5 +0.210 and +47.7, supported.')


def fig3():
    W, H = 760, 560
    S = {(r['arm'], r['baseline'], int(r['cut'])): r for r in rd('qds1_equal_cpu_summary.csv')}
    pairs = [('C_strong', 'A_default'), ('X_exact', 'A_default'), ('E_qaoa1', 'A_default'), ('C_strong', 'B_rand'), ('X_exact', 'B_rand'),
             ('E_qaoa1', 'B_rand'), ('E_hwmodel', 'B_rand'), ('B2u', 'B_rand')]
    name = {'C_strong': 'SB warm start', 'X_exact': 'Exact top-8', 'E_qaoa1': 'Ideal QAOA', 'E_hwmodel': 'Noise-model QAOA', 'B2u': 'Matched null',
            'A_default': 'default library', 'B_rand': 'random libraries'}
    cc = {8: '#1e587a', 32: '#7b4bb0', 128: '#c0561a'}
    L, Rm, T = 270, 24, 92
    lo, hi = -10, 6
    sx = lambda v: L + (W - L - Rm) * (v - lo) / (hi - lo)
    b = [text(14, 26, 'Equal measured CPU (cheap regime): arm minus long baseline, CONFIRM targets of 48', 15, INK, weight='600'),
         text(14, 46, 'Each baseline is cut at the arm\u2019s own inclusive CPU, history-probe cost included. Descriptive; 95% bootstrap intervals.', 12.5, MUTED)]
    for i, c in enumerate((8, 32, 128)):
        x = L + i * 130
        b += ["<circle cx='%d' cy='68' r='5' fill='%s'/>" % (x, cc[c]), text(x + 10, 72, 'arm cut %d' % c, 12, INK)]
    rowh = 44
    for t in range(lo, hi + 1, 2):
        b += [line(sx(t), T, sx(t), T + rowh * len(pairs), GRID), text(sx(t), T + rowh * len(pairs) + 16, ('%+d' % t) if t else '0', 11, MUTED, 'middle')]
    b.append(line(sx(0), T, sx(0), T + rowh * len(pairs), MUTED, 1.2))
    for i, (a, bb) in enumerate(pairs):
        y = T + 14 + i * rowh
        b.append(text(14, y + 6, '%s vs %s' % (name[a], name[bb]), 12.5, INK))
        for j, c in enumerate((8, 32, 128)):
            r = S[(a, bb, c)]; yy = y - 8 + j * 9
            m, l, h = float(r['mean_difference']), float(r['ci95_low']), float(r['ci95_high'])
            b.append(line(sx(max(l, lo)), yy, sx(min(h, hi)), yy, cc[c], 2.2))
            b.append("<circle cx='%.1f' cy='%.1f' r='4' fill='%s'/>" % (sx(m), yy, cc[c]))
    yb = T + rowh * len(pairs) + 40
    b += [text(L, yb - 6, '\u2190 baseline better', 12, INK), text((L + W - Rm) / 2, yb - 6, 'arm minus baseline (targets)', 12, INK, 'middle'),
          text(W - Rm, yb - 6, 'arm better \u2192', 12, INK, 'end')]
    b.append(text(14, yb + 22, 'QAOA arms: in 16 of 48 matches the long baseline had finished before the matched CPU (scored at its final best library).', 11, MUTED))
    b.append(text(14, yb + 38, 'Neither superiority nor equivalence at equal CPU is established. Quantum arms are classical simulations.', 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 3. Differences at equal measured CPU',
               'At equal measured CPU the SB and exact starts are about 2.7 targets above the default library early and about 0.5 at cut 128. '
               'At the three displayed cuts no plotted arm mean exceeds long random search (for example ideal QAOA -5.02 and SB -0.81 at cut 8); '
               'at cut 64, not shown, exact starts were 0.083 targets higher with an interval including zero. Long random search was competitive.')


def fig4():
    W, H = 760, 560
    wr = rd('qds1_worlds.csv'); fam = {w['world']: w['family'] for w in wr}
    gap = lambda a, w: np.mean([float(R[(w, a, r)]['start_best_energy_gap']) for r in (1, 2)])
    auc = lambda a, w: np.mean([sum(int(R[(w, a, r)]['confirm_%d' % c]) for c in CUTS) / 5.0 for r in (1, 2)])
    xs = np.array([gap('B2u', w) - gap('E_qaoa1', w) for w in worlds])
    ys = np.array([auc('E_qaoa1', w) - auc('B2u', w) for w in worlds])
    cor = float(np.corrcoef(xs, ys)[0, 1])
    L, Rm, T, B = 70, 30, 84, 104
    xlo, xhi = -0.1, float(np.ceil(xs.max() * 10) / 10) + 0.1
    ylo, yhi = 2 * int(np.floor(ys.min() / 2)), 2 * int(np.ceil(ys.max() / 2))
    sx = lambda v: L + (W - L - Rm) * (v - xlo) / (xhi - xlo)
    sy = lambda v: T + (H - T - B) * (yhi - v) / (yhi - ylo)
    b = [text(14, 26, 'POST-HOC, exploratory: surrogate-energy gain of ideal QAOA starts vs downstream discovery gain', 15, INK, weight='600'),
         text(14, 46, 'One point per world: ideal QAOA p = 1 starts minus their uniform matched null (B2u). Not a registered test.', 12.5, MUTED)]
    for v in range(ylo, yhi + 1, 2):
        b += [line(L, sy(v), W - Rm, sy(v)), text(L - 8, sy(v) + 4, ('%+d' % v) if v else '0', 12, MUTED, 'end')]
    t = xlo
    while t <= xhi + 1e-9:
        b += [line(sx(t), T, sx(t), H - B), text(sx(t), H - B + 16, '%.1f' % t, 11, MUTED, 'middle')]
        t = round(t + 0.1, 10)
    b += [line(L, sy(0), W - Rm, sy(0), MUTED, 1.2), line(sx(0), T, sx(0), H - B, MUTED, 1.2)]
    cols = {'F1': '#1e587a', 'F2': '#c0561a', 'F3': '#2a7f62'}
    for x, y, w in zip(xs, ys, worlds):
        b.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s' fill-opacity='0.8' stroke='#ffffff'/>" % (sx(x), sy(y), cols[fam[w]]))
    b.append(text((L + W - Rm) / 2, H - B + 36, 'reduction of the best start\u2019s surrogate-energy gap (null minus QAOA; right = QAOA closer to the optimum)', 12, INK, 'middle'))
    b.append("<text transform='translate(18,%.1f) rotate(-90)' font-size='12' fill='%s' text-anchor='middle'>AUC difference, CONFIRM targets of 48 (QAOA minus null)</text>" % ((T + H - B) / 2, INK))
    for i, (f, lab) in enumerate((('F1', 'family F1 (compositional)'), ('F2', 'family F2 (decoy)'), ('F3', 'family F3 (larger)'))):
        x = L + 10 + i * 210
        b += ["<circle cx='%d' cy='%d' r='5' fill='%s'/>" % (x, T - 16, cols[f]), text(x + 10, T - 12, lab, 12, INK)]
    nx = int((xs > 0).sum())
    b.append(text(14, H - 30, 'QAOA starts were closer to the surrogate optimum in %d of 24 worlds (mean reduction %.3f); DS-H2 (+%.3f AUC) was not supported.' % (nx, xs.mean(), ys.mean() / 48), 11, MUTED))
    b.append(text(14, H - 12, 'Pearson r = %.2f over 24 worlds (descriptive, not tested; no multiplicity control).' % cor, 11, MUTED))
    return svg(W, H, '\n'.join(b), 'Figure 4. Surrogate-energy gain versus downstream gain (post-hoc)',
               'Scatter over 24 worlds. QAOA starts were closer to the surrogate optimum than the matched null in %d worlds, but the AUC '
               'difference is spread around zero; Pearson r = %.2f, exploratory.' % (nx, cor))


FIGS = {'fig-1-confirm-vs-budget.svg': fig1, 'fig-2-registered-effects.svg': fig2, 'fig-3-equal-cpu.svg': fig3,
        'fig-4-energy-vs-discovery.svg': fig4}

if __name__ == '__main__':
    out = {k: f() for k, f in FIGS.items()}
    if '--check' in sys.argv:
        bad = [k for k, s in out.items() if not os.path.exists(os.path.join(F, k)) or open(os.path.join(F, k)).read() != s]
        print('figures match data/' if not bad else 'MISMATCH: %s' % bad)
        sys.exit(1 if bad else 0)
    os.makedirs(F, exist_ok=True)
    for k, s in out.items():
        open(os.path.join(F, k), 'w').write(s)
    print('wrote', ', '.join(sorted(out)))
