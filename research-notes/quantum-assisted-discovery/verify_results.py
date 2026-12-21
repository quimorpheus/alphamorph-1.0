#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 AlphaMorph Research
"""Recompute the derivable numerical claims of "From Classical Discovery to Quantum Computation" from the public data in data/.

    python3 -B verify_results.py            # requires Python 3.9+ and NumPy; no network, no quantum SDK

What is recomputed
  Q-WARM1  arm means over 18 worlds; H1-H5 mean differences and win/tie/loss counts (exact); 95% percentile bootstrap
           intervals over worlds (20,000 resamples; a different random stream from the registered analysis, so they agree
           to about +/-0.1); the relative gain of history-informed starts over random starts.
  Q-HW1    for each of the 8 synthetic instances (unadjusted, real-label circuits): the uniform mean energy (exact formula), the ideal p = 1 QAOA mean energy
           (own noiseless statevector simulation from the recorded angles), and the normalised retention
           r = (uniform - hardware) / (uniform - ideal) from the published per-circuit hardware mean energy (a published
           input: raw shots are not published, so it is range-checked, not regenerated); group medians; the
           SHUF-minus-REAL specificity contrast; circuit and shot totals; resource units; the Bell-state correlated fraction.
Not re-derived (reported from the frozen analyses; see CLAIMS.md): Holm-adjusted p-values, the hardware shot-bootstrap
intervals, the readout-null and noise-model columns, effective attenuation, hardware low-energy masses, and the per-instance downstream means. Downstream group
means are re-aggregated from the published per-instance means of two blocks; downstream discovery is not re-run. Registered verdicts are checked against the registered decision rule using the reported
Holm p-values and intervals. Q-WARM2 admission is checked against its gate columns.
Exit status 0 and the final line "ALL CHECKS PASSED" mean every check below held.
"""
import csv, json, math, os, sys
import numpy as np

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
FAIL = []


def check(cond, msg):
    print(('ok    ' if cond else 'FAIL  ') + msg)
    if not cond:
        FAIL.append(msg)


rd = lambda f: list(csv.DictReader(open(os.path.join(D, f))))

# ---------------------------------------------------------------------------------------------------- Q-WARM1
pw = rd('qwarm1_per_world.csv')
worlds = sorted({r['world'] for r in pw})
check(len(worlds) == 18 and sorted({r['family'] for r in pw}) == ['F1', 'F2', 'F3'], '18 worlds in 3 families')
val = {}
for r in pw:
    seeds = [float(r['confirm8_seed%d' % i]) for i in (1, 2, 3)]
    check_mean = abs(sum(seeds) / 3 - float(r['confirm8_mean'])) < 1e-5
    if not check_mean:
        FAIL.append('3-seed mean ' + r['world'] + r['arm'])
    val[(r['world'], r['arm'])] = float(r['confirm8_mean'])
arms = sorted({r['arm'] for r in pw})
mean = {a: float(np.mean([val[(w, a)] for w in worlds])) for a in arms}
EXPECT = {'C_sa': 42.37, 'B_rand': 27.48, 'C_shuf': 25.56, 'E_qaoa1': 40.80, 'B2u_randfilt': 36.65, 'X_exact': 45.50,
          'E_wsqaoa1': 45.70, 'B3_relax': 45.15, 'B2_randfilt': 43.17, 'D_sb': 46.00, 'E_qaoa1_raw': 27.31, 'A_conv': 31.91,
          'E_qaoa3': 42.94}
for a, e in EXPECT.items():
    check(round(mean[a], 2) == e, 'Q-WARM1 mean verified held-out discoveries @8, %-13s = %.2f of 48 (reported %.2f)' % (a, mean[a], e))
