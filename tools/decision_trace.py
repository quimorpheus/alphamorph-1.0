#!/usr/bin/env python3
"""Decision trace tool: explain any decision of an E6 synthetic run in plain text (or JSON).

Re-runs the deterministic E6 decision stage for one arm (same code and inputs as experiments/E6_brain_core/run_e6.py),
re-evaluates every recorded decision with the pure circuit engine, checks the re-evaluation against the hash chain,
and prints for the selected decisions: which signals fired, what memory was retrieved, which inhibitory / conflict /
threat terms applied, the go/no-go margin, and why the decision was ACCEPTED, INHIBITED or REJECTED.

usage: python tools/decision_trace.py [--arm planted|null|planted_fee200] [--seq N] [--candidate c0] [--token 0x..]
                                      [--outcome ACCEPTED|INHIBITED|REJECTED] [--reason threat_veto] [--limit 5]
                                      [--json] [--summary]
Synthetic data only (label SYNTHETIC_TEST). Standard library only, offline."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
from degenbrain.braincore import experiment as X  # noqa: E402
from degenbrain.braincore import trace as TR  # noqa: E402


def select(traces, seq=None, candidate=None, token=None, outcome=None, reason=None):
    out = []
    for t in traces:
        if seq is not None and t["seq"] != seq:
            continue
        if candidate is not None and t["candidate"] != candidate:
            continue
        if token is not None and t["token"] != token.lower():
            continue
        if outcome is not None and t["outcome"] != outcome:
            continue
        if reason is not None and TR.base_reason(t["reason"]) != reason:
            continue
        out.append(t)
    return out


def main(argv=None):
    arms = {a: (w, s, f, x) for a, w, s, f, x in X.ARMS}
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--arm", default="planted", choices=sorted(arms))
    ap.add_argument("--seq", type=int)
    ap.add_argument("--candidate")
    ap.add_argument("--token")
    ap.add_argument("--outcome", choices=TR.OUTCOMES)
    ap.add_argument("--reason")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--summary", action="store_true", help="print outcome counts per candidate instead of traces")
    a = ap.parse_args(argv)
    w, s, f, x = arms[a.arm]
    run = X.decision_stage(w, s, X.N_TOKENS, f, x, record=True)
    traces = TR.build_traces(run["layer"], run["recorder"])
    if a.summary:
        counts = {}
        for t in traces:
            c = counts.setdefault(t["candidate"], {o: 0 for o in TR.OUTCOMES})
            c[t["outcome"]] += 1
        print(json.dumps({"arm": a.arm, "decisions": len(traces), "chain_head": run["layer"].circuit_hash(),
                          "outcomes": counts}, indent=1, sort_keys=True))
        return 0
    hits = select(traces, a.seq, a.candidate, a.token, a.outcome, a.reason)
    if not hits:
        print("no decision matches (arm %s, %d decisions in total)" % (a.arm, len(traces)), file=sys.stderr)
        return 1
    hits = hits[:max(1, a.limit)]
    if a.json:
        print(json.dumps(hits, indent=1, sort_keys=True))
    else:
        print("\n\n".join(TR.render(t) for t in hits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
