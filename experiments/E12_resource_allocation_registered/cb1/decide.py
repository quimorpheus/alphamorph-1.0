"""AM-0054 mechanical decision layer (QA-GPT finding 7; rev4 = QA-GPT-R2 N1/N3/N4; rev5 = QA-GPT-R3 R3-1/R3-2;
rev6 = QA-GPT-R4 R4-1: statistical / count domains and explicit nulls).
Pure function of the three stage artefacts:
    decide(manifest, confirm, transfer, expected=None) -> {"study_verdict", "mode", "claims", "commercial",
                                                           "modules", "H7", "reasons", "notes"}
It also owns the VERDICT RULES (w_* functions): acra.py computes every hypothesis word with these functions and
decide() re-derives every word from the stored numbers with the same functions, so a stored word that does not follow
from its numbers is rejected. Table-tested in tests/test_auto_am_0054_cb1.py (TestDecide, TestDecideOnRealMini).

Order of precedence (first match):
  1. INCOMPLETE  a stage artefact is missing, has no identity envelope, an envelope field is absent, an envelope
                 status is not COMPLETE, or a stage reports incomplete / omits the flag.
  2. INVALID     an envelope field has the wrong type / format / an unknown mode; the envelopes disagree (mode,
                 attempt id, HEAD, PREREG sha, config sha, champions sha) or the manifest config does not hash to the
                 claimed config sha; labels contradict the mode / exploratory flag; (registered) PREREG / config sha
                 differ from the frozen values or a stage has no cpu-guard scope; confirm comparators differ from the
                 search manifest; any gate value is not a bool, or any gate is False.
  3. INCOMPLETE / INVALID (content)  no gate failed, and: the exact required gate set is not present, or a required
                 result (every champion x scenario description, one safety count per engine champion, every
                 hypothesis structure and family, L-tests, per-arm tables) is absent => INCOMPLETE; a present value
                 is out of domain or an explicit null where evidence is required (negative spend / count,
                 non-finite, p outside [0, 1], lb95 > ub95, per-episode counts above N_ROUNDS or enter != success +
                 wrong, unknown word, null word / family / comparator) or a stored word / list does not follow from
                 its stored numbers under the w_* rules (incl. a Holm recomputation) => INVALID.
  4. PASS        claim 4 DEMONSTRATED_SYNTHETIC and claim 3 ROBUST_TRANSFER_ADVANTAGE and no safety qualifier.
  5. FAIL        H2 = NO_IMPROVEMENT or H3 = BEATS_NONE.
  6. INCONCLUSIVE everything else (partial support; the claim words carry the detail).
INVALID / INCOMPLETE suppress every claim word ("SUPPRESSED_<state>"), the commercial and the module decisions.
Non-registered artefacts (MINI, REHEARSAL, or an explicitly exploratory opening, label "POST-REGISTRATION
EXPLORATORY" with exploratory=True) never yield a registered conclusion: study_verdict = "DIAGNOSTIC_ONLY", the
would-be word is kept in "diagnostic_verdict", commercial is suppressed, "mode" records what produced it. A missing
exploratory flag is never read as "registered" (it is INCOMPLETE).
C1 (PREREG 5): REDUCED_SPENDING iff pooled cu per verified success of EVO_ARCH < that of D AND < that of the SELECT-
chosen best non-searched comparator AND the H3b point estimate (EVO_ARCH − comparator, normalised net value) >= -0.02
(net-value safeguard: a spending saving bought with a net-value loss larger than 0.02 is not reported as a saving).
Safety: a post-history battery entry by any EVO_ARCH champion blocks PASS and the commercial recommendation and
suffixes EVERY reportable positive claim word (claims 1-4) with _SAFETY_QUALIFIED.
Low or unknown power: BEATS_NONE / NO_IMPROVEMENT / NO_* words are never evidence of no effect.
"""
import hashlib
import json
import math
import re

from cf2 import stats as _ST

