#!/usr/bin/env python3
"""E7 (engine-driven, pre-registered): single-mechanism interventions on decisions of the exported engine (R3 DRAFT).

Protocol: experiments/E7_interventions/PREREGISTRATION.md (registered in its own commit before this experiment ran).
Driver: degenbrain/braincore/engine_intervene.py (brain.Engine, null model port, shadow circuits, configuration
'fast'). Worlds planted/null (E6 parameters), seeds 1-10, k = 5 decisions per stratum per run, 21 arms per decision.

usage:
  python experiments/E7_interventions/run_e7_engine.py --full [--workers N]         # recompute all 20 runs, compare
  python experiments/E7_interventions/run_e7_engine.py --full --write [--workers N] # (re)write the stored files
  python experiments/E7_interventions/run_e7_engine.py --check-unit planted:1        # one run vs its stored block
  python experiments/E7_interventions/run_e7_engine.py --table                       # print the stored primary table
Synthetic data only (label SYNTHETIC_TEST). Not evidence of profitability. Standard library only, offline.
"""
import argparse
import hashlib
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from degenbrain.braincore import engine_intervene as EI  # noqa: E402
from degenbrain.braincore import feed  # noqa: E402

EXPECTED = os.path.join(HERE, "expected_e7_engine.json")
SAMPLES = os.path.join(HERE, "sample_e7_engine.txt")
PREREG = os.path.join(HERE, "PREREGISTRATION.md")
PREREG_COMMIT = "16c71ddf62bd4ede86d4b159d70dc52b8f5c6862"   # the commit that added PREREGISTRATION.md
PREREG_BLOB = "072db3c8c7631b83211be6de7429768e919aa292"     # git blob sha1 of the registered text
PREREG_BYTES = 11332                      # length of the registered text (deviations are appended after it)
WORLDS = ("planted", "null")
SEEDS = tuple(range(1, 11))
K = 5
N_TOKENS, FEE_BPS, TAX_BPS = 160, 25, 0
BOOT_SEED, BOOT_N = 20261119, 2000
Z95 = 1.959963984540054
CONTROLS = ("identity_repeat", "placebo_unread_genome_key")
PLACEBO = "placebo_unread_genome_key"
HYPOTHESES = (
    ("H1", "planted", "INHIBITED/threat_veto", "threat_veto_off"),
    ("H2", "planted", "INHIBITED/threat_veto", "amygdala_clamp_all"),
    ("H3", "planted", "INHIBITED/nogo", "nogo_gate_off"),
    ("H4", "null", "INHIBITED/nogo", "nogo_gate_off"),
    ("H5", "planted", "INHIBITED/nogo", "memory_ablate"),
    ("H6", "planted", "REJECTED", "attention_route_all"),
)
HARNESS_FILES = ("degenbrain/braincore/engine_intervene.py", "degenbrain/braincore/engine_run.py",
                 "degenbrain/braincore/engine_cfg.py", "degenbrain/braincore/cfdiff.py",
                 "degenbrain/braincore/trace.py", "degenbrain/braincore/record.py",
                 "experiments/E7_interventions/run_e7_engine.py")
SAMPLE_UNITS = (("planted", 1), ("null", 1))


