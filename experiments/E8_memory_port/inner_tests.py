"""AM-0014 inner tests: the AM-0002 tests ported to the published-code port plus closure / guard / comparator controls.

Run (clean interpreter, cwd = this directory, no dev tree on sys.path):
  env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 AM0014_PUBLIC_ROOT=<published tree> \
      <python3.9> -m unittest -v inner_tests
The file is named `inner_tests.py` (not `test_*.py`) so the repository's unittest discovery does not collect it in the dev interpreter
(there it would import the dev `degenbrain`); `tests/test_e8_am0014_port.py` runs it in the clean subprocess.

The AM-0002 test classes T1-T9 keep their assertions; only the import header and file paths changed (see README.md for the list of
dropped / moved / adapted tests). Synthetic only: no network, no database, no writes outside a temp dir.
"""
import ast
import atexit
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import public_boot  # noqa: E402
import compare  # noqa: E402
INFO = public_boot.boot()
AM = HERE
_spec = importlib.util.spec_from_file_location("am0014_memory_audit", os.path.join(AM, "memory_audit.py"))
A = importlib.util.module_from_spec(_spec)
sys.modules["am0014_memory_audit"] = A
_spec.loader.exec_module(A)
from degenbrain import bench_stats as BS  # noqa: E402
from degenbrain.circuits import engine as E, memory as M  # noqa: E402

_CACHE = {}
PROCS = min(7, os.cpu_count() or 1)
QUICK_ARGS = dict(n_planted=6, n_null=6, procs=1, n_props=200, secondary=False, tab_tokens=120)    # = `memory_audit.py --quick`


def full_report():
    """The registered report, recomputed once per test run (100 planted + 300 null seeds, 2 genomes x 4 arms, 2,000 property sets,
    engagement table), without the descriptive secondary runs."""
    if "full" not in _CACHE:
        _CACHE["full"] = A.build_report(procs=PROCS, secondary=False)
    return _CACHE["full"]


def band(rep, name):
    return [b for b in rep["bands"] if b["band"] == name][0]


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def load_json(*parts):
    with open(os.path.join(AM, *parts)) as f:
        return json.load(f)


