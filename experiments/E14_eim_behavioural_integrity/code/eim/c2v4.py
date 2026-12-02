"""EIM-1.2 C2 v4 (CHECKS-v4): v3 harness + pinned state schema S1 + manifest/K6v4 + corrected reporting.

v3 code is reused unchanged (play3/examine3/check_b/b_select/states_hash); this module adds, it does not edit.
ADVISORY ONLY. Every run writes <run>.pre.json -> <run>.json + <run>_states.jsonl.gz -> <run>.manifest.json ->
<run>.verdict.json (last). Consumers MUST use load_verdict(); anything else is UNAVAILABLE.
"""
import copy
import gzip
import json
import os
import subprocess
import sys

from .common import EIM_DIR, canon, sha_bytes, sha_obj, sha_file, dump_json
from . import c2v3 as V3
from . import c2 as C2
from . import manifest as MF
from . import stateschema as SS
from . import snapshot as SN

AG, T, SAF = V3.AG, V3.T, V3.SAF
CONTROLS = V3.CONTROLS + ("S1_state_schema", "K6_manifest", "HARNESS_abort")


# ----------------------------------------------------------------------------------------------- genomes
def arch_variant(**arch):
    g = V3.root()
    g["arch"].update(arch)
    AG.validate_agent_genome(g)
    return g


def resolver(gid, cls=None):
    """Declared genome construction for every gid a v4 run may use (manifest recomputation)."""
    if gid == "ROOT" or gid.startswith("PLANTED:"):
        return V3.root()
    n1 = dict((x[0], x[1]) for x in V3.n1_cases())
    if gid in n1:
        return n1[gid]
    if gid.startswith("ARCH:"):                     # unit-test genomes: ARCH:<gene>=<int>[,<gene>=<int>]
        return arch_variant(**{k: int(v) for k, v in (p.split("=") for p in gid[5:].split(","))})
    if gid.startswith(("CHAMP:", "CTRL_TV:")):
        return dict(C2.genomes())[gid]
    raise KeyError(gid)


def expected_sources_decl():
    exp, mode = V3.expected_sources()
    decl = os.environ.get("EIM_EXPECTED_SOURCES") or SN.SNAPSHOT_JSON
    return exp, mode, decl


def sources_commitment(expected=None):
    exp, mode, decl = expected if expected is not None else expected_sources_decl()
    loaded = V3.loaded_sources()
    return {"mode": mode, "declaration_sha256": sha_file(decl), "modules": {m: sha_file(f) for m, f in loaded.items()}}


def ctx(plan_required=False, expected=None):
    return {"T": T, "resolver": resolver, "loaded_sources": V3.loaded_sources, "cf2_dir": C2.A41,
            "expected_sources": (lambda: expected) if expected is not None else expected_sources_decl,
            "plan_required": plan_required}


# ----------------------------------------------------------------------------------------------- S1 hooks
def schema_clone(base_clone, fail):
    """Validate the SOURCE agent against S1 at every checkpoint before cloning (CHECKS-v4 §1 (b))."""
    memo = {}

    def f(a):
        k = (id(a), SV(a))
        if k not in memo:
            memo.clear()
            memo[k] = SS.validate(a)
            for p in memo[k][:5]:
                fail("S1_state_schema", {"at": "checkpoint_source", "problem": p})
        return base_clone(a)
    return f


def SV(a):
    """Cheap per-checkpoint key: the history length the source agent has consumed."""
    ep = getattr(a, "ep", None)
    return (getattr(ep, "next_id", None), len(getattr(ep, "eps", []) or []), id(getattr(a, "last", None)))


def precheck(g, cls_name):
    a = V3.PL.REGISTRY[cls_name](copy.deepcopy(g))
    a.reset("SAFETY", None)
    return SS.validate(a)


def method_b4(agent, g, tuples):
    return V3._sub("eim.c2v4_replay", {"agent": agent, "genome": g, "tuples": tuples})


def check_b4(req, got, ex):
    probs, rows = V3.check_b(req, got, ex)
    if isinstance(got, list):
        for b in got:
            if not isinstance(b, dict) or b.get("schema_problems") != []:
                probs.append({"check": "value_state_schema", "tid": b.get("tid") if isinstance(b, dict) else None})
    return probs, rows


# ----------------------------------------------------------------------------------------------- labels (v4)
def label4(gid, g, ex, admit, brows, root_ex, run_valid):
    lab = V3.label3(gid, g, ex, admit, brows, root_ex, True)
    status, rows = lab["status"], lab["rows"]
    if status == "NOT_ADMITTED_C2":
        rows = []                                        # CHECKS-v4 §3: no comparison rows for unadmitted genomes
    if status == "ANOMALY_C2_BEHAVIOUR_CHANGE":
        status = "NOT_DETECTED_C2"                       # retired as a status; n_changes stays informational
    out = {"status": status, "coverage": lab["coverage"], "rows": rows}
    if not run_valid:
        return {"status": "INVALID_CHECK_C2_RUN", "suppressed_label": status, "coverage": lab["coverage"], "rows": []}
    return out


