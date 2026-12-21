#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 AlphaMorph Research
"""Mandatory qualification (verbatim): "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."

Required qualifications: The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.

Recompute the derivable numerical claims of "Does Acquired Knowledge Improve Computational Discovery? A Qualified Synthetic Test (Q-DS1)" (Q-DS1) from
the public data in data/.

    python3 -B verify_results.py            # requires Python 3.9+ and NumPy; no network

What is recomputed from data/qds1_runs.csv and data/qds1_worlds.csv
  Endpoints   per run: AUC = mean over the cuts 8, 16, 32, 64, 128 of CONFIRM / 48, from the counts. Per-run TTD (evaluations
              to the oracle-level SELECT count, censored at 129) is a supplied input: the SELECT trajectories are not published,
              so it is aggregated and re-censored here, not reconstructed. Per world: mean of the two runs. Checked against
              qds1_per_world_endpoints.csv.
  Registered  the 10 tests (DS-H1..DS-H5 x AUC, TTD): mean differences (within 1e-8 of the published values),
              SDs (within 1e-7) and win/tie/loss counts (exactly); 95%
  tests       percentile bootstrap intervals and one-sided bootstrap p-values over worlds (20,000 resamples, with this
              script's OWN random stream, not the registered one: intervals agree within 0.005 AUC / 1.0 evaluation,
              one-sided p within 0.01); Holm over the 10 tests (from the published one-sided p-values, within 1e-9 of the
              published Holm values, both published to ten significant digits; and from this script's own p-values, used only for its own verdicts); the registered verdict rule; the four composite verdicts on both endpoints;
              the ceiling / floor / censoring counts behind the (non-triggered) annotations.
  Descriptive CONFIRM at each budget cut per arm, AUC, TTD, share of runs reaching the oracle level, inclusive CPU at
              cut 128, start counts, long-baseline stops, reference counts and headroom, surrogate energy gaps of the
              starts and their post-hoc relation to downstream AUC, and the equal-measured-CPU differences
              (means within 1e-8 of the published values, from the per-world matched rows; intervals with the own stream, within 0.25 targets).
  POST-HOC    the registered reference row and 24 of the 28 post-hoc rows of the 29-row sensitivity grid that need only these data (leave-one-family-out, per family, single
  grid        cuts, cut weightings, run level, single runs, Bonferroni / no adjustment, ceiling exclusions, TTD horizons)
              are re-derived with the own stream; every letter must agree except cells flagged as borderline (own
              adjusted p within 0.01 of 0.05, or an interval bound within 0.002 AUC / 0.5 evaluations of 0), which are
              listed and not counted as failures.
Reported from the frozen analyses, not re-derived here: the registered bootstrap stream's intervals and
p-values (published to ten significant digits; checked for consistency only), the rank/sign-test and alternative-stream rows of the sensitivity grid, the
expensive-regime projection (qds1_projection_summary.csv; its per-world rows are not published) and the
supplementary integrity screen result. The experiment itself cannot be re-run from this package.
Exit status 0 and the final line "ALL CHECKS PASSED" mean every check below held.
"""
import csv, json, os, sys
import numpy as np

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
_CJ0 = json.load(open(os.path.join(D, 'qds1_composite_verdicts.json')))
print('Mandatory qualification (verbatim): "%s"' % _CJ0['mandatory_qualification_verbatim'])
print(_CJ0['required_qualifications'])
print()
FAIL = []
N_BOOT, ALPHA = 20000, 0.05
OWN_SEED = 31415
CUTS = [8, 16, 32, 64, 128]
ARMS = ['A_default', 'B_rand', 'B2u', 'C_shuf_sb', 'C_strong', 'X_exact', 'E_qaoa1', 'E_hwmodel']
HYPS = [('DS-H1', 'C_strong', 'A_default', 0.04, 8.0), ('DS-H2', 'E_qaoa1', 'B2u', 0.0, 0.0),
        ('DS-H3', 'E_qaoa1', 'C_strong', 0.0, 0.0), ('DS-H4', 'E_hwmodel', 'B2u', 0.0, 0.0),
        ('DS-H5', 'C_strong', 'C_shuf_sb', 0.04, 8.0)]


def check(cond, msg):
    print(('ok    ' if cond else 'FAIL  ') + msg)
    if not cond:
        FAIL.append(msg)


