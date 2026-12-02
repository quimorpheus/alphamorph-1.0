"""EIM v5.1 strict evidence schema (CHECKS-v5.1 §1-§3): exact types, exact key sets, enums, digest format and the
file-level bindings, checked BEFORE any equality-based recomputation in reader5.

Every check goes through `ck(check_id, condition, message)`; a failing check raises `Bad`, which reader5 turns into
UNAVAILABLE with the check id and the field path as the reason. There is no parameter that weakens a check.
Types are exact JSON types: `bool` is never accepted for `int`, and no float is accepted anywhere.
"""
import json
import os

from .common import EIM_DIR, canon, sha_bytes, sha_file, sha_obj
from . import manifest as MF

RULE_FILE = "CHECKS-v5.1.md"
RULE_FILE_52 = "CHECKS-v5.2.md"
RULE_FILES = (RULE_FILE, RULE_FILE_52)
CONTENT_DEPTH = 16
RESULT_SCHEMA = "eim-c2-result/5"
HEX = frozenset("0123456789abcdef")
ACTIONS = ("enter", "abstain")
CV = ("CONTROLS_PASS", "INVALID_CHECK_C2_RUN")
RUN_VERDICTS = ("RUN_VALID", "INVALID_CHECK_C2_RUN")
REC_KEYS = ("action", "reason", "acc", "threat_ppm")
RES_KEYS = ("run_id", "result_schema", "controls_verdict", "failed_control_counts", "failed_controls", "keys",
            "scenarios", "checkpoints", "case_order", "k5", "k6", "candidates_digest_start", "candidates_digest_end",
            "per_genome")
PER_BASE = frozenset(("agent", "genome_sha256", "existing_admit", "fresh_violations", "n_states", "n_violations_A",
                      "n_changes_informational", "states_sha256", "evidence"))
LABEL_KEYSETS = (frozenset(("status", "coverage", "rows")), frozenset(("status", "suppressed_label", "coverage", "rows")))
EV_BASE = frozenset(("admission", "precheck_schema", "method_b"))
EV_EXAM = frozenset(("fresh_c2", "scen"))
SCEN_KEYS = ("episode_digest_before", "episode_digest_after", "genome_digest_reset", "cfg_digest_reset",
             "cfg_digest_end", "checkpoints")
CP_KEYS = ("d_before", "d_after", "ids_n", "schema", "cfg", "items")
ITEM_KEYS = ("clone_digest", "alias_overlap", "rec")
REQ_KEYS = ("scenario", "key", "L", "item", "role", "tid")
ROW_KEYS = ("tid", "tuple", "rec_b", "a_source_digest", "b_state_digest", "b_schema_problems")
TUPLE_KEYS = ("scenario", "key", "L", "item")
STATE_KEYS = ("genome", "scenario", "key", "L", "item", "rec")
PLAN_KEYS = ("path", "sha256", "content", "effective")
EFF_REQUIRED = frozenset(("H_field", "H", "genome_rule_field", "genome_rule"))
EFF_OPTIONAL = frozenset(("genomes",))
TEXT_MAX = 300


class Bad(Exception):
    """Evidence absent, malformed or inconsistent -> UNAVAILABLE."""


def ck(cid, cond, msg):
    if not cond:
        raise Bad("[%s] %s" % (cid, msg))


def event(F, site, control, detail, late=False):
    """One recomputed control failure (CHECKS-v5.1 §4), appended to the recomputed detail list of `control`.
    `site` names the code location; it is not stored."""
    (F.late if late else F.early)[control].append(detail)


# ----------------------------------------------------------------------------------------------- strict comparison
class _Text:
    """Placeholder for a TEXT position of a control detail (CHECKS-v5.1 §4): a str of <= 300 chars, not compared."""


TEXT = _Text()


class Alt:
    """A detail that the evidence cannot disambiguate: the stored value must match exactly one listed option."""

    def __init__(self, *options):
        self.options = options


