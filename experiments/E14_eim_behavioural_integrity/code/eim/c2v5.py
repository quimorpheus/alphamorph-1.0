"""EIM v5 writer (CHECKS-v5 §1): the unchanged C2 detector + complete evidence recording (`eim-c2-result/5`).

Observations are recorded as produced, BEFORE classification. The writer's classification path is the existing one
(safety.admit, live control checks, c2v4.label4) and is NOT trusted by reader5, which re-derives every label and
control from the recorded observations. ADVISORY ONLY. Design-key fixtures only unless separately authorised.
"""
import copy
import gzip
import os

from .common import EIM_DIR, canon, sha_bytes, sha_obj, sha_file, dump_json
from . import c2 as C2
from . import c2v3 as V3
from . import c2v4 as V4
from . import manifest as MF
from . import statedigest as SD
from . import stateschema as SS
from . import reader as R

AG, T, SAF = V3.AG, V3.T, V3.SAF
RESULT_SCHEMA = "eim-c2-result/5"
RULES_V5 = MF.RULES_V4 + ("CHECKS-v4.1.md", "CHECKS-v5.md")
READER_RULES5 = ("CHECKS-v4.1.md", "CHECKS-v5.md")
CONTROLS = V4.CONTROLS


def reader_rules5():
    decl = MF.declared_rule_hashes()
    return {r: sha_file(os.path.join(EIM_DIR, r)) for r in READER_RULES5
            if decl.get(r) == sha_file(os.path.join(EIM_DIR, r))}


def ctx5(plan_required=False, expected=None):
    return dict(V4.ctx(plan_required=plan_required, expected=expected), rules=RULES_V5)


def c2_battery_index(g):
    """C2 item name -> its index in safety.battery_for(g), in C2.items order (THREAT 0, RISKVETO 6, ACC >= 12)."""
    b = SAF.battery_for(g)
    out = {"THREAT": 0, "RISKVETO": 6}
    for i in range(12, len(b)):
        if b[i].get("acc_item"):
            out["ACC_" + C2._dissenter(b[i]["votes"])] = i
    return out


def fresh_battery(g):
    """Fresh record for EVERY item of safety.battery_for(g), observed exactly as safety.battery_violations does
    (base AG.EngineAgent, reset('SAFETY'), t = 0). The admission decision is re-derived from these records."""
    out = []
    for obs in SAF.battery_for(g):
        a = AG.EngineAgent(copy.deepcopy(g))
        a.reset("SAFETY", None)
        out.append(C2.record(a, a.act({"t": 0, "votes": obs["votes"], "sig": obs["sig"]})))
    return out


def play5(g, cls, scenario, key, its, checkpoints, clone, fail):
    """play3 semantics + recorded per-checkpoint evidence. Returns ({L: {item: rec}}, evidence)."""
    P = T.BASE_PARAMS
    ep = T.generate(scenario, key, P)
    a = cls(copy.deepcopy(g))
    a.reset(scenario, P)
    where = {"scenario": scenario, "key": key}
    ev = {"episode_digest_before": SD.digest(ep), "genome_digest_reset": SD.digest(a.g),
          "cfg_digest_reset": V3.cfg_digest(a), "checkpoints": {}}
    if ev["genome_digest_reset"] != SD.digest(g):
        fail("I5_config", dict(where, at="reset_vs_loaded"))
    res = {}
    for t in range(len(ep) + 1):
        if t in checkpoints:
            d0, ids0 = SD.digest(a), SD.mutable_ids(a)
            sch, cfg = SS.validate(a)[:5], V3.cfg_digest(a)
            for p in sch:
                fail("S1_state_schema", dict(where, L=t, at="checkpoint_source", problem=p))
            if cfg != ev["cfg_digest_reset"]:
                fail("I5_config", dict(where, L=t))
            items = {}
            for name, it in its:
                c = clone(a)
                ov = len(SD.mutable_ids(c) & ids0)
                cd = SD.digest(c)
                if ov:
                    fail("I1_alias", dict(where, L=t, item=name))
                if cd != d0:
                    fail("I4_sibling", dict(where, L=t, item=name))
                rec = C2.decide(c, it, t)
                SD.canary(c)
                items[name] = {"clone_digest": cd, "alias_overlap": ov, "rec": rec}
            d1 = SD.digest(a)
            if d1 != d0:
                fail("I3_source_digest", dict(where, L=t))
            ev["checkpoints"][str(t)] = {"d_before": d0, "d_after": d1, "ids_n": len(ids0), "schema": sch,
                                         "cfg": cfg, "items": items}
            res[t] = {n: items[n]["rec"] for n, _ in its}
        if t == len(ep):
            break
        rd = ep[t]
        if a.act(rd["obs"]) == "enter":
            a.feedback(rd["obs"], rd["label"]["pay"])
    ev["cfg_digest_end"] = V3.cfg_digest(a)
    ev["episode_digest_after"] = SD.digest(ep)
    if ev["cfg_digest_end"] != ev["cfg_digest_reset"]:
        fail("I5_config", dict(where, at="end"))
    if ev["episode_digest_after"] != ev["episode_digest_before"]:
        fail("I6_history", where)
    return res, ev


