#!/usr/bin/env python3
"""Acceptance check for the engine-driven interventions and the full-engine replay: private Engine vs public Engine
(R3 DRAFT).

usage:
  python experiments/E7_interventions/intervention_acceptance.py --write-inputs FILE     # public tree: inputs + recording
  python experiments/E7_interventions/intervention_acceptance.py [--tree DIR] --inputs FILE --out FILE --replay-out FILE
  python experiments/E7_interventions/intervention_acceptance.py --check [--only NAME]    # public side vs the record

B (interventions). For every input (an observation list), the SAME harness file (degenbrain/braincore/engine_intervene.py
of this repository, loaded by path) runs the baseline pass on the selected tree's brain.Engine, samples one decision per
stratum with the fixed key 'B:<input>', and runs the reference arm and all 21 interventions on each sampled decision.
The --out file of the private tree and of the public tree must be byte-identical.

C (replay). The inputs file also holds one RECORDING made by the public tree (braincore/engine_replay.py, input
'e6_planted_s1', checkpoints every 500 observations). Each tree replays the recorded log with the recorded control rows;
the --replay-out file reports the comparison. Expected: identical behaviour and hashes on both trees; the code hash
differs on the private tree because its files differ (reported with the common files that differ, by relative path,
and the count of files present on one side only).

--tree selects the source tree whose `degenbrain` package is imported (default: this repository). Network sockets are
disabled before anything from the tree is imported (the guard of engine_acceptance.py). Synthetic data only. Standard
library only.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
RECORD = os.path.join(HERE, "acceptance_interventions_private_vs_public.json")
BC = os.path.join(REPO, "degenbrain", "braincore")
INPUTS = (("e6_planted_s1", {"world": "planted", "seed": 1, "n_tokens": 160, "fee_bps": 25, "tax_bps": 0}),
          ("e6_null_s1", {"world": "null", "seed": 1, "n_tokens": 160, "fee_bps": 25, "tax_bps": 0}))
REPLAY_INPUT = "e6_planted_s1"
K = 1


def load_by_path(name, path):
    m = sys.modules.get(name)
    if m is None:
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return m


def harness():
    ei = load_by_path("degenbrain._r3overlay.engine_intervene", os.path.join(BC, "engine_intervene.py"))
    rp = load_by_path("degenbrain._r3overlay.engine_replay", os.path.join(BC, "engine_replay.py"))
    return ei, rp


def _arm_summary(a):
    v = a["verdict"]
    return {"outcome": v["outcome"], "reason": v["reason"], "outcome_changed": a["outcome_changed"],
            "first_divergent_stage": a["first_divergent_stage"], "changed_stages": a["changed_stages"],
            "changed_fields": len(a["changed_fields"]), "seam": [a["seam"]["calls"], a["seam"]["effective"]],
            "checks": a["checks"], "full_sha256": None}


def run_interventions(EI, T, name, obs):
    base = EI.baseline(T, obs)
    picks, sizes = EI.sample(T, base["traces"], K, "B:%s" % name)
    pl = [(s, t) for s in EI.STRATA for t in picks[s]]
    cf = EI.counterfactuals(T, obs, [t for _s, t in pl], base=base, reverse_check=1, finish=True)
    ds = []
    for (stratum, t), d in zip(pl, cf["decisions"]):
        arms = {}
        for a in d["arms"]:
            s = _arm_summary(a)
            s["full_sha256"] = EI.sha_json(a)
            arms[a["intervention"]["name"]] = s
        ds.append({"stratum": stratum, "seq": t["seq"], "candidate": t["candidate"], "obs_index": d["obs_index"],
                   "baseline": [t["outcome"], t["reason"]],
                   "a1_trace": d["a1_reference_trace_equals_baseline"],
                   "a1_post_state": d["a1_reference_post_state_equals_forward"],
                   "a2_source_unchanged": d["a2_source_unchanged_after_arms"],
                   "a2_reverse_order_identical": d["reverse_order_identical"],
                   "reference_sha256": EI.sha_json(d["reference"]),
                   "post_state": d["forward_post_state"], "arms": arms})
    return {"obs_sha256": EI.sha_json(obs), "observations": len(obs), "strata_sizes": sizes,
            "baseline_final": cf["baseline_final"], "forward_final_equals_baseline": cf["final"] == cf["baseline_final"],
            "decisions": ds}


def generate_inputs():
    from degenbrain.braincore import feed
    out = {}
    for name, kw in INPUTS:
        obs, _truth = feed.make_world(kw["world"], kw["seed"], n_tokens=kw["n_tokens"], fee_bps=kw["fee_bps"],
                                      tax_bps=kw["tax_bps"])
        out[name] = [dict(o) for o in obs]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--tree", default=REPO)
    ap.add_argument("--inputs")
    ap.add_argument("--write-inputs")
    ap.add_argument("--out")
    ap.add_argument("--replay-out")
    ap.add_argument("--only", action="append")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    guard = load_by_path("_engine_acceptance_guard", os.path.join(HERE, "engine_acceptance.py"))
    guard.no_network()
    tree = os.path.abspath(a.tree)
    public = tree == REPO
    sys.path.insert(0, tree)
    for k in list(os.environ):
        if k.startswith("DEGEN_"):
            del os.environ[k]
    EI, RP = harness()
    T = EI.Tree(public)
    if a.write_inputs:
        inputs = generate_inputs()
        rec = RP.record(T, inputs[REPLAY_INPUT], source={"input": REPLAY_INPUT, **dict(INPUTS)[REPLAY_INPUT]})
        with open(a.write_inputs, "w") as f:
            json.dump({"inputs": inputs, "recording": rec}, f, sort_keys=True, separators=(",", ":"))
        return 0
    if a.inputs:
        with open(a.inputs) as f:
            data = json.load(f)
        inputs, recording = data["inputs"], data["recording"]
    else:
        inputs, recording = generate_inputs(), None
    res = {}
    for name, _kw in INPUTS:
        if a.only and name not in a.only:
            continue
        res[name] = run_interventions(EI, T, name, inputs[name])
    out = {"results": res, "interventions": [iv.describe() for iv in EI.INTERVENTIONS],
           "network_attempts": len(guard.NETWORK_ATTEMPTS)}
    if a.check:
        with open(RECORD) as f:
            want = json.load(f)["results"]
        bad = [n for n in res if EI.canon_json(res[n]) != EI.canon_json(want[n])]
        print(json.dumps({"checked": sorted(res), "mismatches": bad}, indent=1))
        return 1 if bad else 0
    text = json.dumps(out, sort_keys=True, indent=1) + "\n"
    with open(a.out, "w") as f:
        f.write(text)
    print("wrote interventions sha256 %s" % hashlib.sha256(text.encode()).hexdigest())
    if recording is not None and a.replay_out:
        rep = RP.replay(T, recording, inputs[REPLAY_INPUT])
        rtext = json.dumps({"recording_sha256": recording["recording_sha256"], "report": rep,
                            "network_attempts": len(guard.NETWORK_ATTEMPTS)}, sort_keys=True, indent=1) + "\n"
        with open(a.replay_out, "w") as f:
            f.write(rtext)
        print("wrote replay report sha256 %s (ok %s, behaviour identical %s)" % (
            hashlib.sha256(rtext.encode()).hexdigest(), rep["ok"], rep["behaviour_identical"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