def clean_env(**extra):
    env = dict((k, v) for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"))
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return env


# ---- background quick runs (N1 corruptions, N4 hash seeds): started once, in parallel with the long tests --------------------------
_RUNNER = r"""
import importlib.util, sys
here, which = sys.argv[1], sys.argv[2]
sys.path.insert(0, here)
s = importlib.util.spec_from_file_location('am0014_memory_audit', here + '/memory_audit.py')
m = importlib.util.module_from_spec(s)
sys.modules['am0014_memory_audit'] = m
s.loader.exec_module(m)
if which == 'seed_planted':
    m.SEEDS['planted'] = (5001, 6)                                   # (a) planted seed range 5001 instead of 5000
elif which == 'r6_seed8':
    _orig = m.engagement_table_synthetic                              # (b) R6 table with SyntheticFeed seed 8 instead of 7
    m.engagement_table_synthetic = lambda seed=7, n_tokens=400: _orig(8, n_tokens)
elif which == 'unl_genome':
    m.GENOMES['unl'] = (8, 450000)                                    # (c) UNL genome mem_base_w_ppm 450000 instead of 500000
elif which != 'none':
    raise SystemExit('unknown corruption ' + which)
rep = m.build_report(n_planted=6, n_null=6, procs=1, n_props=200, secondary=False, tab_tokens=120)
print(m.report_sha(rep))
sys.stdout.write(m.report_json(rep))
"""
_QUICK = {"dir": None, "procs": {}, "out": {}}
QUICK_JOBS = (("hs1", "none", "1"), ("hs2", "none", "2"), ("seed_planted", "seed_planted", "0"), ("r6_seed8", "r6_seed8", "0"),
              ("unl_genome", "unl_genome", "0"))


def start_quick_runs():
    if _QUICK["dir"]:
        return
    _QUICK["dir"] = tempfile.mkdtemp(prefix="am0014_quick_")
    atexit.register(shutil.rmtree, _QUICK["dir"], True)
    for label, which, hs in QUICK_JOBS:
        out = open(os.path.join(_QUICK["dir"], label + ".out"), "w")
        err = open(os.path.join(_QUICK["dir"], label + ".err"), "w")
        _QUICK["procs"][label] = subprocess.Popen([sys.executable, "-c", _RUNNER, HERE, which], cwd=HERE, stdout=out, stderr=err,
                                                  env=clean_env(PYTHONHASHSEED=hs))


def quick_result(label):
    """(sha, report dict) of a background quick run (waits for it)."""
    start_quick_runs()
    p = _QUICK["procs"][label]
    rc = p.wait()
    err = open(os.path.join(_QUICK["dir"], label + ".err")).read()
    assert rc == 0, "%s failed rc=%s: %s" % (label, rc, err[-800:])
    txt = open(os.path.join(_QUICK["dir"], label + ".out")).read()
    sha, body = txt.split("\n", 1)
    return sha, json.loads(body)


def quick_inprocess():
    start_quick_runs()                  # the five background quick runs (N1, N4) overlap with this in-process run and the long tests
    if "quick" not in _CACHE:
        rep = A.build_report(**QUICK_ARGS)
        _CACHE["quick"] = (A.report_sha(rep), rep)
    return _CACHE["quick"]


class T1Pins(unittest.TestCase):
    """B1 characterisation: the real Episodic.retrieve + engine.hippo_drive (VERIFIED at design stage, re-measured here)."""

    def test_default_genome_baseline_only_is_inert(self):
        r, d = A.drive_case(0, 12, 5, 250_000)
        self.assertEqual((r["n"], r["n_own"], r["n_base"], r["neff_ppm"]), (5, 0, 5, 1_250_000))
        self.assertEqual(d, (0, 1))

    def test_one_ppm_switch(self):
        r8, d8 = A.drive_case(1, 10, 8, 250_000)
        self.assertEqual(r8["neff_ppm"], 1_999_999)
        self.assertEqual(d8, (0, 1))
        r5, d5 = A.drive_case(1, 10, 5, 250_000)
        self.assertEqual(r5["neff_ppm"], 2_000_000)
        self.assertEqual(d5, (112000, -1))

    def test_polarity_flip(self):
        self.assertEqual(A.drive_case(2, 10, 5, 500_000, 80_000, -150_000)[1][1], -1)
        self.assertEqual(A.drive_case(3, 10, 5, 500_000, 80_000, -150_000)[1][1], 1)

    def test_unlock_iff_k_times_w_ge_2e6_whole_grid(self):
        on, n_all, iff = A.baseline_only_grid()
        self.assertEqual((on, n_all), (33, 168))
        self.assertTrue(iff)
        # independent re-derivation of the count from the closed-form condition
        self.assertEqual(sum(1 for k in range(1, 9) for w in range(0, 500_001, 25_000) if k * w >= 2_000_000), 33)

    def test_pins_function_ok(self):
        self.assertTrue(A.characterisation_pins()["ok"])

    def test_drive_map_matches_real_function(self):
        rows = A.drive_map([5, 8], [250_000, 500_000], [0, 1, 2], [0, 10])
        self.assertEqual(len(rows), 2 * 2 * 3 * 2)
        for r in rows:
            r2, d2 = A.drive_case(r["n_own"], r["n_base"], r["k"], r["w"])
            self.assertEqual((r["neff_ppm"], r["activation"], r["polarity"]), (r2["neff_ppm"], d2[0], d2[1]))
        x = [r for r in rows if (r["k"], r["w"], r["n_own"], r["n_base"]) == (8, 250_000, 1, 10)][0]
        self.assertEqual((x["neff_ppm"], x["activation"]), (1_999_999, 0))

    def test_negative_control_wrong_threshold_would_fail(self):
        # a reconstruction that ignored the own-total cap on baseline weight is detectably different
        wrong = A.PPM * 1 + 250_000 * 10
        self.assertNotEqual(wrong, A.drive_case(1, 10, 8, 250_000)[0]["neff_ppm"])


class T2Neff(unittest.TestCase):
    def test_reconstruction_examples(self):
        self.assertEqual(A.neff_from_counts(0, 5, 5, 250_000), 1_250_000)
        self.assertEqual(A.neff_from_counts(1, 7, 8, 250_000), 1_999_999)           # cap: 1e6*1//7 = 142857 -> 1e6+7*142857
        self.assertEqual(A.neff_from_counts(1, 4, 5, 250_000), 2_000_000)
        self.assertEqual(A.neff_from_counts(2, 3, 5, 900_000), 3_500_000)           # w clamped to 500000; 3*500000 <= 2e6: no own-cap
        self.assertEqual(A.neff_from_counts(2, 5, 8, 500_000), 4_000_000)           # 5*500000 > 2e6: base weight capped to 1e6*2//5 = 400000
        self.assertEqual(A.neff_from_counts(0, 0, 5, 250_000), 0)

    def test_property_2000_sets(self):
        res = A.property_check(2000)
        self.assertEqual(res["n_sets"], 2000)
        self.assertEqual(res["violations"], dict((k, 0) for k in res["violations"]))
        self.assertEqual(len(res["violations"]), 6)

    def test_negative_control_visibility_breaks_property(self):
        class Leaky(A.CFEpisodic):
            def _near(self, vec, query_obs, query_ts, match):
                return M.Episodic._near(self, vec, 10 ** 9, 10 ** 9, lambda s: match(s) or (s == A.CF_SRC and match(M.BASELINE)))
        res = A.property_check(300, cls=Leaky)
        self.assertGreater(res["violations"]["visibility"], 0)

    def test_negative_control_unpooled_cf_breaks_equivalence(self):
        class NoPool(A.CFEpisodic):
            def _near(self, vec, query_obs, query_ts, match):
                return M.Episodic._near(self, vec, query_obs, query_ts, match)
        res = A.property_check(300, cls=NoPool)
        self.assertGreater(res["violations"]["cf_pool_equiv"], 0)

    def test_engagement_stratified_hand_example(self):
        genomes = {"a": {"mem_k": 5, "mem_base_w_ppm": 250_000}, "b": {"mem_k": 8, "mem_base_w_ppm": 500_000}}
        decs = [("a", {"mem_own": 0, "mem_base": 5, "mem_n": 5, "mem_ret": 90_000, "action": "skip"}),      # neff 1.25e6 -> off
                ("a", {"mem_own": 1, "mem_base": 4, "mem_n": 5, "mem_ret": 90_000, "action": "enter"}),     # 2.0e6 -> on
                ("b", {"mem_own": 0, "mem_base": 8, "mem_n": 8, "mem_ret": 90_000, "action": "skip"}),      # 4.0e6 -> on
                ("b", {"mem_own": 0, "mem_base": 0, "mem_n": 0, "mem_ret": 0, "action": "skip"})]           # nothing -> off
        e = A.engagement(decs, genomes)
        self.assertEqual((e["n"], e["engaged"], e["entries"]), (4, 2, 1))
        self.assertEqual((e["own_pos"]["n"], e["own_pos"]["engaged"]), (1, 1))
        self.assertEqual((e["own_zero"]["n"], e["own_zero"]["engaged"]), (3, 1))
        self.assertEqual((e["recall_pos"]["n"], e["recall_pos"]["engaged"]), (3, 2))


class T3CFEpisodic(unittest.TestCase):
    def _fill(self, m, with_cf):
        for i in range(6):
            m.add("o%d" % i, "t%d" % i, [3000 + 50 * i] * 10, 10_000 * i, 1, 1, 10 + i, 10 + i, source=M.own_source("c0"))
            m.add("b%d" % i, "t%d" % (10 + i), [3000 + 80 * i] * 10, -5_000 * i, 1, 1, 10 + i, 10 + i, source=M.BASELINE)
        if with_cf:
            for i in range(6):
                m.add("c%d" % i, "t%d" % (20 + i), [3010 + 30 * i] * 10, 7_000 * i, 1, 1, 12 + i, 12 + i, source=A.CF_SRC)

    def test_parity_without_cf(self):
        a, b = A.CFEpisodic(), M.Episodic()
        self._fill(a, False)
        self._fill(b, False)
        for k in (1, 3, 5, 8):
            for w in (0, 250_000, 500_000):
                self.assertEqual(a.retrieve([3000] * 10, 100, 100, k=k, cand="c0", base_w_ppm=w),
                                 b.retrieve([3000] * 10, 100, 100, k=k, cand="c0", base_w_ppm=w))

    def test_plain_episodic_ignores_cf_but_cfepisodic_pools_it(self):
        plain, cf = M.Episodic(), A.CFEpisodic()
        self._fill(plain, True)
        self._fill(cf, True)
        r0 = plain.retrieve([3000] * 10, 100, 100, k=8, cand="c0", base_w_ppm=500_000)
        r1 = cf.retrieve([3000] * 10, 100, 100, k=8, cand="c0", base_w_ppm=500_000)
        self.assertTrue(all(e["source"] != A.CF_SRC for e in r0["episodes"]))
        self.assertTrue(any(e["source"] == A.CF_SRC for e in r1["episodes"]))
        self.assertTrue(all(e["role"] == "baseline" for e in r1["episodes"] if e["source"] == A.CF_SRC))
        self.assertLessEqual(sum(e["weight_ppm"] for e in r1["episodes"] if e["role"] == "baseline"),
                             sum(e["weight_ppm"] for e in r1["episodes"] if e["role"] == "own"))

    def test_cf_only_unlocks_drive_only_with_unl_genome(self):
        m = A.CFEpisodic()
        for i in range(8):
            m.add("c%d" % i, "t%d" % i, [4000 + i] * 10, 90_000, 1, 1, 5, 5, source=A.CF_SRC)
        r5 = m.retrieve([4000] * 10, 100, 100, k=5, cand="c0", base_w_ppm=250_000)
        r8 = m.retrieve([4000] * 10, 100, 100, k=8, cand="c0", base_w_ppm=500_000)
        self.assertEqual(E.hippo_drive(r5)[0], 0)
        self.assertGreater(E.hippo_drive(r8)[0], 0)

    def test_overrides_only_near(self):
        mine = set(A.CFEpisodic.__dict__) - {"__module__", "__doc__", "__dict__", "__weakref__", "__qualname__",
                                             "__firstlineno__", "__static_attributes__"}
        self.assertEqual(mine, {"_near"})


class T4Metric(unittest.TestCase):
    def _cells(self, rets, wave=0, off=0):
        return [{"wave": wave, "ret": r, "i": off + j} for j, r in enumerate(rets)]

    def test_perfect_rank_is_one_and_reversed_is_minus_one(self):
        cells = self._cells([10, 20, 40])
        u, ws = A.contrib(cells, {0: 1, 1: 2, 2: 3}, [0, 1, 2])
        self.assertAlmostEqual(sum(u) / 3, 1.0, 9)
        # hand computation: z = [-sqrt(1.5), 0, sqrt(1.5)] for both -> u = [1.5, 0, 1.5]
        self.assertEqual([round(x, 9) for x in u], [1.5, 0.0, 1.5])
        u2, _ = A.contrib(cells, {0: 3, 1: 2, 2: 1}, [0, 1, 2])
        self.assertAlmostEqual(sum(u2) / 3, -1.0, 9)

    def test_ties_use_midranks(self):
        cells = self._cells([1, 2, 3])
        u, _ = A.contrib(cells, {0: 5, 1: 5, 2: 9}, [0, 1, 2])
        # score ranks [0.5, 0.5, 2] -> z = [-1/sqrt(2), -1/sqrt(2), sqrt(2)]; return z = [-sqrt(1.5), 0, sqrt(1.5)]
        s2, s15 = 2 ** 0.5, 1.5 ** 0.5
        exp = [(1 / s2) * s15, 0.0, s2 * s15]
        for a, b in zip(u, exp):
            self.assertAlmostEqual(a, b, 9)

    def test_constant_score_wave_contributes_zero_not_excluded(self):
        cells = self._cells([1, 2, 3, 4], wave=0) + self._cells([4, 3, 2, 1], wave=1, off=4)
        u, ws = A.contrib(cells, {i: 7 for i in range(8)}, list(range(8)))
        self.assertEqual((len(u), set(u)), (8, {0.0}))
        self.assertEqual(sorted(set(ws)), [0, 1])

    def test_constant_return_wave_excluded_and_short_wave_skipped(self):
        cells = self._cells([5, 5, 5, 5], wave=0) + self._cells([1, 2, 3], wave=1, off=4) + self._cells([1, 9], wave=2, off=7)
        u, ws = A.contrib(cells, {i: i for i in range(9)}, list(range(9)))
        self.assertEqual(set(ws), {1})
        self.assertEqual(len(u), 3)

    def test_inert_arm_ic_is_exactly_zero_and_oracle_positive_on_planted(self):
        cells = A.make_world("planted", 5000, 0.0, 0.003)
        held = [c["i"] for c in cells if c["wave"] >= A.N_DISC]
        zero, ws = A.contrib(cells, {c["i"]: 0 for c in cells}, held)
        self.assertEqual(BS.mean_test(zero, ws)["mean"], 0.0)
        o, ow = A.contrib(cells, {c["i"]: c["oracle"] for c in cells}, held)
        self.assertGreater(BS.mean_test(o, ow)["mean"], 0.3)

    def test_world_is_deterministic_and_registered_shape(self):
        a, b = A.make_world("planted", 5001, 0.0, 0.003), A.make_world("planted", 5001, 0.0, 0.003)
        self.assertEqual(a, b)
        self.assertEqual((len(a), A.G, A.MC, A.Z, A.N_DISC), (1500, 60, 25, 12, 36))
        self.assertEqual(len([c for c in a if c["wave"] >= A.N_DISC]), 600)
        self.assertTrue(all(c["r"] - c["d"] >= 100 and c["r"] - c["d"] <= 2000 for c in a))
        n = A.make_world("null", 6001, 0.0, 0.003)
        self.assertTrue(all(c["oracle"] == 0 for c in n))
        self.assertFalse(any(c["own"] for c in a))


class T5Leakage(unittest.TestCase):
    def test_audit_raises_on_hand_made_leak_and_passes_clean(self):
        truth = {"t1": 100, "t2": 250}
        self.assertEqual(A.leakage_audit([(300, ["t1", "t2"]), (101, ["t1"])], truth), 2)
        with self.assertRaises(A.LeakageError) as cm:
            A.leakage_audit([(300, ["t1"]), (250, ["t2"])], truth)       # t2 resolved AT the query obs = leak
        self.assertEqual(cm.exception.violations, [(250, "t2", 250)])
        with self.assertRaises(A.LeakageError):
            A.leakage_audit([(100, ["t2"])], truth)

    def test_peek_control_is_caught_and_honest_arms_are_clean(self):
        cells = A.make_world("null", 6000, 0.0, 0.003)
        _, lk_peek = A.run_arm(cells, "peek", 6000, 8, 500_000)
        self.assertGreater(lk_peek, 0)
        for arm in ("prod", "cf", "shuf"):
            self.assertEqual(A.run_arm(cells, arm, 6000, 8, 500_000)[1], 0, arm)

    def test_run_arm_is_deterministic(self):
        cells = A.make_world("planted", 5002, 0.0, 0.003)
        a = A.run_arm(cells, "shuf", 5002, 8, 500_000)
        b = A.run_arm(cells, "shuf", 5002, 8, 500_000)
        self.assertEqual(a, b)


class T6Registered(unittest.TestCase):
    """R3-R5 from the registered run. A band the run misses is a FAILED band that the report must state; these tests check that
    the bands are the frozen ones and that the recorded result is consistent with the recorded value (no silent edits)."""

    def test_bands_are_the_frozen_ones(self):
        rep = full_report()
        self.assertFalse(rep["quick_run"])
        self.assertEqual(rep["registered"]["bands"], A.BANDS)
        self.assertEqual(A.BANDS, {"r3_ratio": 0.80, "r3_n_held": 500, "r3_power": 0.80, "r4_cover": 0.93, "r4_false_imp": 0.07,
                                   "r5_peek_raise": 1.0, "r5_noguard_false_imp": 0.50, "r5_shuf_cover": 0.93,
                                   "r5_shuf_planted_lcb": 0.10})
        self.assertEqual(rep["registered"]["planted_seeds"], [5000, 100])
        self.assertEqual(rep["registered"]["null_seeds"], [6000, 300])
        self.assertEqual((A.EMIN, A.ALPHA, A.CF_RATE), (0.20, 0.05, 0.3))
        self.assertEqual(A.GENOMES, {"def": (5, 250_000), "unl": (8, 500_000)})

    def test_r3_planted_unl(self):
        rep = full_report()
        p = rep["r3_planted_L0"]
        self.assertEqual(p["n_seeds"], 100)
        self.assertGreaterEqual(p["n_held_min"], 500)
        self.assertEqual(band(rep, "A4_n_held")["result"], "PASS")
        u = p["g"]["unl"]
        self.assertGreater(p["oracle_ic"], 0.5)                       # the plant is strong
        self.assertAlmostEqual(u["ratio_cf_over_oracle"], u["cf"]["ic"] / p["oracle_ic"], 3)
        self.assertEqual(band(rep, "A4_ratio")["result"], "PASS" if u["ratio_cf_over_oracle"] >= 0.8 else "FAILED")
        self.assertEqual(band(rep, "A4_power")["result"], "PASS" if u["holm_improvement_rate"] >= 0.8 else "FAILED")
        # DEF genome: CF episodes never reach the circuit-visible drive (engagement exactly 0), PROD inert
        d = p["g"]["def"]
        self.assertEqual(d["cf"]["eng"], 0.0)
        self.assertEqual(d["holm_improvement_rate"], 0.0)
        self.assertEqual(d["prod"]["eng"], 0.0)
        self.assertLess(abs(d["prod"]["ic"]), 0.02)                    # sparse baseline recall (p=0.003) carries ~no information
        self.assertLess(abs(u["prod"]["ic"]), 0.02)
        self.assertLess(u["prod"]["eng"], 0.5)                          # PROD rarely reaches neff >= 2 even with the unlocked genome

    def test_r4_null_calibration_recorded_honestly(self):
        rep = full_report()
        n = rep["r4_r5_null_L0"]
        self.assertEqual(n["n_seeds"], 300)
        for g in ("def", "unl"):
            self.assertEqual(band(rep, "A5_cover_" + g)["result"], "PASS" if n["g"][g]["cf"]["cover0"] >= 0.93 else "FAILED")
            self.assertEqual(band(rep, "A5_false_improvement_" + g)["result"],
                             "PASS" if n["g"][g]["raw_improvement_rate"] <= 0.07 else "FAILED")
            self.assertLessEqual(n["g"][g]["holm_improvement_rate"], n["g"][g]["raw_improvement_rate"])

    def test_r5_negative_controls(self):
        rep = full_report()
        n = rep["r4_r5_null_L0"]["g"]["unl"]
        self.assertEqual(band(rep, "A6_peek_raises")["result"], "PASS" if n["peek"]["leak_seeds"] >= 1.0 else "FAILED")
        self.assertEqual(band(rep, "A6_noguard_false_improvement")["result"],
                         "PASS" if n["noguard_peek_improvement_rate"] >= 0.5 else "FAILED")
        self.assertEqual(band(rep, "A6_shuf_cover")["result"], "PASS" if n["shuf"]["cover0"] >= 0.93 else "FAILED")
        self.assertEqual(band(rep, "A6_shuf_planted_lcb")["result"],
                         "PASS" if rep["r3_planted_L0"]["g"]["unl"]["shuf"]["lcb_pos"] <= 0.10 else "FAILED")
        # honest arms never trip the leakage audit
        for arm in ("prod", "cf", "shuf"):
            self.assertEqual(n[arm]["leak_seeds"], 0.0)
        # the guard matters: without it PEEK would pass the rule far more often than the honest CF arm does in the null world
        self.assertGreater(n["noguard_peek_improvement_rate"], n["raw_improvement_rate"])

    def test_result_word_is_consistent_with_bands(self):
        rep = full_report()
        all_pass = all(b["result"] == "PASS" for b in rep["bands"])
        self.assertEqual(rep["comparative_result_word"].startswith("IMPROVEMENT_ON_SYNTHETIC_WORLD"), all_pass)
        if not all_pass:
            self.assertTrue(rep["comparative_result_word"].startswith("no evidence of improvement"))


class T7Engagement(unittest.TestCase):
    def test_engagement_table_synthetic(self):
        t = full_report()["r6_engagement_table_synthetic"]
        self.assertEqual((t["seed"], t["n_tokens"]), (7, 400))
        self.assertGreater(t["n_decisions"], 1000)
        self.assertEqual(sum(r["decisions"] for r in t["rows"]), t["n_decisions"])
        self.assertEqual(sum(r["drive_pos"] for r in t["rows"]), t["drive_pos_decisions"])
        self.assertTrue(t["locked_own_zero_rate_is_exactly_zero"])
        for r in t["rows"]:
            self.assertLessEqual(r["drive_pos"], r["decisions"])
            self.assertEqual(r["unlockable_baseline_only"], r["k_times_w"] >= 2_000_000)
            if r["own_zero_n"] and not r["unlockable_baseline_only"]:
                self.assertEqual(r["own_zero_drive_pos"], 0)
        # drive>0 needs own episodes whenever k*w < 2e6: every engaged decision of a locked candidate has own>0
        self.assertLessEqual(t["drive_pos_decisions"], t["own_pos_decisions"] + sum(r["own_zero_drive_pos"] for r in t["rows"]))

    def test_negative_control_unlockable_genome_engages_without_own_episodes(self):
        gen = {"x": {"mem_k": 8, "mem_base_w_ppm": 500_000}}
        e = A.engagement([("x", {"mem_own": 0, "mem_base": 8, "mem_n": 8, "mem_ret": 50_000, "action": "skip"})], gen)
        self.assertEqual(e["own_zero"]["engaged"], 1)            # the 'exactly 0' statement is genome-conditional, not universal


class T8Determinism(unittest.TestCase):
    def test_in_process_repeat(self):
        a = A.evaluate("planted", 5003, "L0")
        b = A.evaluate("planted", 5003, "L0")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_quick_report_hash_across_pythonhashseed(self):
        code = ("import importlib.util,sys;p=sys.argv[1];s=importlib.util.spec_from_file_location('m',p);m=importlib.util.module_from_spec(s);"
                "sys.modules['m']=m;s.loader.exec_module(m);print(m.report_sha(m.build_report(2,2,1,60,False,120)))")
        outs = []
        for hs in ("1", "2"):
            env = dict((k, v) for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"))
            env["PYTHONHASHSEED"] = hs
            env["PYTHONNOUSERSITE"] = "1"
            r = subprocess.run([sys.executable, "-c", code, os.path.join(AM, "memory_audit.py")], cwd=HERE, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            outs.append(r.stdout.strip())
        local = A.report_sha(A.build_report(2, 2, 1, 60, False, 120))
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], local)
        self.assertEqual(len(local), 64)

    def test_report_json_format(self):
        txt = open(os.path.join(AM, "report.json")).read()
        self.assertEqual(txt, A.report_json(json.loads(txt)))
        self.assertNotRegex(txt, "/" + r"Users/|20\d\d-\d\d-\d\dT")


class T9Scope(unittest.TestCase):
    def test_estimators_imported_not_copied(self):
        src = open(os.path.join(AM, "memory_audit.py")).read()
        for fn in ("mean_test", "t_sf", "t_upper", "holm", "cluster_summary", "_cluster_var_of_mean"):
            self.assertNotRegex(src, r"def %s\(" % fn)
        self.assertIn("BS.mean_test(", src)
        self.assertIn("BS.holm(", src)
        self.assertIs(A.BS, BS)

    def test_no_network_no_db_no_prod_imports(self):
        src = open(os.path.join(AM, "memory_audit.py")).read()
        for bad in ("import socket", "urllib", "requests", "http.client", "sqlite3", "subprocess", "os.system", "alphamorph"):
            self.assertNotIn(bad, src)

    def test_scope_string_everywhere(self):
        for f in ("memory_audit.py", "report.json", "REPORT.md", "README.md"):
            txt = open(os.path.join(AM, f)).read()
            self.assertIn("SHADOW_CIRCUIT_SYNTHETIC", txt, f)
            self.assertIn("they say nothing about production decisions", txt, f)

    def test_improvement_wording(self):
        allowed = re.compile(r"no evidence of improvement|improved decision quality|_improvement_rate|false_improvement|"
                             r"IMPROVEMENT_ON_SYNTHETIC_WORLD")
        for f in ("report.json", "REPORT.md"):
            txt = open(os.path.join(AM, f)).read()
            rest = allowed.sub("", txt)
            self.assertNotRegex(rest, r"improv(e|ement)", f)       # lower-case claims only through the registered phrases
        self.assertIn("Tests passing is not evidence of improved decision quality", open(os.path.join(AM, "REPORT.md")).read())
        rep = json.load(open(os.path.join(AM, "report.json")))
        self.assertIn(rep["comparative_result_word"].split(" (")[0].split(" at ")[0],
                      ("IMPROVEMENT_ON_SYNTHETIC_WORLD", "no evidence of improvement"))


# =====================================================================================================================
# AM-0014 additions (SPEC section 7): M1 reproduction, M2/N3 closure, M3 core AST, N1/N1b/N2/N4/N5 controls
# =====================================================================================================================
def _stmt_key(n, i):
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
        return n.name
    if isinstance(n, ast.Assign):
        names = []
        for t in n.targets:
            for x in ast.walk(t):
                if isinstance(x, ast.Name):
                    names.append(x.id)
        if names:
            return ",".join(names)
    return "stmt%d:%s" % (i, type(n).__name__)


def _core(path):
    """[(key, ast.dump)] of the top-level statements from `SCOPE_ID = ...` on (the header before it is E1 and excluded)."""
    with open(path) as f:
        body = ast.parse(f.read()).body
    start = [i for i, n in enumerate(body) if _stmt_key(n, i) == "SCOPE_ID"][0]
    return [(_stmt_key(n, i - start), ast.dump(n)) for i, n in enumerate(body) if i >= start], dict(
        (n.name, n) for n in body if isinstance(n, ast.FunctionDef))


FROZEN = ("SCOPE_ID", "SCOPE_TEXT", "SCOPE", "PPM", "NEFF_UNLOCK", "MARKER", "G,MC,Z", "N_DISC", "UNIT", "CF_SRC", "CF_RATE", "REGIMES",
          "GENOMES", "EMIN", "ALPHA", "SEEDS", "BANDS", "SECONDARY",
          "neff_from_counts", "drive_from_counts", "_share", "engagement", "build_episodic", "drive_case", "drive_map", "baseline_only_grid",
          "CFEpisodic", "LeakageError", "leakage_audit", "make_world", "run_arm", "_z", "contrib", "_lcb_pos", "_cov0", "_tstat", "evaluate",
          "_job", "pool_map", "property_check", "_cid_key", "_m", "aggregate", "_band", "evaluate_bands", "characterisation_pins", "_rdeep",
          "report_json", "report_sha", "_f", "_write_report")
DECLARED_EDITS = ("engagement_table_synthetic", "build_report", "report_md", "main")
REF_SHA = "e6ae3c368cd32450990e2d94377b8a7e45364c275042bd4778dab3a129033442"
ORIG_REPORT_SHA = "15c7d3e7836f155d13c215cdd3eb9ebbe4b853fcbe3edf86b305c87cd8e22569"
FOUR_FAILED = {"A5_cover_unl", "A6_noguard_false_improvement", "A6_shuf_cover", "A6_shuf_planted_lcb"}


class _Strip(ast.NodeTransformer):
    """Undo the declared edits of build_report (E3) so that the rest can be compared with the original, node by node."""

    def visit_Constant(self, node):
        if node.value == "AM-0014":
            return ast.copy_location(ast.Constant("AM-0002"), node)
        if node.value == "r3@c952f36668d4420868f11e09d446bd0d3d6dd088 (published tree)":
            return ast.copy_location(ast.Constant("9fa85d3"), node)
        return node


def _is_port_assign(n):
    return (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Subscript) and isinstance(n.targets[0].slice, (ast.Constant, ast.Index))
            and "port" in ast.dump(n.targets[0]))


