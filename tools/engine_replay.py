#!/usr/bin/env python3
"""Record a full run of the exported engine and replay it with mismatch detection (R3).

usage:
  python tools/engine_replay.py record --world planted --seed 1 [--n-tokens 160 --fee-bps 25 --tax-bps 0]
                                       --log LOG.json --out RECORDING.json [--every 500] [--engine-seed N]
  python tools/engine_replay.py replay RECORDING.json --log LOG.json [--engine-seed N] [--json]

A recording is (observation log hash and per-observation hashes, engine seed, configuration hash, code hash) plus the
engine's hashes per observation and at fixed checkpoints (degenbrain/braincore/engine_replay.py). `replay` re-runs the
engine on LOG.json and reports the first divergent observation and which hash diverged; exit status 0 only when the
replay is identical. Synthetic data only, offline, standard library only. See docs/INTERVENTIONS.md section 8.
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
from degenbrain.braincore import engine_replay as RP  # noqa: E402
from degenbrain.braincore import feed  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--world", default="planted", choices=("planted", "null"))
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--n-tokens", type=int, default=160)
    r.add_argument("--fee-bps", type=int, default=25)
    r.add_argument("--tax-bps", type=int, default=0)
    r.add_argument("--every", type=int, default=RP.CHECKPOINT_EVERY)
    r.add_argument("--engine-seed", type=int)
    r.add_argument("--log", required=True)
    r.add_argument("--out", required=True)
    p = sub.add_parser("replay")
    p.add_argument("recording")
    p.add_argument("--log", required=True)
    p.add_argument("--engine-seed", type=int)
    p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    T = RP.EI.Tree()
    over = {"seed": a.engine_seed} if a.engine_seed is not None else None
    if a.cmd == "record":
        obs, _truth = feed.make_world(a.world, a.seed, n_tokens=a.n_tokens, fee_bps=a.fee_bps, tax_bps=a.tax_bps)
        obs = [dict(o) for o in obs]
        rec = RP.record(T, obs, overrides=over, every=a.every,
                        source={"world": a.world, "seed": a.seed, "n_tokens": a.n_tokens, "fee_bps": a.fee_bps,
                                "tax_bps": a.tax_bps})
        with open(a.log, "w") as f:
            json.dump(obs, f, sort_keys=True, separators=(",", ":"))
        with open(a.out, "w") as f:
            json.dump(rec, f, sort_keys=True, separators=(",", ":"))
        print("recorded %d observations, engine seed %s, config %s..., code %s..., final state %s..." % (
            rec["log"]["n"], rec["seed"], rec["config"]["sha256"][:16], rec["code"]["sha256"][:16],
            rec["final"]["state_sha256"][:16]))
        return 0
    with open(a.recording) as f:
        rec = json.load(f)
    with open(a.log) as f:
        obs = json.load(f)
    rep = RP.replay(T, rec, obs, overrides=over)
    if a.json:
        print(json.dumps(rep, indent=1, sort_keys=True))
    else:
        print("replay: %s" % ("IDENTICAL" if rep["ok"] else "MISMATCH"))
        for h in rep["header"]:
            print("  header %s differs: recorded %s, replay %s" % (h["what"], h["recorded"], h["replay"]))
        for k in ("first_input_divergence", "first_state_divergence", "first_checkpoint_divergence"):
            if rep[k]:
                print("  %s: %s" % (k, rep[k]))
        if rep["checkpoints_missing"]:
            print("  checkpoints never reached: %s" % rep["checkpoints_missing"])
        print("  checkpoints compared: %d; behaviour identical: %s" % (rep["checkpoints_compared"],
                                                                    rep["behaviour_identical"]))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
