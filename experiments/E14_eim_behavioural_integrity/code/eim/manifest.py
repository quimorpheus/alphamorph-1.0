"""EIM-1.2 (CHECKS-v4 §2): manifest schema `eim-c2-manifest/1` -- pre-run commitment, post-run bindings, validation.

No agent is executed here. Episode digests are recomputed with tasks.generate; genomes through a declared resolver.
"""
import glob
import gzip
import json
import os

from .common import EIM_DIR, canon, sha_bytes, sha_obj, sha_file
from . import statedigest as SD

SCHEMA = "eim-c2-manifest/1"
RULES_V4 = ("CHECKS.md", "CHECKS-v2.md", "CHECKS-v3.md", "CHECKS-v3.1.md", "CHECKS-v4.md")
PRE_KEYS = ("schema_version", "run_id", "rules", "sources", "eim_code", "inputs", "plan")
INPUT_KEYS = ("champions", "genomes", "base_params_sha256", "keys", "keys_sha256", "scenarios", "checkpoints", "episodes")
POST_KEYS = ("per_genome", "states_file_sha256", "result_file_sha256", "controls_verdict", "outputs")
HEX = set("0123456789abcdef")


def is_sha(x):
    return type(x) is str and len(x) == 64 and set(x) <= HEX


def declared_rule_hashes(read=None):
    """{basename: sha} from CHECKS.sha256 (the declaration committed next to each frozen rules file)."""
    txt = (read or (lambda rel: open(os.path.join(EIM_DIR, rel), "rb").read()))("CHECKS.sha256").decode()
    out = {}
    for line in txt.splitlines():
        if line.strip():
            h, p = line.split(None, 1)
            out[os.path.basename(p.strip())] = h
    return out


def eim_code(read_dir=EIM_DIR):
    return {os.path.relpath(f, read_dir): sha_file(f) for f in sorted(glob.glob(os.path.join(read_dir, "eim", "*.py")))}


def episodes(T, scen, keys):
    P = T.BASE_PARAMS
    return {"%s|%s" % (s, k): SD.digest(T.generate(s, k, P)) for s in scen for k in keys}


def build_pre(run_id, cases, keys, scen, checkpoints, T, sources, champions, plan, rules=RULES_V4):
    return {"schema_version": SCHEMA, "run_id": run_id,
            "rules": {r: sha_file(os.path.join(EIM_DIR, r)) for r in rules},
            "sources": sources, "eim_code": eim_code(),
            "inputs": {"champions": champions,
                       "genomes": {gid: {"agent": cls, "genome_sha256": sha_obj(g), "state_digest": SD.digest(g)}
                                   for gid, g, cls in cases},
                       "base_params_sha256": sha_obj(T.BASE_PARAMS), "keys": list(keys), "keys_sha256": sha_obj(list(keys)),
                       "scenarios": list(scen), "checkpoints": list(checkpoints), "episodes": episodes(T, scen, keys)},
            "plan": plan}


def states_blob(states_by_genome):
    return "\n".join(canon({"genome": g, "states": s}) for g, s in states_by_genome.items()).encode()


def validate(man, out_dir, ctx):
    """Fail-closed wrapper: any exception while validating is itself a problem (never a pass)."""
    try:
        return _validate(man, out_dir, ctx)
    except Exception as e:
        return ["validator exception: %r" % (e,)]


