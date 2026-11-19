#!/usr/bin/env python3
"""Counterfactual intervention tool: evaluate ONE recorded decision again, from the same engine state, with exactly one
internal mechanism changed at a time, and show which mechanism changes the outcome (R3).

usage: python tools/intervene.py --seq 257                       # a decision of the E6 planted arm, all interventions
       python tools/intervene.py --pick borderline_nogo          # one of the E7 pre-registered decisions
       python tools/intervene.py --seq 831 -i threat_veto_off -i memory_ablate [--json]
       python tools/intervene.py --list                          # interventions and their code seams
       options: --world planted|null --seed 1 --n-tokens 160 --fee-bps 25 --tax-bps 0  (default: the E6 planted arm)
ENGINE MODE (the exported brain.Engine with the null model port and shadow circuits; see docs/INTERVENTIONS.md 6):
       python tools/intervene.py --engine --list
       python tools/intervene.py --engine --stratum INHIBITED/nogo [--index 0]   # a decision of that baseline stratum
       python tools/intervene.py --engine --seq 984 [-i nogo_gate_off ...] [--json] [--full-traces]
       (--seq numbers are the circuit chain sequence numbers of the engine run, not of the E6 fixture run)
Find decisions with tools/decision_trace.py (its --seq numbers are the same). Synthetic data only, offline,
standard library only. See docs/INTERVENTIONS.md.
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
from degenbrain.braincore import intervene as IV  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--seq", type=int)
    ap.add_argument("--pick")
    ap.add_argument("-i", "--intervention", action="append")
    ap.add_argument("--world", default="planted", choices=("planted", "null"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n-tokens", type=int, default=160)
    ap.add_argument("--fee-bps", type=int, default=25)
    ap.add_argument("--tax-bps", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fields", type=int, default=8, help="changed fields shown per intervention (text output)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--engine", action="store_true", help="drive the exported brain.Engine (engine mode)")
    ap.add_argument("--stratum", help="engine mode: pick a decision of this baseline stratum")
    ap.add_argument("--index", type=int, default=0, help="engine mode: which decision of --stratum (chain order)")
    ap.add_argument("--full-traces", action="store_true", help="engine mode: print the full trace of changed arms")
    a = ap.parse_args(argv)
    if a.engine:
        return engine_main(a)
    if a.list:
        for iv in IV.INTERVENTIONS:
            print("%-20s %-40s %s" % (iv.name, iv.mechanism, iv.seam))
        return 0
    ivs = IV.INTERVENTIONS
    if a.intervention:
        unknown = [n for n in a.intervention if n not in IV.BY_NAME]
        if unknown:
            print("unknown intervention(s): %s (see --list)" % ", ".join(unknown), file=sys.stderr)
            return 2
        ivs = tuple(IV.BY_NAME[n] for n in a.intervention)
    obs, truth = IV.world(a.world, a.seed, a.n_tokens, a.fee_bps, a.tax_bps)
    base = IV.baseline(obs)
    seq = a.seq
    if a.pick:
        import importlib.util
        spec = importlib.util.spec_from_file_location("run_e7", os.path.join(ROOT, "experiments", "E7_interventions",
                                                                              "run_e7.py"))
        run_e7 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_e7)
        hit = {n: t for n, _d, t in run_e7.pick(base["traces"], truth)}.get(a.pick)
        if hit is None:
            print("no decision for pick %r" % a.pick, file=sys.stderr)
            return 1
        seq = hit["seq"]
    if seq is None or seq not in base["step_of_seq"]:
        print("give --seq (a decision record of this run; %d decisions) or --pick" % len(base["traces"]),
              file=sys.stderr)
        return 1
    cf = IV.counterfactual(obs, seq, ivs, base=base)
    cf["hidden_type"] = truth[cf["token"]]
    if a.json:
        print(json.dumps(cf, indent=1, sort_keys=True))
    else:
        print("hidden token type (synthetic ground truth, not seen by the circuit): %s" % cf["hidden_type"])
        print(IV.render(cf, a.fields))
    return 0


def engine_main(a):
    from degenbrain.braincore import engine_intervene as EI
    if a.list:
        for iv in EI.INTERVENTIONS:
            print("%-26s %-11s entry %-18s %s\n%28s%s" % (iv.name, iv.scope, iv.entry, iv.mechanism, "", iv.seam))
        print("\nno clean seam:")
        for m, why in EI.NO_SEAM:
            print("  %s: %s" % (m, why))
        return 0
    ivs = EI.INTERVENTIONS
    if a.intervention:
        unknown = [n for n in a.intervention if n not in EI.BY_NAME]
        if unknown:
            print("unknown intervention(s): %s (see --engine --list)" % ", ".join(unknown), file=sys.stderr)
            return 2
        ivs = tuple(EI.BY_NAME[n] for n in a.intervention)
    T = EI.Tree()
    obs, truth = IV.world(a.world, a.seed, a.n_tokens, a.fee_bps, a.tax_bps)
    base = EI.baseline(T, obs)
    if a.seq is not None:
        pick = next((t for t in base["traces"] if t["seq"] == a.seq), None)
    elif a.stratum:
        pool = [t for t in base["traces"] if EI.stratum_of(t, T) == a.stratum]
        pick = pool[a.index] if 0 <= a.index < len(pool) else None
    else:
        pick = None
    if pick is None:
        print("give --seq (a decision of this engine run; %d decisions) or --stratum [--index]"
              % len(base["traces"]), file=sys.stderr)
        return 1
    cf = EI.counterfactuals(T, obs, [pick], ivs, base=base)["decisions"][0]
    if a.json:
        print(json.dumps(dict(cf, hidden_type=truth[pick["token"]]), indent=1, sort_keys=True))
    else:
        print("hidden token type (synthetic ground truth, not seen by the engine): %s" % truth[pick["token"]])
        print(EI.render(T, cf, a.fields, a.full_traces))
    return 0


if __name__ == "__main__":
    sys.exit(main())
