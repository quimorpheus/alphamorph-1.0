#!/usr/bin/env python3
"""E7: single-observation counterfactual interventions on the E6 planted world (R3 DRAFT).

For a small, pre-registered set of decisions of the E6 'planted' arm (selection rules in PICKS, applied to the baseline
traces in chain order), every single-mechanism intervention of degenbrain.braincore.intervene.INTERVENTIONS is applied to
the SAME observation from the SAME engine state, and the verdicts and trace diffs are recorded.

usage: python experiments/E7_interventions/run_e7.py            # print the summary table
       python experiments/E7_interventions/run_e7.py --write    # rewrite expected_e7.json and sample_interventions.txt
       python experiments/E7_interventions/run_e7.py --check    # recompute and compare with the stored files
Synthetic data only (label SYNTHETIC_TEST). Not evidence of profitability. Standard library only, offline.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from degenbrain.braincore import intervene as IV  # noqa: E402
from degenbrain.braincore import trace as TR  # noqa: E402
from degenbrain.store import canon, sha  # noqa: E402

EXPECTED = os.path.join(HERE, "expected_e7.json")
SAMPLES = os.path.join(HERE, "sample_interventions.txt")


def _margin_gap(t):
    g = t["go_nogo"]
    return g["required_margin_ppm"] - g["margin_ppm"]


# name -> (description, predicate over (trace, hidden type), optional sort key; first match in chain order otherwise)
PICKS = (
    ("rug_threat_veto", "first c0 decision INHIBITED by threat_veto on a 'rug' token",
     lambda t, ty: t["candidate"] == "c0" and TR.base_reason(t["reason"]) == "threat_veto" and ty == "rug", None),
    ("rug_risk_veto", "first c0 decision INHIBITED by risk_veto on a 'rug' token (vote path)",
     lambda t, ty: t["candidate"] == "c0" and TR.base_reason(t["reason"]) == "risk_veto" and ty == "rug", None),
    ("hot_accepted", "first c0 decision ACCEPTED on a 'hot' token",
     lambda t, ty: t["candidate"] == "c0" and t["outcome"] == "ACCEPTED" and ty == "hot", None),
    ("borderline_nogo", "c0 decision on a 'hot' token INHIBITED by the Go/No-Go rule with the smallest shortfall of "
                        "the margin below the required margin (ties: lowest seq)",
     lambda t, ty: (t["candidate"] == "c0" and TR.base_reason(t["reason"]) == "nogo" and ty == "hot"
                    and _margin_gap(t) > 0), lambda t: (_margin_gap(t), t["seq"])),
    ("acc_conflict", "first c0 decision INHIBITED by acc_conflict",
     lambda t, ty: t["candidate"] == "c0" and TR.base_reason(t["reason"]) == "acc_conflict", None),
    ("evolved_accepted", "first ACCEPTED decision of an evolved candidate (not c0)",
     lambda t, ty: t["candidate"] != "c0" and t["outcome"] == "ACCEPTED", None),
)


def pick(traces, truth):
    out = []
    for name, desc, pred, key in PICKS:
        hits = [t for t in traces if pred(t, truth[t["token"]])]
        if not hits:
            out.append((name, desc, None))
            continue
        out.append((name, desc, min(hits, key=key) if key else hits[0]))
    return out


def _slim(arm):
    return {k: arm[k] for k in ("intervention", "applied", "verdict", "applicable", "differs", "outcome_changed", "gate_changed",
                                "first_changed_stage", "changed_stages", "other_decisions_unchanged")} | {
        "changed_fields": [d["field"] for d in arm["changed_fields"]], "why": arm["why"] if arm["differs"] else None}


def run():
    obs, truth = IV.world()
    base = IV.baseline(obs)
    res = {"experiment": "E7_interventions", "label": "SYNTHETIC_TEST",
           "scope": ("Mechanism-level counterfactuals on single decisions of one synthetic world. Not evidence of "
                     "profitability; says nothing about real markets."),
           "world": {"name": "planted", "seed": 1, "n_tokens": 160, "fee_bps": 25, "tax_bps": 0,
                     "observations": len(obs), "obs_sha256": sha(canon(obs)), "baseline_chain_head": base["head"],
                     "baseline_decisions": len(base["traces"])},
           "interventions": [iv.describe() for iv in IV.INTERVENTIONS], "decisions": {}}
    texts = []
    for name, desc, t in pick(base["traces"], truth):
        if t is None:
            res["decisions"][name] = {"rule": desc, "found": False}
            continue
        cf = IV.counterfactual(obs, t["seq"], base=base)
        res["decisions"][name] = {"rule": desc, "found": True, "seq": cf["seq"], "candidate": cf["candidate"],
                                  "token": cf["token"], "hidden_type": truth[cf["token"]], "obs": cf["obs"],
                                  "obs_index": cf["obs_index"], "snapshot_digest": cf["snapshot_digest"],
                                  "baseline": cf["baseline"], "arms": [_slim(a) for a in cf["arms"]]}
        texts.append("### %s: %s (hidden token type: %s)\n%s" % (name, desc, truth[cf["token"]], IV.render(cf)))
    table = {}
    for name, d in res["decisions"].items():
        if d.get("found"):
            table[name] = {a["intervention"]["name"]: ("%s/%s" % (a["verdict"]["outcome"], TR.base_reason(
                a["verdict"]["reason"]) or "go")) if a["differs"] else "=" if a["applicable"] else "n/a"
                for a in d["arms"]}
    res["table"] = table
    res["changed_counts"] = {name: sum(1 for v in row.values() if v not in ("=", "n/a")) for name, row in table.items()}
    return res, "\n\n".join(texts) + "\n"


def _dump(res):
    return json.dumps(res, indent=1, sort_keys=True) + "\n"


def print_table(res):
    names = [iv["name"] for iv in res["interventions"]]
    print("%-18s %s" % ("decision", "baseline"))
    for dname, d in res["decisions"].items():
        if not d.get("found"):
            print("%-18s (no decision matches the rule)" % dname)
            continue
        print("%-18s seq %d %s %s/%s" % (dname, d["seq"], d["candidate"], d["baseline"]["outcome"],
                                         TR.base_reason(d["baseline"]["reason"]) or "go"))
        for n in names:
            print("    %-20s %s" % (n, res["table"][dname][n]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    res, text = run()
    if a.write:
        with open(EXPECTED, "w") as f:
            f.write(_dump(res))
        with open(SAMPLES, "w") as f:
            f.write(text)
    if a.check:
        with open(EXPECTED) as f:
            exp = f.read()
        with open(SAMPLES) as f:
            smp = f.read()
        ok = exp == _dump(res) and smp == text
        print("E7 check: %s" % ("OK (expected_e7.json and sample_interventions.txt reproduced)" if ok else "MISMATCH"))
        return 0 if ok else 1
    print_table(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