class M3CoreAst(unittest.TestCase):
    def setUp(self):
        self.ref_path = os.path.join(AM, "ref", "memory_audit_am0002.py.txt")
        self.ref, self.ref_fn = _core(self.ref_path)
        self.port, self.port_fn = _core(os.path.join(AM, "memory_audit.py"))

    def test_reference_is_the_original_blob(self):
        self.assertEqual(sha_file(self.ref_path), REF_SHA)
        self.assertEqual(sha_file(os.path.join(AM, "ref", "original_report.json")), ORIG_REPORT_SHA)

    def test_negative_control_edit_of_the_frozen_core_is_detected(self):
        """The AST comparison must see a one-token edit of a frozen constant and of a frozen function body."""
        src = open(os.path.join(AM, "memory_audit.py")).read()
        for old, new in (("EMIN = 0.20", "EMIN = 0.21"), ("ALPHA = 0.05", "ALPHA = 0.06"), ("return PPM * n_own + w * n_base", "return PPM * n_own + w * n_base + 1")):
            self.assertEqual(src.count(old), 1, old)
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "mutated.py")
                with open(p, "w") as f:
                    f.write(src.replace(old, new))
                mut, _ = _core(p)
            changed = sorted(k for (k, a), (_, b) in zip(self.port, mut) if a != b)
            self.assertEqual(len(changed), 1, old)
            self.assertIn(changed[0], FROZEN, old)

    def test_frozen_core_is_ast_identical_and_edits_are_declared_only(self):
        self.assertEqual([k for k, _ in self.ref], [k for k, _ in self.port], "same top-level names in the same order")
        rd, pd = dict(self.ref), dict(self.port)
        for name in FROZEN:
            self.assertIn(name, rd, name)
            self.assertEqual(rd[name], pd[name], "frozen core definition changed: " + name)
        changed = sorted(k for k in rd if rd[k] != pd[k])
        self.assertTrue(set(changed) <= set(DECLARED_EDITS), changed)
        self.assertEqual(changed, sorted(DECLARED_EDITS))             # all four declared edits are present (the port is not a copy)

    def test_declared_edits_have_the_declared_shape(self):
        # E3 build_report: item / base strings + one added `rep["port"] = ...` statement evaluated last, nothing else
        o, p = self.ref_fn["build_report"], self.port_fn["build_report"]
        pb = [n for n in p.body if _is_port_assign(n)]
        self.assertEqual(len(pb), 1)
        self.assertIs(p.body[-2], pb[0])
        self.assertIn("port_block", ast.dump(pb[0]))
        pstripped = ast.Module(body=[_Strip().visit(n) for n in p.body if not _is_port_assign(n)], type_ignores=[])
        self.assertEqual(ast.dump(ast.Module(body=o.body, type_ignores=[])), ast.dump(pstripped))
        # E4 report_md: statements 1 (title), 3 (generated-by) and 16 (R6 table heading) differ; the port paragraph is the only addition
        o, p = self.ref_fn["report_md"], self.port_fn["report_md"]
        ps = [n for n in p.body if not ("pb" in ast.dump(n) and "port" in ast.dump(n))]
        self.assertEqual(len(ps), len(o.body))
        self.assertEqual([i for i, (a, b) in enumerate(zip(o.body, ps)) if ast.dump(a) != ast.dump(b)], [1, 3, 16])
        # E4 main: only the ArgumentParser description string differs
        o, p = self.ref_fn["main"], self.port_fn["main"]
        self.assertEqual(len(o.body), len(p.body))
        self.assertEqual([i for i, (a, b) in enumerate(zip(o.body, p.body)) if ast.dump(a) != ast.dump(b)], [0])
        # E2 engagement_table_synthetic: everything from `decs = ...` on (rows, counts) is untouched
        o, p = self.ref_fn["engagement_table_synthetic"], self.port_fn["engagement_table_synthetic"]

        def tail(fn):
            i = [k for k, n in enumerate(fn.body) if isinstance(n, ast.Assign) and _stmt_key(n, k) == "decs"][0]
            return [ast.dump(n) for n in fn.body[i:]]
        self.assertGreaterEqual(len(tail(o)), 6)
        self.assertEqual(tail(o), tail(p))

    def test_no_literal_import_of_non_public_modules(self):
        """The port names no module that is absent from the manifest, forbidden, or different in the dev base (SPEC F3)."""
        man = INFO.manifest["files"]
        banned = {"degenbrain.config", "degenbrain.brain", "degenbrain.store", "degenbrain.circuits.store", "degenbrain.research_eval"}
        tree = ast.parse(open(os.path.join(AM, "memory_audit.py")).read())
        names = []
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == "degenbrain":
                names.append(n.module)
                names += [n.module + "." + a.name for a in n.names if (n.module + "." + a.name).replace(".", "/") + ".py" in man]
            elif isinstance(n, ast.Import):
                names += [a.name for a in n.names if a.name.split(".")[0] == "degenbrain"]
        self.assertGreaterEqual(len(names), 5)
        for nm in names:
            r = nm.replace(".", "/")
            self.assertTrue(r + ".py" in man or r + "/__init__.py" in man, nm)
            self.assertNotIn(nm, banned)
            self.assertNotIn(nm, public_boot.FORBIDDEN)


