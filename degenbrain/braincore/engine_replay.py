"""Deterministic full-engine replay with mismatch detection (R3 overlay file; DRAFT).

A RECORDING of an engine run is (input observation log, engine seed, configuration hash, code hash) plus the hashes
the run produced: per observation a short fingerprint (observation hash, ledger head, circuit chain head), and at fixed
checkpoints and at the end the full set: hashes() (ledger hash and length, tournament hash, lineage hash,
generations), ledger head, lineage_hash(), sha256 of the canonical state() JSON, the engine_run summary hash and a
digest of the shadow circuit layer (engine_intervene.engine_state).

REPLAY runs a fresh engine over a given observation log with a given configuration and compares, in order:
  header       engine seed, configuration hash, code hash, log hash and length (each reported if different);
  input        the first observation whose hash differs from the recorded one, or where the log ends early / runs
               long (index, what); the recorded control rows are re-applied at their recorded positions;
  state        the first observation after which the engine's fingerprint differs, and which of its parts differ
               (ledger head, ledger length, circuit chain head, circuit chain length);
  checkpoints  the first checkpoint whose full hashes differ and which of them differ; checkpoints never reached.
A replay is `ok` only if nothing differs. A header-only difference (e.g. a different code hash with identical
behaviour) is reported as such: the per-observation comparison then shows whether behaviour diverged.

Code hash: sha256 over {relative path: sha256 of the file} for the engine module and every module of the tree's
`degenbrain` package it imports, transitively (static `import` statements, including imports inside functions, found
with the standard-library ast module), plus the overlay driver braincore/engine_run.py. Two trees whose files differ
have different code hashes even when they behave identically (the private and public trees do).

Like engine_intervene, this module imports nothing from `degenbrain` at module level; the modules come from a Tree.
"""
import ast
import hashlib
import importlib.util
import os
import sys


def _load_ei():
    """engine_intervene, loaded by path under its overlay name (no package import, so this file also works next to
    another source tree; see engine_intervene.load_overlay)."""
    name = "degenbrain._r3overlay.engine_intervene"
    m = sys.modules.get(name)
    if m is None:
        spec = importlib.util.spec_from_file_location(
            name, os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine_intervene.py"))
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return m


EI = _load_ei()

FORMAT = "r3-engine-replay-1"
CHECKPOINT_EVERY = 500
CFG_FIELDS = ("seed", "gen_trades", "gen_seconds", "min_trades", "t2_crit", "unlock_flow_gen", "unlock_flow_trades",
              "unlock_curve_gen", "unlock_curve_trades", "unlock_provenance_gen", "unlock_provenance_trades")
FP_PARTS = ("observation", "ledger_head", "ledger_len", "circuit_head", "circuit_len")
CP_KEYS = ("hashes.ledger_hash", "hashes.ledger_len", "hashes.tournament_hash", "hashes.lineage_hash",
           "hashes.generations", "ledger_head", "lineage_hash", "state_sha256", "run_sha256", "circuit_sha256")


def _h(x, n=12):
    return EI.sha_json(x)[:n]


# ---------------------------------------------------------------------------------------------- header parts
def config_record(T, config, overrides=None):
    over = dict(T.ec.FAST) if config == "fast" else {}
    over.update(overrides or {})
    cfg = T.cfg_factory(**over)
    values = {k: getattr(cfg, k) for k in CFG_FIELDS}
    env = {"DEGEN_CIRCUITS": "shadow", **T.er.RESEARCH_FAST_ENV} if config == "fast" else {}
    body = {"config": config, "values": values, "environment": env,
            "schedule": "engine_run.schedule(n, %r)" % config}
    return {"seed": values["seed"], "sha256": EI.sha_json(body), "body": body}


def _module_file(root, mod):
    base = os.path.join(root, *mod.split("."))
    for cand in (base + ".py", os.path.join(base, "__init__.py")):
        if os.path.isfile(cand):
            return cand
    return None


def _imports(path, mod, is_pkg):
    with open(path, "rb") as f:
        tree = ast.parse(f.read())
    pkg = mod if is_pkg else mod.rsplit(".", 1)[0]
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names if a.name.split(".")[0] == "degenbrain")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = pkg.split(".")
                base = ".".join(parts[:len(parts) - node.level + 1])
                target = base + ("." + node.module if node.module else "")
            else:
                target = node.module or ""
            if target.split(".")[0] != "degenbrain":
                continue
            out.add(target)
            for a in node.names:                    # `from . import x` / `from .pkg import mod`
                out.add(target + "." + a.name)
    return out


def code_record(T):
    """{relative path: sha256} of brain.py's transitive in-package imports (+ the engine_run driver), and its hash."""
    import degenbrain
    root = os.path.dirname(os.path.dirname(os.path.abspath(degenbrain.__file__)))
    seen, todo, files = set(), ["degenbrain.brain", "degenbrain"], {}
    while todo:
        mod = todo.pop()
        if mod in seen:
            continue
        seen.add(mod)
        path = _module_file(root, mod)
        if path is None:
            continue                                  # a name imported from a module, not a module itself
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        with open(path, "rb") as f:
            files[rel] = hashlib.sha256(f.read()).hexdigest()
        parts = mod.split(".")
        for i in range(1, len(parts)):                # parent packages are executed on import
            todo.append(".".join(parts[:i]))
        todo.extend(sorted(_imports(path, mod, path.endswith("__init__.py"))))
    with open(T.er.__file__, "rb") as f:
        files["<overlay>/braincore/engine_run.py"] = hashlib.sha256(f.read()).hexdigest()
    return {"sha256": EI.sha_json(files), "files": files}