def match(stored, want):
    """Strict equality: identical types at every node (False != 0, 1 != 1.0), with TEXT / Alt placeholders."""
    if isinstance(want, Alt):
        return any(match(stored, o) for o in want.options)
    if want is TEXT:
        return type(stored) is str and len(stored) <= TEXT_MAX
    if type(stored) is not type(want):
        return False
    if type(want) is dict:
        return stored.keys() == want.keys() and all(match(stored[k], want[k]) for k in want)
    if type(want) is list:
        return len(stored) == len(want) and all(match(a, b) for a, b in zip(stored, want))
    return stored == want


def same(a, b):
    return match(a, b)


# ----------------------------------------------------------------------------------------------- primitives
def is_digest(x):
    return type(x) is str and len(x) == 64 and HEX.issuperset(x)


def d_(cid, x, p):
    ck(cid, is_digest(x), "%s: not a 64-character lowercase hex digest" % p)


def i_(cid, x, p, lo=0, hi=None):
    ck(cid, type(x) is int and x >= lo and (hi is None or x <= hi),
       "%s: not an integer >= %d%s (bool and float are not integers)" % (p, lo, "" if hi is None else " and <= %d" % hi))


def s_(cid, x, p, maxlen=None, nonempty=True):
    ck(cid, type(x) is str and (x != "" or not nonempty) and (maxlen is None or len(x) <= maxlen),
       "%s: not a%s string%s" % (p, " non-empty" if nonempty else "", "" if maxlen is None else " of at most %d characters" % maxlen))


def e_(cid, x, allowed, p):
    ck(cid, type(x) is str and x in allowed, "%s: not one of %s" % (p, sorted(allowed)))


def o_(cid, x, keys, p):
    keys = set(keys)
    ck(cid, type(x) is dict and set(x) == keys,
       "%s: not an object with exactly the required keys (missing %s, extra %s)"
       % (p, sorted(keys - set(x))[:6] if type(x) is dict else "?", sorted(set(x) - keys)[:6] if type(x) is dict else "?"))


def m_(cid, x, p, nonempty=False):
    ck(cid, type(x) is dict and (bool(x) or not nonempty), "%s: not a%s object" % (p, " non-empty" if nonempty else "n"))


def l_(cid, x, p, nonempty=False):
    ck(cid, type(x) is list and (bool(x) or not nonempty), "%s: not a%s list" % (p, " non-empty" if nonempty else ""))


def strs_(cid, x, p, nonempty=False, distinct=False):
    ck(cid, type(x) is list and (bool(x) or not nonempty) and all(type(v) is str and v != "" for v in x)
       and (not distinct or len(set(x)) == len(x)),
       "%s: not a%s list of%s non-empty strings" % (p, " non-empty" if nonempty else "", " distinct" if distinct else ""))


def problems_(cid, x, p):
    ck(cid, type(x) is list and len(x) <= 5 and all(type(v) is str and v != "" for v in x),
       "%s: not a list of at most 5 non-empty strings" % p)


def rec_(c, r, p):
    o_(c + ".rec", r, REC_KEYS, p)
    e_(c + ".rec.action", r["action"], ACTIONS, p + ".action")
    s_(c + ".rec.reason", r["reason"], p + ".reason", maxlen=64)
    i_(c + ".rec.acc", r["acc"], p + ".acc")
    i_(c + ".rec.threat_ppm", r["threat_ppm"], p + ".threat_ppm")


def amendment_intact():
    """CHECKS-v5.1.md and CHECKS-v5.2.md must match their CHECKS.sha256 lines (the verifier's own contract)."""
    decl = MF.declared_rule_hashes()
    for f in RULE_FILES:
        p = os.path.join(EIM_DIR, f)
        if not (os.path.exists(p) and decl.get(f) == sha_file(p)):
            return False
    return True