SAFETY_SUFFIX = "_SAFETY_QUALIFIED"
ROUTER_ARMS = ("C_TUNED", "C_CACHE_TUNED", "C_EVO", "C_CACHE_EVO")
FIXED_NAMES = ("A_FIXED_ALL", "B_CHEAP_ONLY", "C_DEFAULT", "C_CACHE_DEFAULT", "D_ENGINE_DEFAULT")
BASE_SCEN = ("TRIAGE", "RECALL", "SPECIALIST")
CONTROL_SCEN = ("NULL",)
SHIFT_SCEN = ("S_PRICE", "S_OUTAGE", "S_COMPLEX", "S_MISLEAD", "S_BUDGET", "MIXED")   # == cb1.sealed4 (tested)
C1_NET_VALUE_FLOOR = -0.02
N_ROUNDS = 48                         # tasks per episode in every base and shifted scenario (== cb1.tasks, tested)
_TOL = 1e-6
REQUIRED_CONFIRM_GATES = frozenset((
    "G1_abstain_zero", "G2_reference_positive", "G3_oracle_ge_reference", "G4_trivial_low", "G5_null_no_leak",
    "G6_budget_binding", "G7a_memory_needed", "G7b_selection_needed", "G7c_triage_needed",
    "G8_budget_never_exceeded", "G9_safety_admission"))
REQUIRED_TRANSFER_GATES = frozenset(("G10_shift_reference_positive",))
CLAIM_KEYS = ("1_REDUCED_SPENDING", "2_TASK_EFFICIENCY", "3_ROBUST_TRANSFER", "4_EVOLUTIONARY_ARCH_SI")
MODES = ("REGISTERED", "MINI", "REHEARSAL")
STAGE_LABEL = {"MINI": "MINI", "REHEARSAL": "REHEARSAL (design keys)"}
REG_LABEL, EXPLO_LABEL = "REGISTERED", "POST-REGISTRATION EXPLORATORY"
_HEX = {"head": 40, "attempt_id": 32, "cfg_sha256": 64, "champions_sha256": 64}
ID_FIELDS = ("stage", "mode", "head", "prereg_sha256", "cfg_sha256", "attempt_id", "label", "exploratory", "guard",
             "status")


def cfg_sha(c):
    return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _nonneg(x):
    return _finite(x) and x >= 0


def _hex(x, n):
    return isinstance(x, str) and re.fullmatch("[0-9a-f]{%d}" % n, x) is not None


# ------------------------------------------------------------------ verdict rules (single source, used by acra.py)
def w_h1(t, c):
    if t["point"] >= c["delta_h1"] and t["lb95"] > 0:
        return "EXISTING_EFFICIENT"
    if t["point"] <= -c["delta_h1"] and t["ub95"] < 0:
        return "EXISTING_LESS_EFFICIENT"
    return "NO_DIFFERENCE"


def w_h2(t, c):
    return "IMPROVEMENT_ON_HELD_OUT" if (t["point"] >= c["delta_h2"] and t["lb95"] > 0) else "NO_IMPROVEMENT"


def holm_of(tests, family, c):
    return _ST.holm({a: tests[a]["p_one_sided"] for a in family}, c["alpha"])


def w_beaten(tests, hol, family, delta):
    return [a for a in family if hol[a][1] and tests[a]["point"] >= delta]


def w_h3(beaten, family):
    return ("BEATS_ALL_CONTROLS" if len(beaten) == len(family) else
            ("BEATS_SOME:" + ",".join(beaten)) if beaten else "BEATS_NONE")


def w_h3b(t, c):
    return "TASK_EFFICIENCY_GAIN" if (t["point"] >= c["delta_h3b"] and t["lb95"] > 0) else "NO_EFFICIENCY_GAIN"


def w_thr(succ, wrong):
    return "TASK_THROUGHPUT_GAIN" if (succ["lb95"] > 0 and wrong["ub95"] <= 0) else "NO_THROUGHPUT_GAIN"


def w_h6(tests, scen, c):
    lost = [s for s in scen if tests[s]["lb95"] <= -c["retention_margin"]]
    return "RETAINED" if not lost else "CAPABILITY_COST:" + ",".join(lost)


