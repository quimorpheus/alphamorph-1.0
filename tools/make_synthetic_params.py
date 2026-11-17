#!/usr/bin/env python3
"""Writes the SYNTHETIC execution-cost parameters used by the lab's default cost model (docs/execmodel-params.json) and its load-binned latency
table (degenbrain/lab/latency_load_calib.json). Deterministic, round numbers, NOT fitted on any real trade. usage: python tools/make_synthetic_params.py [--check]

The lab needs some gas and latency assumption to price a simulated fill; these are placeholders with plausible magnitude so that the synthetic
controls (E2) exercise the cost path. They carry no information about any real execution and must not be used to estimate real costs."""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ENTRY_S = [3, 4, 5, 5, 6, 6, 7, 7, 7, 8, 8, 8, 9, 9, 10, 10, 11, 12]
EXIT_S = [3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 11]
PARAMS = {
    "schema": "execmodel-params/1",
    "provenance": {"synthetic": True, "generator": "tools/make_synthetic_params.py",
                   "note": "Placeholder values. NOT fitted on real trades; carries no information about any real execution."},
    "curve": {"q0_wei": 1680000000000000000, "t0": 1000000000000000000000000000, "maths": "chain_buy/chain_sell (fee+tax separate floors)"},
    "gas_model": {"units": {"approve": 50000, "buy": 100000, "sell": 80000}, "price_wei": 20000000, "approve_per_trip": 1.0,
                  "fit": "synthetic round numbers"},
    "latency_model": {"entry_s": {"samples": ENTRY_S}, "exit_s": {"samples": EXIT_S},
                      "entry_blocks": {"samples": [30, 40, 50, 60, 70, 80, 90, 100]}, "exit_blocks": {"samples": [30, 40, 50, 60, 70, 80, 90, 100]},
                      "landing_state": "reserves at the START of the landing block (state_end_of(block-1))"},
    "paper_reference": {"gas_micro_per_fill": 10, "risk_fee_bps_flat": 200},
}
# load-binned table: (load over the preceding 600 blocks, latency in seconds). The latencies are exactly the entry/exit samples above, assigned in
# increasing order to increasing load, so low load -> low latency by construction and the pooled ECDF equals the unbinned one.
def _pairs(samples, lo, hi):
    n = len(samples)
    return [[lo + (hi - lo) * i // (n - 1), x] for i, x in enumerate(sorted(samples))]


CALIB = {"schema": "lab.latency_load_calib/1", "covariate": "synthetic: load over the 600 blocks before the decision",
         "provenance": {"synthetic": True, "generator": "tools/make_synthetic_params.py"},
         "entry": _pairs(ENTRY_S, 3, 120), "exit": _pairs(EXIT_S, 3, 120)}


def render(d):
    return json.dumps(d, indent=1, sort_keys=True) + "\n"


def main(check):
    targets = {os.path.join(ROOT, "docs", "execmodel-params.json"): render(PARAMS), os.path.join(ROOT, "degenbrain", "lab", "latency_load_calib.json"): render(CALIB)}
    ok = True
    for p, text in targets.items():
        if check:
            with open(p) as f:
                same = f.read() == text
            print("%s: %s" % (os.path.relpath(p, ROOT), "up to date" if same else "DIFFERS from the generator"))
            ok = ok and same
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