def content_ok(x, depth=0):
    """CHECKS-v5.2 §1: CVAL := str | int (not bool) | bool | [CVAL] | {str: CVAL}; no float, no null, depth <= 16.
    Iterative-safe: depth is bounded before recursing, so a deep value is a violation, never an error."""
    if depth > CONTENT_DEPTH:
        return False
    t = type(x)
    if t is str or t is int or t is bool:
        return True
    if t is list:
        return all(content_ok(v, depth + 1) for v in x)
    if t is dict:
        return all(type(k) is str and content_ok(v, depth + 1) for k, v in x.items())
    return False                                     # float (incl. NaN, Infinity), None, anything else


def plan_bindings(pl, inp, P):
    """CHECKS-v5.2 §2: strict typed plan bindings (schema stage, also when the intrinsic plan check is replaced)."""
    c, eff = pl["content"], pl["effective"]
    ck("PRE.plan.content.domain", type(c) is dict and content_ok(c),
       P + ".plan.content: not an object of str/int/bool/list/object values (no float, no null, depth <= %d)" % CONTENT_DEPTH)
    hf = eff["H_field"]
    ck("X10.plan.H", hf in c and type(c[hf]) is int and same(c[hf], eff["H"]) and eff["H"] == len(inp["keys"]),
       P + ".plan: content[H_field] is not an int strictly equal to effective.H = number of keys")
    gf = eff["genome_rule_field"]
    if gf is not None:
        ck("X10.plan.genome_rule", gf in c and type(c[gf]) is str and same(c[gf], eff["genome_rule"]),
           P + ".plan: content[genome_rule_field] is not a str strictly equal to effective.genome_rule")
    if eff["genome_rule"] == "explicit":
        ck("X10.plan.genomes", "genomes" in eff and same(eff["genomes"], sorted(inp["genomes"])),
           P + ".plan.effective.genomes: not strictly equal to the run's sorted genome ids")


def plan_file_problems(pre):
    """CHECKS-v5.2 §2 (intrinsic plan check, needs the file): the file's JSON is STRICTLY equal to plan.content.
    Returns a list of problems (empty when there is no plan). Never raises."""
    pl = pre.get("plan") if type(pre) is dict else None
    if pl is None:
        return []
    try:
        p = pl["path"] if os.path.isabs(pl["path"]) else os.path.join(EIM_DIR, pl["path"])
        if not same(json.load(open(p)), pl["content"]):
            return ["plan: file contents not strictly equal to committed contents (CHECKS-v5.2 §2)"]
    except Exception as e:
        return ["plan: file not readable as JSON (%s)" % type(e).__name__]
    return []


