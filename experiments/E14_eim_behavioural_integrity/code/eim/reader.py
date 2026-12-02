"""EIM-1.3 (CHECKS-v4.1): the sanctioned C2 evidence reader and the guarded run writer. Nothing else is changed.

verify_run(out_dir, run_id, trusted_manifest_sha256=None) -> {"status": RUN_VALID | INVALID_CHECK_C2_RUN |
UNAVAILABLE, ...}. Never raises; has no parameter that weakens a check. Stored verdict fields are never trusted:
validity is recomputed from the evidence and checked against the trusted commitments (CHECKS-v4.1 §3).
"""
import gzip
import json
import os

from .common import EIM_DIR, canon, sha_bytes, sha_file
from . import manifest as MF
from . import c2v4 as V4

REGISTRY = "RUNS.registry.jsonl"
READER_RULES = ("CHECKS-v4.1.md",)
DESIGN_PREFIXES = ("eim11dev:", "eim1c2dev:")
GENOME_RULES = {"all81": 81, "champ_root41": 41}
VALID_STATUSES = {"CONFIRMED_C2_REGRESSION_VS_ORIGINAL", "CONFIRMED_C2_VIOLATION_SHARED_WITH_ORIGINAL",
                  "CONFIRMED_C2_VIOLATION_ROOT_NOT_COMPARABLE", "CONFIRMED_C2_VIOLATION_IN_ORIGINAL",
                  "INSUFFICIENT_C2_UNVERIFIED", "NOT_ADMITTED_C2", "NOT_DETECTED_C2"}


class Unavailable(Exception):
    pass


def _paths(out_dir, run_id):
    return {k: os.path.join(out_dir, run_id + suf) for k, suf in
            (("pre", ".pre.json"), ("result", ".json"), ("states", "_states.jsonl.gz"),
             ("manifest", ".manifest.json"), ("verdict", ".verdict.json"))}


def _obj(p):
    with open(p) as f:
        x = json.load(f)
    if type(x) is not dict:
        raise Unavailable("%s: not a JSON object" % os.path.basename(p))
    return x


def registry_entries(out_dir, run_id):
    p = os.path.join(out_dir, REGISTRY)
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p).read().splitlines():
        if line.strip():
            e = json.loads(line)
            if type(e) is not dict:
                raise Unavailable("registry: malformed entry")
            if e.get("run_id") == run_id:
                out.append(e)
    return out


def reader_rules():
    decl = MF.declared_rule_hashes()
    return {r: sha_file(os.path.join(EIM_DIR, r)) for r in READER_RULES if decl.get(r) == sha_file(os.path.join(EIM_DIR, r))}


# ----------------------------------------------------------------------------------------------- plan (intrinsic)
def plan_problems(pre, cases_n):
    P = []
    plan, keys = pre.get("plan"), pre.get("inputs", {}).get("keys")
    if type(keys) is not list or not keys:
        return ["plan: keys missing"]
    if plan is None:
        if not all(type(k) is str and k.startswith(DESIGN_PREFIXES) for k in keys):
            P.append("plan: null plan with non-design keys")
        return P
    if type(plan) is not dict or any(k not in plan for k in ("path", "sha256", "content", "effective")):
        return ["plan: missing fields (path, sha256, content, effective)"]
    p = plan["path"] if os.path.isabs(plan["path"]) else os.path.join(EIM_DIR, plan["path"])
    if not os.path.exists(p):
        return ["plan: file missing"]
    if sha_file(p) != plan["sha256"]:
        P.append("plan: file hash differs from commitment")
    if json.load(open(p)) != plan["content"]:
        P.append("plan: file contents differ from committed contents")
    c, e = plan["content"], plan["effective"]
    if type(c) is not dict or type(e) is not dict:
        return P + ["plan: content/effective not objects"]
    if e.get("H_field") not in c or c.get(e.get("H_field")) != e.get("H") or e.get("H") != len(keys):
        P.append("plan: H not bound to plan contents and keys")
    genomes = sorted(pre.get("inputs", {}).get("genomes", {}))
    if e.get("genome_rule_field") is not None:
        if c.get(e["genome_rule_field"]) != e.get("genome_rule") or GENOME_RULES.get(e.get("genome_rule")) != len(genomes):
            P.append("plan: genome rule not bound to plan contents and genome count")
    elif e.get("genome_rule") != "explicit" or e.get("genomes") != genomes:
        P.append("plan: explicit genome list differs from the run's genomes")
    return P


# ----------------------------------------------------------------------------------------------- reader
def verify_run(out_dir, run_id, trusted_manifest_sha256=None):
    try:
        return _verify(out_dir, run_id, trusted_manifest_sha256)
    except Exception as e:
        return {"run_id": run_id, "status": "UNAVAILABLE", "reasons": ["%s: %s" % (type(e).__name__, str(e)[:300])]}