def fingerprint(eng):
    lay = eng.circuits.layer if eng.circuits is not None else None
    return [_h(eng.ledger.head), len(eng.ledger.hashes), _h(lay.circuit_hash()) if lay else None,
            lay.chain.n if lay else None]


def _flat(d, pre=""):
    out = {}
    for k, v in d.items():
        key = pre + k
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def checkpoint(T, eng):
    s = EI.engine_state(T, eng)
    return {k: v for k, v in _flat(s).items() if k in CP_KEYS}


# ---------------------------------------------------------------------------------------------- record / replay
def record(T, obs, config=EI.CONFIG, overrides=None, every=CHECKPOINT_EVERY, source=None):
    st = EI.EngineStepper(T, obs, config, overrides)
    per, cps = [], {}
    n = len(obs)
    for i in range(n):
        st.step()
        per.append([_h(obs[i])] + fingerprint(st.eng))
        if (i + 1) % every == 0 or i + 1 == n:
            cps[str(i + 1)] = checkpoint(T, st.eng)
    rec = {"format": FORMAT, "seed": None, "config": config_record(T, config, overrides), "code": code_record(T),
           "log": {"n": n, "sha256": EI.sha_json(obs), "source": source}, "checkpoint_every": every,
           "controls": [[i, a, arg] for i in sorted(st.sched) for a, arg in st.sched[i]],
           "per_observation": per, "checkpoints": cps, "final": cps[str(n)] if n else None}
    rec["seed"] = rec["config"]["seed"]
    rec["recording_sha256"] = EI.sha_json(rec)
    return rec


def replay(T, rec, obs, config=None, overrides=None):
    """Replay `obs` under (config, overrides) and compare with recording `rec`. Returns the report (see module doc)."""
    config = config or rec["config"]["body"]["config"]
    cr, code = config_record(T, config, overrides), code_record(T)
    header = []
    for what, got, want in (("seed", cr["seed"], rec["seed"]), ("config_sha256", cr["sha256"], rec["config"]["sha256"]),
                            ("code_sha256", code["sha256"], rec["code"]["sha256"]),
                            ("log_sha256", EI.sha_json(obs), rec["log"]["sha256"]),
                            ("log_length", len(obs), rec["log"]["n"])):
        if got != want:
            header.append({"what": what, "recorded": want, "replay": got})
    if any(h["what"] == "code_sha256" for h in header):
        a, b = rec["code"]["files"], code["files"]
        header[[h["what"] for h in header].index("code_sha256")]["files"] = {
            "differ": sorted(p for p in set(a) & set(b) if a[p] != b[p]),
            "only_in_recording": len(set(a) - set(b)), "only_in_replay": len(set(b) - set(a))}
    st = EI.EngineStepper(T, obs, config, overrides)
    st.sched = {}                                     # the recorded control rows are part of the input
    for i, a, arg in rec["controls"]:
        st.sched.setdefault(i, []).append((a, arg))
    inp = state = None
    cps, n_rec = [], rec["log"]["n"]
    for i in range(len(obs)):
        if i >= n_rec:
            inp = inp or {"index": i, "what": "log_runs_long"}
            break
        want = rec["per_observation"][i]
        oh = _h(obs[i])
        if inp is None and oh != want[0]:
            inp = {"index": i, "what": "observation_hash", "recorded": want[0], "replay": oh}
        st.step()
        got = [oh] + fingerprint(st.eng)
        if state is None and got[1:] != want[1:]:
            state = {"index": i, "diverged": [p for p, x, y in zip(FP_PARTS[1:], want[1:], got[1:]) if x != y]}
        key = str(i + 1)
        if key in rec["checkpoints"]:
            c = checkpoint(T, st.eng)
            bad = [k for k in CP_KEYS if c.get(k) != rec["checkpoints"][key].get(k)]
            cps.append({"after_observations": i + 1, "diverged": bad})
    if inp is None and len(obs) < n_rec:
        inp = {"index": len(obs), "what": "log_ends_early"}
    reached = {c["after_observations"] for c in cps}
    missing = sorted(int(k) for k in rec["checkpoints"] if int(k) not in reached)
    first_cp = next((c for c in cps if c["diverged"]), None)
    final = checkpoint(T, st.eng)
    ok = not header and inp is None and state is None and first_cp is None and not missing
    return {"ok": ok, "header": header, "first_input_divergence": inp, "first_state_divergence": state,
            "first_checkpoint_divergence": first_cp, "checkpoints_compared": len(cps), "checkpoints_missing": missing,
            "behaviour_identical": inp is None and state is None and first_cp is None and not missing,
            "final": final}