def git_blob_sha1(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def prereg_record():
    with open(PREREG, "rb") as f:
        data = f.read()
    return {"file": "experiments/E7_interventions/PREREGISTRATION.md", "commit": PREREG_COMMIT,
            "registered_blob_sha1": PREREG_BLOB, "registered_bytes": PREREG_BYTES,
            "registered_text_unchanged": git_blob_sha1(data[:PREREG_BYTES]) == PREREG_BLOB}


def harness_sha256():
    out = {}
    for p in HARNESS_FILES:
        with open(os.path.join(ROOT, p), "rb") as f:
            out[p] = hashlib.sha256(f.read()).hexdigest()
    return out


# ---------------------------------------------------------------------------------------------- one run (world, seed)
ARM_FIELDS = ("outcome", "reason", "flip", "direction", "first", "stages", "n_fields", "margin_delta",
              "engine_step_changed", "verdict_changed", "calls", "effective", "ok", "applied")
ARM_FIELDS_UNCHANGED = ("calls", "effective", "ok")      # arms with no changed field at all


def _arm_compact(a):
    """One arm as a list (field order ARM_FIELDS, or ARM_FIELDS_UNCHANGED when no field changed)."""
    ok = all(a["checks"].values())
    if not a["changed_fields"]:
        return [a["seam"]["calls"], a["seam"]["effective"], ok]
    return [a["verdict"]["outcome"], a["verdict"]["reason"], a["outcome_changed"], a["direction"],
            a["first_divergent_stage"], a["changed_stages"], len(a["changed_fields"]), a["margin_delta_ppm"],
            a["engine_step_changed"], a["verdict_changed"], a["seam"]["calls"], a["seam"]["effective"], ok,
            sorted(a["applied"])]


def arm(x):
    """Expand a stored arm list into a dict (unchanged arms: no flip, no change)."""
    if len(x) == len(ARM_FIELDS_UNCHANGED):
        d = dict(zip(ARM_FIELDS_UNCHANGED, x))
        d.update(flip=False, n_fields=0, verdict_changed=False)
        return d
    return dict(zip(ARM_FIELDS, x))


def run_unit(unit):
    world, seed = unit
    T = EI.Tree()
    obs, truth = feed.make_world(world, seed, n_tokens=N_TOKENS, fee_bps=FEE_BPS, tax_bps=TAX_BPS)
    base = EI.baseline(T, obs)
    picks, sizes = EI.sample(T, base["traces"], K, "E7:%s:%d" % (world, seed))
    pl = [(s, t) for s in EI.STRATA for t in picks[s]]
    cf = EI.counterfactuals(T, obs, [t for _s, t in pl], base=base, reverse_check=1, finish=True)
    decisions, samples = [], []
    for (stratum, t), d in zip(pl, cf["decisions"]):
        g = t["go_nogo"]
        decisions.append({
            "seq": t["seq"], "candidate": t["candidate"], "token": t["token"], "hidden_type": truth[t["token"]],
            "obs_index": d["obs_index"], "stratum": stratum, "outcome": t["outcome"], "reason": t["reason"],
            "margin_ppm": g["margin_ppm"],
            "checks": {"a1_trace": d["a1_reference_trace_equals_baseline"],
                       "a1_post_state": d["a1_reference_post_state_equals_forward"],
                       "a2_source_unchanged": d["a2_source_unchanged_after_arms"],
                       "a2_reverse_order_identical": d["reverse_order_identical"]},
            "post_state_sha256": d["forward_post_state"]["engine_state_sha256"],
            "arms": {a["intervention"]["name"]: _arm_compact(a) for a in d["arms"]},
            "full_sha256": EI.sha_json({k: d[k] for k in ("reference", "arms")})})
    first = {}
    for (stratum, _t), d in zip(pl, cf["decisions"]):
        first.setdefault(stratum, d)
    for stratum in EI.STRATA:
        if stratum in first:
            samples.append("### %s seed %d, stratum %s (first sampled decision)\n%s" % (
                world, seed, stratum, EI.render(T, first[stratum], fields=4)))
    rec = {"world": world, "seed": seed, "observations": len(obs), "obs_sha256": EI.sha_json(obs),
           "strata_sizes": sizes, "decisions_sampled": len(decisions),
           "baseline_final": cf["baseline_final"], "forward_final_equals_baseline": cf["final"] == cf["baseline_final"],
           "decisions": decisions}
    rec["unit_sha256"] = EI.sha_json(rec)
    return rec, "\n\n".join(samples)


# ---------------------------------------------------------------------------------------------- statistics
def wilson(x, n, z=Z95):
    if n == 0:
        return None
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 6), round(min(1.0, c + h), 6)]