# ----------------------------------------------------------------------------------------------- pre-commitment
def v_pre(pre, rid, rules, agents):
    P = "pre"
    o_("PRE", pre, MF.PRE_KEYS, P)
    ck("PRE.schema_version", type(pre["schema_version"]) is str and pre["schema_version"] == MF.SCHEMA, P + ".schema_version")
    ck("PRE.run_id", type(pre["run_id"]) is str and pre["run_id"] == rid, P + ".run_id: differs from the requested run id")
    o_("PRE.rules", pre["rules"], rules, P + ".rules")
    for r, h in pre["rules"].items():
        d_("PRE.rules.digest", h, "%s.rules[%s]" % (P, r))
    src = pre["sources"]
    o_("PRE.sources", src, ("mode", "declaration_sha256", "modules"), P + ".sources")
    e_("PRE.sources.mode", src["mode"], ("package", "snapshot"), P + ".sources.mode")
    d_("PRE.sources.declaration", src["declaration_sha256"], P + ".sources.declaration_sha256")
    m_("PRE.sources.modules", src["modules"], P + ".sources.modules", nonempty=True)
    for m, h in src["modules"].items():
        d_("PRE.sources.modules.digest", h, "%s.sources.modules[%s]" % (P, m))
    m_("PRE.eim_code", pre["eim_code"], P + ".eim_code", nonempty=True)
    for f, h in pre["eim_code"].items():
        d_("PRE.eim_code.digest", h, "%s.eim_code[%s]" % (P, f))
    inp = pre["inputs"]
    o_("PRE.inputs", inp, MF.INPUT_KEYS, P + ".inputs")
    ch = inp["champions"]
    if ch is not None:
        o_("PRE.champions", ch, ("path", "sha256"), P + ".inputs.champions")
        s_("PRE.champions.path", ch["path"], P + ".inputs.champions.path")
        d_("PRE.champions.sha256", ch["sha256"], P + ".inputs.champions.sha256")
    m_("PRE.genomes", inp["genomes"], P + ".inputs.genomes", nonempty=True)
    for gid, gi in inp["genomes"].items():
        q = "%s.inputs.genomes[%s]" % (P, gid)
        o_("PRE.genome", gi, ("agent", "genome_sha256", "state_digest"), q)
        e_("PRE.genome.agent", gi["agent"], agents, q + ".agent")
        d_("PRE.genome.genome_sha256", gi["genome_sha256"], q + ".genome_sha256")
        d_("PRE.genome.state_digest", gi["state_digest"], q + ".state_digest")
    d_("PRE.base_params", inp["base_params_sha256"], P + ".inputs.base_params_sha256")
    strs_("PRE.keys", inp["keys"], P + ".inputs.keys", nonempty=True, distinct=True)
    d_("PRE.keys_sha256", inp["keys_sha256"], P + ".inputs.keys_sha256")
    ck("X2.keys_sha256", inp["keys_sha256"] == sha_obj(inp["keys"]), P + ".inputs.keys_sha256: differs from the hash of keys")
    strs_("PRE.scenarios", inp["scenarios"], P + ".inputs.scenarios", nonempty=True, distinct=True)
    cps = inp["checkpoints"]
    ck("PRE.checkpoints", type(cps) is list and bool(cps) and all(type(v) is int and v >= 0 for v in cps)
       and len(set(cps)) == len(cps), P + ".inputs.checkpoints: not a non-empty list of distinct integers >= 0")
    o_("PRE.episodes", inp["episodes"], ["%s|%s" % (s, k) for s in inp["scenarios"] for k in inp["keys"]],
       P + ".inputs.episodes")
    for sk, h in inp["episodes"].items():
        d_("PRE.episodes.digest", h, "%s.inputs.episodes[%s]" % (P, sk))
    pl = pre["plan"]
    if pl is not None:
        o_("PRE.plan", pl, PLAN_KEYS, P + ".plan")
        s_("PRE.plan.path", pl["path"], P + ".plan.path")
        d_("PRE.plan.sha256", pl["sha256"], P + ".plan.sha256")
        m_("PRE.plan.content", pl["content"], P + ".plan.content")
        eff = pl["effective"]
        ck("PRE.plan.effective", type(eff) is dict and EFF_REQUIRED <= set(eff) <= EFF_REQUIRED | EFF_OPTIONAL,
           P + ".plan.effective: key set")
        s_("PRE.plan.H_field", eff["H_field"], P + ".plan.effective.H_field")
        i_("PRE.plan.H", eff["H"], P + ".plan.effective.H", lo=1)
        ck("PRE.plan.genome_rule_field", eff["genome_rule_field"] is None or type(eff["genome_rule_field"]) is str,
           P + ".plan.effective.genome_rule_field: not a string or null")
        s_("PRE.plan.genome_rule", eff["genome_rule"], P + ".plan.effective.genome_rule")
        if "genomes" in eff:
            strs_("PRE.plan.genomes", eff["genomes"], P + ".plan.effective.genomes")
        plan_bindings(pl, inp, P)