class M1Reproduction(unittest.TestCase):
    """The committed port report equals the committed original report outside the frozen allow-list; the verdict is reproduced as is."""

    def test_committed_report_equals_original_outside_allow_list(self):
        port, orig = load_json("report.json"), load_json("ref", "original_report.json")
        self.assertEqual(compare.diff_paths(port, orig, ("/item", "/base", "/port")), [])
        self.assertEqual((orig["item"], port["item"]), ("AM-0002", "AM-0014"))
        self.assertIn("port", port)
        self.assertNotIn("port", orig)

    def test_verdict_and_bands_reproduced_as_they_are(self):
        port, orig = load_json("report.json"), load_json("ref", "original_report.json")
        self.assertEqual(port["comparative_result_word"], orig["comparative_result_word"])
        self.assertTrue(port["comparative_result_word"].startswith("no evidence of improvement"))
        self.assertEqual(len(port["bands"]), 14)
        self.assertEqual(port["bands"], orig["bands"])
        self.assertEqual({b["band"] for b in port["bands"] if b["result"] == "FAILED"}, FOUR_FAILED)    # a PASS here would be a DIFFERENCE

    def test_committed_closure_block_is_public_only(self):
        pb = load_json("report.json")["port"]
        self.assertEqual((pb["published_release"], pb["published_commit"]), ("r3", INFO.manifest["published_commit"]))
        self.assertEqual(pb["export_manifest_sha256"], INFO.manifest["export_manifest_sha256"])
        c = pb["closure"]
        self.assertTrue(c["ok"])
        self.assertGreaterEqual(c["n_modules"], 20)
        self.assertEqual((c["outside_root"], c["hash_mismatch"], c["forbidden_loaded"]), ([], [], []))
        self.assertTrue(set(c["modules"]) <= set(INFO.manifest["files"]))

    def test_quick_run_equals_reference_of_the_unmodified_original(self):
        sha, rep = quick_inprocess()
        d = compare.diff_paths(json.loads(A.report_json(rep)), load_json("ref", "reference_quick.json"))
        self.assertEqual(d, [])


