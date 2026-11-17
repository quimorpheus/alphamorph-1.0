"""CLI: python -m degenbrain.lab <command> ...

  genome-validate FILE            validate a genome JSON file, print its hash
  synth-check [--seed N]          run the planted-edge and null (all-losing) synthetic worlds (self-validation summary)
  dev-baselines --db PATH         DEV mechanics run (read-only DB) -> --out-json / --out-md
  evolve --db PATH                population search on DEV validation folds (prints candidates; DEV only)
  evolve-dev --db PATH            full DEV evolution run: multi-seed search, top-k selection on validation, one DEV_HOLDOUT
                                  evaluation vs B0-B3 -> --out-json / --out-md (docs/LAB-DEV-EVOLUTION.*)
  freeze-manifest GENOMES.json    freeze candidate genomes into a hashed manifest (--out, --frozen-at, --code-sha,
                                  --protocol FILE)
  test-run --db PATH --manifest M --t0 TS --t1 TS --log FILE
                                  evaluate frozen genomes on a TEST window; REFUSES without a valid manifest and
                                  refuses a second run of the same manifest unless --deviation is given
--workers is accepted for interface stability; evaluation is sequential (1 worker) by design.
"""
import argparse
import json
import sys

from . import baselines as B
from . import costs as C
from . import data as D
from . import evaluate as E
from . import evolve as V
from . import features as F
from . import folds as FO
from . import genome as G
from . import stats as S
from . import synth


def _workers(a):
    if a.workers != 1:
        print("note: --workers %d requested; the lab evaluates sequentially (1 worker)" % a.workers, file=sys.stderr)


def cmd_genome_validate(a):
    with open(a.file) as f:
        g = G.loads(f.read())
    print(json.dumps({"ok": True, "hash": G.genome_hash(g), "species": G.species(g)}))


def cmd_synth_check(a):
    out = {}
    for world in ("planted", "null"):
        s, hot = synth.make_world(world, seed=a.seed)
        ds = F.build(s, role="SYNTHETIC")
        ev = E.Evaluator(ds, C.default())
        fl, hold = FO.walk_forward(ds, n_segments=5, max_horizon_s=1800)
        se = V.Search(ev, FO.validation_union(fl), seed=a.seed, pop=a.pop, min_tokens=20, seeds=[B.b1()])
        se.run(a.gens)
        pr = se.promoted()
        row = {"opps": len(ds.opps), "promoted": [G.short(g) for g in pr]}
        if pr:
            r = ev.evaluate(pr[0], hold.idxs, window=hold)
            c = S.clustered(r.values_eth())
            ent = r.entries()
            row["champion"] = G.strip_meta(pr[0])
            row["holdout_value_per_opp_micro_eth"] = {"mean": c["mean"] * 1e6, "ci95": [x * 1e6 for x in c["ci95"]],
                                                      "lcb95": c["lcb95"] * 1e6, "tokens": c["k"]}
            row["holdout_entries"] = len(ent)
            row["holdout_hot_share_of_entries"] = sum(1 for x in ent if hot[x[1]]) / max(1, len(ent))
        out[world] = row
    print(json.dumps(out, indent=1, sort_keys=True))


def cmd_dev_baselines(a):
    _workers(a)
    from . import devrun
    res = devrun.run(a.db, n_segments=a.segments, log=lambda m: print(m, file=sys.stderr))
    prev = appendix = None
    if a.stopgap_json:
        with open(a.stopgap_json) as f:
            prev = json.load(f)
    if a.stopgap_md:
        with open(a.stopgap_md) as f:
            appendix = f.read()
    devrun.write_reports(res, a.out_json, a.out_md, prev=prev, appendix_md=appendix)
    print(json.dumps({"json": a.out_json, "md": a.out_md, "runtime_s": res["runtime_s"]}))


def cmd_evolve(a):
    _workers(a)
    stream = D.load_db(a.db)
    ds = F.build(stream, role="DEV")
    leak = F.leakage_check(stream[: min(len(stream), 60000)], n_cuts=2)
    ev = E.Evaluator(ds, C.default(), leak_report=leak)
    fl, hold = FO.walk_forward(ds, n_segments=a.segments, max_horizon_s=1800, max_latency_s=15)
    se = V.Search(ev, FO.validation_union(fl), seed=a.seed, pop=a.pop, min_tokens=30, leak_report=leak,
                  seeds=[B.b1()] + [g for _, g in B.compositions()[:6]])
    se.run(a.gens)
    out = {"label": "DEV", "history": se.history, "promoted": [], "top": []}
    for g in se.final[:5]:
        out["top"].append({"hash": G.short(g), "fitness_validation": se.fitness(g), "genome": G.strip_meta(g)})
    for g in se.promoted():
        r = ev.evaluate(g, hold.idxs, window=hold)
        out["promoted"].append({"hash": G.short(g), "genome": G.strip_meta(g),
                                "holdout_value_per_opp": S.clustered(r.values_eth())})
    print(json.dumps(out, indent=1, sort_keys=True, default=str))