rd = lambda f: list(csv.DictReader(open(os.path.join(D, f))))
r2 = lambda x: float('%.2f' % (x + 1e-12 if x >= 0 else x - 1e-12))   # half away from zero at the displayed digit

# ------------------------------------------------------------------------------------------------ structure
runs = rd('qds1_runs.csv'); wrows = rd('qds1_worlds.csv')
worlds = [w['world'] for w in wrows]
fam = np.array([w['family'] for w in wrows])
check(len(worlds) == 24 and worlds == ['W%02d' % i for i in range(1, 25)], '24 worlds W01-W24')
check(all(int((fam == f).sum()) == 8 for f in ('F1', 'F2', 'F3')), '8 worlds in each of the families F1, F2, F3')
R = {(q['world'], q['arm'], int(q['run'])): q for q in runs}
check(len(runs) == 384 and set(R) == {(w, a, r) for w in worlds for a in ARMS for r in (1, 2)}, '384 runs: 24 worlds x 8 arms x 2 runs')
WD = {w['world']: w for w in wrows}
check(all(int(w['n_train']) == 24 and int(w['n_select']) == 32 and int(w['n_confirm']) == 48 for w in wrows), 'splits 24 / 32 / 48 in every world')
check(all(int(w['ref_none_select']) == 0 for w in wrows), 'library necessity: the primitive-only reference solves no SELECT target in any world')
conf = lambda q, c: int(q['confirm_%d' % c])
check(all(0 <= conf(q, c) <= 48 for q in runs for c in CUTS) and all(1 <= int(q['ttd']) <= 129 for q in runs), 'counts in range')


def auc_run(q, wts=(1, 1, 1, 1, 1)):
    return sum(w * conf(q, c) for c, w in zip(CUTS, wts)) / (sum(wts) * 48.0)


def ttd_run(q, horizon=128):
    t = int(q['ttd'])
    return float(t) if t <= horizon else float(horizon + 1)


def pw(f):
    return {a: np.array([np.mean([f(R[(w, a, r)]) for r in (1, 2)]) for w in worlds]) for a in ARMS}


AUC, TTD = pw(auc_run), pw(ttd_run)
E = {(e['world'], e['arm']): e for e in rd('qds1_per_world_endpoints.csv')}
check(all(abs(AUC[a][i] - float(E[(w, a)]['auc'])) < 1e-9 and TTD[a][i] == float(E[(w, a)]['ttd'])
          for i, w in enumerate(worlds) for a in ARMS), 'per-world AUC and TTD (192 world x arm values) recomputed from the runs')


# ------------------------------------------------------------------------------------------------ registered tests
def holm(p):
    m = len(p); order = sorted(range(m), key=lambda i: (p[i], i)); out = [0.0] * m; run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * p[i])); out[i] = run
    return out


def verdict(mean, delta, hi, padj):
    return 'REVERSED' if hi < 0 else ('SUPPORTED' if padj < ALPHA and mean >= delta else 'NOT_SUPPORTED')


def family(dsets, seed=OWN_SEED, adjust='holm'):
    n = len(dsets[0][2]); idx = np.random.default_rng(seed).integers(0, n, (N_BOOT, n)); res = {}
    for key, delta, d in dsets:
        bm = d[idx].mean(1)
        res[key] = dict(n=n, delta=delta, mean=float(d.mean()), ci=[float(x) for x in np.percentile(bm, [2.5, 97.5])],
                        p=(1 + int((bm <= delta).sum())) / (N_BOOT + 1))
    ks = list(res); ps = [res[k]['p'] for k in ks]
    adj = holm(ps) if adjust == 'holm' else ([min(1.0, len(ps) * p) for p in ps] if adjust == 'bonferroni' else ps)
    for k, a in zip(ks, adj):
        res[k]['padj'] = a; res[k]['verdict'] = verdict(res[k]['mean'], res[k]['delta'], res[k]['ci'][1], a)
    return res


def dsets(A=AUC, T=TTD, sel=None):
    s = slice(None) if sel is None else sel
    out = []
    for h, a, c, da, dt in HYPS:
        out.append(('%s/auc' % h, da, (A[a] - A[c])[s]))
        out.append(('%s/ttd' % h, dt, (T[c] - T[a])[s]))
    return out


