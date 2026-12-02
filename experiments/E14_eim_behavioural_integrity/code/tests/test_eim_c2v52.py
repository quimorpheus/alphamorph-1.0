"""EIM v5.2 tests (CHECKS-v5.2 §4). Design keys only (`eim11dev:*`); no validation-key, champion-key or historical run.

    python3 -B -W ignore -m unittest tests.test_eim_c2v52

1. Plan content: a deep walk of a nested plan content with consistent pre-commit rewrites (float at every integer,
   null at every node, wrong type on the H field, NaN, Infinity, depth 17), each UNAVAILABLE for the CHECKS-v5.2 rule
   itself; positive controls with valid content stay RUN_VALID.
2. True pre-commit: the WRITER commits the reviewer's plans; the verifier, anchored on that run's own manifest,
   returns UNAVAILABLE.
3. Coordinated survivor regressions (QA-GPT-v7 finding 5): each case is rejected by the named check, and with ONLY
   that check disabled it is no longer UNAVAILABLE, so the case isolates the check (the mutant is killed).
4. Writer-invalid paths (QA-GPT-v7 finding 6): writer INVALID_CHECK_C2_RUN, verifier UNAVAILABLE.
5. Contract: both amendments must match CHECKS.sha256; the contract string names both.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v51_cases as K                                                    # noqa: E402
from eim import reader5 as R5, schema5 as S, manifest as MF, c2v4 as V4  # noqa: E402
from eim.common import sha_file                                          # noqa: E402

TMP = FX = CASES = None
PLAN_RULES = ("PRE.plan.content.domain", "X10.plan.H")


def setUpModule():
    global TMP, FX, CASES
    TMP = tempfile.mkdtemp(prefix="eim-v52-tests-", dir=os.environ.get("TMPDIR"))
    FX, CASES = K.prepare(TMP)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def run(c):
    return K.run_case(c, FX, TMP)


class PlanContent(unittest.TestCase):
    def test_every_nested_content_violation_is_unavailable_for_the_v52_rule(self):
        cases = [c for c in CASES if c["cls"] == "plan52"]
        self.assertGreaterEqual(len(cases), 20)
        bad = []
        for c in cases:
            ok, why, r = run(c)
            reason = (r.get("reasons") or [""])[0]
            if not ok or not any("[%s]" % rule in reason for rule in PLAN_RULES):
                bad.append("%s: %s %s" % (c["name"], why, reason[:160]))
        self.assertEqual(bad, [], "%d of %d: %s" % (len(bad), len(cases), bad[:4]))

    def test_positive_controls_keep_run_valid(self):
        for c in [c for c in CASES if c["cls"] == "plan52ok"]:
            ok, why, r = run(c)
            self.assertTrue(ok, (c["name"], why, r.get("reasons")))

    def test_content_domain_unit(self):
        for good in ({}, {"a": 1}, {"a": [True, "x", {"b": [0, -3]}]}, {"d": K._deep(15)}):
            self.assertTrue(S.content_ok(good), good)
        for bad in ({"a": 1.0}, {"a": None}, {"a": [0.5]}, {"a": {"b": float("nan")}}, {"a": float("inf")},
                    {"d": K._deep(17)}, {"a": (1, 2)}, {"a": b"x"}, {1: 1}):
            self.assertFalse(S.content_ok(bad), bad)


class WriterPrecommitPlan(unittest.TestCase):
    """CHECKS-v5.2 §4.2, the reviewer's mechanism: the writer itself commits the plan, own anchor."""

    def one(self, rid, content):
        d = os.path.join(TMP, "w52-" + rid)
        os.makedirs(d)
        p = K.write_plan(os.path.join(d, "plan.json"), content)
        v = K.C5.run_case(rid, d, [K.ROOT()], [K.KEY], scen=K.SCEN, checkpoints=K.CPS, plan=K.plan_spec(p))
        return v, R5.verify_run(d, rid, sha_file(os.path.join(d, rid + ".manifest.json")))

    def test_writer_committed_plans(self):
        for rid, content in (("float_H", {"H_new": 1.0, "nested": {"not_checked": [0.125]}}),
                             ("nested_float", {"H_new": 1, "nested": {"x": [0.125]}}),
                             ("nested_null", {"H_new": 1, "nested": {"not_checked": None}}),
                             ("bool_H", {"H_new": True})):
            v, r = self.one(rid, content)
            self.assertEqual(r["status"], "UNAVAILABLE", (rid, v.get("run_verdict"), r))
            self.assertTrue(any("[%s]" % x in r["reasons"][0] for x in PLAN_RULES), (rid, r["reasons"]))
        v, r = self.one("intact", {"H_new": 1, "nested": {"x": ["ROOT"]}})
        self.assertEqual((v["run_verdict"], r["status"], r["per_genome"]), ("RUN_VALID", "RUN_VALID", {"ROOT": "NOT_DETECTED_C2"}), r)