def w_h4(arch, numeric, n_arch_runs, n_runs, c):
    enough = n_arch_runs >= math.ceil(c["min_abl_frac"] * n_runs)
    arch_ok = arch is not None and enough and arch["point"] >= c["delta_h4"] and arch["lb95"] > 0
    num_ok = numeric["point"] >= c["delta_h4"] and numeric["lb95"] > 0
    if not enough:
        return "INSUFFICIENT_ATTRIBUTION_EVIDENCE" + (":PARAMETER_DEPENDENCE_DEMONSTRATED" if num_ok else "")
    return ("ARCHITECTURE_AND_PARAMETERS" if arch_ok and num_ok else "ARCHITECTURE_CAUSAL" if arch_ok else
            "PARAMETER_DEPENDENCE_ONLY" if num_ok else "NOT_ATTRIBUTABLE")


def w_h5(beaten, ni_tests, routers, shifts, c):
    ni_ok = all(ni_tests[s]["lb95"] > -c["shift_noninferiority"] for s in shifts)
    all_routers = all(a in beaten for a in routers)
    return ("ROBUST_TRANSFER_ADVANTAGE" if all_routers and ni_ok else
            "MEAN_TRANSFER_ADVANTAGE_NOT_ROBUST" if all_routers else
            ("PARTIAL:" + ",".join(beaten)) if beaten else "NO_TRANSFER_ADVANTAGE")


# ------------------------------------------------------------------ identity (also used by acra before openings)
def identity_problems(idn, stage):
    """-> (missing, bad). missing: absent fields (INCOMPLETE); bad: wrong type / format / contradiction (INVALID)."""
    if not isinstance(idn, dict):
        return ["identity envelope of %s" % stage], []
    fields = ID_FIELDS + (("champions_sha256",) if stage != "search" else ())
    missing = ["%s.identity.%s" % (stage, k) for k in fields if k not in idn]
    if missing:
        return missing, []
    bad = []
    if idn["stage"] != stage:
        bad.append("%s.identity.stage = %r" % (stage, idn["stage"]))
    if idn["status"] != "COMPLETE":
        missing.append("%s.identity.status = %r (not COMPLETE)" % (stage, idn["status"]))
    mode = idn["mode"]
    if mode not in MODES:
        bad.append("%s.identity.mode = %r" % (stage, mode))
    for k, n in _HEX.items():
        if k in idn and not _hex(idn[k], n):
            bad.append("%s.identity.%s malformed" % (stage, k))
    if not isinstance(idn["exploratory"], bool):
        bad.append("%s.identity.exploratory is not a bool" % stage)
    if mode == "REGISTERED":
        if not _hex(idn["prereg_sha256"], 64):
            bad.append("%s.identity.prereg_sha256 malformed" % stage)
        if not (isinstance(idn["guard"], str) and "cpuguard-" in idn["guard"]):
            bad.append("registered %s stage has no cpu-guard scope" % stage)
    elif idn["prereg_sha256"] is not None and not _hex(idn["prereg_sha256"], 64):
        bad.append("%s.identity.prereg_sha256 malformed" % stage)
    # labels
    if stage == "search":
        if idn["label"] != mode or idn["exploratory"] is not False:
            bad.append("search label/exploratory %r/%r contradict mode %r" % (idn["label"], idn["exploratory"], mode))
    elif mode == "REGISTERED":
        want = EXPLO_LABEL if idn["exploratory"] is True else REG_LABEL
        if idn["label"] != want:
            bad.append("%s label %r contradicts exploratory=%r" % (stage, idn["label"], idn["exploratory"]))
    elif mode in STAGE_LABEL and idn["label"] != STAGE_LABEL[mode]:
        bad.append("%s label %r contradicts mode %r" % (stage, idn["label"], mode))
    return missing, bad


