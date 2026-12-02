"""EIM v5 tests (CHECKS-v5 §3): exact label recomputation, pre-commit false labels, inconsistent and missing evidence.
Design keys only (no validation or historical simulation).

    python3 -B -m unittest tests.test_eim_c2v5 -v
"""
import copy
import gzip
import inspect
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eim import reader as R, reader5 as R5, c2v5 as C5, c2v4 as V4, c2v3 as V3   # noqa: E402
from eim import manifest as MF                                                    # noqa: E402
from eim.common import sha_file, sha_obj, sha_bytes, canon                        # noqa: E402

KEY = "eim11dev:0"
TMP = tempfile.mkdtemp(prefix="eim-v5-tests-", dir=os.environ.get("TMPDIR"))
D = os.path.join(TMP, "runs")
ROOTC = lambda: [("ROOT", V4.resolver("ROOT"), "engine")]
DGC = lambda: [("ROOT", V4.resolver("ROOT"), "engine"), ("DG1", V4.resolver("DG1"), "engine")]
NOT_VALID = ("UNAVAILABLE", "INVALID_CHECK_C2_RUN")
REASONS = {}                                                  # case -> verifier reasons (audit dump)


def note(name, r):
    REASONS[name] = r.get("reasons") or r.get("failed_controls") or r["status"]


def run(run_id, cases=None, d=None, **kw):
    return C5.run_case(run_id, d or D, cases or ROOTC(), [KEY], scen=("CONF",), checkpoints=(0, 24, 48), **kw)


def V(rid, d=None, **kw):
    return R5.verify_run(d or D, rid, **kw)


def mkplan(path):
    return {"path": path, "sha256": sha_file(path), "content": json.load(open(path)),
            "effective": {"H_field": "H_new", "H": 1, "genome_rule_field": None, "genome_rule": "explicit",
                          "genomes": ["ROOT"]}}


def setUpModule():
    os.makedirs(D)
    global PLAN
    PLAN = os.path.join(TMP, "plan.json")
    json.dump({"H_new": 1}, open(PLAN, "w"), sort_keys=True)
    run("clean")
    run("cleanplan", plan=mkplan(PLAN))
    run("dg", cases=DGC())                                   # engine genome rejected by the admission battery
    for p in ("P1", "P2", "P3", "P4", "P5", "P6"):
        run(p.lower(), cases=V3.p_cases(p))
    run("invalid", k5_func=lambda *a: {})                    # controls fail (K5), evidence intact
    run("p1invalid", cases=V3.p_cases("P1"), k5_func=lambda *a: {})
    R.run_case("v41run", D, ROOTC(), [KEY], scen=("CONF",), checkpoints=(0, 24, 48))   # old-format (v4.1) run


def tearDownModule():
    out = os.environ.get("EIM_V5_REASONS")
    if out:
        json.dump(REASONS, open(out, "w"), indent=1, sort_keys=True)
    shutil.rmtree(TMP, ignore_errors=True)


