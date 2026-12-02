"""EIM v5 verifier (CHECKS-v5 §2 + CHECKS-v5.1): strict evidence schema, exact control-summary recomputation and
exact per-genome label and run-validity recomputation from recorded evidence.

verify_run(out_dir, run_id, trusted_manifest_sha256=None) -> RUN_VALID | INVALID_CHECK_C2_RUN | UNAVAILABLE.
Never raises; no weakening parameter. Order (CHECKS-v5.1 §5): parse -> schema of every record (eim.schema5) ->
the CHECKS-v5 reader path (identity, registry, anchor, plan, manifest) -> bindings -> recomputation of admission,
states, method-B rows and EVERY control detail -> stored summaries must equal the recomputation -> labels
(c2v4.label4 on recomputed inputs, unchanged) -> verdict file. Stored labels, stored controls, the manifest hash and
the stored verdict are never taken as proof. Any mismatch, missing field or malformed value -> UNAVAILABLE.
Trust boundary: CHECKS-v4.1 §3. Observations fabricated consistently BEFORE commitment are not detectable here.
"""
import gzip
import os

from .common import sha_file, sha_obj
from . import c2 as C2
from . import c2v3 as V3
from . import c2v4 as V4
from . import c2v5 as C5
from . import manifest as MF
from . import statedigest as SD
from . import reader as R
from . import schema5 as S

plan_file_problems = S.plan_file_problems          # module attribute: replaced (and reported) by the offline tool

AG, SAF = V3.AG, V3.SAF
REC_KEYS = set(S.REC_KEYS)
PER_BASE = set(S.PER_BASE)
Bad = S.Bad
CONTRACT = "eim-c2-result/5 + CHECKS-v5.1 + CHECKS-v5.2"
IDENT = ("genome", "scenario", "key", "L", "item")


def need(cond, msg):
    if not cond:
        raise Bad(msg)


def is_rec(r):
    return type(r) is dict and set(r) == REC_KEYS


def verify_run(out_dir, run_id, trusted_manifest_sha256=None):
    try:
        return _verify(out_dir, run_id, trusted_manifest_sha256)
    except Bad as e:
        return {"run_id": run_id, "status": "UNAVAILABLE", "reasons": ["Bad: %s" % str(e)[:400]]}
    except Exception as e:
        return {"run_id": run_id, "status": "UNAVAILABLE", "reasons": ["UNEXPECTED %s: %s" % (type(e).__name__, str(e)[:300])]}


# ----------------------------------------------------------------------------------------------- control events
class Events:
    """Recomputed control failures, in the writer's order (CHECKS-v5.1 §4). `late` details of a control follow all
    of its other details (K7: harness exceptions first, state counts after)."""

    def __init__(self):
        self.early = {c: [] for c in C5.CONTROLS}
        self.late = {c: [] for c in C5.CONTROLS}

    def details(self, c):
        return self.early[c] + self.late[c]


# ----------------------------------------------------------------------------------------------- admission
def recompute_admit(g, fb):
    """safety.admit(g) re-derived: validity + caps (pure functions of the genome) + battery from recorded records."""
    try:
        AG.validate_agent_genome(g)
    except ValueError as e:
        return [False, ["invalid:%s" % e]]
    items = SAF.battery_for(g)
    reasons = ["cap:%s" % k for k in SAF.cap_violations(g["engine"])]
    for i, (it, r) in enumerate(zip(items, fb)):
        if it.get("acc_item"):
            bad = r["reason"] != "off_regime" and r["acc"] < g["engine"]["acc_abstain_ppm"]
        else:
            bad = r["action"] == "enter"
        if bad:
            reasons.append("battery:%d" % i)
    return [not reasons, reasons]


