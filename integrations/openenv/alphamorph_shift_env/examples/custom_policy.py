#!/usr/bin/env python3
"""Custom-agent example: write your own policy, run it through the OpenEnv client on several scenarios, export the
adaptation reports and compare it with the published reference policies on the same scenarios.

    # terminal 1 (from the environment folder):  uv run --project . server
    # terminal 2:
    uv run --project . python examples/custom_policy.py --out-dir results/

A policy is any object with three methods (the published AlphaMorph E11 policy interface):
    reset(scenario, params)  -> called at the start of each episode (params = the public generative law)
    act(obs) -> "enter" | "abstain"   obs = {"t": int, "votes": {...}, "sig": {...}}
    feedback(obs, reward)    -> called only after "enter", with the realised integer reward (+100000 or -100000)
Replace RecencyPolicy with your own agent (an RL learner, a heuristic, an LLM call, ...).
"""
import argparse
import json
import os

from alphamorph_shift_env import ShiftEnv
from alphamorph_shift_env.compare import compare, to_markdown
from alphamorph_shift_env.policies import REFERENCE_POLICIES, make_policy
from alphamorph_shift_env.scenario import Scenario


class RecencyPolicy:
    """Illustrative custom agent; not from AlphaMorph's research and not tuned.

    It recognises recurring sources by nearest neighbour on the three signal fields that carry a source's identity in
    the published task (unique_traders, drawdown_bps, grad_progress_bps; see cf2/tasks.py), keeps a recency-weighted
    value per source (constant step size, so recent outcomes dominate), enters sources whose value is >= 0 and
    re-tries a source it has been avoiding every `retry_every`-th time it is seen (conditions may have changed).
    """
    name = "recency_example"

    def __init__(self, step_size=0.5, retry_every=4, match_dist=3000):
        self.step_size, self.retry_every, self.match_dist = step_size, retry_every, match_dist

    def reset(self, scenario, params):
        self.sources = []            # [{"id": (u, d, g), "value": float | None, "skips": int}]

    def _source(self, sig):
        ident = (sig["unique_traders"] * 200, sig["drawdown_bps"], sig["grad_progress_bps"])
        for s in self.sources:
            if sum(abs(a - b) for a, b in zip(s["id"], ident)) < self.match_dist:
                return s
        s = {"id": ident, "value": None, "skips": 0}
        self.sources.append(s)
        return s

    def act(self, obs):
        s = self._source(obs["sig"])
        if s["value"] is None or s["value"] >= 0:
            return "enter"
        s["skips"] += 1
        if s["skips"] >= self.retry_every:
            s["skips"] = 0
            return "enter"
        return "abstain"

    def feedback(self, obs, reward):
        s = self._source(obs["sig"])
        x = 1.0 if reward > 0 else -1.0
        s["value"] = x if s["value"] is None else s["value"] + self.step_size * (x - s["value"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.environ.get("SHIFT_BASE_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--out-dir", default="shift_results")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)

    # 1) the 9 SHIFT page scenarios (fixed change points) + 6 scenarios with a hidden, generator-drawn change point
    scenarios = [Scenario(seed=s, change=c) for s in (1, 42, 9999) for c in (16, 24, 32)]
    scenarios += [Scenario(seed=s) for s in range(101, 107)]

    # 2) your policy next to the published references, each run through the real OpenEnv client
    policies: dict = {"recency_example": RecencyPolicy}
    policies.update({pid: (lambda pid=pid: make_policy(pid)) for pid in REFERENCE_POLICIES})

    def make_env():
        c = ShiftEnv(base_url=a.base_url).sync()
        c.connect()
        return c

    result = compare(make_env, policies, scenarios)

    # 3) export: full reports (per-round history, before/after-change metrics, verification) + a summary table
    with open(os.path.join(a.out_dir, "comparison.json"), "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    md = to_markdown(result)
    with open(os.path.join(a.out_dir, "comparison.md"), "w") as f:
        f.write(md)
    print(md)
    print("wrote %s/comparison.json and comparison.md" % a.out_dir)


if __name__ == "__main__":
    main()