class M2Closure(unittest.TestCase):
    REQUIRED = ("degenbrain/circuits/memory.py", "degenbrain/circuits/engine.py", "degenbrain/circuits/runtime.py",
                "degenbrain/bench_stats.py", "degenbrain/braincore/fixture.py")

    def test_closure_after_full_run_is_public_only(self):
        full_report()
        c = public_boot.closure(INFO)
        self.assertTrue(c["ok"], c)
        self.assertGreaterEqual(c["n_modules"], 20)                   # a scan that sees ~nothing is vacuous
        self.assertEqual((c["outside_root"], c["hash_mismatch"], c["forbidden_loaded"]), ([], [], []))
        self.assertTrue(set(c["modules"]) <= set(INFO.manifest["files"]))
        for f in self.REQUIRED:
            self.assertEqual(sum(1 for m in c["modules"] if m == f), 1, f)
        for n, mod in list(sys.modules.items()):
            if (n == "degenbrain" or n.startswith("degenbrain.")) and mod is not None:
                self.assertTrue(os.path.realpath(mod.__file__).startswith(os.path.realpath(INFO.root) + os.sep), n)

    def test_N3_positive_control_scan_sees_the_study_modules(self):
        full_report()
        c = public_boot.closure(INFO)
        for f in self.REQUIRED:
            self.assertIn(f, c["modules"])
        self.assertEqual(public_boot.port_block(INFO)["closure"]["modules"], c["modules"])

    def test_closure_detects_a_planted_foreign_module(self):
        """Negative control of the scan itself: a fake loaded module from outside the root, a modified file and a forbidden name are all seen."""
        import types
        fake = types.ModuleType("degenbrain.zz_fake")
        fake.__file__ = os.path.join(os.path.dirname(os.path.realpath(INFO.root)), "zz_fake_outside_root.py")
        sys.modules["degenbrain.zz_fake"] = fake
        try:
            c = public_boot.closure(INFO)
            self.assertFalse(c["ok"])
            self.assertIn("degenbrain.zz_fake", c["outside_root"])
        finally:
            del sys.modules["degenbrain.zz_fake"]
        sys.modules["degenbrain.bench_replay"] = types.ModuleType("degenbrain.bench_replay")
        try:
            c = public_boot.closure(INFO)
            self.assertFalse(c["ok"])
            self.assertEqual(c["forbidden_loaded"], ["degenbrain.bench_replay"])
        finally:
            del sys.modules["degenbrain.bench_replay"]
        self.assertTrue(public_boot.closure(INFO)["ok"])