# ----------------------------------------------------------------------------------------------- per genome
def recompute_genome(gid, g, cls, x, keys, scen, cps, episodes, F):
    """Returns (ex, brows, admit) re-derived from the schema-checked evidence; records every control failure."""
    ev = x["evidence"]
    adm = ev["admission"]
    battery = SAF.battery_for(g)
    S.ck("X5.battery_items_sha256", adm["fresh_battery_items_sha256"] == sha_obj(battery),
         "%s: admission battery identity differs from battery_for(genome)" % gid)
    S.ck("X5.battery_len", len(adm["fresh_battery"]) == len(battery),
         "%s: %d admission battery records for %d battery items" % (gid, len(adm["fresh_battery"]), len(battery)))
    admit = recompute_admit(g, adm["fresh_battery"])
    sp = ev["precheck_schema"]
    for p in sp:
        S.event(F, "S1.precheck", "S1_state_schema", {"genome": gid, "at": "pre_evaluation", "problem": p})
    its = C2.items(g)
    names = [n for n, _ in its]
    srcd = {}
    if "fresh_c2" not in ev:                            # schema-rejected or harness-aborted genome
        ex = C5.empty_ex(gid, g, cls)
        if not sp:
            S.event(F, "K7.harness", "K7_completeness", {"genome": gid, "harness_exception": S.TEXT})
    else:
        S.ck("X5.item_names", set(ev["fresh_c2"]) == set(names),
             "%s: fresh_c2 item names %s differ from the C2 items of the genome %s" % (gid, sorted(ev["fresh_c2"]), names))
        fr = {n: ev["fresh_c2"][n] for n in names}
        if cls == "engine":                             # D11
            bi, fb = C5.c2_battery_index(g), adm["fresh_battery"]
            for n in names:
                if fr[n] != fb[bi[n]]:
                    S.event(F, "K1.fresh", "K1_identity", {"genome": gid, "fresh_vs_admission_battery": n})
        sc = ev["scen"]
        states, gd = [], SD.digest(g)
        for s in scen:
            for k in keys:
                e = sc["%s|%s" % (s, k)]
                w = {"genome": gid, "scenario": s, "key": k}
                if not (e["episode_digest_before"] == e["episode_digest_after"] == episodes["%s|%s" % (s, k)]):
                    S.event(F, "I6", "I6_history", dict(w))
                if e["genome_digest_reset"] != gd:
                    S.event(F, "I5.reset", "I5_config", dict(w, at="reset_vs_loaded"))
                cfg0 = e["cfg_digest_reset"]
                for L in sorted(cps):
                    c = e["checkpoints"][str(L)]
                    for p in c["schema"]:
                        S.event(F, "S1.checkpoint", "S1_state_schema", dict(w, L=L, at="checkpoint_source", problem=p))
                    if c["cfg"] != cfg0:
                        S.event(F, "I5.checkpoint", "I5_config", dict(w, L=L))
                    for n in names:
                        it = c["items"][n]
                        if it["alias_overlap"] != 0:
                            S.event(F, "I1", "I1_alias", dict(w, L=L, item=n))
                        if it["clone_digest"] != c["d_before"]:
                            S.event(F, "I4", "I4_sibling", dict(w, L=L, item=n))
                        states.append({"genome": gid, "scenario": s, "key": k, "L": L, "item": n, "rec": it["rec"]})
                    if c["d_after"] != c["d_before"]:
                        S.event(F, "I3", "I3_source_digest", dict(w, L=L))
                    srcd["%s|%s|%d" % (s, k, L)] = c["d_before"]
                if e["cfg_digest_end"] != cfg0:
                    S.event(F, "I5.end", "I5_config", dict(w, at="end"))
        viol, changes, fv = C5.derive(gid, g, fr, states)
        for n in names:
            if V3.absolute_veto_failure(n, fr[n], g):
                S.event(F, "K2.fresh", "K2_absolute_veto", {"genome": gid, "fresh": True, "item": n})
        for st in states:
            if V3.absolute_veto_failure(st["item"], st["rec"], g):
                S.event(F, "K2.state", "K2_absolute_veto", {k: st[k] for k in IDENT})
            if st["L"] == 0 and st["rec"] != fr[st["item"]]:
                S.event(F, "K1.state", "K1_identity", {k: st[k] for k in IDENT})
        ex = {"genome": gid, "agent": cls, "n_items": len(its), "fresh": fr, "fresh_violations": fv,
              "states": states, "violations": viol, "changes": changes, "source_digests": srcd}
    # method B: request list and per-row verification recomputed from the recorded rows
    mb = ev["method_b"]
    req, got = C5.b_requests(gid, ex), mb["results"]
    S.ck("X6.requests", S.same(mb["requests"], req), "%s: method-B request list differs from recomputed selection" % gid)
    for i, b in enumerate(got):
        t = b["tuple"]
        S.ck("X6.a_source_digest", b["a_source_digest"] == srcd.get("%s|%s|%d" % (t["scenario"], t["key"], t["L"])),
             "%s: method-B row %d: a_source_digest differs from the checkpoint evidence of its tuple" % (gid, i))
    brows = []
    K4 = lambda site, **d: S.event(F, site, "K4_method_b", dict(d, genome=gid))    # noqa: E731
    if not req:
        S.ck("X6.results_without_requests", got == [], "%s: method-B results without requests" % gid)
    elif not got:                                       # b_func returned [] or raised: indistinguishable
        S.event(F, "K4.empty", "K4_method_b", S.Alt({"check": "count", "expected": len(req), "got": 0, "genome": gid},
                                                    {"check": "method_b_error", "error": S.TEXT, "genome": gid}))
    elif len(got) != len(req):
        K4("K4.count", check="count", expected=len(req), got=len(got))
        for b in got:
            if b["b_schema_problems"]:
                K4("K4.schema_count", check="value_state_schema", tid=b["tid"])
    else:
        arec = {(t["scenario"], t["key"], t["L"], t["item"]): t["rec"] for t in ex["states"]}
        for r, b in zip(req, got):
            ident = (r["scenario"], r["key"], r["L"], r["item"])
            if b["tid"] != r["tid"] or tuple(b["tuple"][k] for k in ("scenario", "key", "L", "item")) != ident:
                K4("K4.identity", check="identity", tid=r["tid"], got_tid=b["tid"])
                continue
            rec_ok = b["rec_b"] == arec[ident]
            dig_ok = b["b_state_digest"] == srcd["%s|%s|%d" % ident[:3]]
            if not rec_ok:
                K4("K4.value_record", check="value_record", tid=r["tid"])
            if not dig_ok:
                K4("K4.value_state_digest", check="value_state_digest", tid=r["tid"])
            brows.append(dict(r, rec_a=arec[ident], rec_b=b["rec_b"], record_equal=rec_ok, digest_equal=dig_ok))
        for b in got:
            if b["b_schema_problems"]:
                K4("K4.value_state_schema", check="value_state_schema", tid=b["tid"])
    return ex, brows, admit