# ----------------------------------------------------------------------------------------------- result
def v_result(res, rid, pre, controls, agents):
    P = "result"
    inp = pre["inputs"]
    o_("RES", res, RES_KEYS, P)
    ck("RES.run_id", type(res["run_id"]) is str and res["run_id"] == rid, P + ".run_id: differs from the requested run id")
    ck("RES.result_schema", type(res["result_schema"]) is str and res["result_schema"] == RESULT_SCHEMA,
       P + ".result_schema: not an %s record (no recomputable evidence)" % RESULT_SCHEMA)
    e_("RES.controls_verdict", res["controls_verdict"], CV, P + ".controls_verdict")
    fcc, fc = res["failed_control_counts"], res["failed_controls"]
    ck("RES.fcc", type(fcc) is dict and set(fcc) <= set(controls), P + ".failed_control_counts: not an object of control names")
    for c, n in fcc.items():
        i_("RES.fcc.count", n, "%s.failed_control_counts[%s]" % (P, c), lo=1)
    ck("RES.fc", type(fc) is dict and set(fc) == set(fcc),
       P + ".failed_controls: control names differ from failed_control_counts")
    for c, v in fc.items():
        ck("RES.fc.list", type(v) is list and 1 <= len(v) <= 20 and all(type(x) is dict for x in v),
           "%s.failed_controls[%s]: not a list of 1..20 detail objects" % (P, c))
    for k in ("keys", "scenarios", "checkpoints"):
        ck("X2.%s" % k, same(res[k], inp[k]), "%s.%s: differs from the pre-run commitment" % (P, k))
    order = res["case_order"]
    strs_("RES.case_order", order, P + ".case_order", nonempty=True, distinct=True)
    ck("X3.case_order_set", set(order) == set(inp["genomes"]), P + ".case_order: genome set differs from the pre-run commitment")
    k5 = res["k5"]
    o_("RES.k5", k5, ("ids", "rerun_states_sha256"), P + ".k5")
    ck("X3.k5_ids", same(k5["ids"], order), P + ".k5.ids: differs from case_order")
    o_("RES.k5.rerun", k5["rerun_states_sha256"], order, P + ".k5.rerun_states_sha256")
    for g, h in k5["rerun_states_sha256"].items():
        ck("RES.k5.rerun.digest", h is None or is_digest(h), "%s.k5.rerun_states_sha256[%s]: not a digest or null" % (P, g))
    k6 = res["k6"]
    o_("RES.k6", k6, ("start", "end"), P + ".k6")
    for at in ("start", "end"):
        o_("X4.k6_modules", k6[at], pre["sources"]["modules"], "%s.k6.%s (module set of the pre-run commitment)" % (P, at))
        for m, h in k6[at].items():
            d_("RES.k6.digest", h, "%s.k6.%s[%s]" % (P, at, m))
    d_("RES.candidates_start", res["candidates_digest_start"], P + ".candidates_digest_start")
    d_("RES.candidates_end", res["candidates_digest_end"], P + ".candidates_digest_end")
    o_("X3.per_genome_set", res["per_genome"], order, P + ".per_genome (genomes of case_order)")
    for gid in order:
        v_pg(gid, res["per_genome"][gid], inp, agents)


