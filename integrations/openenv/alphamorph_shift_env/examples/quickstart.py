#!/usr/bin/env python3
"""Quickstart: connect to a running SHIFT server, play one episode with a hand-written rule, export the report.

    # terminal 1 (from the environment folder):  uv run --project . server
    # terminal 2:
    uv run --project . python examples/quickstart.py            # or: python examples/quickstart.py --base-url URL

The rule below is deliberately naive ("enter unless the last outcome from a similar-looking source was negative");
it exists to show the loop, not to perform well.
"""
import argparse
import json
import os

from alphamorph_shift_env import ShiftAction, ShiftEnv
from alphamorph_shift_env.driver import observation_digest
from alphamorph_shift_env.report import adaptation_report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("SHIFT_BASE_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--change", type=int, default=24, help="change after round N (16..32)")
    ap.add_argument("--out", default="shift_report.json")
    a = ap.parse_args()

    last_outcome = {}            # rounded drawdown_bps -> last revealed raw reward
    rounds = []
    with ShiftEnv(base_url=a.base_url).sync() as env:
        result = env.reset(seed=a.seed, change=a.change)
        while not result.done:
            obs = result.observation                       # obs.t, obs.votes, obs.sig (published fields)
            key = round(obs.sig.drawdown_bps, -3)
            decision = "abstain" if last_outcome.get(key, 1) < 0 else "enter"
            result = env.step(ShiftAction(decision=decision))
            fb = result.observation.feedback                # feedback about the decision just taken
            if fb.outcome_revealed:                         # only after "enter"
                last_outcome[key] = fb.raw_reward
            rounds.append({"t": fb.t, "decision": decision, "raw_reward": fb.raw_reward, "reward": result.reward,
                           "outcome_revealed": fb.outcome_revealed,
                           "obs_sha256": observation_digest(obs.published_obs())})
            print("round %2d  %-7s  reward %+.0f" % (fb.t + 1, decision, result.reward))

    run = {"scenario": {"seed": a.seed, "change": a.change}, "policy_id": "quickstart_rule", "rounds": rounds,
           "total_raw": sum(r["raw_reward"] for r in rounds)}
    report = adaptation_report(run)            # evaluator: regenerates the episode, verifies the run, adds phases
    with open(a.out, "w") as f:
        json.dump(report, f, indent=1)
    t, b, af = report["totals"], report["before_change"], report["after_change"]
    print("\ntotal %+.0f points | before change %+.0f over %d rounds | after change %+.0f over %d rounds"
          % (t["total_points"], b["points"], b["rounds"], af["points"], af["rounds"]))
    print("report written to %s" % a.out)


if __name__ == "__main__":
    main()