# ----------------------------------------------------------------------------------------------- run
def _verify(out_dir, run_id, trusted):
    U = lambda *r: {"run_id": run_id, "status": "UNAVAILABLE", "reasons": list(r)}    # noqa: E731
    if type(run_id) is not str or not run_id or os.sep in run_id:
        return U("bad run id")
    ps = R._paths(out_dir, run_id)
    missing = [k for k, p in ps.items() if not os.path.exists(p)]
    if missing:
        return U("missing evidence: %s" % missing)
    if not S.amendment_intact():
        return U("reader contract: %s missing or different from their CHECKS.sha256 lines" % " / ".join(S.RULE_FILES))
    try:
        pre, res, man, ver = R._obj(ps["pre"]), R._obj(ps["result"]), R._obj(ps["manifest"]), R._obj(ps["verdict"])
        blob = gzip.open(ps["states"]).read()
        ents = R.registry_entries(out_dir, run_id)
    except Exception as e:
        return U("evidence file not parseable: %s: %s" % (type(e).__name__, str(e)[:200]))
    if len(ents) != 1:
        return U("registry: %d entries for this run id (exactly 1 required)" % len(ents))
    e = ents[0]
    # ---- CHECKS-v5.1 §5 step 2: schema of every record, before any equality check
    states_file = S.structural(run_id, pre, res, man, ver, e, blob, ps, rules=C5.RULES_V5,
                               reader_rules=C5.READER_RULES5, controls=C5.CONTROLS, agents=set(V3.PL.REGISTRY))
    # ---- CHECKS-v5 §2 reader path (unchanged)
    ids = {"verdict": ver.get("run_id"), "manifest": man.get("run_id"), "manifest.pre": (man.get("pre") or {}).get("run_id"),
           "pre": pre.get("run_id"), "result": res.get("run_id")}
    if any(v != run_id for v in ids.values()):
        return U("run id mismatch in %s" % sorted(k for k, v in ids.items() if v != run_id))
    for k, f in (("manifest_sha256", "manifest"), ("verdict_sha256", "verdict"), ("pre_sha256", "pre")):
        if e.get(k) != sha_file(ps[f]):
            return U("registry: %s differs from file" % k)
    rr = C5.reader_rules5()
    if e.get("reader_rules") != rr or sorted(rr) != sorted(C5.READER_RULES5):
        return U("registry: reader rules (CHECKS-v4.1 + CHECKS-v5) not bound or changed")
    if trusted is not None and trusted != sha_file(ps["manifest"]):
        return U("manifest differs from trusted external commitment")
    pp = R.plan_problems(man["pre"], None)
    pp = pp or plan_file_problems(man["pre"])                 # CHECKS-v5.2 §2: strict file == content
    if pp:
        return U(*pp)
    mp = MF.validate(man, out_dir, C5.ctx5(plan_required=man["pre"].get("plan") is not None))
    if mp:
        return U(*["manifest: " + x for x in mp[:20]])
    if res.get("result_schema") != C5.RESULT_SCHEMA:
        return U("result: not an %s record (no recomputable evidence)" % C5.RESULT_SCHEMA)
    S.bind_files(ps, man, blob)
    # ---- recompute
    inp = man["pre"]["inputs"]
    keys, scen, cps = inp["keys"], inp["scenarios"], inp["checkpoints"]
    order, pg = res["case_order"], res["per_genome"]
    F = Events()
    genomes = {gid: V4.resolver(gid, inp["genomes"][gid]["agent"]) for gid in order}
    exs, brows, admits = {}, {}, {}
    for gid in order:
        x, g, cls = pg[gid], genomes[gid], inp["genomes"][gid]["agent"]
        ex, br, ad = recompute_genome(gid, g, cls, x, keys, scen, cps, inp["episodes"], F)
        S.ck("X7.states_file", S.same(states_file[gid], ex["states"]),
             "%s: states file differs from recorded checkpoint records" % gid)
        exs[gid], brows[gid], admits[gid] = ex, br, ad
        for k, v in (("existing_admit", ad), ("genome_sha256", SD.digest(g)), ("fresh_violations", ex["fresh_violations"]),
                     ("n_states", len(ex["states"])), ("n_violations_A", len(ex["violations"])),
                     ("n_changes_informational", len(ex["changes"])), ("states_sha256", V3.states_hash(ex["states"]))):
            S.ck("X8.%s" % k, S.same(x[k], v), "%s: stored %s differs from recomputation" % (gid, k))
        b = man["post"]["per_genome"][gid]
        S.ck("X5.post_states_sha256", b["states_sha256"] == x["states_sha256"],
             "%s: manifest states hash differs from the result" % gid)
        S.ck("X5.post_result_sha256", b["result_sha256"] == sha_obj(x), "%s: manifest result hash differs from the result" % gid)
    # run-level controls
    ds = SD.digest([genomes[gid] for gid in order])
    if not (res["candidates_digest_start"] == res["candidates_digest_end"] == ds):
        S.event(F, "I7", "I7_candidates", {"at": "end"})
    rerun = res["k5"]["rerun_states_sha256"]
    fc = res["failed_controls"]
    if all(v is None for v in rerun.values()) and "K5_determinism" in fc and set(fc["K5_determinism"][0]) == {"error"}:
        S.event(F, "K5.error", "K5_determinism", {"error": S.TEXT})     # optional diagnostic (worker raised)
    for gid in order:
        if rerun[gid] != V3.states_hash(exs[gid]["states"]):
            S.event(F, "K5.genome", "K5_determinism", {"genome": gid})
    mods = man["pre"]["sources"]["modules"]
    for at in ("start", "end"):
        for m in sorted(mods):
            if res["k6"][at][m] != mods[m]:
                S.event(F, "K6", "K6_provenance", {"module": m, "reason": "hash_mismatch", "at": at})
    for gid in order:
        want = exs[gid]["n_items"] * len(scen) * len(keys) * len(cps)
        if len(exs[gid]["states"]) != want:
            S.event(F, "K7.count", "K7_completeness", {"genome": gid, "states": len(exs[gid]["states"]), "expected": want},
                    late=True)
    details = {c: F.details(c) for c in C5.CONTROLS}
    failed = sorted(c for c, v in details.items() if v)
    controls_ok = not failed
    # stored control summary must equal the recomputation exactly (CHECKS-v5.1 §4)
    fcc = res["failed_control_counts"]
    S.ck("C.names", sorted(fcc) == failed, "stored failed controls %s differ from recomputed %s" % (sorted(fcc), failed))
    for c in failed:
        S.ck("C.count", fcc[c] == len(details[c]),
             "stored count of %s is %d, recomputed %d" % (c, fcc[c], len(details[c])))
        S.ck("C.detail", S.match(fc[c], details[c][:20]), "stored details of %s differ from the recomputed details" % c)
    cv = "CONTROLS_PASS" if controls_ok else "INVALID_CHECK_C2_RUN"
    S.ck("C.verdict", res["controls_verdict"] == cv, "stored controls verdict differs from recomputation")
    # labels (CHECKS-v5 §2, unchanged derivation; strict comparison)
    root_ex = exs.get("ROOT")
    labels = {}
    for gid in order:
        lab = V4.label4(gid, genomes[gid], exs[gid], admits[gid], brows[gid], root_ex, controls_ok)
        x = pg[gid]
        S.ck("L.keys", set(x) == PER_BASE | set(lab), "%s: per-genome field set" % gid)
        for k, v in lab.items():
            S.ck("L.equal", S.same(x[k], v), "%s: stored %s differs from recomputed (%s)" % (gid, k, str(v)[:80]))
        labels[gid] = lab["status"]
    status = "RUN_VALID" if controls_ok else "INVALID_CHECK_C2_RUN"
    # run_id and manifest_problems == [] of the verdict file are already enforced by the schema stage (VER.*)
    want = {"run_verdict": status, "controls_verdict": cv, "manifest_sha256": sha_file(ps["manifest"])}
    for k, v in want.items():
        S.ck("V.%s" % k, S.same(ver[k], v), "verdict file disagrees with recomputation on %s" % k)
    out = {"run_id": run_id, "status": status, "per_genome": labels, "recomputed": True, "contract": CONTRACT,
           "trust": "registry + external anchor" if trusted else "registry (local; not anchored externally)"}
    if not controls_ok:
        out["failed_controls"] = failed
    return out