def _pct(vals):
    m = len(vals)
    if m == 0:
        return None
    vals = sorted(vals)
    return [round(vals[int(math.floor(0.025 * m))], 6), round(vals[int(math.ceil(0.975 * m)) - 1], 6)]


def boot_ci(per_seed):
    """per_seed: list of (flips, n), one per seed cluster. Percentile CI of the pooled proportion."""
    rng = random.Random(BOOT_SEED)
    G = len(per_seed)
    vals, skipped = [], 0
    for _ in range(BOOT_N):
        x = n = 0
        for _g in range(G):
            f, m = per_seed[int(rng.random() * G)]
            x += f
            n += m
        if n == 0:
            skipped += 1
            continue
        vals.append(x / n)
    return _pct(vals), skipped


def boot_diff(a, b):
    rng = random.Random(BOOT_SEED)
    vals, skipped = [], 0
    for _ in range(BOOT_N):
        xa = na = xb = nb = 0
        for _g in range(len(a)):
            f, m = a[int(rng.random() * len(a))]
            xa += f
            na += m
        for _g in range(len(b)):
            f, m = b[int(rng.random() * len(b))]
            xb += f
            nb += m
        if na == 0 or nb == 0:
            skipped += 1
            continue
        vals.append(xa / na - xb / nb)
    return _pct(vals), skipped


def mcnemar_one_sided(b, c):
    n = b + c
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(b, n + 1)) / 2 ** n


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: (ps[i], i))
    adj = [None] * len(ps)
    run = 0.0
    m = len(ps)
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


def _flip(arm):
    return bool(arm.get("flip"))