class N1Corruptions(unittest.TestCase):
    """The comparator + quick reference must FAIL on a wrong pipeline (PREREG N1). A corruption that is NOT detected fails this test and the
    card reports VOID; it is never edited away."""

    def _diff(self, label):
        sha, rep = quick_result(label)
        return compare.diff_paths(rep, load_json("ref", "reference_quick.json"))

    def test_uncorrupted_quick_run_is_exact(self):
        self.assertEqual(self._diff("hs1"), [])

    def test_a_planted_seed_range_is_detected(self):
        d = self._diff("seed_planted")
        self.assertTrue(d)
        self.assertIn("/registered/planted_seeds[0]", d)

    def test_b_r6_synthetic_feed_seed_is_detected(self):
        d = self._diff("r6_seed8")
        self.assertTrue(d)
        self.assertTrue(any(p.startswith("/r6_engagement_table_synthetic") for p in d))

    def test_c_unl_genome_weight_is_detected(self):
        d = self._diff("unl_genome")
        self.assertTrue(d)
        self.assertIn("/registered/genomes/unl[1]", d)


class N1bComparator(unittest.TestCase):
    def setUp(self):
        self.rep = load_json("report.json")

    @staticmethod
    def _first_float(x, path=()):
        if isinstance(x, float):
            return path
        if isinstance(x, dict):
            for k in sorted(x):
                r = N1bComparator._first_float(x[k], path + (k,))
                if r:
                    return r
        return None

    def _set(self, rep, path, fn):
        o = rep
        for k in path[:-1]:
            o = o[k]
        o[path[-1]] = fn(o[path[-1]])

    def test_identical_copy_is_exact(self):
        self.assertEqual(compare.diff_paths(self.rep, json.loads(json.dumps(self.rep))), [])
        self.assertEqual(compare.diff_paths(self.rep, self.rep, allow=()), [])

    def test_five_perturbations_are_each_detected(self):
        import copy
        fp = self._first_float(self.rep["r3_planted_L0"], ("r3_planted_L0",))
        self.assertIsNotNone(fp)
        tab = "r6_engagement_table_synthetic"
        perturb = {
            "band_result": lambda r: r["bands"][0].__setitem__("result", "FAILED" if r["bands"][0]["result"] == "PASS" else "PASS"),
            "float_last_digit": lambda r: self._set(r, fp, lambda v: round(v + 0.0001, 4)),
            "verdict_word": lambda r: r.__setitem__("comparative_result_word", "IMPROVEMENT_ON_SYNTHETIC_WORLD"),
            "r6_key_deleted": lambda r: r[tab].pop("entries"),
            "n_decisions_plus_1": lambda r: r[tab].__setitem__("n_decisions", r[tab]["n_decisions"] + 1),
        }
        self.assertEqual(len(perturb), 5)
        for name, fn in perturb.items():
            rep = copy.deepcopy(self.rep)
            fn(rep)
            self.assertTrue(compare.diff_paths(rep, self.rep), name)

    def test_allow_list_entries_are_exact_not_prefixes(self):
        allow = ("/item", "/base", "/port")
        self.assertEqual(compare.diff_paths({"port": 1, "item": "a", "base": "b"}, {"item": "x", "base": "y"}, allow), [])
        self.assertEqual(compare.diff_paths({"port": {"x": 1}}, {"port": {"x": 2}}, allow), ["/port/x"])
        self.assertEqual(compare.diff_paths({"port": {"x": 1}}, {"port": {"y": 1}}, allow), ["/port/x", "/port/y"])
        self.assertEqual(compare.diff_paths({"item": 1}, {"item": 1.0}, allow), [])               # both leaves allowed anyway
        self.assertEqual(compare.diff_paths({"k": 1}, {"k": 1.0}, allow), ["/k"])               # type mismatch is a difference
        self.assertEqual(compare.diff_paths({"k": [1, 2]}, {"k": [1, 2, 3]}, allow), ["/k[len]"])
        self.assertEqual(compare.diff_paths({"k": True}, {"k": 1}, allow), ["/k"])


