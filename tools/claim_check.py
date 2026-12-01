#!/usr/bin/env python3
"""Checks that CLAIMS.md is consistent with the repository: (1) every claim row has a known status; (2) every backticked path or test name in its evidence
column exists; (3) 'Supported' and 'Negative' rows cite an experiment (E0-E11) or a test; (4) 'Attributed' rows say they are not reproducible;
(5) numbers quoted in EXPERIMENTS.md / README.md equal the stored experiment outputs; (6) since r10.1, each string checked in README.md occurs there exactly once
as a whole token sequence (not as part of a longer number or word, so "0/50" -> "10/50" or "0.439" -> "0.4391" fails). It checks text, not meaning: a contradicting
or retracting sentence added elsewhere in a document is not detected. Exit 0 when everything holds. usage: python tools/claim_check.py"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
# Claim rows whose evidence is not part of this repository; their backticked paths (if any) are not checked for existence.
# Every other row's evidence paths must exist (r10.1: replaces a test for the word "private" anywhere in the evidence cell).
EVIDENCE_OUTSIDE_REPOSITORY = {"C5": "private internal report (not part of this release)"}
STATUS = ("Supported", "Negative/Limitation", "Negative", "Inconclusive", "Attributed", "Not claimed", "Not published")


def read(p):
    with open(os.path.join(ROOT, p)) as f:
        return f.read()


def js(p):
    with open(os.path.join(ROOT, p)) as f:
        return json.load(f)


def occurrences(doc, s):
    """Occurrences of s in doc as a whole token sequence.
    - Where s starts (ends) with a letter or digit, the neighbouring character must not be a letter, digit or underscore
      (Unicode-aware, so superscript and other-script digits count), and a number must not continue across a decimal
      point or comma ("0.439" does not occur in "0.4391", "0/50" does not occur in "10/50").
    - Where s starts with a digit, it must not be preceded by a sign (+ - \u2212 \u00b1): "1,626,380" does not occur in
      "-1,626,380". Where the document prints a sign, the checked string includes it.
    - Where s ends with a digit, it must not be followed by a percent or per-mille sign or a multiplication sign
      ("0.439" does not occur in "0.439%")."""
    pat = re.escape(s)
    if s[:1].isalnum():
        pat = r"(?<![\w])(?<![0-9][.,])" + (r"(?<![+\-\u2212\u00b1])" if s[0].isdigit() else "") + pat
    if s[-1:].isalnum():
        pat = pat + r"(?![\w])(?![.,][0-9])" + (r"(?!\s?[%\u2030\u00d7])" if s[-1].isdigit() else "")
    return len(re.findall(pat, doc))


def problems():
    bad = []
    rows = [l for l in read("CLAIMS.md").split("\n") if re.match(r"\| C\d+ \|", l)]
    if not rows:
        bad.append("no claim rows found")
    for l in rows:
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        cid, claim, ev, status = cells[0], cells[1], cells[2], cells[3].replace("*", "")
        st = next((s for s in STATUS if status.startswith(s)), None)
        if st is None:
            bad.append("%s: unknown status %r" % (cid, status))
            continue
        for tok in re.findall(r"`([^`]+)`", ev):
            if "/" in tok and not tok.startswith(("python", "bash")):
                path = tok.split(" ")[0]
                if not os.path.exists(os.path.join(ROOT, path)) and cid not in EVIDENCE_OUTSIDE_REPOSITORY:
                    bad.append("%s: evidence path missing: %s" % (cid, path))
        if st in ("Supported", "Negative", "Negative/Limitation") and not re.search(r"\bE[0-9]{1,2}\b|tests/|tools/", ev):
            bad.append("%s: %s claim without an experiment, test or tool reference" % (cid, st))
        if st == "Attributed" and "not reproducible" not in status.lower() + claim.lower() + ev.lower():
            bad.append("%s: attributed claim must say it is not reproducible here" % cid)
    # numbers
    e0, e1, e3 = js("experiments/E0_ledger/expected_e0.json"), js("experiments/E1_phantom_close/expected_e1.json"), js("experiments/E3_benchmark_results/expected_e3.json")
    e2 = js("experiments/E2_lab_selfcheck/expected_e2_seed1.json")
    ex, rd = read("EXPERIMENTS.md"), read("README.md")
    leg, v1 = e1["close_on_phantom_state"]["legacy_v0_quote_floor_none"], e1["close_on_phantom_state"]["quality_v1_quote_floor_set"]
    want = [(ex, e0["head"][:16]), (ex, "{:,}".format(leg["sell_quote_micro"])), (ex, "+{:,}".format(leg["pnl_micro"])), (ex, "{:,}".format(leg["cost_micro"])),
            (ex, "{:,}".format(v1["pnl_micro"])), (ex, "{:,}".format(e1["close_on_last_valid_state"]["pnl_micro"])), (rd, "+{:,}".format(leg["pnl_micro"])),
            (ex, "ids {}-{}".format(e1["rows_flagged_by_validator"][0]["orig_id"], e1["rows_flagged_by_validator"][-1]["orig_id"]))]
    pl = e2["planted"]
    h = pl["holdout_value_per_opp_micro_eth"]
    want += [(ex, "%d promoted genomes" % len(pl["promoted"])), (ex, "+%.1f micro-ETH" % h["mean"]), (ex, "%.1f to %.1f" % tuple(h["ci95"])), (ex, "%d held-out entries" % pl["holdout_entries"]),
             (ex, "%d token clusters" % h["tokens"])]
    for r in e3["runs"]:
        a, t = r["class_B_paper_executed"]["evolution_window"], r["class_B_paper_executed"]["test_window"]
        want.append((ex, "run %d %.1f%% / %.1f%%" % (r["run"], a["mean_return_per_trade_ppm"] / 1e4, t["mean_return_per_trade_ppm"] / 1e4)))
        want.append((ex, "{:,}".format(r["obs_id_max"])))
    e4 = js("experiments/E4_search_controls/expected_e4_seeds1-50.json")["summary"]
    p4, n4, l4 = e4["planted"], e4["null"], e4["losing"]
    n = p4["seeds"]
    pr = p4["paired_champion_holdout"]
    want += [(ex, "null world: %d/%d promotions for both methods" % (n4["evolution"]["seeds_with_promotion"], n)),
             (ex, "Planted world: %d/%d promotions for both methods" % (p4["evolution"]["seeds_with_promotion"], n)),
             (ex, "evolution %d/%d, random %d/%d" % (p4["evolution"]["champions_with_holdout_lcb95_above_0"], n, p4["random"]["champions_with_holdout_lcb95_above_0"], n)),
             (ex, "+%.1f vs +%.1f micro-ETH" % (p4["evolution"]["median_holdout_mean_micro_eth"], p4["random"]["median_holdout_mean_micro_eth"])),
             (ex, "higher in %d and random's in %d (sign test p = %.2f)" % (pr["evolution_higher"], pr["random_higher"], pr["sign_test_p_two_sided"])),
             (read("CLAIMS.md"), "%d vs %d paired wins, sign test p = %.2f" % (pr["evolution_higher"], pr["random_higher"], pr["sign_test_p_two_sided"])),
             (read("CLAIMS.md"), "(%d/%d for both methods)" % (p4["random"]["seeds_with_promotion"], n)),
             (ex, "evolution promoted in %d/%d seeds and random in %d/%d" % (l4["evolution"]["seeds_with_promotion"], n, l4["random"]["seeds_with_promotion"], n))]
    want += [(rd, "%d/%d promotions in a true null" % (n4["evolution"]["seeds_with_promotion"], n)),
             (rd, "planted edge found in %d/%d seeds" % (p4["evolution"]["seeds_with_promotion"], n))]
    mc = p4["paired_holdout_lcb95_above_0"]
    mcs = "evolution only %d, random only %d, both %d (McNemar exact p = %.2f)" % (mc["evolution_only"], mc["random_only"], mc["both"], mc["mcnemar_exact_p_two_sided"])
    want.append((ex, mcs))
    tr = read("docs/TECHNICAL-REPORT.md")
    def w95(c): return "95%% CI %.1f–%.1f%%" % (100 * c[0], 100 * c[1])
    want += [(tr, "%d/%d (%s)" % (p4[m]["seeds_with_promotion"], n, w95(p4[m]["promotion_rate_wilson95"]))) for m in ("evolution", "random")]
    want += [(tr, "%d/%d (%s)" % (p4[m]["champions_with_holdout_lcb95_above_0"], n, w95(p4[m]["holdout_lcb95_above_0_rate_wilson95"]))) for m in ("evolution", "random")]
    want += [(tr, "%d/%d (%s)" % (l4[m]["seeds_with_promotion"], n, w95(l4[m]["promotion_rate_wilson95"]))) for m in ("evolution", "random")]
    want += [(tr, "%d/%d (%s)" % (l4[m]["champions_with_holdout_lcb95_above_0"], n, w95(l4[m]["holdout_lcb95_above_0_rate_wilson95"]))) for m in ("evolution", "random")]
    want += [(tr, "evolution only %d, random only %d, both %d; McNemar exact p = %.2f" % (mc["evolution_only"], mc["random_only"], mc["both"], mc["mcnemar_exact_p_two_sided"])),
             (tr, "%d vs %d, sign test p = %.2f" % (pr["evolution_higher"], pr["random_higher"], pr["sign_test_p_two_sided"])),
             (tr, "0/%d; 95%% upper bound %.1f%%" % (n, 100 * n4["evolution"]["promotion_rate_wilson95"][1])),
             (tr, "+%.1f |" % p4["evolution"]["median_holdout_mean_micro_eth"]), (tr, "+%.1f |" % p4["random"]["median_holdout_mean_micro_eth"]),
             (tr, "{:,}".format(leg["pnl_micro"])), (tr, "{:,}".format(leg["sell_quote_micro"])),
             (tr, "+%.1f micro-ETH (95%% CI %.1f to %.1f)" % (h["mean"], h["ci95"][0], h["ci95"][1]))]
    t5 = js("experiments/E5_benchmark_tables/tables.json")
    pol5 = [r for r in t5["rows"] if "policy" in r]
    c5 = [r for r in pol5 if r["class"] == "C"]
    want += [(tr, "all %d policy rows" % len(pol5)), (tr, "Of the %d cells" % len(c5)),
             (tr, "%d have enough paper-executed trades" % sum(r["paper_evidence"] == "OK" for r in c5)),
             (tr, "%d have an `OK` counterfactual" % sum(r["cf_evidence"] == "OK" for r in c5))]
    want.append((ex, "%d policy rows over the four runs" % sum(1 for r in t5["rows"] if "policy" in r)))
    e6 = js("experiments/E6_brain_core/expected_e6.json")["arms"]
    p6, n6, f6 = e6["planted"], e6["null"], e6["planted_fee200"]
    r6 = p6["decision_path"]["c0_rates_by_hidden_type"]
    c0 = next(c for c in p6["evolution"]["candidates"] if c["id"] == "c0")
    want += [(ex, "{:,} (planted), {:,} (null), {:,} (planted_fee200)".format(
                 p6["decision_path"]["decisions"], n6["decision_path"]["decisions"], f6["decision_path"]["decisions"])),
             (ex, "`%s...`" % p6["decision_path"]["chain_head"][:16]),
             (ex, "{:,} ppm of its decisions on hot tokens, {:,} ppm on cold tokens and {:,} on rug tokens".format(
                 r6["hot"]["accepted_ppm"], r6["cold"]["accepted_ppm"], r6["rug"]["accepted_ppm"])),
             (ex, "inhibited at {:,} ppm, against {:,} ppm for cold tokens".format(r6["rug"]["inhibited_ppm"],
                                                                                   r6["cold"]["inhibited_ppm"])),
             (ex, "mean value {:+,.1f} ppm per decision, lower bound {:+,.1f} ppm".format(
                 p6["selection"]["oracle_control"]["mean_value_ppm"], p6["selection"]["oracle_control"]["lcb_ppm"])),
             (ex, "null world (mean {:,.1f} ppm) or at the 2% fee (mean {:,.1f} ppm)".format(
                 n6["selection"]["oracle_control"]["mean_value_ppm"], f6["selection"]["oracle_control"]["mean_value_ppm"])),
             (ex, "mean {:+,.1f} ppm in the planted world, {:,.1f} in the null world".format(
                 p6["selection"]["baselines"]["fixed_rule"]["mean_ppm"], n6["selection"]["baselines"]["fixed_rule"]["mean_ppm"])),
             (ex, "%d performance and %d research generations in the planted arm, %d candidates" % (
                 p6["evolution"]["performance_generations"], p6["evolution"]["research_generations"],
                 len(p6["evolution"]["candidates"]))),
             (ex, "c0: {:,} ppm per closed trade".format(c0["mean_ret_ppm"]))]
    if not (p6["selection"]["oracle_control"]["promotable"] and not n6["selection"]["oracle_control"]["promotable"]
            and not f6["selection"]["oracle_control"]["promotable"]):
        bad.append("E6 oracle-control promotability differs from EXPERIMENTS.md")
    if any(a["selection"]["promotable"] or a["evolution"]["leading"] for a in (p6, n6, f6)):
        bad.append("E6: a circuit candidate is promotable, contradicting C24")
    # E7 (r3): engine acceptance and intervention numbers in EXPERIMENTS.md, docs/INTERVENTIONS.md, CLAIMS.md
    acc = js("experiments/E7_interventions/acceptance_private_vs_public_engine.json")
    e7 = js("experiments/E7_interventions/expected_e7.json")
    iv, cl = read("docs/INTERVENTIONS.md"), read("CLAIMS.md")
    shas = set(acc["output_sha256"].values())
    if not acc["identical"] or len(shas) != 1 or acc["network_attempts"] != 0:
        bad.append("E7 acceptance record is not identical / has network attempts")
    gens = [r[c]["counts"]["generations"] for r in acc["results"].values() for c in ("default", "fast")]
    cc = e7["changed_counts"]
    per = ", ".join("%s %d" % (k, cc[k]) for k in ("rug_threat_veto", "rug_risk_veto", "hot_accepted", "borderline_nogo",
                                                    "acc_conflict", "evolved_accepted"))
    want += [(ex, "`%s...`" % sorted(shas)[0][:16]), (ex, "%d-%d tournament generations" % (min(gens), max(gens))),
             (ex, per), (iv, per), (ex, "%d single changes" % cc["borderline_nogo"]),
             (iv, "{:,} observations, {:,} decisions".format(e7["world"]["observations"], e7["world"]["baseline_decisions"])),
             (iv, "all %d interventions" % len(e7["interventions"])),
             (cl, "of %d single-mechanism interventions, %d flip the borderline No-Go decision to ACCEPTED, %d change the "
                  "rug threat-veto decision" % (len(e7["interventions"]), cc["borderline_nogo"], cc["rug_threat_veto"])),
             (cl, "%d changes the ACC-conflict decision" % cc["acc_conflict"])]
    if cc["rug_risk_veto"] or cc["hot_accepted"] or cc["evolved_accepted"]:
        bad.append("E7: C29 says no intervention changes the risk-veto or accepted decisions")
    for name, row in e7["table"].items():
        if name == "rug_threat_veto" and any(v not in ("=", "REJECTED/no_plan") for v in row.values()):
            bad.append("E7: a rug threat-veto arm differs from C29")
        if name == "borderline_nogo" and any(v not in ("=", "ACCEPTED/sensory_only") for v in row.values()):
            bad.append("E7: a borderline arm differs from docs/INTERVENTIONS.md")
    # E7 engine-driven, pre-registered (r3): every quoted block is regenerated from expected_e7_engine.json
    import importlib.util
    spec = importlib.util.spec_from_file_location("_e7_tables", os.path.join(ROOT, "experiments", "E7_interventions",
                                                                            "e7_engine_tables.py"))
    tb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tb)
    e7e = js("experiments/E7_interventions/expected_e7_engine.json")
    blk = tb.blocks(e7e)
    pv = read("PROVENANCE.md")
    for k in ("design", "controls", "primary", "zero", "hypotheses", "engine_arms"):
        want.append((iv, blk[k]))
    want += [(ex, blk["design"]), (ex, blk["controls"]), (ex, blk["claim"]), (cl, blk["claim"])]
    r7 = e7e["results"]
    v7 = r7["validity_failures"]
    if any(v7[k] for k in ("a1_trace", "a1_post_state", "a2_source_unchanged", "a2_reverse_order_identical",
                           "a3_arm_failures", "forward_final_differs_from_baseline")):
        bad.append("E7 engine: a validity check failed but the docs say none did")
    if any(r7["controls"][c]["flips"] or r7["controls"][c]["arms_with_any_changed_field"] for c in r7["controls"]):
        bad.append("E7 engine: a control arm changed something")
    pr = e7e["preregistration"]
    if not pr["registered_text_unchanged"]:
        bad.append("E7 engine: the registered text of PREREGISTRATION.md changed")
    want += [(iv, "commit `%s`" % pr["commit"][:7]), (iv, "`%s...`" % pr["registered_blob_sha1"][:8]),
             (ex, "(`%s`)" % pr["commit"][:7]),
             (cl, "all %d E7 decisions and %s arms" % (v7["decisions"], "{:,}".format(v7["arms"]))),
             (iv, "No deviation from the protocol"),
             (iv, "`expected_e7_engine.json` (sha256 `%s...`)" % hashlib.sha256(
                 read("experiments/E7_interventions/expected_e7_engine.json").encode()).hexdigest()[:16]),
             (ex, "results sha256 `%s...`" % hashlib.sha256(
                 read("experiments/E7_interventions/expected_e7_engine.json").encode()).hexdigest()[:16]),
             (iv, "`sample_e7_engine.txt` (sha256 `%s...`)" % hashlib.sha256(
                 read("experiments/E7_interventions/sample_e7_engine.txt").encode()).hexdigest()[:16])]
    if "(none at registration)" not in read("experiments/E7_interventions/PREREGISTRATION.md").split("## 12.")[1]:
        want.append((iv, "Deviations from the protocol: see PREREGISTRATION.md section 12"))
    if any(d["bootstrap95"] and (d["bootstrap95"][0] > 0 or d["bootstrap95"][1] < 0) for d in r7["planted_minus_null"]):
        bad.append("E7 engine: a planted-minus-null interval excludes 0, contradicting docs/INTERVENTIONS.md")
    cell = {(c["world"], c["intervention"], c["stratum"]): c for c in r7["cells"]}

    def step(w, name):
        return sum(c["engine_step_changed"] for k, c in cell.items() if k[0] == w and k[1] == name and c["n"])

    def n_of(w, name):
        return sum(c["n"] for k, c in cell.items() if k[0] == w and k[1] == name)
    sw = [cell[(w, "selection_swap", "ACCEPTED")]["directions"].get("to_INHIBITED", 0) for w in ("planted", "null")]
    tv = cell[("planted", "threat_veto_off", "INHIBITED/threat_veto")]
    ca = cell[("planted", "amygdala_clamp_all", "INHIBITED/threat_veto")]
    want += [(iv, "entries in %d of %d (planted) and %d of %d (null) steps" % (
                 step("planted", "region_gate_off"), n_of("planted", "region_gate_off"), step("null", "region_gate_off"),
                 n_of("null", "region_gate_off"))),
             (iv, "(%d and %d of 50 become\n  INHIBITED)" % tuple(sw)),
             (iv, "changes the outcome of %d of %d vetoed\n  decisions" % (tv["flips"], tv["n"])),
             (iv, "the other %d stay INHIBITED" % tv["reason_changes_within_class"]),
             (iv, "(%d of %d; %d to ACCEPTED)" % (ca["flips"], ca["n"], ca["direction_summary"]["to_ACCEPTED"]))]
    if sum(c["seam_effective"] for k, c in cell.items() if k[1] == "elimination_rule_off") != 0:
        bad.append("E7 engine: elimination_rule_off was effective, contradicting docs/INTERVENTIONS.md")
    # E7 intervention acceptance and replay (r3)
    ia = js("experiments/E7_interventions/acceptance_interventions_private_vs_public.json")
    ish = set(ia["output_sha256"].values())
    if not ia["identical"] or len(ish) != 1 or ia["network_attempts"] != 0:
        bad.append("E7 intervention acceptance record is not identical / has network attempts")
    rp = ia["replay"]
    if not (rp["public"]["ok"] and rp["private"]["behaviour_identical"]
            and [h["what"] for h in rp["private"]["header"]] == ["code_sha256"]):
        bad.append("E7 replay acceptance differs from docs/INTERVENTIONS.md section 8")
    nd = sum(len(r["decisions"]) for r in ia["results"].values())
    want += [(iv, "`%s`" % sorted(ish)[0]), (pv, "`%s`" % sorted(ish)[0]), (iv, "`%s`" % rp["recording"]["recording_sha256"]),
             (iv, "`%s`" % rp["public"]["final"]["state_sha256"]),
             (iv, "({:,} observations, {:d} checkpoints".format(rp["recording"]["observations"], rp["recording"]["checkpoints"])),
             (pv, "(%d decisions)" % nd), (cl, "(%d decisions x %d interventions" % (nd, len(ia["interventions"])))]
    # E8 (r8, study AM-0014): published-code reproduction; every quoted number comes from the stored reports
    import importlib.util as _ilu
    e8d = os.path.join("experiments", "E8_memory_port")
    e8, e8o = js(os.path.join(e8d, "report.json")), js(os.path.join(e8d, "ref", "original_report.json"))
    _s = _ilu.spec_from_file_location("_e8_compare", os.path.join(ROOT, e8d, "compare.py"))
    _cmp = _ilu.module_from_spec(_s)
    _s.loader.exec_module(_cmp)
    if _cmp.diff_paths(e8, e8o, ("/item", "/base", "/port")) != []:
        bad.append("E8: the stored report differs from the original outside the allow-list")
    if e8["comparative_result_word"] != e8o["comparative_result_word"] or not e8["comparative_result_word"].startswith("no evidence of improvement"):
        bad.append("E8: result word differs from the docs")
    clo = e8["port"]["closure"]
    if not clo["ok"] or clo["outside_root"] or clo["hash_mismatch"] or clo["forbidden_loaded"]:
        bad.append("E8: the recorded import closure is not public-only")
    e8b = {b["band"]: b for b in e8["bands"]}
    failed = [b for b in e8["bands"] if b["result"] == "FAILED"]
    e8r = read(os.path.join(e8d, "README.md"))
    fl = ", ".join("%s %s" % (b["band"], b["value"]) for b in failed)
    pl8, nu8 = e8["r3_planted_L0"], e8["r4_r5_null_L0"]
    t8 = e8["r6_engagement_table_synthetic"]
    want += [(ex, fl), (cl, fl), (ex, "(thresholds %s)" % ", ".join(str(b["threshold"]) for b in failed)),
             (ex, "%d `degenbrain` modules loaded" % clo["n_modules"]), (cl, "%d `degenbrain` modules loaded" % clo["n_modules"]),
             (ex, "oracle IC %s" % pl8["oracle_ic"]), (ex, "ratio %s of the oracle" % e8b["A4_ratio"]["value"]),
             (cl, "ratio %s of the oracle IC" % e8b["A4_ratio"]["value"]),
             (ex, "(IC %s; band A4_ratio PASS)" % pl8["g"]["unl"]["cf"]["ic"]), (ex, "(IC %s)" % pl8["g"]["unl"]["prod"]["ic"]),
             (ex, "{:,} circuit decisions over {} candidates".format(t8["n_decisions"], t8["n_candidates_with_decisions"])),
             (cl, "({:,} decisions, exactly 0)".format(t8["n_decisions"])),
             (e8r, "oracle IC is %s" % pl8["oracle_ic"]),
             (e8r, "IC(CF) is %s for `unl` (ratio %s)" % (pl8["g"]["unl"]["cf"]["ic"], pl8["g"]["unl"]["ratio_cf_over_oracle"])),
             (e8r, "%s for `def` (ratio %s)" % (pl8["g"]["def"]["cf"]["ic"], pl8["g"]["def"]["ratio_cf_over_oracle"])),
             (e8r, "{:,} circuit decisions over {} candidates; {:,} decisions with no own episodes".format(
                 t8["n_decisions"], t8["n_candidates_with_decisions"], t8["own_zero_decisions"])),
             (e8r, "the mean IC(CF) is %s (`unl`) and %s (`def`)" % (nu8["g"]["unl"]["cf"]["ic"], nu8["g"]["def"]["cf"]["ic"])),
             (e8r, "the IMPROVEMENT rule fires in %s (`unl`) and %s (`def`)" % (nu8["g"]["unl"]["raw_improvement_rate"],
                                                                            nu8["g"]["def"]["raw_improvement_rate"]))]
    for b in e8["bands"]:
        if not isinstance(b["value"], dict):
            if "| %s |" % b["band"] not in e8r:
                bad.append("E8 README: band row %s missing" % b["band"])
            else:
                row = [l for l in e8r.split("\n") if l.startswith("| %s |" % b["band"])][0]
                cells = [c.strip() for c in row.strip("|").split("|")]
                if cells[2] != str(b["value"]) or cells[4] != b["result"]:
                    bad.append("E8 README: band row %s differs from report.json" % b["band"])
    # E9 (r8, study AM-0035): the registered artifact; the exploratory re-run must agree on every S1 gate value
    e9d = os.path.join("experiments", "E9_evaluator_contract")
    v1, x9 = js(os.path.join(e9d, "report_v1_defective_q1q2q3q4.json")), js(os.path.join(e9d, "report.json"))
    e9r = read(os.path.join(e9d, "README.md"))
    g1, gx = v1["gates"], x9["gates"]
    for k in ("fpr_cr1", "fpr_iid"):
        if any(g1[k][f] != gx[k][f] for f in ("rate", "ci_lo", "ci_hi", "denom")):
            bad.append("E9: registered and exploratory S1 %s differ" % k)
    if any(g1["paired_diff"][f] != gx["paired_diff"][f] for f in ("value", "ci_lo", "ci_hi")) or g1["overall_verdict"] != gx["overall_verdict"]:
        bad.append("E9: registered and exploratory S1 paired difference or verdict differ")
    if g1["overall_verdict"] != "CONTRACT_VERIFIED_SIZE_NOT_ESTABLISHED" or g1["strict_size_gate"] or not g1["nominal_compatibility"]:
        bad.append("E9: registered verdict differs from the docs")
    # C37 (strict size): the interval contains 0.05 and its upper bound exceeds it, so the claim is neither supported nor
    # rejected: its status must be Inconclusive in CLAIMS.md, and the summaries must say so
    c37 = [l for l in read("CLAIMS.md").split("\n") if l.startswith("| C37 |")]
    if g1["fpr_cr1"]["ci_lo"] <= 0.05 < g1["fpr_cr1"]["ci_hi"]:
        if len(c37) != 1 or not [c.strip() for c in c37[0].strip().strip("|").split("|")][3].startswith("Inconclusive"):
            bad.append("C37: status must be Inconclusive (0.05 lies inside the registered Wilson interval)")
    else:
        bad.append("E9: registered cluster-robust interval no longer contains 0.05; C37 status must be reviewed")
    if not all(g1["mutant_results"].values()) or any(v1["scenarios"][s]["digest_match_fraction"] != 1.0 for s in v1["scenarios"]):
        bad.append("E9: a mutant or digest result differs from the docs")
    def ci6(d):
        return "%.6f to %.6f" % (d["ci_lo"], d["ci_hi"])
    def rej(s):
        c = v1["scenarios"][s]["cell_counts"]
        return c["both_reject"] + c["cr1_only"], c["both_reject"] + c["iid_only"], v1["scenarios"][s]["n_reps"]
    s3, s6, s2 = rej("S3"), rej("S6"), rej("S2")
    want += [(ex, "naive IID false-positive rate %s (Wilson 95%% CI %s)" % (g1["fpr_iid"]["rate"], ci6(g1["fpr_iid"]))),
             (ex, "cluster-robust %s (Wilson 95%% CI %s)" % (g1["fpr_cr1"]["rate"], ci6(g1["fpr_cr1"]))),
             (ex, "paired difference %s (95%% CI %s)" % (g1["paired_diff"]["value"], ci6(g1["paired_diff"]))),
             (cl, "rejects at %s while the cluster-robust test rejects at %s, paired difference %s" % (
                 g1["fpr_iid"]["rate"], g1["fpr_cr1"]["rate"], g1["paired_diff"]["value"])),
             (cl, "Wilson 95%% CI %s" % ci6(g1["fpr_cr1"])), (ex, g1["strict_size_gate_message"]),
             (rd, "CLAIMS.md C37: Inconclusive"), (ex, "CLAIMS.md C37: Inconclusive"), (e9r, "CLAIMS.md C37: Inconclusive"),
             (ex, "{:,} of {:,} null replicates with unequal".format(s3[0], s3[2])), (ex, "{:,} of {:,} with one dominant".format(s6[0], s6[2])),
             (cl, "S3: {:,} of {:,}; S6: {:,} of {:,}".format(s3[0], s3[2], s6[0], s6[2])),
             (ex, "both evaluators reject in {:,} of {:,}".format(s2[0], s2[2])),
             (e9r, "| %s (%s rejections) | Wilson [%.6f, %.6f] |" % (g1["fpr_cr1"]["rate"], "{:,}".format(rej("S1")[0]), g1["fpr_cr1"]["ci_lo"], g1["fpr_cr1"]["ci_hi"])),
             (e9r, "| %s (%s rejections) | Wilson [%.6f, %.6f] |" % (g1["fpr_iid"]["rate"], "{:,}".format(rej("S1")[1]), g1["fpr_iid"]["ci_lo"], g1["fpr_iid"]["ci_hi"])),
             (e9r, "| %s (IID-only {:,}, CR1-only {:,}) | [%.6f, %.6f] |".format(v1["scenarios"]["S1"]["cell_counts"]["iid_only"], v1["scenarios"]["S1"]["cell_counts"]["cr1_only"]) % (
                 g1["paired_diff"]["value"], g1["paired_diff"]["ci_lo"], g1["paired_diff"]["ci_hi"])),
             (e9r, "rejects in {:,} of {:,} ({})".format(s3[0], s3[2], round(s3[0] / s3[2], 4))),
             (e9r, "naive one in {:,} of {:,} ({})".format(s3[1], s3[2], round(s3[1] / s3[2], 4))),
             (e9r, "they reject in {:,} of {:,} ({}) and {:,} of {:,} ({})".format(s6[0], s6[2], round(s6[0] / s6[2], 4), s6[1], s6[2], round(s6[1] / s6[2], 4))),
             (e9r, "both evaluators reject in {:,} of {:,} replicates ({})".format(s2[0], s2[2], round(s2[0] / s2[2], 4)))]
    # E10 (r9, study AM-0032): registered environment readings; every quoted number comes from the stored report.json
    e10d = os.path.join("experiments", "E10_controlled_environment")
    e10, e10p = js(os.path.join(e10d, "report.json")), js(os.path.join(e10d, "perf.json"))
    e10rep = read(os.path.join(e10d, "REPORT.md"))
    g10 = e10["gates"]
    if g10["G_RETRY_BUDGET"] or not all(g10[k] for k in ("G_SEEDHASH", "G_NEG", "G_SAFETY", "G_DET", "G_COST")):
        bad.append("E10: registered gates differ from the docs (only G_RETRY_BUDGET fails)")
    if "Primary verdict word: RETRY_BUDGET_EXHAUSTED" not in e10rep:
        bad.append("E10: registered verdict word differs from the docs")
    rs, bn, bl, nc = e10["random_search"], e10["best_of_n"], e10["baseline"], e10["negative_control"]
    f10 = lambda v: "{:,}".format(v) if v < 0 else "+{:,}".format(v)
    want += [(ex, "verdict `RETRY_BUDGET_EXHAUSTED`"), (rd, "`RETRY_BUDGET_EXHAUSTED`"), (cl, "`RETRY_BUDGET_EXHAUSTED`"),
             (ex, "generator slots %d and %d of RANDOM_SEARCH and %d of BEST_OF_N" % (tuple(rs["dropped_slots"]) + tuple(bn["dropped_slots"]))),
             (cl, "generator slots %d and %d of random search and %d of Best-of-N" % (tuple(rs["dropped_slots"]) + tuple(bn["dropped_slots"]))),
             (ex, "scored %d/%d and %d/%d distinct genomes" % (rs["n_evaluated"], rs["budget"], bn["n_evaluated"], bn["budget"])),
             (cl, "(%d/%d and %d/%d distinct genomes scored)" % (rs["n_evaluated"], rs["budget"], bn["n_evaluated"], bn["budget"])),
             (ex, "Baseline mean return per episode %s (SEARCH), %s (HELD_OUT) and %s (SHIFTED) ppm" % (
                 f10(bl["search"]["mean_return_ppm"]), f10(bl["held_out"]["mean_return_ppm"]), f10(bl["shifted"]["mean_return_ppm"]))),
             (ex, "blind_sensory %s and blind_memory %s on SEARCH" % (f10(nc["blind_sensory_search_mean_ppm"]), f10(nc["blind_memory_search_mean_ppm"]))),
             (cl, "(blind_sensory %s and blind_memory %s against %s ppm per episode)" % (
                 f10(nc["blind_sensory_search_mean_ppm"]), f10(nc["blind_memory_search_mean_ppm"]), f10(nc["default_search_mean_ppm"]))),
             (rd, "SEARCH mean return %s ppm per episode" % f10(bl["search"]["mean_return_ppm"])),
             (rd, "(%s and %s)" % (f10(nc["blind_sensory_search_mean_ppm"]), f10(nc["blind_memory_search_mean_ppm"]))),
             (ex, "RANDOM_SEARCH winner %s on SEARCH and %s on HELD_OUT; BEST_OF_N winner %s / %s" % (
                 f10(rs["best_search_mean_ppm"]), f10(rs["best_held_out_mean_ppm"]), f10(bn["best_search_mean_ppm"]), f10(bn["best_held_out_mean_ppm"]))),
             (cl, "(%s / %s)" % (f10(rs["best_search_mean_ppm"]), f10(rs["best_held_out_mean_ppm"]))),
             (ex, "cost %.3f ms per episode" % e10p["ms_per_episode"]), (ex, "`%s...`" % e10["seed_set_hash"][:16])]
    if not nc["blind_sensory_search_mean_ppm"] < nc["default_search_mean_ppm"] or not nc["blind_memory_search_mean_ppm"] < nc["default_search_mean_ppm"]:
        bad.append("E10: a negative control does not score worse than the baseline")
    # r10: E12 (AM-0054). Verdict word, the 13 confirm-stage scores at three decimals, the H2/H3b/H4 stage labels and
    # bounds (ERRATA rounding: plain three-decimal rounding of the stored value), and the E13 power/adequacy figures.
    e12 = os.path.join("experiments", "E12_resource_allocation_registered", "results", "registered")
    dec12, c12 = js(os.path.join(e12, "decision.json")), js(os.path.join(e12, "confirm.json"))
    if dec12.get("study_verdict") != "INCOMPLETE" or "verdict INCOMPLETE" not in rd.replace("Official registered study verdict: INCOMPLETE", "verdict INCOMPLETE"):
        bad.append("E12: official verdict differs from the docs")
    sc12 = dict(c12["arm_primary"], **{k: c12["primary"][k] for k in ("A_FIXED_ALL", "B_CHEAP_ONLY", "C_DEFAULT", "C_CACHE_DEFAULT", "D_ENGINE_DEFAULT")})
    for k, v in sc12.items():
        if "%s %.3f" % (k, v) not in ex:
            bad.append("E12: score %s %.3f not quoted in EXPERIMENTS.md" % (k, v))
    f3 = lambda x: ("+" if x >= 0 else "−") + "%.3f" % abs(x)
    for lab, d in (("H2", c12["H2"]), ("H3b", c12["H3b"])):
        want_s = "%s [%s, %s]" % (f3(d["point"]), f3(d["lb95"]), f3(d["ub95"]))
        if want_s not in ex or d["verdict"] not in ex:
            bad.append("E12: %s value or stage label differs from the docs (%s %s)" % (lab, d["verdict"], want_s))
    for lab, d in (("architecture", c12["H4"]["arch"]), ("numeric", c12["H4"]["numeric"])):
        if "%s %s [%s, %s]" % (lab, f3(d["point"]), f3(d["lb95"]), f3(d["ub95"])) not in ex:
            bad.append("E12: H4 %s differs from the docs" % lab)
    if not all(c12["gates"].values()) or "All registered gates G1–G9 held" not in ex:
        bad.append("E12: gates differ from the docs")
    a13 = js(os.path.join("experiments", "E13_economic_perception_exploratory", "data", "ACRA-2-PREREG", "pilot-1", "analysis-declared.json"))
    npt = sorted(v["n_runs_needed_point"] for v in a13["power"].values())
    nub = sorted(v["n_runs_needed_ucb80"] for v in a13["power"].values())
    if a13["power_decision"]["feasibility"] != "NOT_FEASIBLE" or "%d-%d runs per arm at point variance, %d-%d" % (npt[0], npt[-1], nub[0], nub[-1]) not in ex:
        bad.append("E13: power figures differ from the docs")
    econ = a13["adequacy"]["S2_inversion/HARD/TRIAGE"]["ECON"]
    if a13["adequacy_decision"]["environment"] != "UNDETERMINED" or "%.3f [%.3f, %.3f]" % (econ["evi"], econ["ci95"][0], econ["ci95"][1]) not in ex:
        bad.append("E13: adequacy figures differ from the docs")
    e11dg = read(os.path.join("experiments", "E11_architectural_self_improvement", "DIAGNOSIS.md"))
    if "−53,333 ppm" not in e11dg or "5,000 search-family episodes" not in e11dg:
        bad.append("E11 DIAGNOSIS.md: the quoted abstention diagnosis differs from EXPERIMENTS/CLAIMS")
    want += [(ex, "-53,333 ppm"), (cl, "-53,333 ppm"), (ex, "5,000 search-family episodes"), (cl, "5,000 search-family episodes")]
    # E11 (r9, study AM-0041): registered confirm.json / transfer.json; intervals are 5th-95th percentile spans
    e11d = os.path.join("experiments", "E11_architectural_self_improvement")
    c11 = js(os.path.join(e11d, "run", "registered", "search", "confirm.json"))
    t11 = js(os.path.join(e11d, "run", "registered", "search", "transfer.json"))
    e11rd = read(os.path.join(e11d, "README.md"))
    if c11["label"] != "REGISTERED" or t11["label"] != "REGISTERED":
        bad.append("E11: stored confirm/transfer are not the registered outputs")
    if (c11["verdict_H1"], c11["verdict_H2"], c11["verdict_H3"], t11["verdict_H4"], t11["verdict_H4_vs_fixed"]) != (
            "IMPROVEMENT_ON_HELD_OUT", "ARCHITECTURE_CAUSAL", "RECURSIVE_IMPROVEMENT", "TRANSFER_VS_ORIGINAL", "ARCH_TRANSFERS_BETTER"):
        bad.append("E11: registered verdicts differ from the docs")
    if not all(c11["gates"].values()) or len(c11["gates"]) != 9:
        bad.append("E11: the nine evaluator gates do not all pass")
    sf, s3 = c11["scores_final"], lambda v: "%.3f" % v
    def span(d):
        if not d["lb95"] <= d["point"] <= d["ub95"]:
            bad.append("E11: a point estimate lies outside its printed span")
        return "[%s, %s]" % (s3(d["lb95"]), s3(d["ub95"]))
    h1 = c11["H1"]
    want += [(ex, "FINAL primary score: EVO_ARCH %s, EVO_FIXED %s, RANDOM %s, BEST_OF_N %s, original brain %s" % tuple(
                 s3(sf[a]["primary"]) for a in ("EVO_ARCH", "EVO_FIXED", "RANDOM", "BEST_OF_N", "DEFAULT"))),
             (cl, "EVO_ARCH %s against %s, %s, %s and %s" % tuple(s3(sf[a]["primary"]) for a in ("EVO_ARCH", "DEFAULT", "EVO_FIXED", "RANDOM", "BEST_OF_N"))),
             (rd, "EVO_ARCH %s against the original brain %s, fixed architecture %s, random search %s and Best-of-N %s" % tuple(
                 s3(sf[a]["primary"]) for a in ("EVO_ARCH", "DEFAULT", "EVO_FIXED", "RANDOM", "BEST_OF_N"))),
             (rd, "Held-out primary score: %s against %s" % (s3(sf["EVO_ARCH"]["primary"]), s3(sf["DEFAULT"]["primary"]))),
             (ex, "+%s %s, +%s %s, +%s %s and +%s %s against the original brain, EVO_FIXED, RANDOM and BEST_OF_N" % sum(
                 ((s3(h1[x]["point"]), span(h1[x])) for x in ("DEFAULT", "EVO_FIXED", "RANDOM", "BEST_OF_N")), ())),
             (cl, "differences +%s, +%s, +%s and +%s" % tuple(s3(h1[x]["point"]) for x in ("DEFAULT", "EVO_FIXED", "RANDOM", "BEST_OF_N")))]
    if not all(h1[x]["pass"] and "%.3f" % h1[x]["holm_p"] == "0.002" for x in h1):
        bad.append("E11: an H1 comparison differs from 'Holm p 0.002 each'")
    sh, h2 = c11["H1_SHIFT_secondary"], c11["H2"]
    sb = c11["H1_shuffled_control"]
    want += [(ex, "SHIFT (%s against %s; secondary H1-SHIFT +%s %s)" % (s3(sf["EVO_ARCH"]["SHIFT"]), s3(sf["EVO_FIXED"]["SHIFT"]), s3(sh["point"]), span(sh))),
             (cl, "SHIFT %s against %s on FINAL (secondary H1-SHIFT +%s, 5th-95th percentile bootstrap span %s to %s)" % (
                 s3(sf["EVO_ARCH"]["SHIFT"]), s3(sf["EVO_FIXED"]["SHIFT"]), s3(sh["point"]), s3(sh["lb95"]), s3(sh["ub95"]))),
             (ex, "CONF (%s against %s) and MEM (%s against %s)" % (s3(sf["EVO_ARCH"]["CONF"]), s3(sf["EVO_FIXED"]["CONF"]), s3(sf["EVO_ARCH"]["MEM"]), s3(sf["EVO_FIXED"]["MEM"]))),
             (cl, "CONF (%s against %s) and MEM (%s against %s)" % (s3(sf["EVO_ARCH"]["CONF"]), s3(sf["EVO_FIXED"]["CONF"]), s3(sf["EVO_ARCH"]["MEM"]), s3(sf["EVO_FIXED"]["MEM"]))),
             (ex, "costs %s %s and reverting all numerics costs %s %s" % (s3(h2["point"]), span(h2), s3(h2["numeric_reverted"]["point"]), span(h2["numeric_reverted"]))),
             (cl, "by %s (5th-95th percentile bootstrap span %s to %s); reverting all numerics instead costs %s (%s to %s)" % (
                 s3(h2["point"]), s3(h2["lb95"]), s3(h2["ub95"]), s3(h2["numeric_reverted"]["point"]), s3(h2["numeric_reverted"]["lb95"]), s3(h2["numeric_reverted"]["ub95"]))),
             (rd, "reverting the architectural changes costs %s (H2)" % s3(h2["point"])),
             (ex, "EVO_SHUFFLED minus original +%s %s, p %.2f" % (s3(sb["point"]), span(sb), sb["p_one_sided"])),
             (pv, "the stored lower end (`H1_shuffled_control` `lb95` in `confirm.json`) is %.6f" % sb["lb95"])]
    h3 = c11["H3"]
    chains = h3["recursive_chains"]
    want += [(cl, "in %d of 8 E11 lineages" % len(chains)), (ex, "In %d of 8 lineages" % len(chains)), (rd, "in %d of 8 lineages" % len(chains))]
    marg = sorted(d["point"] for d in h3["singles"].values() if d.get("beneficial") and d["point"] < 0.011)
    ms = "%.6f and %.6f" % tuple(marg) if len(marg) == 2 else "?"
    want += [(ex, "(%s against the 0.01 threshold)" % ms), (cl, "marginal links, %s)" % ms.replace(" and ", " and "))]
    h4 = t11["H4"]
    st = t11["scores_shifted"]
    s4 = lambda v: "%.4f" % v     # H4 is quoted at four decimals (three-decimal rounding: 0.050 / 0.016; PROVENANCE r9)
    want += [(ex, "EVO_ARCH %s against %s for the original brain (+%s %s, Holm p %s" % (
                 s3(st["EVO_ARCH"]["primary"]), s3(st["DEFAULT"]["primary"]), s4(h4["DEFAULT"]["point"]), span(h4["DEFAULT"]), s4(h4["DEFAULT"]["holm_p"]))),
             (ex, "%s for fixed architecture (+%s %s, Holm p %s" % (s3(st["EVO_FIXED"]["primary"]), s4(h4["EVO_FIXED"]["point"]), span(h4["EVO_FIXED"]), s4(h4["EVO_FIXED"]["holm_p"]))),
             (cl, "EVO_ARCH scores %s against %s for the original brain (+%s, Holm p %s) and %s for fixed architecture (+%s, Holm p %s)" % (
                 s3(st["EVO_ARCH"]["primary"]), s3(st["DEFAULT"]["primary"]), s4(h4["DEFAULT"]["point"]), s4(h4["DEFAULT"]["holm_p"]),
                 s3(st["EVO_FIXED"]["primary"]), s4(h4["EVO_FIXED"]["point"]), s4(h4["EVO_FIXED"]["holm_p"]))),
             (ex, "(CONF %s against %s)" % (s3(st["EVO_ARCH"]["CONF"]), s3(st["DEFAULT"]["CONF"]))), (cl, "(CONF %s against %s)" % (s3(st["EVO_ARCH"]["CONF"]), s3(st["DEFAULT"]["CONF"]))),
             (ex, "MEM (%s against %s)" % (s3(st["EVO_ARCH"]["MEM"]), s3(st["DEFAULT"]["MEM"]))), (cl, "MEM (%s against %s)" % (s3(st["EVO_ARCH"]["MEM"]), s3(st["DEFAULT"]["MEM"]))),
             (rd, "transfer +%s on a shifted family (H4)" % s4(h4["DEFAULT"]["point"]))]
    # narrow headline: identical in the README, EXPERIMENTS and the reviewed E11 README; interval labels; H3 and C47 statuses
    head = ("Under a frozen protocol on the author-designed synthetic CF2 task, a fixed external evolutionary optimiser "
            "selected and composed human-written module genes and topology edits. Its champions improved held-out primary "
            "score over the original and equal-evaluation-budget fixed-architecture, random and one-step controls.")
    for doc, name in ((rd, "README.md"), (ex, "EXPERIMENTS.md"), (e11rd.replace("\n", " "), "E11 README.md")):
        if head not in doc:
            bad.append("%s: the E11 headline differs from the approved wording" % name)
    e11x = ex.split("## E11 ", 1)[1].split("\n## ", 1)[0] if "## E11 " in ex else ""
    if "5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound)" not in e11x or "95% CI" in e11x or "Wilson" in e11x:
        bad.append("E11 (EXPERIMENTS.md): intervals must be labelled as 5th-95th percentile bootstrap spans")
    crow = {l.split("|")[1].strip(): [c.strip() for c in l.strip().strip("|").split("|")] for l in read("CLAIMS.md").split("\n") if re.match(r"\| C\d+ \|", l)}
    for cid in ("C42", "C43", "C48"):
        if cid not in crow or "5th-95th percentile" not in crow[cid][1] + crow[cid][3] or "95% CI" in crow[cid][1]:
            bad.append("%s: E11 intervals must be labelled as 5th-95th percentile bootstrap spans" % cid)
    if "C44" not in crow or "accumulation" not in crow["C44"][3] or "not compounding" not in crow["C44"][3]:
        bad.append("C44: H3 must be stated as accumulation, not compounding")
    if "C45" not in crow or not crow["C45"][3].startswith("Not claimed"):
        bad.append("C45: compounding / self-diagnosis must be Not claimed")
    if "C47" not in crow or not crow["C47"][3].startswith("Negative/Limitation"):
        bad.append("C47: the safety-admission limitation must have status Negative/Limitation")
    want += [(ex, "4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat 750,000 below veto 800,000)"),
             (cl, "4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat 750,000 below veto 800,000)")]
    if "4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat\n  750,000 < veto 800,000)" not in read(os.path.join(e11d, "REPORT.md")):
        bad.append("E11 REPORT.md: the safety limitation numbers differ from CLAIMS C47")
    # salts: the published file matches the commitments of cf2/sealed.py and PREREG section 10 (constants read as text)
    sealed_src = read(os.path.join(e11d, "cf2", "sealed.py"))
    com = dict(re.findall(r'"(FINAL|ABL|SHIFTED)": "([0-9a-f]{64})"', sealed_src.split("COMMITMENTS =", 1)[1].split("}", 1)[0]))
    salts = js(os.path.join(e11d, "seal-salts.json"))
    pre10 = read(os.path.join(e11d, "PREREG.md")).split("## 10.", 1)[1]
    if sorted(com) != ["ABL", "FINAL", "SHIFTED"] or sorted(salts) != sorted(com) or any(
            hashlib.sha256(salts[k].encode()).hexdigest() != com[k] or com[k] not in pre10 for k in com):
        bad.append("E11: seal-salts.json does not match the pre-registered commitments")
    for doc, s in want:
        if s not in doc:
            bad.append("number %r not found where expected" % s)
    # r10.1: every string checked in README.md, and the E11 headline there, must occur exactly once as a whole token
    # sequence, so that a repeated claim cannot hide an edited copy and a number cannot be extended (0/50 -> 10/50)
    for s in sorted({s for doc, s in want if doc is rd} | {head}):
        n = occurrences(rd, s)
        if n != 1:
            bad.append("README.md: checked string %r occurs %d times as a whole token sequence; it must occur exactly once" % (s, n))
    return bad


if __name__ == "__main__":
    b = problems()
    for x in b:
        print("PROBLEM: " + x)
    print("claim check: %s" % ("FAIL" if b else "OK"))
    sys.exit(1 if b else 0)