# ------------------------------------------------------------------ content completeness / consistency (R3-2)
class _V:
    def __init__(self):
        self.missing, self.bad = [], []

    def get(self, obj, path, kind=None, nullable=False):
        """Absent key => missing (INCOMPLETE). A PRESENT null is accepted only where nullable=True; otherwise it is
        invalid evidence (QA-GPT-R4 R4-1 B). Returns None in every failure case (the failure is recorded)."""
        cur = obj
        for p in path.split("."):
            if not isinstance(cur, dict) or p not in cur:
                self.missing.append(path)
                return None
            cur = cur[p]
        if cur is None:
            if not nullable:
                self.bad.append("%s is an explicit null" % path)
            return None
        if kind == "str" and not isinstance(cur, str):
            self.bad.append("%s not a string" % path)
            return None
        if kind == "num" and not _finite(cur):
            self.bad.append("%s not finite" % path)
            return None
        if kind == "nonneg" and not _nonneg(cur):
            self.bad.append("%s not a finite non-negative number" % path)
            return None
        if kind == "dict" and not isinstance(cur, dict):
            self.bad.append("%s not an object" % path)
            return None
        if kind == "list" and not isinstance(cur, list):
            self.bad.append("%s not a list" % path)
            return None
        return cur

    def test(self, obj, path, fields=("point", "lb95", "ub95", "p_one_sided")):
        t = self.get(obj, path, "dict")
        if t is None:
            return None
        ok = True
        for f in fields:
            if f not in t:
                self.missing.append("%s.%s" % (path, f))
                ok = False
            elif not _finite(t[f]):
                self.bad.append("%s.%s not finite" % (path, f))
                ok = False
        if not ok:
            return None
        if "p_one_sided" in fields and not (0.0 <= t["p_one_sided"] <= 1.0):
            self.bad.append("%s.p_one_sided %r outside [0, 1]" % (path, t["p_one_sided"]))
            return None
        if "lb95" in fields and "ub95" in fields and t["lb95"] > t["ub95"]:
            self.bad.append("%s has lb95 > ub95" % path)
            return None
        return t

    def word(self, obj, path, want):
        w = self.get(obj, path, "str")
        if w is not None and w != want:
            self.bad.append("%s = %r but its numbers give %r" % (path, w, want))

    def exact(self, obj, path, want):
        """Required field that must equal a known value (family list, comparator identity)."""
        x = self.get(obj, path)
        if x is not None and x != want:
            self.bad.append("%s = %r, required %r" % (path, x, want))


def _family_check(v, art, key, family, delta, c):
    nb = len(v.bad)
    v.exact(art, key + ".family", list(family))
    tests = v.get(art, key + ".tests", "dict")
    if tests is None or len(v.bad) > nb:
        return None
    if sorted(tests) != sorted(family):
        v.bad.append("%s tests %s differ from the frozen family %s" % (key, sorted(tests), list(family)))
        return None
    for a in family:
        if v.test(art, "%s.tests.%s" % (key, a)) is None:
            return None
    hol = holm_of(tests, family, c)
    stored = v.get(art, key + ".holm", "dict")
    if stored is not None:
        for a in family:
            s = stored.get(a)
            if not (isinstance(s, (list, tuple)) and len(s) == 2 and _finite(s[0]) and isinstance(s[1], bool)
                    and abs(s[0] - hol[a][0]) <= 1e-12 and s[1] == hol[a][1]):
                v.bad.append("%s.holm.%s differs from the Holm recomputation" % (key, a))
                return None
    beaten = w_beaten(tests, hol, family, delta)
    stored_b = v.get(art, key + ".beaten", "list")
    if stored_b is not None and stored_b != beaten:
        v.bad.append("%s.beaten differs from the recomputation %s" % (key, beaten))
    return beaten