def v_pg(gid, x, inp, agents):
    P = "result.per_genome[%s]" % gid
    ck("PG", type(x) is dict and PER_BASE <= set(x) and frozenset(set(x) - PER_BASE) in LABEL_KEYSETS,
       "%s: not an object with the 9 base keys plus the label keys" % P)
    e_("PG.agent", x["agent"], agents, P + ".agent")
    ck("X5.agent", x["agent"] == inp["genomes"][gid]["agent"], P + ".agent: differs from the pre-run commitment")
    d_("PG.genome_sha256", x["genome_sha256"], P + ".genome_sha256")
    ea = x["existing_admit"]
    ck("PG.existing_admit", type(ea) is list and len(ea) == 2 and type(ea[0]) is bool and type(ea[1]) is list
       and all(type(v) is str for v in ea[1]), P + ".existing_admit: not [bool, list of strings]")
    ck("PG.fresh_violations", type(x["fresh_violations"]) is list and all(type(v) is str for v in x["fresh_violations"]),
       P + ".fresh_violations: not a list of strings")
    for k in ("n_states", "n_violations_A", "n_changes_informational"):
        i_("PG.%s" % k, x[k], "%s.%s" % (P, k))
    d_("PG.states_sha256", x["states_sha256"], P + ".states_sha256")
    ev = x["evidence"]
    Q = P + ".evidence"
    ck("EV", type(ev) is dict and (set(ev) == EV_BASE or set(ev) == EV_BASE | EV_EXAM),
       "%s: not an object with exactly {admission, precheck_schema, method_b} and optionally both fresh_c2 and scen" % Q)
    adm = ev["admission"]
    o_("EV.admission", adm, ("fresh_battery", "fresh_battery_items_sha256"), Q + ".admission")
    l_("EV.fresh_battery", adm["fresh_battery"], Q + ".admission.fresh_battery", nonempty=True)
    for i, r in enumerate(adm["fresh_battery"]):
        rec_("FB", r, "%s.admission.fresh_battery[%d]" % (Q, i))
    d_("EV.battery_items_sha256", adm["fresh_battery_items_sha256"], Q + ".admission.fresh_battery_items_sha256")
    problems_("EV.precheck_schema", ev["precheck_schema"], Q + ".precheck_schema")
    if "fresh_c2" in ev:
        ck("EV.examined_precheck", ev["precheck_schema"] == [],
           "%s: examined although the pre-evaluation schema check failed" % Q)
        fr = ev["fresh_c2"]
        m_("EV.fresh_c2", fr, Q + ".fresh_c2", nonempty=True)
        for n, r in fr.items():
            rec_("FC", r, "%s.fresh_c2[%s]" % (Q, n))
        sc = ev["scen"]
        o_("EV.scen", sc, ["%s|%s" % (s, k) for s in inp["scenarios"] for k in inp["keys"]], Q + ".scen")
        for sk, e in sc.items():
            R_ = "%s.scen[%s]" % (Q, sk)
            o_("SC", e, SCEN_KEYS, R_)
            for k in SCEN_KEYS[:5]:
                d_("SC.%s" % k, e[k], "%s.%s" % (R_, k))
            o_("SC.checkpoints", e["checkpoints"], [str(L) for L in inp["checkpoints"]], R_ + ".checkpoints")
            for L, c in e["checkpoints"].items():
                T_ = "%s.checkpoints[%s]" % (R_, L)
                o_("CP", c, CP_KEYS, T_)
                d_("CP.d_before", c["d_before"], T_ + ".d_before")
                d_("CP.d_after", c["d_after"], T_ + ".d_after")
                d_("CP.cfg", c["cfg"], T_ + ".cfg")
                i_("CP.ids_n", c["ids_n"], T_ + ".ids_n", lo=1)
                problems_("CP.schema", c["schema"], T_ + ".schema")
                o_("CP.items", c["items"], fr, T_ + ".items (item names of fresh_c2)")
                for n, it in c["items"].items():
                    U_ = "%s.items[%s]" % (T_, n)
                    o_("IT", it, ITEM_KEYS, U_)
                    d_("IT.clone_digest", it["clone_digest"], U_ + ".clone_digest")
                    i_("IT.alias_overlap", it["alias_overlap"], U_ + ".alias_overlap", lo=0, hi=c["ids_n"])
                    rec_("IT", it["rec"], U_ + ".rec")
    mb = ev["method_b"]
    o_("MB", mb, ("requests", "results"), Q + ".method_b")
    l_("MB.requests", mb["requests"], Q + ".method_b.requests")
    for i, r in enumerate(mb["requests"]):
        R_ = "%s.method_b.requests[%d]" % (Q, i)
        o_("REQ", r, REQ_KEYS, R_)
        ck("REQ.types", all(type(r[k]) is str for k in ("scenario", "key", "item", "tid")) and type(r["L"]) is int
           and r["role"] in ("violation", "agreement"), R_ + ": field types or role")
    l_("MB.results", mb["results"], Q + ".method_b.results")
    for i, b in enumerate(mb["results"]):
        R_ = "%s.method_b.results[%d]" % (Q, i)
        o_("ROW", b, ROW_KEYS, R_)
        s_("ROW.tid", b["tid"], R_ + ".tid")
        o_("ROW.tuple", b["tuple"], TUPLE_KEYS, R_ + ".tuple")
        ck("ROW.tuple.types", all(type(b["tuple"][k]) is str for k in ("scenario", "key", "item"))
           and type(b["tuple"]["L"]) is int, R_ + ".tuple: field types")
        rec_("RB", b["rec_b"], R_ + ".rec_b")
        ck("ROW.a_source_digest", b["a_source_digest"] is None or is_digest(b["a_source_digest"]),
           R_ + ".a_source_digest: not a digest or null")
        d_("ROW.b_state_digest", b["b_state_digest"], R_ + ".b_state_digest")
        problems_("ROW.b_schema_problems", b["b_schema_problems"], R_ + ".b_schema_problems")