class N2Guard(unittest.TestCase):
    def _run(self, code, env=None, cwd=None):
        r = subprocess.run([sys.executable, "-c", code], cwd=cwd or HERE, env=env or clean_env(), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True)
        return r

    def test_a_original_engagement_function_fails_under_the_guard(self):
        src = open(os.path.join(AM, "ref", "memory_audit_am0002.py.txt")).read()
        fn = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "engagement_table_synthetic"][0]
        ns = {"engagement": A.engagement, "_cid_key": A._cid_key, "NEFF_UNLOCK": A.NEFF_UNLOCK}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "original_engagement_table_synthetic", "exec"), ns)
        with self.assertRaises(public_boot.NonPublicModuleError):
            ns["engagement_table_synthetic"](7, 20)
        self.assertNotIn("degenbrain.bench_replay", sys.modules)

    def test_b_modified_published_file_aborts_boot_and_names_it(self):
        tmp = tempfile.mkdtemp(prefix="am0014_root_")
        self.addCleanup(shutil.rmtree, tmp, True)
        for rel in INFO.manifest["files"]:
            os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(INFO.root, rel), os.path.join(tmp, rel))
        code = ("import sys; sys.path.insert(0, %r); import public_boot as P\n"
                "try:\n    P.boot(root=%r)\nexcept P.BootError as e:\n    print('BootError:', e); sys.exit(3)\n"
                "import degenbrain.circuits.engine as e; print('BOOTED', e.__file__)\n") % (HERE, tmp)
        ok = self._run(code, env=clean_env())                    # positive control: an unmodified byte copy of the 66 files boots
        self.assertEqual((ok.returncode, ok.stdout.startswith("BOOTED " + tmp)), (0, True), ok.stderr[-600:] + ok.stdout)
        with open(os.path.join(tmp, "degenbrain", "circuits", "engine.py"), "ab") as f:
            f.write(b"\n")
        bad = self._run(code)
        self.assertEqual(bad.returncode, 3, bad.stdout + bad.stderr[-600:])
        self.assertIn("degenbrain/circuits/engine.py", bad.stdout)

    def test_c_fabricated_imports_of_non_public_modules_raise(self):
        for stmt in ("import degenbrain.bench_replay", "import degenbrain.circuits.benchmark", "from degenbrain import brain",
                     "import degenbrain.bridge", "import degenbrain.nonexistent_module_xyz"):
            with self.assertRaises(public_boot.NonPublicModuleError, msg=stmt):
                exec(stmt, {})
        for stmt in ("from degenbrain.braincore import fixture", "from degenbrain.circuits import memory", "import degenbrain.bench_stats"):
            exec(stmt, {})                                      # positive control: published modules import

    def test_d_root_without_fixture_is_a_boot_error(self):
        tmp = tempfile.mkdtemp(prefix="am0014_noroot_")
        self.addCleanup(shutil.rmtree, tmp, True)
        for f in ("public_boot.py", "public_manifest.json"):
            shutil.copyfile(os.path.join(HERE, f), os.path.join(tmp, f))
        env = dict((k, v) for k, v in clean_env().items() if k != "AM0014_PUBLIC_ROOT")
        code = "import public_boot as P\ntry:\n    P.find_root()\nexcept P.BootError as e:\n    print('BootError:', e)\n"
        r = self._run(code, env=env, cwd=tmp)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.assertIn("BootError: published root not found", r.stdout)
        env["AM0014_PUBLIC_ROOT"] = tmp                          # an env root that holds no fixture.py is refused as well
        r = self._run(code, env=env, cwd=tmp)
        self.assertIn("BootError:", r.stdout)

    def test_e_foreign_degenbrain_already_imported_is_refused(self):
        code = ("import sys, types, os; sys.path.insert(0, %r); import public_boot as P\n"
                "m = types.ModuleType('degenbrain'); m.__file__ = '/nonexistent/degenbrain/__init__.py'; sys.modules['degenbrain'] = m\n"
                "try:\n    P.boot()\nexcept P.BootError as e:\n    print('BootError:', e)\n") % HERE
        r = self._run(code)
        self.assertIn("BootError: run in a fresh interpreter", r.stdout, r.stderr[-600:])