rel = mean['C_sa'] / mean['B_rand'] - 1
check(abs(rel - 0.542) < 0.0005, 'history-informed vs random starts: +%.1f%% relative' % (100 * rel))
rng = np.random.default_rng(20261221)
for h in rd('qwarm1_registered_hypotheses.csv'):
    d = np.array([val[(w, h['arm'])] - val[(w, h['comparator'])] for w in worlds])
    wtl = [int((d > 0).sum()), int((d == 0).sum()), int((d < 0).sum())]
    bm = d[rng.integers(0, 18, (20000, 18))].mean(1)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    ok = (abs(d.mean() - float(h['mean_difference'])) < 1e-3 and wtl == [int(h['wins']), int(h['ties']), int(h['losses'])]
          and abs(lo - float(h['ci95_low'])) < 0.25 and abs(hi - float(h['ci95_high'])) < 0.25)
    check(ok, '%s %s - %s: %+.2f, W/T/L %s, bootstrap 95%% [%+.2f, %+.2f] (registered [%+.2f, %+.2f]; verdict %s)' % (
        h['hypothesis'], h['arm'], h['comparator'], d.mean(), '/'.join(map(str, wtl)), lo, hi, float(h['ci95_low']),
        float(h['ci95_high']), h['registered_verdict']))
    v = h['registered_verdict']
    rule = ('SUPPORTED' if float(h['p_holm']) < 0.05 and float(h['mean_difference']) >= float(h['delta_registered']) else
            'REVERSED' if float(h['ci95_high']) < 0 else 'NOT_SUPPORTED')
    check(rule == v, '%s registered verdict consistent with its reported interval and Holm p (%s)' % (h['hypothesis'], v))


# ---------------------------------------------------------------------------------------------------- Q-HW1
def energies(q, M):
    idx = np.arange(1 << M)
    X = ((idx[:, None] >> np.arange(M)[None, :]) & 1).astype(float)
    h = np.asarray(q['h']); J = np.triu(np.asarray(q['J_upper']), 1)
    return q['c'] + X @ h + np.einsum('bi,ij,bj->b', X, J, X)


def qaoa_p1_mean(E, M, gamma, beta):
    """Noiseless p = 1 QAOA: |+>^M, cost phase exp(-i*gamma*E_norm), mixer exp(-i*beta*X) on every qubit."""
    en = (E - E.min()) / (E.max() - E.min())
    psi = np.exp(-1j * gamma * en) / math.sqrt(1 << M)
    c, s = math.cos(beta), -1j * math.sin(beta)
    for q in range(M):
        v = psi.reshape((1 << (M - 1 - q), 2, 1 << q))
        a0, a1 = v[:, 0, :].copy(), v[:, 1, :].copy()
        v[:, 0, :] = c * a0 + s * a1
        v[:, 1, :] = s * a0 + c * a1
    p = np.abs(psi) ** 2
    return float(p @ E), float(p.sum())