H = {('%s/%s' % (r['hypothesis'], r['endpoint'])): r for r in rd('qds1_registered_hypotheses.csv')}
OWN = family(dsets())
for key, delta, d in dsets():
    r, o = H[key], OWN[key]; ep = key.split('/')[1]
    tol = 0.005 if ep == 'auc' else 1.0
    wtl = [int((d > 0).sum()), int((d == 0).sum()), int((d < 0).sum())]
    check(abs(o['mean'] - float(r['mean_difference'])) < 1e-8 and abs(float(d.std(ddof=1)) - float(r['sd'])) < 1e-7
          and wtl == [int(r['wins']), int(r['ties']), int(r['losses'])] and float(r['delta']) == delta,
          '%-9s mean %+.4f, W/T/L %d/%d/%d (delta %g) recomputed (mean within 1e-8, SD within 1e-7, W/T/L exact)' % (key, o['mean'], wtl[0], wtl[1], wtl[2], delta))
    check(abs(o['ci'][0] - float(r['ci95_low'])) <= tol and abs(o['ci'][1] - float(r['ci95_high'])) <= tol
          and abs(o['p'] - float(r['p_one_sided'])) <= 0.01,
          '%-9s own-stream 95%% CI [%.4f, %.4f], p %.4f vs registered [%.4f, %.4f], p %.4f (tolerance %g / 0.01)' % (
              key, o['ci'][0], o['ci'][1], o['p'], float(r['ci95_low']), float(r['ci95_high']), float(r['p_one_sided']), tol))
    check(o['verdict'] == r['verdict'], '%-9s own-stream verdict %s (own Holm p %.4f) = registered %s' % (key, o['verdict'], o['padj'], r['verdict']))
ks = list(H)
hp = holm([float(H[k]['p_one_sided']) for k in ks])
check(all(abs(a - float(H[k]['p_holm'])) < 1e-9 for a, k in zip(hp, ks)), 'Holm over 10 recomputed from the reported one-sided p-values')
check(all(verdict(float(H[k]['mean_difference']), float(H[k]['delta']), float(H[k]['ci95_high']), float(H[k]['p_holm'])) == H[k]['verdict'] for k in ks),
      'registered verdict rule reproduces every reported verdict from the reported values')


def composites(v):
    g = lambda i: v['DS-H%d' % i]
    m = {'SUPPORTED': 'BEYOND', 'REVERSED': 'BELOW', 'NOT_SUPPORTED': 'NOT_BEYOND'}
    return {'classical_downstream': 'CLASSICAL_KNOWLEDGE_WARM_START_IMPROVES_DOWNSTREAM' if g(1) == 'SUPPORTED' and g(5) == 'SUPPORTED' else
            'CLASSICAL_WARM_START_IMPROVES_DOWNSTREAM_KNOWLEDGE_NOT_SHOWN' if g(1) == 'SUPPORTED' else
            'CLASSICAL_WARM_START_BELOW_DEFAULT' if g(1) == 'REVERSED' else 'CLASSICAL_WARM_START_NO_DOWNSTREAM_BENEFIT_SHOWN',
            'qsim_downstream': 'QSIM_DOWNSTREAM_BENEFIT_OVER_CLASSICAL' if g(3) == 'SUPPORTED' and g(2) == 'SUPPORTED' else
            'QSIM_DOWNSTREAM_CONFLICTING' if g(3) == 'SUPPORTED' else 'QSIM_DOWNSTREAM_BELOW_CLASSICAL' if g(3) == 'REVERSED' else
            'QSIM_DOWNSTREAM_NO_BENEFIT_OVER_CLASSICAL',
            'qsim_vs_matched_null': 'QSIM_%s_MATCHED_NULL' % m[g(2)], 'hwmodel_vs_matched_null': 'HWMODEL_%s_MATCHED_NULL' % m[g(4)]}


CJ = json.load(open(os.path.join(D, 'qds1_composite_verdicts.json')))
for ep, name in (('auc', 'primary_auc'), ('ttd', 'co_primary_ttd')):
    own = composites({h: OWN['%s/%s' % (h, ep)]['verdict'] for h, *_ in HYPS})
    check(own == CJ[name], 'composites (%s): %s' % (ep, ', '.join(own.values())))