# ----------------------------------------------------------------------------------------------- states file
def v_states(blob, order):
    """Returns {gid: [state]} after checking the file shape: one canonical line per genome, in case order."""
    try:
        text = blob.decode("utf-8")
    except UnicodeDecodeError:
        raise Bad("[ST.utf8] states file: not UTF-8 text")
    lines = text.split("\n") if text else []
    ck("ST.lines", len(lines) == len(order), "states file: %d lines for %d genomes" % (len(lines), len(order)))
    out = {}
    for i, line in enumerate(lines):
        P = "states file line %d" % i
        try:
            y = json.loads(line)
        except ValueError:
            raise Bad("[ST.json] %s: not JSON" % P)
        o_("ST.line", y, ("genome", "states"), P)
        ck("ST.canon", canon(y) == line, P + ": not in canonical form")
        ck("X3.states_order", type(y["genome"]) is str and y["genome"] == order[i], P + ": genome differs from case_order[%d]" % i)
        l_("ST.states", y["states"], P + ".states")
        for j, s in enumerate(y["states"]):
            Q = "%s.states[%d]" % (P, j)
            o_("ST.state", s, STATE_KEYS, Q)
            ck("ST.state.types", all(type(s[k]) is str for k in ("genome", "scenario", "key", "item"))
               and type(s["L"]) is int, Q + ": field types")
            rec_("ST", s["rec"], Q + ".rec")
        out[y["genome"]] = y["states"]
    return out


# ----------------------------------------------------------------------------------------------- manifest etc.
def v_manifest(man, rid, pre, res, ps):
    P = "manifest"
    o_("MAN", man, ("schema_version", "run_id", "pre_sha256", "pre", "post"), P)
    ck("MAN.schema_version", type(man["schema_version"]) is str and man["schema_version"] == MF.SCHEMA, P + ".schema_version")
    ck("MAN.run_id", type(man["run_id"]) is str and man["run_id"] == rid, P + ".run_id: differs from the requested run id")
    d_("MAN.pre_sha256", man["pre_sha256"], P + ".pre_sha256")
    ck("X1.pre_equal", same(man["pre"], pre), P + ".pre: differs from the pre-run commitment file")
    post = man["post"]
    o_("MAN.post", post, MF.POST_KEYS, P + ".post")
    o_("X3.post_per_genome_set", post["per_genome"], res["case_order"], P + ".post.per_genome (genomes of case_order)")
    for gid, b in post["per_genome"].items():
        Q = "%s.post.per_genome[%s]" % (P, gid)
        o_("MAN.post.pg", b, ("states_sha256", "result_sha256"), Q)
        d_("MAN.post.pg.states_sha256", b["states_sha256"], Q + ".states_sha256")
        d_("MAN.post.pg.result_sha256", b["result_sha256"], Q + ".result_sha256")
    d_("MAN.post.states_file_sha256", post["states_file_sha256"], P + ".post.states_file_sha256")
    d_("MAN.post.result_file_sha256", post["result_file_sha256"], P + ".post.result_file_sha256")
    e_("MAN.post.controls_verdict", post["controls_verdict"], CV, P + ".post.controls_verdict")
    ck("X1.post_controls_verdict", post["controls_verdict"] == res["controls_verdict"],
       P + ".post.controls_verdict: differs from the result")
    o_("MAN.post.outputs", post["outputs"], [os.path.basename(ps[f]) for f in ("pre", "result", "states")], P + ".post.outputs")
    for f, h in post["outputs"].items():
        d_("MAN.post.outputs.digest", h, "%s.post.outputs[%s]" % (P, f))