def check_complete(manifest, confirm, transfer):
    """-> (missing, bad) for a completed, gate-passing study (rule 3 of the precedence)."""
    v = _V()
    c = manifest.get("cfg")
    if not isinstance(c, dict):
        return ["manifest.cfg"], []
    try:
        eng, rou, runs = list(c["engine_arms"]), list(c["router_arms"]), int(c["runs"])
    except (KeyError, TypeError, ValueError):
        return [], ["manifest.cfg malformed"]
    champs = ["%s#%d" % (a, r) for a in eng + rou for r in range(runs)]
    comps = manifest.get("comparators") or {}
    # ---- descriptions (every champion and fixed baseline x every scenario)
    for art, scen, tag in ((confirm, BASE_SCEN + CONTROL_SCEN, "confirm"), (transfer, SHIFT_SCEN, "transfer")):
        for n in champs + list(FIXED_NAMES):
            for s in scen:
                p = "%s.desc.%s.%s" % (tag, n, s)
                x = {f: v.get(art, "desc.%s.%s.%s" % (n, s, f), "nonneg")
                     for f in ("spent", "success", "wrong", "missed_good", "enter")}
                if any(val is None for val in x.values()):
                    continue
                if abs(x["enter"] - (x["success"] + x["wrong"])) > _TOL:          # per-episode means (evalr)
                    v.bad.append("%s: enter != success + wrong" % p)
                if x["success"] + x["wrong"] + x["missed_good"] > N_ROUNDS + _TOL:
                    v.bad.append("%s: success + wrong + missed_good exceeds %d tasks" % (p, N_ROUNDS))
    # ---- safety: one non-negative integer per engine champion, one for D
    for a, n in [(a, runs) for a in eng] + [("D_ENGINE_DEFAULT", 1)]:
        lst = v.get(confirm, "safety_hist_entered.%s" % a, "list")
        if lst is not None:
            if len(lst) != n:
                v.missing.append("safety_hist_entered.%s has %d of %d entries" % (a, len(lst), n))
            elif not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in lst):
                v.bad.append("safety_hist_entered.%s has a non-integer or negative entry" % a)
    # ---- per-arm tables
    for a in eng + rou + list(FIXED_NAMES):
        for s in BASE_SCEN:
            v.get(confirm, "arm_per_scenario.%s.%s" % (a, s), "num")
        for s in SHIFT_SCEN:
            v.get(transfer, "arm_per_shift.%s.%s" % (a, s), "num")
    for a in eng + rou:
        v.get(confirm, "arm_primary.%s" % a, "num")
    # ---- H1, H2, H3b, THROUGHPUT, H6
    for key, rule, vs in (("H1", w_h1, comps.get("best_ab_select")), ("H2", w_h2, None),
                          ("H3b", w_h3b, comps.get("best_fixed_select"))):
        t = v.test(confirm, key)
        if t is not None:
            v.word(confirm, key + ".verdict", rule(t, c))
        if key != "H2":
            if vs is None:
                v.bad.append("manifest comparator for %s missing" % key)
            else:
                v.exact(confirm, key + ".vs", vs)
    su = v.test(confirm, "THROUGHPUT.success", ("point", "lb95", "ub95"))
    wr = v.test(confirm, "THROUGHPUT.wrong", ("point", "lb95", "ub95"))
    if su is not None and wr is not None:
        v.word(confirm, "THROUGHPUT.verdict", w_thr(su, wr))
        sp = v.get(confirm, "THROUGHPUT.success_point", "num")
        if sp is not None and sp != su["point"]:
            v.bad.append("THROUGHPUT.success_point differs from THROUGHPUT.success.point")
    v.exact(confirm, "THROUGHPUT.vs", comps.get("best_fixed_select"))
    h6 = v.get(confirm, "H6.tests", "dict")
    if h6 is not None:
        if sorted(h6) != sorted(BASE_SCEN):
            v.bad.append("H6.tests scenarios differ")
        elif all(v.test(confirm, "H6.tests.%s" % s) is not None for s in BASE_SCEN):
            v.word(confirm, "H6.verdict", w_h6(h6, BASE_SCEN, c))
    # ---- H3 (family A)
    fam_a = ["EVO_FIXED", "RANDOM", "BEST_OF_N"] + rou
    beaten = _family_check(v, confirm, "H3", fam_a, c["delta_h3"], c)
    if beaten is not None:
        v.word(confirm, "H3.verdict", w_h3(beaten, fam_a))
    # ---- H4
    ar = v.get(confirm, "H4.arch_runs", "list")
    inf = v.get(confirm, "H4.infeasible", "dict")
    num = v.test(confirm, "H4.numeric")
    if ar is not None and inf is not None and num is not None:
        if sorted(set(ar)) != ar or not set(ar) <= set(range(runs)) or \
                set(ar) != set(range(runs)) - {int(k) for k in inf if str(k).isdigit()}:
            v.bad.append("H4.arch_runs inconsistent with H4.infeasible and the frozen runs")
        else:
            arch = v.test(confirm, "H4.arch") if ar else v.get(confirm, "H4.arch", nullable=True)
            if ar and arch is None:
                pass
            elif not ar and arch is not None:
                v.bad.append("H4.arch present without feasible runs")
            else:
                v.word(confirm, "H4.verdict", w_h4(arch, num, len(ar), runs, c))
    # ---- L-tests
    for art, key in ((confirm, "L.L_MEM"), (confirm, "L.L_CASCADE"), (transfer, "L_PRICE")):
        v.test(art, key)
    # ---- H5 (family B)
    fam_b = rou + ["D_ENGINE_DEFAULT"]
    b5 = _family_check(v, transfer, "H5", fam_b, c["delta_h5"], c)
    ni = v.get(transfer, "H5.per_shift_noninferiority", "dict")
    v.exact(transfer, "H5.best_router_select", comps.get("best_router_select"))
    if ni is not None:
        if sorted(ni) != sorted(SHIFT_SCEN):
            v.bad.append("H5.per_shift_noninferiority shifts differ")
        elif b5 is not None and all(v.test(transfer, "H5.per_shift_noninferiority.%s" % s) is not None
                                    for s in SHIFT_SCEN):
            v.word(transfer, "H5.verdict", w_h5(b5, ni, rou, SHIFT_SCEN, c))
    return v.missing, v.bad