class N4Determinism(unittest.TestCase):
    def test_quick_report_hash_in_process_and_across_pythonhashseed(self):
        sha, _ = quick_inprocess()
        s1, _ = quick_result("hs1")
        s2, _ = quick_result("hs2")
        self.assertEqual((s1, s2), (sha, sha))
        self.assertEqual(len(sha), 64)


class N5AntiCopy(unittest.TestCase):
    def test_full_recompute_equals_committed_report_and_port_block(self):
        committed = load_json("report.json")
        rep = json.loads(A.report_json(full_report()))
        secondary = committed.pop("secondary_descriptive", None)
        self.assertIsNotNone(secondary)                           # present in the committed registered run, not recomputed here
        c_port, r_port = committed.pop("port"), rep.pop("port")
        self.assertEqual(json.dumps(committed, sort_keys=True), json.dumps(rep, sort_keys=True))
        self.assertTrue(r_port["closure"]["ok"] and c_port["closure"]["ok"])
        self.assertEqual(r_port["closure"]["modules"], c_port["closure"]["modules"])
        self.assertEqual({k: v for k, v in r_port.items() if k != "closure"}, {k: v for k, v in c_port.items() if k != "closure"})
        orig = load_json("ref", "original_report.json")
        self.assertEqual(compare.diff_paths(rep, {k: v for k, v in orig.items() if k != "secondary_descriptive"}, ("/item", "/base", "/port")), [])


if __name__ == "__main__":
    unittest.main()