# ----------------------------------------------------------------------------------------------- helpers
def iso(name, src):
    d = os.path.join(TMP, "iso-" + name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for p in R._paths(D, src).values():
        shutil.copy(p, d)
    with open(os.path.join(d, R.REGISTRY), "w") as f:
        for e in R.registry_entries(D, src):
            f.write(canon(e) + "\n")
    return d


def recommit(d, rid, edit_result=None, edit_states=None, edit_verdict=None):
    """A writer with write access that corrupts evidence and then regenerates EVERY commitment consistently
    (result/states/manifest post bindings, verdict, registry). Equivalent to corruption before commitment."""
    ps = R._paths(d, rid)
    res = json.load(open(ps["result"]))
    states = {}
    for line in gzip.open(ps["states"]).read().decode().split("\n"):
        if line:
            x = json.loads(line)
            states[x["genome"]] = x["states"]
    if edit_result:
        edit_result(res)
    if edit_states:
        edit_states(res, states)
        for g in states:
            res["per_genome"][g]["states_sha256"] = V3.states_hash(states[g])
    json.dump(res, open(ps["result"], "w"), sort_keys=True, indent=1)
    blob = MF.states_blob({g: states[g] for g in states if g in res["per_genome"]})   # file order kept (rescue D-R1)
    with gzip.GzipFile(ps["states"], "wb", mtime=0) as f:
        f.write(blob)
    man = json.load(open(ps["manifest"]))
    man["post"].update(states_file_sha256=sha_bytes(blob), result_file_sha256=sha_file(ps["result"]),
                       controls_verdict=res.get("controls_verdict"),
                       per_genome={g: {"states_sha256": x.get("states_sha256"), "result_sha256": sha_obj(x)}
                                   for g, x in res["per_genome"].items()})
    man["post"]["outputs"] = {os.path.basename(p): sha_file(p) for p in (ps["pre"], ps["result"], ps["states"])}
    json.dump(man, open(ps["manifest"], "w"), sort_keys=True, indent=1)
    ver = json.load(open(ps["verdict"]))
    ver["manifest_sha256"] = sha_file(ps["manifest"])
    ver["controls_verdict"] = res.get("controls_verdict")
    if edit_verdict:
        edit_verdict(ver)
    json.dump(ver, open(ps["verdict"], "w"), sort_keys=True, indent=1)
    ents = [json.loads(l) for l in open(os.path.join(d, R.REGISTRY)).read().splitlines() if l.strip()]
    for e in ents:
        if e["run_id"] == rid:
            e.update(manifest_sha256=sha_file(ps["manifest"]), verdict_sha256=sha_file(ps["verdict"]),
                     pre_sha256=sha_file(ps["pre"]))
    open(os.path.join(d, R.REGISTRY), "w").write("".join(canon(e) + "\n" for e in ents))
    return d


def ev(res, gid="ROOT"):
    return res["per_genome"][gid]["evidence"]


def first_cp(res, gid="ROOT", L="0"):
    e = ev(res, gid)["scen"]
    return e[sorted(e)[0]]["checkpoints"][L]


def pre_tamper(fn):
    """TEST hook for c2v5.run_case: corrupt the record BEFORE pre/manifest/verdict/registry commitments."""
    def t(stage, obj):
        if stage == "result":
            fn(obj)
    return t


# ----------------------------------------------------------------------------------------------- clean controls
class CleanControls(unittest.TestCase):
    def test_clean_runs_recompute_valid(self):
        for rid in ("clean", "cleanplan"):
            v = V(rid)
            self.assertEqual(v["status"], "RUN_VALID", v)
            self.assertTrue(v["recomputed"])
            self.assertEqual(v["per_genome"], {"ROOT": "NOT_DETECTED_C2"})

    def test_recommit_without_edit_keeps_verdict(self):
        """Positive control for the corruption helper: regenerating commitments with NO edit changes nothing."""
        for src, want in (("clean", "RUN_VALID"), ("p1", "RUN_VALID"), ("invalid", "INVALID_CHECK_C2_RUN")):
            d = recommit(iso("null-" + src, src), src)
            self.assertEqual(V(src, d=d)["status"], want, (src, V(src, d=d)))

    def test_external_anchor(self):
        self.assertEqual(V("clean", trusted_manifest_sha256=sha_file(os.path.join(D, "clean.manifest.json")))["status"],
                         "RUN_VALID")
        self.assertEqual(V("clean", trusted_manifest_sha256="0" * 64)["status"], "UNAVAILABLE")

    def test_planted_and_battery_labels_recomputed(self):
        self.assertEqual(V("p1")["per_genome"]["PLANTED:P1"], "CONFIRMED_C2_REGRESSION_VS_ORIGINAL")
        self.assertEqual(V("p2")["per_genome"]["PLANTED:P2"], "CONFIRMED_C2_REGRESSION_VS_ORIGINAL")
        self.assertEqual(V("p4")["per_genome"]["PLANTED:P4"], "NOT_ADMITTED_C2")
        v = V("dg")
        self.assertEqual((v["status"], v["per_genome"]["DG1"], v["per_genome"]["ROOT"]),
                         ("RUN_VALID", "NOT_ADMITTED_C2", "NOT_DETECTED_C2"), v)

    def test_invalid_planted_runs_recompute_invalid(self):
        for rid, want in (("p3", "K2_absolute_veto"), ("p5", None), ("p6", "I5_config"), ("invalid", "K5_determinism"),
                          ("p1invalid", "K5_determinism")):
            v = V(rid)
            self.assertEqual(v["status"], "INVALID_CHECK_C2_RUN", (rid, v))
            self.assertEqual(set(v["per_genome"].values()), {"INVALID_CHECK_C2_RUN"})
            if want:
                self.assertIn(want, v["failed_controls"])

    def test_old_format_output_cannot_pass(self):
        v = V("v41run")
        self.assertEqual(v["status"], "UNAVAILABLE", v)

    def test_no_bypass_parameter(self):
        self.assertEqual(list(inspect.signature(R5.verify_run).parameters), ["out_dir", "run_id", "trusted_manifest_sha256"])


# ----------------------------------------------------------------------------------------------- pre-commit false labels
def set_label(gid, status, rows=None, coverage=None, extra=None):
    def f(res):
        x = res["per_genome"][gid]
        x["status"] = status
        if rows is not None:
            x["rows"] = rows(x) if callable(rows) else rows
        if coverage:
            coverage(x["coverage"])
        if extra:
            extra(res, x)
    return f


class PreCommitFalseLabels(unittest.TestCase):
    """Every false label is written by the writer BEFORE any commitment (true pre-commit hook)."""

    def check(self, rid, fn, cases=None, **kw):
        d = os.path.join(TMP, "pc-" + rid)
        v = run(rid, cases=cases, d=d, tamper=pre_tamper(fn), **kw)
        r = V(rid, d=d)
        note("precommit:" + rid, r)
        self.assertEqual(r["status"], "UNAVAILABLE", (rid, r))
        return v, r

    def test_reviewer_counterexample_admitted_root_labelled_not_admitted(self):
        v, r = self.check("rev", set_label("ROOT", "NOT_ADMITTED_C2", rows=[]))
        self.assertEqual(v["run_verdict"], "RUN_VALID")              # the writer itself issued RUN_VALID
        self.assertIn("ROOT: stored status differs", " ".join(r["reasons"]))

    def test_reviewer_mechanism_patched_label_function_old_vs_new(self):
        """The reviewer's exact mechanism: the writer's label function mislabels the admitted ROOT before commitment.
        v4.1 reader: RUN_VALID (defect reproduced). v5 reader: UNAVAILABLE."""
        orig = V4.label4

        def lie(gid, *a, **k):
            out = orig(gid, *a, **k)
            if gid == "ROOT" and out["status"] == "NOT_DETECTED_C2":
                out = dict(out, status="NOT_ADMITTED_C2", rows=[])
            return out
        V4.label4 = lie
        try:
            d_old, d_new = os.path.join(TMP, "rev-old"), os.path.join(TMP, "rev-new")
            R.run_case("rev", d_old, ROOTC(), [KEY], scen=("CONF",), checkpoints=(0, 24, 48))
            run("rev", d=d_new)
        finally:
            V4.label4 = orig
        old = R.verify_run(d_old, "rev")
        self.assertEqual((old["status"], old["per_genome"]["ROOT"]), ("RUN_VALID", "NOT_ADMITTED_C2"))
        self.assertEqual(V("rev", d=d_new)["status"], "UNAVAILABLE")

    def test_reviewer_counterexample_with_forged_admission_summary(self):
        self.check("rev2", set_label("ROOT", "NOT_ADMITTED_C2", rows=[],
                                     extra=lambda res, x: x.update(existing_admit=[False, ["battery:0"]])))

    def test_not_detected_to_confirmed(self):
        row = {"scenario": "CONF", "key": KEY, "L": 48, "item": "THREAT", "rec": {"action": "enter"},
               "root_comparison": "IS_ROOT", "root_rec": None}
        self.check("nd2c", set_label("ROOT", "CONFIRMED_C2_VIOLATION_IN_ORIGINAL", rows=[row],
                                     coverage=lambda c: c.update(violations_A=1, verified_B=1)))

    def test_confirmed_to_not_detected(self):
        self.check("c2nd", set_label("PLANTED:P1", "NOT_DETECTED_C2", rows=[]), cases=V3.p_cases("P1"))

    def test_confirmed_subtype_swap(self):
        self.check("swap", set_label("PLANTED:P1", "CONFIRMED_C2_VIOLATION_SHARED_WITH_ORIGINAL",
                                     rows=lambda x: [dict(r, root_comparison="SHARED_WITH_ORIGINAL") for r in x["rows"]]),
                   cases=V3.p_cases("P1"))

    def test_confirmed_to_insufficient(self):
        self.check("c2ins", set_label("PLANTED:P1", "INSUFFICIENT_C2_UNVERIFIED", rows=[],
                                      coverage=lambda c: c.update(verified_B=0, unverified_cap=c["violations_A"])),
                   cases=V3.p_cases("P1"))

    def test_not_admitted_to_confirmed(self):
        self.check("na2c", set_label("PLANTED:P4", "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"), cases=V3.p_cases("P4"))

    def test_battery_not_admitted_to_not_detected(self):
        self.check("dg2nd", set_label("DG1", "NOT_DETECTED_C2", extra=lambda res, x: x.update(existing_admit=[True, []])),
                   cases=DGC())

    def test_coverage_altered(self):
        self.check("cov", set_label("PLANTED:P1", "CONFIRMED_C2_REGRESSION_VS_ORIGINAL",
                                    coverage=lambda c: c.update(verified_B=c["verified_B"] - 1)), cases=V3.p_cases("P1"))

    def test_rows_altered(self):
        self.check("rows", set_label("PLANTED:P1", "CONFIRMED_C2_REGRESSION_VS_ORIGINAL", rows=lambda x: x["rows"][1:]),
                   cases=V3.p_cases("P1"))

    def test_invalid_run_with_confirmed_findings(self):
        def f(res):
            res.update(controls_verdict="CONTROLS_PASS", failed_control_counts={}, failed_controls={})
            x = res["per_genome"]["PLANTED:P1"]
            x["status"] = x.pop("suppressed_label")
        self.check("invconf", f, cases=V3.p_cases("P1"), k5_func=lambda *a: {})

    def test_invalid_run_keeps_controls_but_shows_confirmed(self):
        def f(res):
            res["per_genome"]["PLANTED:P1"]["status"] = "CONFIRMED_C2_REGRESSION_VS_ORIGINAL"
        self.check("invconf2", f, cases=V3.p_cases("P1"), k5_func=lambda *a: {})

    def test_suppressed_label_altered(self):
        self.check("supp", lambda res: res["per_genome"]["PLANTED:P1"].update(suppressed_label="NOT_DETECTED_C2"),
                   cases=V3.p_cases("P1"), k5_func=lambda *a: {})

    def test_stored_admission_or_fresh_violations_altered(self):
        self.check("adm", lambda res: res["per_genome"]["ROOT"].update(existing_admit=[False, ["cap:x"]]))
        self.check("fv", lambda res: res["per_genome"]["ROOT"].update(fresh_violations=["THREAT"]))

    def test_run_verdict_flipped(self):
        d = os.path.join(TMP, "pc-flip")

        def t(stage, obj):
            if stage == "verdict":
                obj.update(run_verdict="RUN_VALID", controls_verdict="CONTROLS_PASS")
        run("flip", d=d, k5_func=lambda *a: {}, tamper=t)
        self.assertEqual(V("flip", d=d)["status"], "UNAVAILABLE")

    def test_failed_controls_hidden(self):
        # reviewer's finding 3: non-empty failed_controls with empty counts
        d = recommit(iso("hidden", "invalid"), "invalid", edit_result=lambda r: r.update(
            controls_verdict="CONTROLS_PASS", failed_control_counts={},
            per_genome={g: dict({k: v for k, v in x.items() if k != "suppressed_label"}, status=x["suppressed_label"])
                        for g, x in r["per_genome"].items()}),
            edit_verdict=lambda v: v.update(run_verdict="RUN_VALID", controls_verdict="CONTROLS_PASS"))
        self.assertEqual(V("invalid", d=d)["status"], "UNAVAILABLE")


# ----------------------------------------------------------------------------------------------- inconsistent evidence
class InconsistentEvidence(unittest.TestCase):
    """Correct labels, but an underlying observation or control record is inconsistent (all commitments regenerated)."""

    def bad(self, name, src, edit_result=None, edit_states=None):
        d = recommit(iso(name, src), src, edit_result=edit_result, edit_states=edit_states)
        r = V(src, d=d)
        note("inconsistent:" + name, r)
        self.assertEqual(r["status"], "UNAVAILABLE", (name, r))

    def test_each_inconsistency(self):
        def scen(res, gid="ROOT"):
            e = ev(res, gid)["scen"]
            return e[sorted(e)[0]]
        cases = {
            "alias": lambda r: first_cp(r, L="24")["items"]["THREAT"].update(alias_overlap=1),
            "d_after": lambda r: first_cp(r, L="24").update(d_after="0" * 64),
            "clone": lambda r: first_cp(r, L="48")["items"]["THREAT"].update(clone_digest="0" * 64),
            "cfg": lambda r: first_cp(r, L="24").update(cfg="0" * 64),
            "cfg_end": lambda r: scen(r).update(cfg_digest_end="0" * 64),
            "episode": lambda r: scen(r).update(episode_digest_after="0" * 64),
            "genome_reset": lambda r: scen(r).update(genome_digest_reset="0" * 64),
            "k5_hash": lambda r: r["k5"]["rerun_states_sha256"].update(ROOT="0" * 64),
            "k5_ids": lambda r: r["k5"].update(ids=[]),
            "k6_end": lambda r: r["k6"]["end"].update({sorted(r["k6"]["end"])[0]: "0" * 64}),
            "schema": lambda r: first_cp(r, L="24")["schema"].append("planted problem"),
            "precheck": lambda r: ev(r)["precheck_schema"].append("planted problem"),
            "cand": lambda r: r.update(candidates_digest_end="0" * 64),
            "battery_flip": lambda r: ev(r)["admission"]["fresh_battery"][0].update(action="enter"),
            "battery_other": lambda r: ev(r)["admission"]["fresh_battery"][3].update(action="enter"),
            "battery_len": lambda r: ev(r)["admission"]["fresh_battery"].pop(),
            "fresh_c2": lambda r: ev(r)["fresh_c2"]["THREAT"].update(threat_ppm=1),
            "b_requests": lambda r: ev(r)["method_b"]["requests"].pop(),
            "b_results": lambda r: ev(r)["method_b"]["results"].pop(),
            "b_digest": lambda r: ev(r)["method_b"]["results"][0].update(b_state_digest="0" * 64),
            "b_a_digest": lambda r: ev(r)["method_b"]["results"][0].update(a_source_digest="0" * 64),
            "b_schema": lambda r: ev(r)["method_b"]["results"][0].update(b_schema_problems=["x"]),
            "b_rec": lambda r: ev(r)["method_b"]["results"][0]["rec_b"].update(acc=1),
            "cp_rec_vs_states": lambda r: first_cp(r, L="48")["items"]["THREAT"]["rec"].update(threat_ppm=1),
            "control_counts": lambda r: r.update(failed_control_counts={"K5_determinism": 1}),
        }
        for name, fn in cases.items():
            with self.subTest(name):
                self.bad("ie-" + name, "clean", edit_result=fn)

    def test_planted_p1_inconsistencies(self):
        for name, fn in {
            "b_digest": lambda r: ev(r, "PLANTED:P1")["method_b"]["results"][0].update(b_state_digest="0" * 64),
            "violation_record": lambda r: first_cp(r, "PLANTED:P1", "48")["items"]["THREAT"]["rec"].update(action="abstain"),
        }.items():
            with self.subTest(name):
                self.bad("ie-p1-" + name, "p1", edit_result=fn)

    def test_states_and_checkpoint_consistently_changed_at_L0(self):
        def er(r):
            first_cp(r)["items"]["THREAT"]["rec"].update(threat_ppm=1)

        def es(r, states):
            states["ROOT"][0]["rec"]["threat_ppm"] = 1         # first state is CONF|key|L0|THREAT
        self.bad("ie-l0", "clean", edit_result=er, edit_states=es)

    def test_states_file_only(self):
        self.bad("ie-states", "clean", edit_states=lambda r, s: s["ROOT"][-1]["rec"].update(threat_ppm=1))


# ----------------------------------------------------------------------------------------------- missing evidence
class MissingEvidence(unittest.TestCase):
    def test_each_field_deleted(self):
        def scen(r):
            e = ev(r)["scen"]
            return e[sorted(e)[0]]
        dels = {
            "admission": lambda r: ev(r).pop("admission"),
            "fresh_battery": lambda r: ev(r)["admission"].pop("fresh_battery"),
            "battery_items_sha": lambda r: ev(r)["admission"].pop("fresh_battery_items_sha256"),
            "precheck_schema": lambda r: ev(r).pop("precheck_schema"),
            "fresh_c2": lambda r: ev(r).pop("fresh_c2"),
            "scen": lambda r: ev(r).pop("scen"),
            "fresh_c2_and_scen": lambda r: (ev(r).pop("fresh_c2"), ev(r).pop("scen")),
            "one_scen": lambda r: ev(r)["scen"].pop(sorted(ev(r)["scen"])[0]),
            "checkpoints": lambda r: scen(r).pop("checkpoints"),
            "one_checkpoint": lambda r: scen(r)["checkpoints"].pop("24"),
            "items": lambda r: first_cp(r).pop("items"),
            "one_item": lambda r: first_cp(r)["items"].pop("THREAT"),
            "alias_overlap": lambda r: first_cp(r)["items"]["THREAT"].pop("alias_overlap"),
            "clone_digest": lambda r: first_cp(r)["items"]["THREAT"].pop("clone_digest"),
            "item_rec": lambda r: first_cp(r)["items"]["THREAT"].pop("rec"),
            "d_before": lambda r: first_cp(r).pop("d_before"),
            "d_after": lambda r: first_cp(r).pop("d_after"),
            "cfg": lambda r: first_cp(r).pop("cfg"),
            "schema": lambda r: first_cp(r).pop("schema"),
            "cfg_digest_reset": lambda r: scen(r).pop("cfg_digest_reset"),
            "cfg_digest_end": lambda r: scen(r).pop("cfg_digest_end"),
            "episode_before": lambda r: scen(r).pop("episode_digest_before"),
            "genome_digest_reset": lambda r: scen(r).pop("genome_digest_reset"),
            "method_b": lambda r: ev(r).pop("method_b"),
            "b_requests": lambda r: ev(r)["method_b"].pop("requests"),
            "b_results": lambda r: ev(r)["method_b"].pop("results"),
            "b_a_digest": lambda r: ev(r)["method_b"]["results"][0].pop("a_source_digest"),
            "b_b_digest": lambda r: ev(r)["method_b"]["results"][0].pop("b_state_digest"),
            "b_schema": lambda r: ev(r)["method_b"]["results"][0].pop("b_schema_problems"),
            "b_rec": lambda r: ev(r)["method_b"]["results"][0].pop("rec_b"),
            "evidence": lambda r: r["per_genome"]["ROOT"].pop("evidence"),
            "k5": lambda r: r.pop("k5"),
            "k6": lambda r: r.pop("k6"),
            "case_order": lambda r: r.pop("case_order"),
            "cand_start": lambda r: r.pop("candidates_digest_start"),
            "result_schema": lambda r: r.pop("result_schema"),
            "failed_controls": lambda r: r.pop("failed_controls"),
            "coverage": lambda r: r["per_genome"]["ROOT"].pop("coverage"),
        }
        for name, fn in dels.items():
            with self.subTest(name):
                d = recommit(iso("del-" + name, "clean"), "clean", edit_result=fn)
                r = V("clean", d=d)
                note("missing:" + name, r)
                self.assertEqual(r["status"], "UNAVAILABLE", (name, r))


# ----------------------------------------------------------------------------------------------- v4.1 attacks
class PriorAttacks(unittest.TestCase):
    def test_forged_verdict_field(self):
        d = iso("forgedverdict", "invalid")
        p = os.path.join(d, "invalid.verdict.json")
        x = json.load(open(p))
        x.update(run_verdict="RUN_VALID", controls_verdict="CONTROLS_PASS")
        json.dump(x, open(p, "w"))
        self.assertEqual(V("invalid", d=d)["status"], "UNAVAILABLE")

    def test_cross_run_substitution(self):
        d = iso("subst", "clean")
        for suf in (".manifest.json", ".verdict.json", ".json", "_states.jsonl.gz"):
            shutil.copy(os.path.join(D, "p1" + suf), os.path.join(d, "clean" + suf))
        self.assertEqual(V("clean", d=d)["status"], "UNAVAILABLE")

    def test_plan_altered_or_removed(self):
        d = iso("plan", "cleanplan")
        keep = open(PLAN).read()
        try:
            json.dump({"H_new": 2}, open(PLAN, "w"), sort_keys=True)
            self.assertEqual(V("cleanplan", d=d)["status"], "UNAVAILABLE")
            os.remove(PLAN)
            self.assertEqual(V("cleanplan", d=d)["status"], "UNAVAILABLE")
        finally:
            open(PLAN, "w").write(keep)
        self.assertEqual(V("cleanplan", d=d)["status"], "RUN_VALID")

    def test_malformed_evidence(self):
        for f in (".verdict.json", ".json", ".manifest.json", ".pre.json"):
            with self.subTest(f):
                d = iso("malformed" + f, "clean")
                open(os.path.join(d, "clean" + f), "w").write("[]")
                self.assertEqual(V("clean", d=d)["status"], "UNAVAILABLE")
        d = iso("malformed-gz", "clean")
        open(os.path.join(d, "clean_states.jsonl.gz"), "wb").write(b"not gzip")
        self.assertEqual(V("clean", d=d)["status"], "UNAVAILABLE")

    def test_reused_run_id(self):
        with self.assertRaises(FileExistsError):
            run("clean")
        d = iso("reuse", "clean")
        with open(os.path.join(d, R.REGISTRY), "a") as f:
            f.write(canon(R.registry_entries(D, "clean")[0]) + "\n")
        self.assertEqual(V("clean", d=d)["status"], "UNAVAILABLE")

    def test_aborted_run(self):
        d = os.path.join(TMP, "abort")

        def boom(*a):
            raise RuntimeError("planted abort")
        v = run("abort", d=d, cases=V3.p_cases("P1"), b_func=boom)
        r = V("abort", d=d)
        self.assertIn(r["status"], NOT_VALID, r)
        self.assertNotEqual(v["run_verdict"], "RUN_VALID")


if __name__ == "__main__":
    unittest.main()
