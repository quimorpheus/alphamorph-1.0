#!/usr/bin/env python3
"""Checks that CLAIMS.md is consistent with the repository: (1) every claim row has a known status; (2) every backticked path or test name in its evidence
column exists; (3) 'Supported' and 'Negative' rows cite an experiment (E0-E5) or a test; (4) 'Attributed' rows say they are not reproducible;
(5) numbers quoted in EXPERIMENTS.md / README.md equal the stored experiment outputs. Exit 0 when everything holds. usage: python tools/claim_check.py"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
STATUS = ("Supported", "Negative", "Attributed", "Not claimed", "Not published")


def read(p):
    with open(os.path.join(ROOT, p)) as f:
        return f.read()


def js(p):
    with open(os.path.join(ROOT, p)) as f:
        return json.load(f)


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
                if not os.path.exists(os.path.join(ROOT, path)) and "private" not in ev:
                    bad.append("%s: evidence path missing: %s" % (cid, path))
        if st in ("Supported", "Negative") and not re.search(r"\bE[0-5]\b|tests/|tools/", ev):
            bad.append("%s: %s claim without an experiment, test or tool reference" % (cid, st))
        if st == "Attributed" and "not reproducible" not in status.lower() + claim.lower() + ev.lower():
            bad.append("%s: attributed claim must say it is not reproducible here" % cid)
    # numbers
    e0, e1, e3 = js("experiments/E0_ledger/expected_e0.json"), js("experiments/E1_phantom_close/expected_e1.json"), js("experiments/E3_benchmark_results/expected_e3.json")
    e2 = js("experiments/E2_lab_selfcheck/expected_e2_seed1.json")
    ex, rd = read("EXPERIMENTS.md"), read("README.md")
    leg, v1 = e1["close_on_phantom_state"]["legacy_v0_quote_floor_none"], e1["close_on_phantom_state"]["quality_v1_quote_floor_set"]
    want = [(ex, e0["head"][:16]), (ex, "{:,}".format(leg["sell_quote_micro"])), (ex, "+{:,}".format(leg["pnl_micro"])), (ex, "{:,}".format(leg["cost_micro"])),
            (ex, "{:,}".format(v1["pnl_micro"])), (ex, "{:,}".format(e1["close_on_last_valid_state"]["pnl_micro"])), (rd, "{:,}".format(leg["pnl_micro"])),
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
    for doc, s in want:
        if s not in doc:
            bad.append("number %r not found where expected" % s)
    return bad


if __name__ == "__main__":
    b = problems()
    for x in b:
        print("PROBLEM: " + x)
    print("claim check: %s" % ("FAIL" if b else "OK"))
    sys.exit(1 if b else 0)
