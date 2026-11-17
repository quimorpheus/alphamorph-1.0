#!/usr/bin/env python3
"""Checks that CLAIMS.md is consistent with the repository: (1) every claim row has a known status; (2) every backticked path or test name in its evidence
column exists; (3) 'Supported' and 'Negative' rows cite an experiment (E0-E3) or a test; (4) 'Attributed' rows say they are not reproducible;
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
        if st in ("Supported", "Negative") and not re.search(r"\bE[0-3]\b|tests/|tools/", ev):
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