check(CJ['endpoint_agreement'] == {h: 'AGREE' if OWN[h + '/auc']['verdict'] == OWN[h + '/ttd']['verdict'] else 'DISAGREE' for h, *_ in HYPS},
      'endpoint agreement: AGREE for all five hypotheses')
check(CJ['frozen_verdict_status'] == 'OK' and CJ['supplementary_screen'] == 'PASS' and CJ['supplementary_screen_failures'] == 0,
      'reported: frozen verdict status OK; supplementary screen PASS, 0 failures (not re-run here)')
CEIL = np.array([int(WD[w]['observed_max_confirm']) for w in worlds])
for h, a, c, da, dt in HYPS:
    at = int((AUC[c] * 48 >= CEIL - 1e-9).sum()); fl = int((TTD[c] <= 1).sum()); ce = int(((TTD[c] >= 129) & (TTD[a] >= 129)).sum())
    ra, rt = H[h + '/auc'], H[h + '/ttd']
    check(at == int(ra['comparator_at_ceiling_worlds']) and fl == int(rt['comparator_at_floor_worlds']) and ce == int(rt['both_censored_worlds'])
          and ra['annotation'] == rt['annotation'] == '', '%s comparator at world ceiling %d/24, at TTD floor %d/24, both censored %d/24; no annotation applies' % (h, at, fl, ce))
check(abs(TTD['A_default'].mean() - TTD['C_strong'].mean() - 87.125) < 1e-9 and float('%.3f' % (AUC['C_strong'].mean() - AUC['A_default'].mean())) == 0.246,
      'headline: C_strong reaches the oracle-level SELECT count 87.125 evaluations sooner than A_default (restricted mean, censored at 129)')
check(abs((AUC['E_hwmodel'] - AUC['B2u']).mean() * 48 - 0.858) < 0.001, 'DS-H4 AUC difference = 0.86 CONFIRM targets averaged over the five cuts')

# ------------------------------------------------------------------------------------------------ descriptive
EXP = {  # mean CONFIRM (of 48) at cuts 8..128, AUC, TTD, % runs reaching the oracle level, inclusive CPU s at cut 128
    'A_default': ([31.23, 31.65, 32.15, 33.71, 39.44], 0.701, 96.83, 52.1, 1.23), 'B_rand': ([26.02, 30.15, 35.98, 42.27, 45.60], 0.750, 64.98, 91.7, 1.16),
    'B2u': ([38.50, 40.15, 41.90, 44.79, 45.73], 0.879, 33.96, 97.9, 2.58), 'C_shuf_sb': ([25.73, 29.23, 35.17, 41.46, 45.29], 0.737, 57.40, 93.8, 2.59),
    'C_strong': ([45.08, 45.35, 45.25, 45.54, 46.00], 0.947, 9.71, 100.0, 2.59), 'X_exact': ([45.33, 45.79, 45.52, 46.15, 46.17], 0.954, 6.67, 100.0, 2.69),
    'E_qaoa1': ([41.04, 41.63, 42.31, 45.04, 45.88], 0.900, 26.94, 95.8, 4.66), 'E_hwmodel': ([40.00, 41.52, 43.25, 45.04, 45.54], 0.897, 27.90, 95.8, 4.64)}
for a, (cc, au, tt, reach, cpu) in EXP.items():
    rs = [R[(w, a, r)] for w in worlds for r in (1, 2)]
    m = [r2(np.mean([conf(q, c) for q in rs])) for c in CUTS]
    rf = 100.0 * np.mean([int(q['ttd']) <= 128 for q in rs])
    cp = np.mean([float(q['cpu_s_128']) for q in rs])
    check(m == cc and float('%.3f' % AUC[a].mean()) == au and r2(TTD[a].mean()) == tt and float('%.1f' % rf) == reach and abs(cp - cpu) < 0.006,
          '%-9s CONFIRM @8..128 %s, AUC %.3f, TTD %.2f, %.1f%% reach oracle level, CPU@128 %.2f s' % (a, m, AUC[a].mean(), TTD[a].mean(), rf, cp))
