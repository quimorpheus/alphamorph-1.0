#!/usr/bin/env python3
"""Acceptance check for the exported engine: private Engine vs public Engine on the same synthetic inputs (R3).

usage:
  python experiments/E7_interventions/engine_acceptance.py --write-inputs FILE      # public tree: dump the inputs
  python experiments/E7_interventions/engine_acceptance.py [--tree DIR] [--inputs FILE] [--only NAME] --out FILE
  python experiments/E7_interventions/engine_acceptance.py --check [--only NAME]    # public side vs recorded hashes

--tree selects the source tree whose `degenbrain` package is imported (default: this repository). For the acceptance
record the SAME command was run once with --tree pointing at an offline, read-only extraction of the private release
and once on this repository; both runs read the same inputs file and the two output files were compared byte for byte.
Every run constructs the engine with inference=None (the model path is inert), and network sockets are disabled
before anything from the tree is imported. Synthetic data only. Standard library only.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
RECORD = os.path.join(HERE, "acceptance_private_vs_public_engine.json")

# name -> (generator, args) ; generators: 'brain' = brain.SyntheticFeed (the engine module's own feed),
# 'core' = braincore.feed.SyntheticFeed (R2 verbatim excerpt), 'world' = braincore.feed.make_world
INPUTS = (
    ("brainfeed_s7_n60", "brain", {"seed": 7, "n_tokens": 60}),
    ("brainfeed_s11_n60", "brain", {"seed": 11, "n_tokens": 60}),
    ("brainfeed_s23_n150", "brain", {"seed": 23, "n_tokens": 150}),
    ("corefeed_s5_n60", "core", {"seed": 5, "n_tokens": 60}),
    ("e6_planted_s1_fee25", "world", {"world": "planted", "seed": 1, "n_tokens": 160, "fee_bps": 25, "tax_bps": 0}),
    ("e6_null_s1_fee25", "world", {"world": "null", "seed": 1, "n_tokens": 160, "fee_bps": 25, "tax_bps": 0}),
    ("planted_s2_n120", "world", {"world": "planted", "seed": 2, "n_tokens": 120}),
    ("null_s2_n120", "world", {"world": "null", "seed": 2, "n_tokens": 120}),
    ("planted_s3_n120_fee200", "world", {"world": "planted", "seed": 3, "n_tokens": 120, "fee_bps": 100,
                                         "tax_bps": 100}),
)


NETWORK_ATTEMPTS = []


def no_network():
    """Refuse every outgoing connection and name lookup (and count attempts). The socket class itself is kept, so
    standard-library modules that subclass it (ssl, http.client) still import."""
    import ssl  # noqa: F401  (imported before the guard is installed)
    import http.client  # noqa: F401

    def refuse(*a, **k):
        NETWORK_ATTEMPTS.append(1)
        raise OSError("network disabled for the acceptance check")
    socket.socket.connect = refuse
    socket.socket.connect_ex = refuse
    socket.create_connection = refuse
    socket.getaddrinfo = refuse


def load_by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def generate_inputs():
    return generate_inputs_subset(None)


def generate_inputs_subset(only):
    from degenbrain import brain
    from degenbrain.braincore import feed
    out = {}
    for name, gen, kw in INPUTS:
        if only and name not in only:
            continue
        if gen == "brain":
            obs = [dict(o) for o in brain.SyntheticFeed(**kw)]
        elif gen == "core":
            obs = [dict(o) for o in feed.SyntheticFeed(**kw)]
        else:
            obs, _truth = feed.make_world(**kw)
            obs = [dict(o) for o in obs]
        out[name] = obs
    return out


def tree_modules(tree_is_public):
    from degenbrain import brain, quality, papersim_version, store, config
    mods = {"brain": brain, "quality": quality, "papersim_version": papersim_version, "store": store,
            "load_risk": config.load_risk}
    if tree_is_public:
        from degenbrain.braincore.engine_cfg import EngineConfig
        factory = EngineConfig
    else:
        factory = config.Config            # the source tree's own configuration class, same overrides
    return mods, factory


def run_all(inputs, tree_is_public, only=None):
    er = load_by_path("_engine_run", os.path.join(REPO, "degenbrain", "braincore", "engine_run.py"))
    ec = load_by_path("_engine_cfg", os.path.join(REPO, "degenbrain", "braincore", "engine_cfg.py"))
    mods, factory = tree_modules(tree_is_public)
    res = {}
    for name, _g, _kw in INPUTS:
        if only and name not in only:
            continue
        obs = inputs[name]
        res[name] = {"obs_sha256": er.sha_json(obs), "observations": len(obs)}
        for config in er.CONFIGS:
            res[name][config] = er.run(mods, factory, ec.FAST, obs, config)
    # the engine module's own feed, regenerated inside this tree, must equal the shared input bytes
    from degenbrain import brain
    own = {}
    for name, gen, kw in INPUTS:
        if gen == "brain" and (not only or name in only):
            own[name] = er.sha_json([dict(o) for o in brain.SyntheticFeed(**kw)]) == res[name]["obs_sha256"]
    return {"results": res, "own_feed_equals_input": own}


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--tree", default=REPO)
    ap.add_argument("--inputs")
    ap.add_argument("--write-inputs")
    ap.add_argument("--out")
    ap.add_argument("--only", action="append")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    no_network()
    tree = os.path.abspath(a.tree)
    tree_is_public = tree == REPO
    sys.path.insert(0, tree)
    for k in list(os.environ):
        if k.startswith("DEGEN_"):
            del os.environ[k]
    if a.write_inputs:
        with open(a.write_inputs, "w") as f:
            json.dump(generate_inputs(), f, sort_keys=True, separators=(",", ":"))
        return 0
    if a.inputs:
        with open(a.inputs) as f:
            inputs = json.load(f)
    else:
        inputs = generate_inputs()
    out = run_all(inputs, tree_is_public, a.only)
    out["network_attempts"] = len(NETWORK_ATTEMPTS)
    print("tree modules loaded: %s" % sorted(m for m in sys.modules if m.startswith("degenbrain")), file=sys.stderr)
    if a.check:
        with open(RECORD) as f:
            rec = json.load(f)
        bad = []
        for name, r in out["results"].items():
            want = rec["results"][name]
            for k in ("obs_sha256", "default", "fast"):
                got = r[k]["run_sha256"] if k != "obs_sha256" else r[k]
                exp = want[k]["run_sha256"] if k != "obs_sha256" else want[k]
                if got != exp:
                    bad.append("%s/%s" % (name, k))
        print(json.dumps({"checked": sorted(out["results"]), "mismatches": bad}, indent=1))
        return 1 if bad else 0
    text = json.dumps(out, sort_keys=True, indent=1) + "\n"
    with open(a.out, "w") as f:
        f.write(text)
    print("wrote %s sha256 %s" % (a.out, hashlib.sha256(text.encode()).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