inst = json.load(open(os.path.join(D, 'qhw1_instances.json')))['instances']
hwm = {(r['backend'], r['instance'], r['circuit']): r for r in rd('qhw1_hardware_mean_energies.csv')}
res = {(r['backend'], r['instance']): r for r in rd('qhw1_instance_results.csv')}
groups = {}
for I in inst:
    M = I['M']; E = energies(I['qubo'], M)
    mu_u = float(E.mean())
    check(abs(mu_u - I['mean_energy_uniform']) < 1e-9 and abs(mu_u - (I['qubo']['c'] + sum(I['qubo']['h']) / 2 + np.triu(np.asarray(I['qubo']['J_upper']), 1).sum() / 4)) < 1e-9,
          '%s uniform mean energy %.4f (exact)' % (I['label'], mu_u))
    mi, norm = qaoa_p1_mean(E, M, *I['qaoa_params_real'])
    check(abs(norm - 1) < 1e-9 and abs(mi - I['mean_energy_ideal']) < 1e-6, '%s ideal p=1 QAOA mean energy %.5f (own statevector simulation)' % (I['label'], mi))
    check(abs(float(E[I['ideal_samples']].mean()) - mi) < 0.25, '%s 2,048 recorded ideal samples consistent with the ideal mean' % I['label'])
    check(sorted(np.argsort(E, kind='stable')[:8].tolist()) == sorted(I['exact_top8']) or
          abs(np.sort(E)[7] - np.sort(E)[8]) < 1e-12, '%s exact eight lowest-energy states' % I['label'])
    for (bk, lab_, tag), hrow in sorted(hwm.items()):
        if lab_ != I['label']:
            continue
        check(hrow['shots'] == '2048' and int(hrow['M']) == M and E.min() - 1e-9 <= float(hrow['mean_energy']) <= E.max() + 1e-9,
              '%s %s %s: hardware mean energy %.4f over 2,048 shots (within the energy range)' % (I['label'], bk, tag, float(hrow['mean_energy'])))
        if tag != 'REAL':
            continue
        r = (mu_u - float(hrow['mean_energy'])) / (mu_u - mi)
        row = res[(bk, I['label'])]
        check(abs(r - float(row['retention'])) < 1e-5, '%s %s retention r = %.4f (reported %s)' % (I['label'], bk, r, row['retention']))
        groups.setdefault((bk, M), []).append(r)
        if row['specificity_label'] != 'NOT_TESTED':
            dsp = float(hwm[(bk, I['label'], 'SHUF')]['mean_energy']) - float(hrow['mean_energy'])
            check(abs(dsp - float(row['specificity_contrast_hardware'])) < 1e-4, '%s specificity contrast (SHUF - REAL) %+.3f' % (I['label'], dsp))
            idl = I['mean_energy_ideal_shuffled_circuit_on_real'] - mi
            check(abs(idl - float(row['specificity_contrast_ideal'])) < 1e-4, '%s ideal specificity contrast %+.3f' % (I['label'], idl))
            lo, hi = float(row['specificity_ci95_low']), float(row['specificity_ci95_high'])
            lab = 'REAL_BETTER' if lo > 0 else 'SHUF_BETTER' if hi < 0 else 'UNRESOLVED'
            check(lab == row['specificity_label'], '%s specificity label %s consistent with its interval' % (I['label'], lab))
med = {k: float(np.median(v)) for k, v in groups.items()}
for k, e in {('kingston', 16): 0.8095, ('fez', 16): 0.6202, ('kingston', 12): 0.6191}.items():
    check(len(groups[k]) == 4 and abs(med[k] - e) < 5e-5, 'median retention %s n=%d: %.4f (4 instances)' % (k[0], k[1], med[k]))
for k in groups:
    rows = [res[(k[0], I['label'])] for I in inst if I['M'] == k[1]]
    pos = sum(float(r['retention_ci95_low']) > 0 for r in rows)
    print('info  %s n=%d: %d of 4 instances with retention interval above 0' % (k[0], k[1], pos))
lab = {}
for r in res.values():
    if r['backend'] == 'kingston':
        lab[r['specificity_label']] = lab.get(r['specificity_label'], 0) + 1
check(lab == {'REAL_BETTER': 1, 'SHUF_BETTER': 2, 'UNRESOLVED': 5}, 'Kingston specificity labels: %s' % lab)
ex = rd('qhw1_execution.csv')
oc = sum(int(r['optimization_circuits']) for r in ex); os_ = sum(int(r['optimization_shots']) for r in ex)
check(oc == 20 and os_ == 40960, 'optimization circuits %d, optimization measurement shots %d' % (oc, os_))
check(oc * 2048 == os_ and all(r['shots_per_circuit'] == '2048' for r in ex), '2,048 shots per circuit')
check(sum(int(r['shots_total']) for r in ex) == 53248 and sum(int(r['circuits']) for r in ex) == 26, 'including readout checks: 26 circuits, 53,248 shots')
check(len(hwm) == 20 and sum(int(r['shots']) for r in hwm.values()) == 40960 and
      sum(1 for k in hwm if k[0] == 'kingston') == 16 and sum(1 for k in hwm if k[0] == 'fez') == 4,
      'per-circuit hardware summaries: 20 circuits (Kingston 16, Fez 4) x 2,048 = 40,960 shots')