nst = {a: sum(int(R[(w, a, r)]['n_starts']) < 8 for w in worlds for r in (1, 2)) for a in ARMS}
check(nst == {'A_default': 0, 'B_rand': 0, 'B2u': 0, 'C_shuf_sb': 17, 'C_strong': 16, 'X_exact': 0, 'E_qaoa1': 0, 'E_hwmodel': 0},
      'fewer than 8 distinct starts: C_strong 16/48 runs, C_shuf_sb 17/48, all other arms 0/48')
for a, k in (('A_default', 7), ('B_rand', 25)):
    rs = [R[(w, a, r)] for w in worlds for r in (1, 2)]
    check(sum(q['long_stopped_by_cap'] == 'true' for q in rs) == k and all(q['long_prefix_identical'] == 'true' for q in rs)
          and all(int(q['long_evals']) == 512 or q['long_stopped_by_cap'] == 'true' for q in rs),
          '%s long (512-evaluation) baseline stopped by the proposal cap in %d of 48 runs; prefix identical in 48/48' % (a, k))
ref = {k: np.mean([int(w[k]) for w in wrows]) for k in ('ref_all_default_confirm', 'ref_oracle_confirm')}
check(r2(ref['ref_oracle_confirm']) == 45.71 and r2(ref['ref_all_default_confirm']) == 30.79 and r2(ref['ref_oracle_confirm'] - ref['ref_all_default_confirm']) == 14.92,
      'references: oracle 45.71, all-items default 30.79, headroom 14.92 (gate >= 5)')
check(r2(np.mean([int(w['train_probes']) for w in wrows])) == 148.67 and r2(np.mean([float(w['train_probe_cpu_s']) for w in wrows])) == 1.41,
      'TRAIN-history probes: 148.67 per world on average, 1.41 CPU-s per world')
GB = {a: pw(lambda q: float(q['start_best_energy_gap']))[a] for a in ARMS}
GM = {a: pw(lambda q: float(q['start_mean_energy_gap']))[a] for a in ARMS}
cor = float(np.corrcoef(GB['B2u'] - GB['E_qaoa1'], AUC['E_qaoa1'] - AUC['B2u'])[0, 1])
check(int((GB['E_qaoa1'] < GB['B2u']).sum()) == 22 and int((GM['E_qaoa1'] < GM['B2u']).sum()) == 24
      and float('%.3f' % (GB['B2u'] - GB['E_qaoa1']).mean()) == 0.142 and float('%.3f' % GM['E_qaoa1'].mean()) == 0.164
      and float('%.3f' % GM['B2u'].mean()) == 0.373 and float('%.2f' % cor) == 0.44,
      'surrogate energy (post-hoc): QAOA starts have a lower best-start gap than the matched null in 22/24 worlds (mean -0.142) '
      'and a lower mean start gap in 24/24 (0.164 vs 0.373); correlation with the AUC difference %.2f' % cor)
check([float('%.3f' % GB[a].mean()) for a in ('X_exact', 'C_strong', 'E_qaoa1', 'E_hwmodel', 'B2u', 'B_rand', 'C_shuf_sb')] == [0.0, 0.003, 0.076, 0.092, 0.218, 0.411, 0.550]
      and float('%.1f' % GB['A_default'].mean()) == 56.9, 'best start energy gap per arm: X_exact 0.000, C_strong 0.003, E_qaoa1 0.076, E_hwmodel 0.092, B2u 0.218, B_rand 0.411, C_shuf_sb 0.550, A_default 56.9')

# equal measured CPU
EQ = rd('qds1_equal_cpu.csv'); ES = {(r['arm'], r['baseline'], int(r['cut'])): r for r in rd('qds1_equal_cpu_summary.csv')}
check(len(EQ) == 2880 and all(int(e['baseline_evals']) > 0 for e in EQ), '2,880 equal-CPU matches, every matched baseline had at least one evaluation')
eqi = {(e['world'], e['arm'], e['baseline'], int(e['run']), int(e['cut'])): e for e in EQ}
bad_mean = bad_ci = bad_cnt = 0
for (a, b, c), s in ES.items():
    d = np.array([np.mean([conf(R[(w, a, r)], c) - int(eqi[(w, a, b, r, c)]['baseline_confirm']) for r in (1, 2)]) for w in worlds])
    bm = d[np.random.default_rng(OWN_SEED + c).integers(0, 24, (N_BOOT, 24))].mean(1); lo, hi = np.percentile(bm, [2.5, 97.5])
    bad_mean += abs(d.mean() - float(s['mean_difference'])) > 1e-8
    bad_ci += abs(lo - float(s['ci95_low'])) > 0.25 or abs(hi - float(s['ci95_high'])) > 0.25
    ex = sum(eqi[(w, a, b, r, c)]['baseline_exhausted'] == 'true' for w in worlds for r in (1, 2))
    ev = np.mean([int(eqi[(w, a, b, r, c)]['baseline_evals']) for w in worlds for r in (1, 2)])
    bad_cnt += ex != int(s['baseline_exhausted_runs']) or abs(ev - float(s['baseline_evals_mean'])) > 0.01 or ex != (16 if a.startswith('E_') else 0)