def aggregate(units):
    names = [iv.name for iv in EI.INTERVENTIONS]
    cells, per_seed = [], {}
    for world in WORLDS:
        us = [u for u in units if u["world"] == world]
        for name in names:
            for stratum in EI.STRATA:
                ds = [(u["seed"], d) for u in us for d in u["decisions"] if d["stratum"] == stratum]
                arms = [(sd, arm(d["arms"][name])) for sd, d in ds]
                n = len(arms)
                flips = sum(1 for _s, a in arms if _flip(a))
                seeds = [(sum(1 for sd, a in arms if sd == s and _flip(a)), sum(1 for sd, _a in arms if sd == s))
                         for s in SEEDS]
                per_seed[(world, name, stratum)] = seeds
                dirs, first, md, rc, esc, reached, eff = {}, {}, [], 0, 0, 0, 0
                for _s, a in arms:
                    if a.get("direction"):
                        dirs[a["direction"]] = dirs.get(a["direction"], 0) + 1
                    if a.get("first"):
                        first[a["first"]] = first.get(a["first"], 0) + 1
                    if a.get("margin_delta") is not None:
                        md.append(a["margin_delta"])
                    if a.get("verdict_changed") and not a.get("flip"):
                        rc += 1
                    if a.get("engine_step_changed"):
                        esc += 1
                    reached += 1 if a["calls"] > 0 else 0
                    eff += 1 if a["effective"] > 0 else 0
                md.sort()
                bci, skipped = boot_ci(seeds) if n else (None, None)
                cells.append({
                    "world": world, "intervention": name, "stratum": stratum, "n": n, "flips": flips,
                    "proportion": round(flips / n, 6) if n else None, "wilson95": wilson(flips, n),
                    "bootstrap95": bci, "bootstrap_skipped": skipped, "directions": dirs,
                    "direction_summary": {"to_ACCEPTED": dirs.get("to_ACCEPTED", 0),
                                          "to_REJECTED": dirs.get("to_REJECTED", 0),
                                          "other": flips - dirs.get("to_ACCEPTED", 0) - dirs.get("to_REJECTED", 0)},
                    "first_divergent_stage": first,
                    "margin_delta_ppm": {"n": len(md), "median": (md[len(md) // 2] if len(md) % 2 else
                                                                  (md[len(md) // 2 - 1] + md[len(md) // 2]) // 2)
                                         if md else None, "min": md[0] if md else None,
                                         "max": md[-1] if md else None},
                    "reason_changes_within_class": rc, "engine_step_changed": esc,
                    "seam_reached": reached, "seam_effective": eff})
    diffs = []
    for name in names:
        for stratum in EI.STRATA:
            a, b = per_seed[("planted", name, stratum)], per_seed[("null", name, stratum)]
            na, nb = sum(m for _f, m in a), sum(m for _f, m in b)
            if na and nb:
                ci, sk = boot_diff(a, b)
                diffs.append({"intervention": name, "stratum": stratum,
                              "planted_minus_null": round(sum(f for f, _m in a) / na - sum(f for f, _m in b) / nb, 6),
                              "bootstrap95": ci, "bootstrap_skipped": sk})
    tests = []
    for hid, world, stratum, name in HYPOTHESES:
        b = c = n = 0
        for u in units:
            if u["world"] != world:
                continue
            for d in u["decisions"]:
                if d["stratum"] != stratum:
                    continue
                n += 1
                fi, fp = _flip(arm(d["arms"][name])), _flip(arm(d["arms"][PLACEBO]))
                b += 1 if fi and not fp else 0
                c += 1 if fp and not fi else 0
        tests.append({"id": hid, "world": world, "stratum": stratum, "intervention": name, "vs": PLACEBO,
                      "n_pairs": n, "b": b, "c": c, "p_one_sided": mcnemar_one_sided(b, c)})
    for t, adj in zip(tests, holm([t["p_one_sided"] for t in tests])):
        t["p_holm"] = adj
        t["p_one_sided"] = float("%.6g" % t["p_one_sided"])
        t["p_holm"] = float("%.6g" % t["p_holm"])
        t["reject_at_0.05_holm"] = t["p_holm"] < 0.05
    all_d = [d for u in units for d in u["decisions"]]
    controls = {}
    for name in CONTROLS:
        controls[name] = {"decisions": len(all_d), "flips": sum(1 for d in all_d if _flip(arm(d["arms"][name]))),
                          "arms_with_any_changed_field": sum(1 for d in all_d if arm(d["arms"][name])["n_fields"])}
    checks = {k: sum(1 for d in all_d if d["checks"][k] is False) for k in
              ("a1_trace", "a1_post_state", "a2_source_unchanged", "a2_reverse_order_identical")}
    checks["a2_reverse_order_checked"] = sum(1 for d in all_d if d["checks"]["a2_reverse_order_identical"] is not None)
    checks["a3_arm_failures"] = sum(1 for d in all_d for a in d["arms"].values() if not arm(a)["ok"])
    checks["forward_final_differs_from_baseline"] = sum(1 for u in units if not u["forward_final_equals_baseline"])
    checks["decisions"] = len(all_d)
    checks["arms"] = sum(len(d["arms"]) for d in all_d)
    sizes = {w: {s: sum(u["strata_sizes"][s] for u in units if u["world"] == w) for s in EI.STRATA} for w in WORLDS}
    sampled = {w: {s: sum(1 for u in units if u["world"] == w for d in u["decisions"] if d["stratum"] == s)
                   for s in EI.STRATA} for w in WORLDS}
    return {"cells": cells, "planted_minus_null": diffs, "hypotheses": tests, "controls": controls,
            "validity_failures": checks, "strata_population": sizes, "strata_sampled": sampled}


def build(units, samples):
    units = sorted(units, key=lambda u: (WORLDS.index(u["world"]), u["seed"]))
    res = {"experiment": "E7_engine_interventions", "label": "SYNTHETIC_TEST", "status": "R3 DRAFT",
           "scope": ("Mechanism-level counterfactuals on single decisions of the exported engine's shadow circuit layer "
                     "in synthetic worlds. Not evidence of profitability; says nothing about real markets."),
           "preregistration": prereg_record(), "harness_sha256": harness_sha256(),
           "design": {"worlds": list(WORLDS), "seeds": list(SEEDS), "k_per_stratum": K, "n_tokens": N_TOKENS,
                      "fee_bps": FEE_BPS, "tax_bps": TAX_BPS, "config": EI.CONFIG, "strata": list(EI.STRATA),
                      "interventions": [iv.describe() for iv in EI.INTERVENTIONS],
                      "bootstrap": {"seed": BOOT_SEED, "resamples": BOOT_N, "cluster": "world seed"},
                      "arm_fields": list(ARM_FIELDS), "arm_fields_unchanged": list(ARM_FIELDS_UNCHANGED),
                      "no_clean_seam": [{"mechanism": m, "why": w} for m, w in EI.NO_SEAM]},
           "units": units}
    res["results"] = aggregate(units)
    text = "\n\n".join(samples[(w, s)] for w, s in SAMPLE_UNITS if (w, s) in samples) + "\n"
    return res, text


def dump(res):
    return json.dumps(res, sort_keys=True, separators=(",", ":")) + "\n"


def run_all(workers=1):
    units = [(w, s) for w in WORLDS for s in SEEDS]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers) as ex:
            out = list(ex.map(run_unit, units))
    else:
        out = [run_unit(u) for u in units]
    return [r for r, _t in out], {u: t for u, (_r, t) in zip(units, out)}


def _table(res):
    L = []
    for c in res["results"]["cells"]:
        if c["n"] == 0 or c["intervention"] in CONTROLS:
            continue
        L.append("%-7s %-26s %-22s %3d/%-3d %.3f wilson [%.3f,%.3f] boot [%.3f,%.3f] %s" % (
            c["world"], c["intervention"], c["stratum"], c["flips"], c["n"], c["proportion"], c["wilson95"][0],
            c["wilson95"][1], c["bootstrap95"][0], c["bootstrap95"][1], c["direction_summary"]))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--check-unit", action="append", default=[])
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args(argv)
    if a.table:
        with open(EXPECTED) as f:
            print(_table(json.load(f)))
        return 0
    if a.check_unit:
        with open(EXPECTED) as f:
            stored = json.load(f)
        with open(SAMPLES) as f:
            smp = f.read()
        ok = True
        for spec in a.check_unit:
            w, s = spec.split(":")
            rec, text = run_unit((w, int(s)))
            want = next(u for u in stored["units"] if u["world"] == w and u["seed"] == int(s))
            same = dump(rec) == dump(want) and ((w, int(s)) not in SAMPLE_UNITS or text in smp)
            print("E7 engine unit %s: %s (unit_sha256 %s)" % (spec, "OK, byte-identical" if same else "MISMATCH",
                                                               rec["unit_sha256"][:16]))
            ok = ok and same
        return 0 if ok else 1
    if a.full:
        t0 = time.time()
        units, samples = run_all(a.workers)
        res, text = build(units, samples)
        out = dump(res)
        print("E7 engine full run: %d units, %.0f s, results sha256 %s, samples sha256 %s" % (
            len(units), time.time() - t0, hashlib.sha256(out.encode()).hexdigest(),
            hashlib.sha256(text.encode()).hexdigest()), file=sys.stderr)
        if a.write:
            with open(EXPECTED, "w") as f:
                f.write(out)
            with open(SAMPLES, "w") as f:
                f.write(text)
            return 0
        with open(EXPECTED) as f:
            exp = f.read()
        with open(SAMPLES) as f:
            smp = f.read()
        ok = exp == out and smp == text
        print("E7 engine full check: %s" % ("OK (expected_e7_engine.json and sample_e7_engine.txt reproduced)"
                                            if ok else "MISMATCH"))
        return 0 if ok else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