check(all(r['processor'] == 'Heron r2' and r['processor_qubits'] == '156' for r in ex), 'both processors: Heron r2, 156 qubits; circuits used 12 or 16')
b = rd('bell_validation.csv')
check(len(b) == 1 and set(b[0]) == {'backend', 'processor', 'shots', 'correlated_outcomes_00_or_11', 'charged_resource_units', 'date_utc'},
      'Bell check published as one summary row (no outcome distribution)')
n = int(b[0]['shots']); cor = int(b[0]['correlated_outcomes_00_or_11'])
check((n, cor) == (4000, 3937) and round(100 * cor / n, 1) == 98.4, 'Bell-state check: %d of %d correlated = %.2f%%' % (cor, n, 100 * cor / n))
ru = sum(float(r['charged_resource_units']) for r in ex) + float(b[0]['charged_resource_units'])
check(abs(ru - 0.395226) < 1e-6, 'resource units, Bell + three jobs: %.6f' % ru)
e5 = {}
for r in rd('qhw1_downstream_confirm8.csv'):
    e5.setdefault((int(r['M']), r['start_source']), []).append(float(r['confirm8_mean_of_2_blocks']))
want = {(16, 'HW_REAL'): 44.38, (16, 'HW_SHUF'): 40.88, (16, 'IDEAL'): 42.62, (16, 'UNIF'): 32.5, (16, 'EXACT'): 48.0,
        (12, 'HW_REAL'): 40.38, (12, 'HW_SHUF'): 44.75, (12, 'IDEAL'): 44.25, (12, 'UNIF'): 41.62, (12, 'EXACT'): 44.75}
for k, e in want.items():
    m = float(np.mean(e5[k]))
    check(len(e5[k]) == 4 and abs(m - e) < 0.006, 'downstream (descriptive, Kingston n=%d) %-7s %.2f of 48' % (k[0], k[1], m))
q2 = rd('qwarm2_screen.csv')
check(sorted(r['generator_revision'] for r in q2) == ['Q2-DEEP', 'Q2-TAIL', 'Q2-TAILDEEP'] and all(r['worlds'] == '12' for r in q2),
      'Q-WARM2: exactly the three declared revisions, 12 worlds each')
for r in q2:
    hp = int(r['worlds_with_headroom_ge4']) >= 8; cp = int(r['worlds_exact_at_ceiling']) <= 4
    sp = r['sanity_primitive_only_select_zero'] == 'True' and int(r['sanity_worlds_failing_pool_order_solvability']) == 0 and float(r['sanity_generator_rejection_rate']) <= 0.25
    check((hp, cp, sp, hp and cp and sp) == (r['headroom_pass'] == 'True', r['ceiling_pass'] == 'True', r['sanity_pass'] == 'True', r['admitted'] == 'True'),
          'Q-WARM2 %s: headroom %s, ceiling %s, sanity %s (pool-order solvability failing in %s of 12 worlds) -> admitted %s' % (
              r['generator_revision'], hp, cp, sp, r['sanity_worlds_failing_pool_order_solvability'], hp and cp and sp))
sc = {r['arm']: r for r in rd('qwarm1_start_counts.csv')}
short = {a: int(r['runs_with_fewer_than_8_distinct_starts']) for a, r in sc.items()}
check(set(sc) == set(arms) and len(arms) == 13 and all(int(r['runs']) == 54 for r in sc.values())
      and short == {a: {'D_sb': 15, 'C_sa': 3, 'C_shuf': 3}.get(a, 0) for a in arms},
      'recorded start-count summaries: 13 arms x 54 runs; fewer than 8 distinct starts in 15 (simulated bifurcation), 3 (history), 3 (shuffled history), 0 (others)')
check(not any(r['admitted'] == 'True' for r in q2) and open(os.path.join(D, 'qwarm2_verdict.txt')).read().strip() == 'NO_DISCRIMINATING_REGIME_FOUND',
      'Q-WARM2: no generator revision admitted (NO_DISCRIMINATING_REGIME_FOUND)')
print('ALL CHECKS PASSED' if not FAIL else '%d CHECK(S) FAILED' % len(FAIL))
sys.exit(1 if FAIL else 0)