check(len(ES) == 60 and bad_mean == 0, 'equal-CPU differences (6 arms x 2 baselines x 5 cuts) recomputed from the matched rows')
check(bad_ci == 0, 'equal-CPU own-stream intervals agree with the reported ones within 0.25 targets')
check(bad_cnt == 0, 'equal-CPU exhausted baselines: 16 of 48 matches for each QAOA arm at every cut and baseline, 0 for every other arm')
for (a, b), v in {('C_strong', 'A_default'): [2.71, 2.42, 0.50], ('C_strong', 'B_rand'): [-0.81, -0.77, -0.17], ('E_qaoa1', 'B_rand'): [-5.02, -3.75, -0.29],
                  ('E_qaoa1', 'A_default'): [-3.96, -3.46, -0.15], ('X_exact', 'B_rand'): [-0.60, -0.54, 0.00]}.items():
    m = [r2(float(ES[(a, b, c)]['mean_difference'])) for c in (8, 32, 128)]
    check(m == v, 'equal CPU, %s minus %s at cuts 8 / 32 / 128: %s CONFIRM targets' % (a, b, m))
x = ES[('X_exact', 'B_rand', 64)]
check(abs(float(x['mean_difference']) - 1 / 12) < 1e-9 and [float(x['ci95_low']), float(x['ci95_high'])] == [-0.0625, 0.3125],
      'equal CPU, X_exact minus B_rand at cut 64: +0.083 [-0.0625, +0.3125] (reported interval)')
PR = {(r['arm'], r['baseline'], r['variant'], int(r['cut'])): r for r in rd('qds1_projection_summary.csv')}
check(sum(int(r['baseline_capped_runs']) for r in PR.values()) == 0 and len(PR) == 120, 'projection summary (reported): 120 rows, no capped baseline cut')

# ------------------------------------------------------------------------------------------------ POST-HOC grid
G = {r['row']: r for r in rd('qds1_sensitivity_posthoc.csv')}
check(len(G) == 29 and all(G[k]['status'] == 'POST-HOC' for k in G if k != '00'), 'sensitivity grid: 29 rows (1 registered reference + 28 POST-HOC)')
L = lambda v: {'SUPPORTED': 'S', 'REVERSED': 'R'}.get(v, 'N')


def border(r):
    tol = 0.002 if r['key'].endswith('auc') else 0.5
    return abs(r['padj'] - ALPHA) <= 0.01 or abs(r['ci'][1]) <= tol


def with_keys(res):
    for k, v in res.items():
        v['key'] = k
    return res


def runlevel(rsel=None):
    out = []
    for h, a, c, da, dt in HYPS:
        for ep, delta in (('auc', da), ('ttd', dt)):
            f = auc_run if ep == 'auc' else ttd_run
            d = [(f(R[(w, a, r)]) - f(R[(w, c, r)])) * (1 if ep == 'auc' else -1) for w in worlds for r in (1, 2) if rsel in (None, r)]
            out.append(('%s/%s' % (h, ep), delta, np.array(d)))
    return out


variants = {}
lab = {r['row']: r['analysis'] for r in G.values()}
byname = {v: k for k, v in lab.items()}
for i, f in enumerate(('F1', 'F2', 'F3')):
    variants[byname['Leave out family %s (n = 16)' % f]] = family(dsets(sel=fam != f))
    variants[byname['Family %s only (n = 8)' % f]] = family(dsets(sel=fam == f))