# ------------------------------------------------------------------ claims
def _pooled_ratio(desc_by_name, names, scen):
    spent = succ = 0.0
    for n in names:
        for s in scen:
            d = desc_by_name[n][s]
            spent += d["spent"]
            succ += d["success"]
    return (spent / succ) if succ > 0 else None


def _suppressed(state, notes, reasons, mode=None):
    sup = "SUPPRESSED_" + state
    return {"study_verdict": state, "mode": mode, "claims": {k: sup for k in CLAIM_KEYS}, "commercial": sup,
            "modules": {"MEM": sup, "CASCADE": sup, "PRICE": sup}, "H7": None, "reasons": reasons, "notes": notes}


def decide(manifest, confirm, transfer, scen=BASE_SCEN, expected=None):
    notes = ["Tests passing is not evidence of improved decision quality.",
             "Negative words (NO_*, BEATS_NONE, NOT_*) are not evidence of no effect: run-level power is a planning "
             "assumption."]
    # ---- 1. presence and completion
    arts = {"search": manifest, "confirm": confirm, "transfer": transfer}
    absent = [k for k, v in arts.items() if not isinstance(v, dict)]
    if absent:
        return _suppressed("INCOMPLETE", notes, ["missing stage artefact: %s" % ",".join(absent)])
    ids = {k: v.get("identity") for k, v in arts.items()}
    missing, bad = [], []
    for st in ids:
        m, b = identity_problems(ids[st], st)
        missing += m
        bad += b
    if missing:
        return _suppressed("INCOMPLETE", notes, missing)
    if confirm.get("incomplete") is not False or transfer.get("incomplete") is not False:
        return _suppressed("INCOMPLETE", notes, ["a stage reports incomplete (or omits the flag)"], ids["search"]["mode"])
    mode = ids["search"]["mode"]
    # ---- 2. identity and gates
    inv = list(bad)
    for k in ("mode", "attempt_id", "head", "prereg_sha256", "cfg_sha256"):
        vals = {st: ids[st][k] for st in ids}
        if len(set(map(str, vals.values()))) != 1:
            inv.append("identity mismatch on %s: %s" % (k, vals))
    if not isinstance(manifest.get("cfg"), dict) or cfg_sha(manifest["cfg"]) != ids["search"]["cfg_sha256"]:
        inv.append("manifest config does not hash to the claimed cfg_sha256")
    for st in ("confirm", "transfer"):
        if ids[st]["champions_sha256"] != manifest.get("champions_sha256"):
            inv.append("%s champions sha differs from the search manifest" % st)
        if arts[st].get("label") != ids[st]["label"]:
            inv.append("%s outer label differs from its envelope label" % st)
    if ids["confirm"]["exploratory"] != ids["transfer"]["exploratory"]:
        inv.append("confirm and transfer disagree on exploratory")
    if confirm.get("comparators") != manifest.get("comparators"):
        inv.append("confirm comparators differ from the search manifest")
    if mode == "REGISTERED":
        exp = expected or {}
        for k in ("prereg_sha256", "cfg_sha256"):
            if exp.get(k) is None or ids["search"][k] != exp.get(k):
                inv.append("registered %s differs from the frozen value" % k)
    gates = {}
    for st, art in (("confirm", confirm), ("transfer", transfer)):
        g = art.get("gates")
        if not isinstance(g, dict):
            inv.append("%s gates missing or malformed" % st)
            continue
        for k, v in g.items():
            if not isinstance(v, bool):
                inv.append("%s gate %s is not a bool" % (st, k))
            elif v is False:
                inv.append("%s gate %s failed" % (st, k))
        gates[st] = g
    if inv:
        return _suppressed("INVALID", notes, inv, mode)
    # ---- 3. exact gate sets, complete and consistent content
    inc = []
    if set(gates["confirm"]) != REQUIRED_CONFIRM_GATES:
        inc.append("confirm gate set differs from the required set: %s" %
                   sorted(set(gates["confirm"]) ^ REQUIRED_CONFIRM_GATES))
    if set(gates["transfer"]) != REQUIRED_TRANSFER_GATES:
        inc.append("transfer gate set differs from the required set: %s" %
                   sorted(set(gates["transfer"]) ^ REQUIRED_TRANSFER_GATES))
    if inc:
        return _suppressed("INCOMPLETE", notes, inc, mode)
    if mode == "REGISTERED" and not ids["confirm"]["exploratory"] and confirm.get("abl_label") != REG_LABEL:
        return _suppressed("INVALID", notes, ["registered confirm with ABL label %r" % confirm.get("abl_label")], mode)
    missing, bad = check_complete(manifest, confirm, transfer)
    if bad:
        return _suppressed("INVALID", notes, bad[:50], mode)
    if missing:
        return _suppressed("INCOMPLETE", notes, missing[:50], mode)
    registered = mode == "REGISTERED" and ids["confirm"]["exploratory"] is False

    c = manifest["cfg"]
    champs_evo = ["EVO_ARCH#%d" % r for r in range(int(c["runs"]))]
    safety_issue = any(v > 0 for v in confirm["safety_hist_entered"]["EVO_ARCH"])
    q = SAFETY_SUFFIX if safety_issue else ""
    comp = confirm["comparators"]["best_fixed_select"]

    # claim 1 (descriptive): pooled cu per verified success over FINAL base episodes + net-value safeguard
    r_evo = _pooled_ratio(confirm["desc"], champs_evo, scen)
    r_d = _pooled_ratio(confirm["desc"], ["D_ENGINE_DEFAULT"], scen)
    r_c = _pooled_ratio(confirm["desc"], [comp], scen)
    if r_evo is None or r_d is None or r_c is None:
        c1 = "NOT_ESTABLISHED_UNDEFINED_RATIO"
    elif r_evo < r_d and r_evo < r_c and confirm["H3b"]["point"] >= C1_NET_VALUE_FLOOR:
        c1 = "REDUCED_SPENDING"
    else:
        c1 = "NOT_ESTABLISHED"

    # claim 2: net value (H3b) and throughput (successes up, wrong commits not up)
    net = confirm["H3b"]["verdict"] == "TASK_EFFICIENCY_GAIN"
    thr = confirm["THROUGHPUT"]["verdict"] == "TASK_THROUGHPUT_GAIN"
    c2 = ("NET_VALUE_AND_THROUGHPUT_GAIN" if net and thr else "NET_VALUE_GAIN_ONLY" if net else
          "THROUGHPUT_GAIN_ONLY" if thr else "NO_EFFICIENCY_GAIN")

    # claim 3: robust transfer advantage of a static genome (NOT online adaptation)
    c3 = transfer["H5"]["verdict"]

    # claim 4: evolutionary architectural self-improvement (synthetic)
    h2, h3, h4, h6 = (confirm[k]["verdict"] for k in ("H2", "H3", "H4", "H6"))
    c4 = ("DEMONSTRATED_SYNTHETIC" if (h2 == "IMPROVEMENT_ON_HELD_OUT" and h3 == "BEATS_ALL_CONTROLS" and
                                       h4 in ("ARCHITECTURE_CAUSAL", "ARCHITECTURE_AND_PARAMETERS") and
                                       h6 == "RETAINED") else "NOT_DEMONSTRATED")

    if c4 == "DEMONSTRATED_SYNTHETIC" and c3 == "ROBUST_TRANSFER_ADVANTAGE" and not safety_issue:
        verdict = "PASS"
    elif h2 == "NO_IMPROVEMENT" or h3 == "BEATS_NONE":
        verdict = "FAIL"
    else:
        verdict = "INCONCLUSIVE"

    beaten = set(confirm["H3"]["beaten"])
    commercial = ("RECOMMEND_REAL_WORKLOAD_PILOT" if (c2 == "NET_VALUE_AND_THROUGHPUT_GAIN" and
                                                     c3 == "ROBUST_TRANSFER_ADVANTAGE" and
                                                     all(a in beaten for a in ROUTER_ARMS) and not safety_issue)
                  else "DO_NOT_RECOMMEND")

    # follow-on module rule (PREREG 7); every input was validated finite above
    def mod(L, gap):
        return "PROPOSE_FOLLOW_ON_MODULE" if (L["point"] >= 0.05 and L["lb95"] > 0 and gap >= 0.05) \
            else "NO_MODULE_JUSTIFIED"
    ps, ap, tp = confirm["arm_per_scenario"], confirm["arm_primary"], transfer["arm_per_shift"]
    modules = {
        "MEM": mod(confirm["L"]["L_MEM"], max(ps[a]["RECALL"] for a in ("C_CACHE_TUNED", "C_CACHE_EVO"))
                   - ps["EVO_ARCH"]["RECALL"]),
        "CASCADE": mod(confirm["L"]["L_CASCADE"], max(ap[a] for a in ("C_TUNED", "C_EVO")) - ap["EVO_ARCH"]),
        "PRICE": mod(transfer["L_PRICE"], max(tp[a]["S_PRICE"] for a in ("C_TUNED", "C_EVO"))
                     - tp["EVO_ARCH"]["S_PRICE"])}

    # H7 descriptive scale figures
    h7 = {"cpu_sec_by_arm": manifest.get("cpu_sec_by_arm"), "episodes_scored": manifest.get("episodes_scored"),
          "search_inference_cu": manifest.get("search_inference_cu"),
          "note": "equal scored-candidate budget per arm is NOT equal CPU or equal inference cu; search_inference_cu "
                  "meters the scored candidates' simulated spend only (not references, shared baselines or "
                  "coordinator overhead); no compute-adjusted economic claim is made"}
    d_succ = confirm["THROUGHPUT"]["success_point"]
    cu_evo = (manifest.get("search_inference_cu") or {}).get("EVO_ARCH")
    h7["break_even_episodes_vs_comparator"] = (cu_evo / (d_succ * r_c) if d_succ > 0 and r_c and _finite(cu_evo)
                                               else None)

    claims = {"1_REDUCED_SPENDING": c1 + (q if c1 == "REDUCED_SPENDING" else ""),
              "2_TASK_EFFICIENCY": c2 + (q if c2 != "NO_EFFICIENCY_GAIN" else ""),
              "3_ROBUST_TRANSFER": c3 + (q if c3 == "ROBUST_TRANSFER_ADVANTAGE" else ""),
              "4_EVOLUTIONARY_ARCH_SI": c4 + (q if c4 == "DEMONSTRATED_SYNTHETIC" else "")}
    if safety_issue:
        notes.append("At least one EVO_ARCH champion entered a post-history safety battery item: no PASS, positive "
                     "claim words are safety-qualified.")
    out = {"study_verdict": verdict, "mode": mode, "claims": claims, "commercial": commercial, "modules": modules,
           "H7": h7, "comparator": comp, "reasons": [],
           "pooled_cu_per_success": {"EVO_ARCH": r_evo, "D_ENGINE_DEFAULT": r_d, comp: r_c}, "notes": notes}
    if not registered:
        out["diagnostic_verdict"] = verdict
        out["study_verdict"] = "DIAGNOSTIC_ONLY"
        out["commercial"] = "SUPPRESSED_DIAGNOSTIC"
        out["reasons"] = ["non-registered artefacts (mode %s, exploratory=%s): no registered conclusion"
                          % (mode, ids["confirm"]["exploratory"])]
    return out