def cmd_evolve_dev(a):
    _workers(a)
    from . import evorun
    seeds = tuple(int(x) for x in a.seeds.split(","))
    res = evorun.run(a.db, seeds=seeds, pop=a.pop, gens=a.gens, n_segments=a.segments, top_k=a.top_k,
                     log=lambda m: print(m, file=sys.stderr, flush=True), max_cached_exits=a.max_cached_exits,
                     distinct=a.distinct)
    prev = None
    if a.previous_run:
        with open(a.previous_run) as f:
            prev = json.load(f)
    evorun.write_reports(res, a.out_json, a.out_md, prev=prev, prev_name=a.previous_run)
    print(json.dumps({"json": a.out_json, "md": a.out_md, "runtime_s": res["runtime_s"], "verdict": res["verdict"]}))


def cmd_freeze_manifest(a):
    """GENOMES.json is either a list of genomes (legacy) or {"roles": {"B0": g, .., "B3": g, "C1": g, ..},
    "mde_target_micro_eth": x, "test_window": {...}} (EXP-TI-1). Records the code's cost-model hash and validator."""
    from .validity import default as default_validity
    with open(a.genomes) as f:
        spec = json.load(f)
    with open(a.protocol) as f:
        proto = f.read()
    cost = C.default()
    roles = extra = None
    if isinstance(spec, dict):
        by_role = {r: G.validate(g) for r, g in spec["roles"].items()}
        gs = list(by_role.values())
        roles = {G.genome_hash(g): r for r, g in by_role.items()}
        extra = {k: v for k, v in spec.items() if k != "roles"}
    else:
        gs = [G.validate(g) for g in spec]
    m = FO.make_manifest(gs, a.frozen_at, a.code_sha, cost.hash(), default_validity().version, proto,
                         notes="cost model %s; mark policy exclude (trades only)" % cost.version, roles=roles,
                         extra=extra)
    with open(a.out, "w") as f:
        json.dump(m, f, indent=1, sort_keys=True)
    print(json.dumps({"manifest_hash": m["manifest_hash"], "n_genomes": len(gs)}))


def cmd_test_run(a):
    from . import testrun
    manifest = None
    if a.manifest:
        with open(a.manifest) as f:
            manifest = json.load(f)
    if manifest is None:
        raise FO.RefusedError("refusing to evaluate on a TEST window without a frozen candidate manifest")
    out = testrun.run_test(a.db, manifest, a.t0, a.t1, a.log, deviation=a.deviation)
    text = testrun.dumps(out)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text)
    print(text)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m degenbrain.lab")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("genome-validate")
    s.add_argument("file")
    s.set_defaults(fn=cmd_genome_validate)
    s = sub.add_parser("synth-check")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--pop", type=int, default=24)
    s.add_argument("--gens", type=int, default=6)
    s.set_defaults(fn=cmd_synth_check)
    s = sub.add_parser("dev-baselines")
    s.add_argument("--db", required=True)
    s.add_argument("--out-json", default="docs/LAB-DEV-BASELINES.json")
    s.add_argument("--out-md", default="docs/LAB-DEV-BASELINES.md")
    s.add_argument("--segments", type=int, default=5)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--stopgap-json", help="previous stop-gap run JSON (comparison table)")
    s.add_argument("--stopgap-md", help="previous stop-gap run markdown (kept as appendix)")
    s.set_defaults(fn=cmd_dev_baselines)
    s = sub.add_parser("evolve")
    s.add_argument("--db", required=True)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--pop", type=int, default=32)
    s.add_argument("--gens", type=int, default=8)
    s.add_argument("--segments", type=int, default=5)
    s.add_argument("--workers", type=int, default=1)
    s.set_defaults(fn=cmd_evolve)
    s = sub.add_parser("evolve-dev")
    s.add_argument("--db", required=True)
    s.add_argument("--seeds", default="0,1,2")
    s.add_argument("--pop", type=int, default=40)
    s.add_argument("--gens", type=int, default=12)
    s.add_argument("--top-k", type=int, default=3)
    s.add_argument("--segments", type=int, default=5)
    s.add_argument("--max-cached-exits", type=int, default=64)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--distinct", choices=("phenotype", "genotype"), default="phenotype")
    s.add_argument("--previous-run", help="JSON of an earlier run of the same search (labelled deviation section)")
    s.add_argument("--out-json", default="docs/LAB-DEV-EVOLUTION.json")
    s.add_argument("--out-md", default="docs/LAB-DEV-EVOLUTION.md")
    s.set_defaults(fn=cmd_evolve_dev)
    s = sub.add_parser("freeze-manifest")
    s.add_argument("genomes")
    s.add_argument("--out", required=True)
    s.add_argument("--frozen-at", required=True)
    s.add_argument("--code-sha", required=True)
    s.add_argument("--protocol", required=True)
    s.set_defaults(fn=cmd_freeze_manifest)
    s = sub.add_parser("test-run")
    s.add_argument("--db", required=True)
    s.add_argument("--manifest")
    s.add_argument("--t0", type=int, required=True)
    s.add_argument("--t1", type=int, required=True)
    s.add_argument("--log", required=True)
    s.add_argument("--deviation")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_test_run)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except FO.RefusedError as ex:
        print("REFUSED: %s" % ex, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