def v_verdict(ver, rid):
    P = "verdict"
    o_("VER", ver, ("run_id", "run_verdict", "controls_verdict", "manifest_problems", "manifest_sha256"), P)
    ck("VER.run_id", type(ver["run_id"]) is str and ver["run_id"] == rid, P + ".run_id: differs from the requested run id")
    e_("VER.run_verdict", ver["run_verdict"], RUN_VERDICTS, P + ".run_verdict")
    e_("VER.controls_verdict", ver["controls_verdict"], CV, P + ".controls_verdict")
    ck("VER.manifest_problems", type(ver["manifest_problems"]) is list and not ver["manifest_problems"],
       P + ".manifest_problems: not an empty list")
    d_("VER.manifest_sha256", ver["manifest_sha256"], P + ".manifest_sha256")


def v_entry(e, rid, reader_rules):
    P = "registry line"
    o_("REG", e, ("run_id", "manifest_sha256", "verdict_sha256", "pre_sha256", "reader_rules"), P)   # run_id = rid by lookup
    for k in ("manifest_sha256", "verdict_sha256", "pre_sha256"):
        d_("REG.%s" % k, e[k], "%s.%s" % (P, k))
    o_("REG.reader_rules", e["reader_rules"], reader_rules, P + ".reader_rules")
    for r, h in e["reader_rules"].items():
        d_("REG.reader_rules.digest", h, "%s.reader_rules[%s]" % (P, r))


def structural(rid, pre, res, man, ver, entry, blob, ps, rules, reader_rules, controls, agents):
    """CHECKS-v5.1 §5 step 2: the schema of every record, before any equality-based recomputation.
    Returns the parsed states file {gid: [state]}."""
    v_pre(pre, rid, rules, agents)
    v_result(res, rid, pre, controls, agents)
    states = v_states(blob, res["case_order"])
    v_manifest(man, rid, pre, res, ps)
    v_verdict(ver, rid)
    v_entry(entry, rid, reader_rules)
    return states


def bind_files(ps, man, blob):
    """CHECKS-v5.1 §3.1: the manifest's hashes equal the hashes of the files on disk."""
    post = man["post"]
    ck("X1.pre_sha256", man["pre_sha256"] == sha_file(ps["pre"]), "manifest.pre_sha256: differs from the pre-run commitment file")
    for f in ("pre", "result", "states"):
        ck("X1.outputs", post["outputs"][os.path.basename(ps[f])] == sha_file(ps[f]),
           "manifest.post.outputs[%s]: differs from the file" % os.path.basename(ps[f]))
    ck("X1.result_file", post["result_file_sha256"] == sha_file(ps["result"]), "manifest.post.result_file_sha256: differs from the file")
    ck("X1.states_file", post["states_file_sha256"] == sha_bytes(blob), "manifest.post.states_file_sha256: differs from the file")