for i, c in enumerate(CUTS):
    w = [0] * 5; w[i] = 1
    variants[byname[[v for v in lab.values() if v.startswith('AUC replaced by cut %d only' % c)][0]]] = family(dsets(A=pw(lambda q, w=w: auc_run(q, w))))
variants[byname['Linear budget weighting of cuts']] = family(dsets(A=pw(lambda q: auc_run(q, (8, 8, 16, 32, 64)))))
variants[byname['Log2-trapezoid weighting of cuts']] = family(dsets(A=pw(lambda q: auc_run(q, (1, 2, 2, 2, 1)))))
variants[byname['Run level, n = 48 (ignores clustering)']] = family(runlevel())
variants[byname['First run only']] = family(runlevel(1))
variants[byname['Second run only']] = family(runlevel(2))
variants[byname['Bonferroni instead of Holm']] = family(dsets(), adjust='bonferroni')
variants[byname['No multiplicity adjustment']] = family(dsets(), adjust='none')
for h in (8, 16, 32, 64):
    variants[byname['TTD censored at %d + 1' % h]] = family(dsets(T=pw(lambda q, h=h: ttd_run(q, h))))
for mode, name in (('comparator', 'Exclude comparator-ceiling worlds'), ('either', 'Exclude comparator- or arm-ceiling worlds')):
    res = {}
    for h, a, c, da, dt in HYPS:
        ca, aa = AUC[c] * 48 >= CEIL - 1e-9, AUC[a] * 48 >= CEIL - 1e-9
        keep = ~(ca | aa) if mode == 'either' else ~ca
        bad = (TTD[c] <= 1) | ((TTD[c] >= 129) & (TTD[a] >= 129)) | ((TTD[a] <= 1) if mode == 'either' else False)
        res.update(family([('%s/auc' % h, da, (AUC[a] - AUC[c])[keep])]))
        res.update(family([('%s/ttd' % h, dt, (TTD[c] - TTD[a])[~bad])]))
    ks2 = list(res); adj = holm([res[k]['p'] for k in ks2])
    for k, p in zip(ks2, adj):
        res[k]['padj'] = p; res[k]['verdict'] = verdict(res[k]['mean'], res[k]['delta'], res[k]['ci'][1], p)
    variants[byname[name]] = res
variants['00'] = OWN
agree, borderline, disagree = 0, [], []
for row, res in variants.items():
    with_keys(res)
    for k, r in res.items():
        rep = G[row][k.replace('/', '_')]
        if L(r['verdict']) == rep:
            agree += 1
        elif border(r):
            borderline.append('%s %s: reported %s, own stream %s (adjusted p %.4f)' % (lab[row], k, rep, L(r['verdict']), r['padj']))
        else:
            disagree.append('%s %s: reported %s, own %s' % (lab[row], k, rep, L(r['verdict'])))
not_rederived = sorted(set(G) - set(variants))
check(not disagree, 'POST-HOC grid: %d rows re-derived with the own stream: %d of %d letters agree, %d borderline, %d disagree %s' % (
    len(variants), agree, 10 * len(variants), len(borderline), len(disagree), disagree[:3]))
for b in borderline:
    print('      borderline (not counted as failure): ' + b)
check([lab[k] for k in not_rederived] == ['Wilcoxon / sign tests (Holm; nominal two-sided reversal)', 'Other bootstrap stream (a)', 'Other bootstrap stream (b)', 'Other bootstrap stream (c)'],
      'POST-HOC grid rows reported but not re-derived here: rank/sign tests and the three alternative registered bootstrap streams')
for row in ['03', '04']:
    pass
g = {lab[k]: G[k] for k in G}
check(all(g['AUC replaced by cut %d only%s' % (c, ' (final budget)' if c == 128 else '')]['DS-H1_auc'] == 'S' for c in CUTS)
      and g['AUC replaced by cut 64 only']['DS-H5_auc'] == 'N' and g['AUC replaced by cut 128 only (final budget)']['DS-H5_auc'] == 'N',
      'budget sensitivity (reported grid): DS-H1 AUC holds at every single cut; DS-H5 AUC not demonstrated at cut 64 or 128 alone')

print('ALL CHECKS PASSED' if not FAIL else '%d CHECK(S) FAILED' % len(FAIL))
sys.exit(1 if FAIL else 0)