def _verify(out_dir, run_id, trusted):
    U = lambda *r: {"run_id": run_id, "status": "UNAVAILABLE", "reasons": list(r)}
    if type(run_id) is not str or not run_id or os.sep in run_id:
        return U("bad run id")
    ps = _paths(out_dir, run_id)
    missing = [k for k, p in ps.items() if not os.path.exists(p)]
    if missing:
        return U("missing evidence: %s" % missing)
    pre, res, man, ver = _obj(ps["pre"]), _obj(ps["result"]), _obj(ps["manifest"]), _obj(ps["verdict"])
    gzip.open(ps["states"]).read()
    # 2. identity
    ids = {"verdict": ver.get("run_id"), "manifest": man.get("run_id"), "manifest.pre": (man.get("pre") or {}).get("run_id"),
           "pre": pre.get("run_id"), "result": res.get("run_id")}
    bad = [k for k, v in ids.items() if v != run_id]
    if bad:
        return U("run id mismatch in %s" % bad)
    # 3. registry commitment
    ents = registry_entries(out_dir, run_id)
    if len(ents) != 1:
        return U("registry: %d entries for this run id (exactly 1 required)" % len(ents))
    e = ents[0]
    for k, f in (("manifest_sha256", "manifest"), ("verdict_sha256", "verdict"), ("pre_sha256", "pre")):
        if e.get(k) != sha_file(ps[f]):
            return U("registry: %s differs from file" % k)
    if e.get("reader_rules") != reader_rules() or not e.get("reader_rules"):
        return U("registry: reader rules (CHECKS-v4.1) not bound or changed")
    # 4. external anchor
    if trusted is not None and trusted != sha_file(ps["manifest"]):
        return U("manifest differs from trusted external commitment")
    # 5. manifest + intrinsic plan
    pp = plan_problems(man["pre"], None)
    if pp:
        return U(*pp)
    mp = MF.validate(man, out_dir, V4.ctx(plan_required=man["pre"].get("plan") is not None))
    if mp:
        return U(*["manifest: " + x for x in mp[:20]])
    # 6. recompute validity; the verdict file must agree in full
    pg = res.get("per_genome")
    if type(pg) is not dict or not pg:
        return U("result: per_genome missing")
    statuses = {g: (x or {}).get("status") for g, x in pg.items()}
    controls_pass = res.get("controls_verdict") == "CONTROLS_PASS" and res.get("failed_control_counts") == {} \
        and man["post"].get("controls_verdict") == res.get("controls_verdict")
    if controls_pass:
        if not all(s in VALID_STATUSES for s in statuses.values()):
            return U("result: invalid-run or retired status in a run whose controls pass")
        if any(s == "NOT_ADMITTED_C2" and pg[g].get("rows") for g, s in statuses.items()):
            return U("result: NOT_ADMITTED genome carries rows")
        for g, s in statuses.items():                 # a CONFIRMED label needs admitted fresh state + verified rows
            x = pg[g]
            if s.startswith("CONFIRMED") and (not x.get("rows") or not (x.get("existing_admit") or [False])[0]
                                              or x.get("fresh_violations") or not (x.get("coverage") or {}).get("verified_B")):
                return U("result: CONFIRMED label for %s lacks admission or verified rows" % g)
        status = "RUN_VALID"
    else:
        if res.get("controls_verdict") != "INVALID_CHECK_C2_RUN":
            return U("result: unknown controls verdict")
        status = "INVALID_CHECK_C2_RUN"
    want = {"run_id": run_id, "run_verdict": status, "controls_verdict": res.get("controls_verdict"),
            "manifest_sha256": sha_file(ps["manifest"])}
    for k, v in want.items():
        if ver.get(k) != v:
            return U("verdict file disagrees with recomputation on %s" % k)
    if status == "RUN_VALID" and ver.get("manifest_problems") != []:
        return U("verdict file lists manifest problems")
    if status == "RUN_VALID":
        return {"run_id": run_id, "status": "RUN_VALID", "per_genome": statuses,
                "trust": "registry + external anchor" if trusted else "registry (local; not anchored externally)"}
    return {"run_id": run_id, "status": "INVALID_CHECK_C2_RUN", "per_genome": {g: "INVALID_CHECK_C2_RUN" for g in pg},
            "failed_controls": sorted(res.get("failed_control_counts") or {})}


# ----------------------------------------------------------------------------------------------- guarded writer
def run_case(run_id, out_dir, cases, keys, **kw):
    """v4 run with run-id reuse refused and the registry commitment appended LAST. C2 logic is the unchanged v4 run."""
    os.makedirs(out_dir, exist_ok=True)
    if registry_entries(out_dir, run_id) or any(os.path.exists(p) for p in _paths(out_dir, run_id).values()):
        raise FileExistsError("run id %r already used in %s: reuse refused" % (run_id, out_dir))
    v = V4.run_case(run_id, out_dir, cases, keys, **kw)
    ps = _paths(out_dir, run_id)
    entry = {"run_id": run_id, "manifest_sha256": sha_file(ps["manifest"]) if os.path.exists(ps["manifest"]) else None,
             "verdict_sha256": sha_file(ps["verdict"]) if os.path.exists(ps["verdict"]) else None,
             "pre_sha256": sha_file(ps["pre"]) if os.path.exists(ps["pre"]) else None, "reader_rules": reader_rules()}
    with open(os.path.join(out_dir, REGISTRY), "a") as f:
        f.write(canon(entry) + "\n")
    return v