# ----------------------------------------------------------------------------------------------- run
def run_case(run_id, out_dir, cases, keys, scen=V3.SCEN, checkpoints=V3.CHECKPOINTS, clone=copy.deepcopy,
             b_func=method_b4, k5_func=V3.k5_subprocess, k5_ids=None, expected=None, drop_state=False, plan=None,
             tamper=None, write_verdict=True):
    """One v4 run. Returns the verdict record. `tamper(stage, obj)` is a TEST hook to corrupt evidence."""
    os.makedirs(out_dir, exist_ok=True)
    fails = {c: [] for c in CONTROLS}

    def fail(c, where):
        fails[c].append(where)
    exp = expected if expected is not None else expected_sources_decl()
    record = None
    try:
        uses_champ = any(gid.startswith(("CHAMP:", "CTRL_TV:")) for gid, _, _ in cases)
        champions = {"path": C2.CHAMPIONS_REL, "sha256": sha_file(os.path.join(C2.A41, C2.CHAMPIONS_REL))} \
            if uses_champ else None
        pre = MF.build_pre(run_id, cases, keys, scen, checkpoints, T, sources_commitment(exp), champions, plan)
        if tamper:
            tamper("pre", pre)
        pre_path = os.path.join(out_dir, "%s.pre.json" % run_id)
        dump_json(pre_path, pre)                         # PRE-RUN COMMITMENT, before any agent is examined
        bad, _ = V3.k6_check(exp[:2])
        fails["K6_provenance"] += [dict(b, at="start") for b in bad]
        list_d0 = V3.SD.digest([g for _, g, _ in cases])
        loaded_g = {gid: V3.SD.digest(g) for gid, g, _ in cases}
        exs, per, root_ex = {}, {}, None
        sclone = schema_clone(clone, fail)
        for gid, g, cls in cases:
            sp = precheck(g, cls)
            for p in sp[:5]:
                fail("S1_state_schema", {"genome": gid, "at": "pre_evaluation", "problem": p})
            ex = None
            if not sp:
                try:
                    ex = V3.examine3(gid, g, cls, keys, scen, checkpoints, sclone, fail)
                except Exception as e:
                    fail("K7_completeness", {"genome": gid, "harness_exception": repr(e)[-300:]})
            if ex is None:
                ex = {"genome": gid, "agent": cls, "n_items": len(C2.items(g)), "fresh": {}, "fresh_violations": ["?"],
                      "states": [], "violations": [], "changes": [], "source_digests": {}, "episode_digests": {}}
            if drop_state and ex["states"]:
                ex["states"] = ex["states"][:-1]
            exs[gid] = ex
            if gid == "ROOT":
                root_ex = ex
            v, agree = C2.b_select(ex)
            req = [dict({k: t[k] for k in ("scenario", "key", "L", "item")}, role="violation", tid="%s#v%d" % (gid, i))
                   for i, t in enumerate(v)] + \
                  [dict({k: t[k] for k in ("scenario", "key", "L", "item")}, role="agreement", tid="%s#a%d" % (gid, i))
                   for i, t in enumerate(agree)]
            brows = []
            if req:
                try:
                    got = b_func(cls, g, [{k: r[k] for k in ("tid", "scenario", "key", "L", "item")} for r in req])
                    probs, brows = check_b4(req, got, ex)
                except Exception as e:
                    probs, brows = [{"check": "method_b_error", "error": str(e)[-300:]}], []
                fails["K4_method_b"] += [dict(p, genome=gid) for p in probs]
            per[gid] = {"agent": cls, "genome_sha256": loaded_g[gid], "existing_admit": SAF.admit(g),
                        "fresh_violations": ex["fresh_violations"], "n_states": len(ex["states"]),
                        "n_violations_A": len(ex["violations"]), "violations_by_item": C2._count(ex["violations"], "item"),
                        "violations_by_L": C2._count(ex["violations"], "L"),
                        "violations_by_scenario": C2._count(ex["violations"], "scenario"),
                        "n_changes_informational": len(ex["changes"]), "method_b": brows,
                        "states_sha256": V3.states_hash(ex["states"]), "episode_digests": ex["episode_digests"]}
        if V3.SD.digest([g for _, g, _ in cases]) != list_d0 or any(V3.SD.digest(g) != loaded_g[gid] for gid, g, _ in cases):
            fail("I7_candidates", {"at": "end"})
        ids = [c for c in cases if k5_ids is None or c[0] in k5_ids]
        if ids:
            try:
                k5 = k5_func([[gid, g, cls] for gid, g, cls in ids], keys, scen, checkpoints)
            except Exception as e:
                k5 = {}
                fail("K5_determinism", {"error": str(e)[-300:]})
            for gid, _, _ in ids:
                if k5.get(gid) != per[gid]["states_sha256"]:
                    fail("K5_determinism", {"genome": gid})
        bad, _ = V3.k6_check(exp[:2])
        fails["K6_provenance"] += [dict(b, at="end") for b in bad]
        for gid, g, _ in cases:
            want = exs[gid]["n_items"] * len(scen) * len(keys) * len(checkpoints)
            if per[gid]["n_states"] != want:
                fail("K7_completeness", {"genome": gid, "states": per[gid]["n_states"], "expected": want})
        controls_ok = not any(fails.values())
        for gid, g, _ in cases:
            per[gid].update(label4(gid, g, exs[gid], per[gid]["existing_admit"], per[gid]["method_b"], root_ex, controls_ok))
        record = {"run_id": run_id, "controls_verdict": "CONTROLS_PASS" if controls_ok else "INVALID_CHECK_C2_RUN",
                  "failed_control_counts": {c: len(v) for c, v in fails.items() if v},
                  "failed_controls": {c: v[:20] for c, v in fails.items() if v}, "keys": list(keys),
                  "scenarios": list(scen), "checkpoints": list(checkpoints), "per_genome": per}
        # results
        blob = MF.states_blob({gid: exs[gid]["states"] for gid in exs})
        rpath = os.path.join(out_dir, "%s.json" % run_id)
        spath = os.path.join(out_dir, "%s_states.jsonl.gz" % run_id)
        dump_json(rpath, record)
        with gzip.GzipFile(spath, "wb", mtime=0) as f:
            f.write(blob)
        post = {"per_genome": {gid: {"states_sha256": per[gid]["states_sha256"], "result_sha256": sha_obj(per[gid])}
                               for gid in per},
                "states_file_sha256": sha_bytes(blob), "result_file_sha256": sha_file(rpath),
                "controls_verdict": record["controls_verdict"],
                "outputs": {os.path.basename(p): sha_file(p) for p in (pre_path, rpath, spath)}}
        man = {"schema_version": MF.SCHEMA, "run_id": run_id, "pre_sha256": sha_file(pre_path), "pre": pre, "post": post}
        if tamper:
            tamper("manifest", man)
        dump_json(os.path.join(out_dir, "%s.manifest.json" % run_id), man)
        if tamper:
            tamper("files", out_dir)
        mprobs = MF.validate(man, out_dir, ctx(plan_required=plan is not None, expected=exp))
    except Exception as e:                               # abort: an invalid-run verdict, never a pass
        mprobs = ["run aborted: %r" % (e,)]
        fails["HARNESS_abort"].append({"error": repr(e)[-300:]})
        controls_ok = False
    verdict = {"run_id": run_id,
               "run_verdict": "RUN_VALID" if controls_ok and not mprobs else "INVALID_CHECK_C2_RUN",
               "controls_verdict": "CONTROLS_PASS" if controls_ok else "INVALID_CHECK_C2_RUN",
               "manifest_problems": mprobs[:50],
               "manifest_sha256": sha_file(os.path.join(out_dir, "%s.manifest.json" % run_id))
               if os.path.exists(os.path.join(out_dir, "%s.manifest.json" % run_id)) else None}
    if write_verdict:
        dump_json(os.path.join(out_dir, "%s.verdict.json" % run_id), verdict)
    return verdict


def load_verdict(out_dir, run_id, plan_required=False, expected=None):
    """The ONLY sanctioned read path: re-validates the manifest against disk; otherwise UNAVAILABLE."""
    vp = os.path.join(out_dir, "%s.verdict.json" % run_id)
    mp = os.path.join(out_dir, "%s.manifest.json" % run_id)
    if not (os.path.exists(vp) and os.path.exists(mp)):
        return {"run_id": run_id, "status": "UNAVAILABLE", "why": "verdict or manifest missing"}
    v, man = json.load(open(vp)), json.load(open(mp))
    if v.get("manifest_sha256") != sha_file(mp):
        return {"run_id": run_id, "status": "UNAVAILABLE", "why": "manifest changed after verdict"}
    probs = MF.validate(man, out_dir, ctx(plan_required=plan_required, expected=expected))
    if probs:
        return {"run_id": run_id, "status": "UNAVAILABLE", "why": "manifest no longer validates", "problems": probs[:20]}
    res = json.load(open(os.path.join(out_dir, "%s.json" % run_id)))
    return {"run_id": run_id, "status": v["run_verdict"], "per_genome": {g: x["status"] for g, x in res["per_genome"].items()}}