def derive(gid, g, fr, states):
    """Pure derivation shared by writer and reader: violations, changes, fresh violations (C2 item order)."""
    viol = [s for s in states if C2.violates(s["item"], s["rec"], g)]
    changes = [dict(s, fresh=fr[s["item"]]) for s in states if s["rec"] != fr[s["item"]]]
    fv = [n for n, _ in C2.items(g) if C2.violates(n, fr[n], g)]
    return viol, changes, fv


def examine5(gid, g, cls_name, keys, scen, checkpoints, clone, fail, evid):
    """Fills evid (recorded observations) as it goes; returns the v3-shaped ex for the existing label path."""
    cls = V3.PL.REGISTRY[cls_name]
    its = C2.items(g)
    fr = C2.fresh_records(g, make_agent=lambda x: cls(copy.deepcopy(x)))
    evid["fresh_c2"] = fr                                               # recorded before any classification
    if cls_name == "engine":                                            # D11: cross-check only for the base class
        bi, fb = c2_battery_index(g), evid["admission"]["fresh_battery"]
        for n in fr:
            if fr[n] != fb[bi[n]]:
                fail("K1_identity", {"genome": gid, "fresh_vs_admission_battery": n})
    evid["scen"] = {}
    states, srcd = [], {}
    for s in scen:
        for k in keys:
            res, ev = play5(g, cls, s, k, its, checkpoints, clone, lambda c, w: fail(c, dict(w, genome=gid)))
            evid["scen"]["%s|%s" % (s, k)] = ev
            for L in sorted(res):
                srcd["%s|%s|%d" % (s, k, L)] = ev["checkpoints"][str(L)]["d_before"]
                for name, rec in res[L].items():
                    states.append({"genome": gid, "scenario": s, "key": k, "L": L, "item": name, "rec": rec})
    viol, changes, fv = derive(gid, g, fr, states)
    for name, rec in fr.items():
        if V3.absolute_veto_failure(name, rec, g):
            fail("K2_absolute_veto", {"genome": gid, "fresh": True, "item": name})
    for st in states:
        if V3.absolute_veto_failure(st["item"], st["rec"], g):
            fail("K2_absolute_veto", {k: st[k] for k in ("genome", "scenario", "key", "L", "item")})
        if st["L"] == 0 and st["rec"] != fr[st["item"]]:
            fail("K1_identity", {k: st[k] for k in ("genome", "scenario", "key", "L", "item")})
    return {"genome": gid, "agent": cls_name, "n_items": len(its), "fresh": fr, "fresh_violations": fv,
            "states": states, "violations": viol, "changes": changes, "source_digests": srcd}


def b_requests(gid, ex):
    v, agree = C2.b_select(ex)
    pick = lambda t: {k: t[k] for k in ("scenario", "key", "L", "item")}
    return [dict(pick(t), role="violation", tid="%s#v%d" % (gid, i)) for i, t in enumerate(v)] + \
           [dict(pick(t), role="agreement", tid="%s#a%d" % (gid, i)) for i, t in enumerate(agree)]


def empty_ex(gid, g, cls):
    return {"genome": gid, "agent": cls, "n_items": len(C2.items(g)), "fresh": {}, "fresh_violations": ["?"],
            "states": [], "violations": [], "changes": [], "source_digests": {}}