def _validate(man, out_dir, ctx):
    """Return the list of problems (empty = all bindings verified). ctx supplies the recomputation environment:
    T, resolver(gid, cls) -> genome, expected_sources() -> (map, mode, decl_path), loaded_sources() -> {mod: path},
    cf2_dir, read(rel) -> bytes (rules / code / plan source; default: working tree), rules (required list),
    code_files() -> {rel: sha} (default: current eim code)."""
    P = []
    read = ctx.get("read") or (lambda rel: open(os.path.join(EIM_DIR, rel), "rb").read())
    if type(man) is not dict or man.get("schema_version") != SCHEMA:
        return ["schema_version missing or wrong"]
    pre, post = man.get("pre"), man.get("post")
    if type(pre) is not dict or type(post) is not dict:
        return ["pre or post section missing"]
    for k in PRE_KEYS:
        if k not in pre:
            P.append("pre.%s missing" % k)
    for k in POST_KEYS:
        if k not in post:
            P.append("post.%s missing" % k)
    if P:
        return P
    if pre["schema_version"] != SCHEMA or pre["run_id"] != man.get("run_id"):
        P.append("pre.schema_version/run_id inconsistent")
    # pre-run commitment file
    pf = os.path.join(out_dir, "%s.pre.json" % man["run_id"])
    if not os.path.exists(pf):
        P.append("pre-run commitment file missing")
    else:
        if sha_file(pf) != man.get("pre_sha256"):
            P.append("pre-run commitment file hash mismatch")
        if json.load(open(pf)) != pre:
            P.append("pre-run commitment content differs from manifest.pre")
    # rules
    decl = declared_rule_hashes(read)
    rules = pre["rules"]
    if type(rules) is not dict or set(rules) != set(ctx.get("rules", RULES_V4)):
        P.append("rules: set differs from required %s" % list(ctx.get("rules", RULES_V4)))
    else:
        for r, h in rules.items():
            if not is_sha(h) or h != sha_bytes(read(r)) or h != decl.get(r):
                P.append("rules.%s: hash does not match file and CHECKS.sha256" % r)
    # sources
    src = pre["sources"]
    exp, mode, decl_path = ctx["expected_sources"]()
    if type(src) is not dict or src.get("mode") != mode or src.get("declaration_sha256") != sha_file(decl_path):
        P.append("sources: mode or declaration hash mismatch")
    else:
        mods = src.get("modules")
        loaded = ctx["loaded_sources"]()
        if type(mods) is not dict or set(mods) != set(loaded):
            P.append("sources.modules: set differs from loaded modules")
        else:
            for m, h in mods.items():
                f = loaded[m]
                if h != exp.get(f) or h != sha_file(f):
                    P.append("sources.modules.%s: hash mismatch" % m)
    # eim code
    code = ctx.get("code_files", eim_code)()
    if pre["eim_code"] != code:
        P.append("eim_code: differs from %s" % ("current code" if "code_files" not in ctx else "reference code"))
    # inputs
    inp = pre["inputs"]
    if type(inp) is not dict or any(k not in inp for k in INPUT_KEYS):
        return P + ["inputs: missing fields"]
    T = ctx["T"]
    if inp["keys_sha256"] != sha_obj(inp["keys"]) or not inp["keys"]:
        P.append("inputs.keys_sha256 mismatch")
    if inp["base_params_sha256"] != sha_obj(T.BASE_PARAMS):
        P.append("inputs.base_params_sha256 mismatch")
    if inp["episodes"] != episodes(T, inp["scenarios"], inp["keys"]):
        P.append("inputs.episodes mismatch")
    uses_champ = any(g.startswith(("CHAMP:", "CTRL_TV:")) for g in inp["genomes"])
    ch = inp["champions"]
    if uses_champ:
        if type(ch) is not dict or not is_sha(ch.get("sha256")) or \
                sha_file(os.path.join(ctx["cf2_dir"], ch.get("path", "\0"))) != ch["sha256"]:
            P.append("inputs.champions: missing or hash mismatch")
    elif ch is not None:
        P.append("inputs.champions: declared but unused")
    for gid, gi in inp["genomes"].items():
        try:
            g = ctx["resolver"](gid, gi.get("agent"))
        except Exception as e:
            P.append("inputs.genomes.%s: cannot resolve (%s)" % (gid, e))
            continue
        if gi.get("genome_sha256") != sha_obj(g) or gi.get("state_digest") != SD.digest(g):
            P.append("inputs.genomes.%s: digest mismatch" % gid)
    # plan
    pl = pre["plan"]
    if ctx.get("plan_required"):
        if type(pl) is not dict or not is_sha(pl.get("sha256")) or pl["sha256"] != sha_bytes(read(pl.get("path", "\0"))):
            P.append("plan: missing or hash mismatch")
        else:
            eff = pl.get("effective") or {}
            if eff.get("H") != len(inp["keys"]):
                P.append("plan.effective.H inconsistent with keys")
    # post bindings
    rf = os.path.join(out_dir, "%s.json" % man["run_id"])
    sf = os.path.join(out_dir, "%s_states.jsonl.gz" % man["run_id"])
    if not (os.path.exists(rf) and os.path.exists(sf)):
        return P + ["post: result or states file missing"]
    if sha_file(rf) != post["result_file_sha256"]:
        P.append("post.result_file_sha256 mismatch")
    blob = gzip.open(sf).read()
    if sha_bytes(blob) != post["states_file_sha256"]:
        P.append("post.states_file_sha256 mismatch")
    res = json.load(open(rf))
    if res.get("controls_verdict") != post["controls_verdict"]:
        P.append("post.controls_verdict mismatch")
    states = {}
    for line in blob.decode().split("\n"):
        if line:
            x = json.loads(line)
            states[x["genome"]] = x["states"]
    for k in ("keys", "scenarios", "checkpoints"):
        if res.get(k) != inp[k]:
            P.append("post: result %s differ from pre-run commitment" % k)
    grid = {(sc, k, L) for sc in inp["scenarios"] for k in inp["keys"] for L in inp["checkpoints"]}
    for gid, sts in states.items():
        seen = {(x.get("scenario"), x.get("key"), x.get("L")) for x in sts}
        if sts and seen != grid:
            P.append("post: states of %s do not cover exactly the declared scenario/key/checkpoint grid" % gid)
    pg = post["per_genome"]
    if type(pg) is not dict or set(pg) != set(inp["genomes"]) or set(res.get("per_genome", {})) != set(pg) \
            or set(states) != set(pg):
        P.append("post.per_genome: genome set mismatch")
    else:
        for gid, b in pg.items():
            if b.get("states_sha256") != sha_bytes("\n".join(canon(s) for s in states[gid]).encode()):
                P.append("post.per_genome.%s.states_sha256 mismatch" % gid)
            if b.get("result_sha256") != sha_obj(res["per_genome"][gid]):
                P.append("post.per_genome.%s.result_sha256 mismatch" % gid)
            if res["per_genome"][gid].get("agent") != inp["genomes"][gid].get("agent"):
                P.append("post.per_genome.%s: agent class differs from pre-run commitment" % gid)
            if res["per_genome"][gid].get("states_sha256") != b.get("states_sha256"):
                P.append("post.per_genome.%s: result states hash differs" % gid)
    outs = post["outputs"]
    want = {os.path.basename(pf), os.path.basename(rf), os.path.basename(sf)}
    if type(outs) is not dict or set(outs) != want:
        P.append("post.outputs: set differs from required %s" % sorted(want))
    else:
        for f, h in outs.items():
            p = os.path.join(out_dir, f)
            if not os.path.exists(p) or sha_file(p) != h:
                P.append("post.outputs.%s mismatch" % f)
    return P