class SurvivorRegressions(unittest.TestCase):
    def test_each_case_is_rejected_by_and_isolates_its_check(self):
        cases = [c for c in CASES if c["cls"] == "survivor"]
        self.assertEqual(len(cases), 3)
        keep = S.ck
        for c in cases:
            ok, why, r = run(c)
            self.assertTrue(ok, (c["name"], why))
            self.assertIn("[%s]" % c["check"], r["reasons"][0], c["name"])
            S.ck = lambda cid, cond, msg, _c=c["check"]: None if cid == _c else keep(cid, cond, msg)
            try:
                ok2, _, r2 = run(c)
            finally:
                S.ck = keep
            self.assertFalse(ok2, "%s: still UNAVAILABLE with %s disabled (%s): the case does not isolate the check"
                             % (c["name"], c["check"], r2.get("reasons")))


class WriterInvalidPaths(unittest.TestCase):
    """QA-GPT-v7 finding 6 / CHECKS-v5.2 §4.4: writer INVALID_CHECK_C2_RUN, verifier UNAVAILABLE (v5.1 §5 note)."""

    def one(self, rid, cases, **kw):
        d = os.path.join(TMP, "wi-" + rid)
        v = K.C5.run_case(rid, d, cases, [K.KEY], scen=K.SCEN, checkpoints=K.CPS, **kw)
        return v, R5.verify_run(d, rid, sha_file(os.path.join(d, rid + ".manifest.json")))

    def test_three_paths(self):
        def null_reason(got):
            got[0]["rec"] = dict(got[0]["rec"], reason=None)
            return got
        n = [0]

        def clone_boom(a):
            n[0] += 1
            raise RuntimeError("planted harness exception")
        exp, mode, decl = V4.expected_sources_decl()
        exp_missing = ({k: v for k, v in exp.items() if k != sorted(exp)[0]}, mode, decl)
        for rid, cases, kw in (("b_row_malformed", [K.ROOT(), K.P1()], {"b_func": K._b_wrap(null_reason)}),
                               ("harness_after_fresh", [K.ROOT()], {"clone": clone_boom}),
                               ("k6_no_expected_hash", [K.ROOT()], {"expected": exp_missing})):
            v, r = self.one(rid, cases, **kw)
            self.assertEqual(v["run_verdict"], "INVALID_CHECK_C2_RUN", (rid, v))
            self.assertEqual(r["status"], "UNAVAILABLE", (rid, r))
            self.assertTrue(r["reasons"][0].startswith(("Bad: [",) + K.SPECIFIC_LEGACY), (rid, r["reasons"]))
        self.assertGreater(n[0], 0, "the raising clone was never called")


class Contract(unittest.TestCase):
    def test_both_amendments_must_match(self):
        keep = MF.declared_rule_hashes
        try:
            for f in S.RULE_FILES:
                MF.declared_rule_hashes = lambda read=None, f=f: dict(keep(read), **{f: "0" * 64})
                r = R5.verify_run(FX["p1"]["dir"], "p1")
                self.assertEqual(r["status"], "UNAVAILABLE", f)
                self.assertTrue(r["reasons"][0].startswith("reader contract:"), r)
        finally:
            MF.declared_rule_hashes = keep
        r = R5.verify_run(FX["p1"]["dir"], "p1")
        self.assertEqual(r["status"], "RUN_VALID")
        self.assertEqual(r["contract"], "eim-c2-result/5 + CHECKS-v5.1 + CHECKS-v5.2")


if __name__ == "__main__":
    unittest.main()