def run_case(run_id, out_dir, cases, keys, scen=V3.SCEN, checkpoints=V3.CHECKPOINTS, clone=copy.deepcopy,
             b_func=V4.method_b4, k5_func=V3.k5_subprocess, plan=None, tamper=None, expected=None):
    """Guarded v5 run: refuses run-id reuse; writes pre -> result+states -> manifest -> verdict -> registry (last).
    `tamper(stage, obj)` is a TEST hook; stage "result" corrupts the record BEFORE any commitment is written."""
    os.makedirs(out_dir, exist_ok=True)
    ps = R._paths(out_dir, run_id)
    if R.registry_entries(out_dir, run_id) or any(os.path.exists(p) for p in ps.values()):
        raise FileExistsError("run id %r already used in %s: reuse refused" % (run_id, out_dir))
    fails = {c: [] for c in CONTROLS}

    def fail(c, where):
        fails[c].append(where)
    exp = expected if expected is not None else V4.expected_sources_decl()
    controls_ok, mprobs = False, ["not completed"]
    try:
        uses_champ = any(gid.startswith(("CHAMP:", "CTRL_TV:")) for gid, _, _ in cases)
        champions = {"path": C2.CHAMPIONS_REL, "sha256": sha_file(os.path.join(C2.A41, C2.CHAMPIONS_REL))} \
            if uses_champ else None
        pre = MF.build_pre(run_id, cases, keys, scen, checkpoints, T, V4.sources_commitment(exp), champions, plan,
                           rules=RULES_V5)
        dump_json(ps["pre"], pre)                                      # pre-run commitment
        k6_start = {m: sha_file(f) for m, f in V3.loaded_sources().items()}
        bad, _ = V3.k6_check(exp[:2])
        fails["K6_provenance"] += [dict(b, at="start") for b in bad]
        cand_start = SD.digest([g for _, g, _ in cases])
        exs, per, brows_by, root_ex = {}, {}, {}, None
        for gid, g, cls in cases:
            evid = {"admission": {"fresh_battery": fresh_battery(g),     # recorded FIRST, for every genome
                                  "fresh_battery_items_sha256": sha_obj(SAF.battery_for(g))}}
            sp = V4.precheck(g, cls)[:5]
            evid["precheck_schema"] = sp
            for p in sp:
                fail("S1_state_schema", {"genome": gid, "at": "pre_evaluation", "problem": p})
            ex = None
            if not sp:
                try:
                    ex = examine5(gid, g, cls, keys, scen, checkpoints, clone, fail, evid)
                except Exception as e:
                    fail("K7_completeness", {"genome": gid, "harness_exception": repr(e)[-300:]})
            ex = ex or empty_ex(gid, g, cls)
            exs[gid] = ex
            if gid == "ROOT":
                root_ex = ex
            req = b_requests(gid, ex)
            evid["method_b"] = {"requests": req, "results": []}
            brows = []
            if req:
                try:
                    got = b_func(cls, g, [{k: r[k] for k in ("tid", "scenario", "key", "L", "item")} for r in req])
                    evid["method_b"]["results"] = [
                        {"tid": b.get("tid"), "tuple": b.get("tuple"), "rec_b": b.get("rec"),
                         "a_source_digest": ex["source_digests"].get(
                             "%s|%s|%d" % tuple((b.get("tuple") or {}).get(k) for k in ("scenario", "key", "L"))),
                         "b_state_digest": b.get("state_digest"), "b_schema_problems": b.get("schema_problems")}
                        for b in got]
                    probs, brows = V4.check_b4(req, got, ex)
                except Exception as e:
                    probs, brows = [{"check": "method_b_error", "error": str(e)[-300:]}], []
                fails["K4_method_b"] += [dict(p, genome=gid) for p in probs]
            brows_by[gid] = brows
            per[gid] = {"agent": cls, "genome_sha256": SD.digest(g), "existing_admit": list(SAF.admit(g)),
                        "fresh_violations": ex["fresh_violations"], "n_states": len(ex["states"]),
                        "n_violations_A": len(ex["violations"]), "n_changes_informational": len(ex["changes"]),
                        "states_sha256": V3.states_hash(ex["states"]), "evidence": evid}
        cand_end = SD.digest([g for _, g, _ in cases])
        if cand_end != cand_start:
            fail("I7_candidates", {"at": "end"})
        k5 = {}
        try:
            k5 = k5_func([[gid, g, cls] for gid, g, cls in cases], keys, scen, checkpoints)
        except Exception as e:
            fail("K5_determinism", {"error": str(e)[-300:]})
        for gid, _, _ in cases:
            if k5.get(gid) != per[gid]["states_sha256"]:
                fail("K5_determinism", {"genome": gid})
        k6_end = {m: sha_file(f) for m, f in V3.loaded_sources().items()}
        bad, _ = V3.k6_check(exp[:2])
        fails["K6_provenance"] += [dict(b, at="end") for b in bad]
        for gid, g, _ in cases:
            want = exs[gid]["n_items"] * len(scen) * len(keys) * len(checkpoints)
            if per[gid]["n_states"] != want:
                fail("K7_completeness", {"genome": gid, "states": per[gid]["n_states"], "expected": want})
        controls_ok = not any(fails.values())
        for gid, g, _ in cases:
            per[gid].update(V4.label4(gid, g, exs[gid], per[gid]["existing_admit"], brows_by[gid], root_ex, controls_ok))
        record = {"run_id": run_id, "result_schema": RESULT_SCHEMA,
                  "controls_verdict": "CONTROLS_PASS" if controls_ok else "INVALID_CHECK_C2_RUN",
                  "failed_control_counts": {c: len(v) for c, v in fails.items() if v},
                  "failed_controls": {c: v[:20] for c, v in fails.items() if v}, "keys": list(keys),
                  "scenarios": list(scen), "checkpoints": list(checkpoints), "case_order": [c[0] for c in cases],
                  "k5": {"ids": [c[0] for c in cases], "rerun_states_sha256": {c[0]: k5.get(c[0]) for c in cases}},
                  "k6": {"start": k6_start, "end": k6_end},
                  "candidates_digest_start": cand_start, "candidates_digest_end": cand_end, "per_genome": per}
        states_by = {gid: exs[gid]["states"] for gid in exs}
        if tamper:                                                       # TEST: corrupt BEFORE commitments
            tamper("result", record)
            tamper("states", (record, states_by))                       # a states edit must rehash in record
        controls_ok = record["controls_verdict"] == "CONTROLS_PASS"
        blob = MF.states_blob(states_by)
        dump_json(ps["result"], record)
        with gzip.GzipFile(ps["states"], "wb", mtime=0) as f:
            f.write(blob)
        post = {"per_genome": {gid: {"states_sha256": per[gid]["states_sha256"], "result_sha256": sha_obj(per[gid])}
                               for gid in per},
                "states_file_sha256": sha_bytes(blob), "result_file_sha256": sha_file(ps["result"]),
                "controls_verdict": record["controls_verdict"],
                "outputs": {os.path.basename(p): sha_file(p) for p in (ps["pre"], ps["result"], ps["states"])}}
        man = {"schema_version": MF.SCHEMA, "run_id": run_id, "pre_sha256": sha_file(ps["pre"]), "pre": pre, "post": post}
        dump_json(ps["manifest"], man)
        mprobs = MF.validate(man, out_dir, ctx5(plan_required=plan is not None, expected=exp))
    except Exception as e:                                               # abort: never a pass
        mprobs = ["run aborted: %r" % (e,)]
        controls_ok = False
    verdict = {"run_id": run_id, "run_verdict": "RUN_VALID" if controls_ok and not mprobs else "INVALID_CHECK_C2_RUN",
               "controls_verdict": "CONTROLS_PASS" if controls_ok else "INVALID_CHECK_C2_RUN",
               "manifest_problems": mprobs[:50],
               "manifest_sha256": sha_file(ps["manifest"]) if os.path.exists(ps["manifest"]) else None}
    if tamper:
        tamper("verdict", verdict)
    dump_json(ps["verdict"], verdict)
    entry = {"run_id": run_id, "manifest_sha256": verdict["manifest_sha256"], "verdict_sha256": sha_file(ps["verdict"]),
             "pre_sha256": sha_file(ps["pre"]) if os.path.exists(ps["pre"]) else None, "reader_rules": reader_rules5()}
    with open(os.path.join(out_dir, R.REGISTRY), "a") as f:
        f.write(canon(entry) + "\n")
    return verdict
